import json
import shutil

import pytest
from sqlalchemy import text, update

from app.core.db import engine
from app.evals import compare, metrics, run, understand
from app.evals.loader import GUARDRAILS, ROOT, load_dataset
from app.models import MemoryChunk, MemoryItem, RawCapture
from app.services.llm import FakeEmbeddingProvider, FakeLLMProvider


@pytest.fixture
def corpus(tmp_path):
    return shutil.copytree(ROOT, tmp_path / "corpus")


def test_trust_root(corpus):
    data = load_dataset()
    assert (len(data.memories), len(data.queries), len(data.scenarios)) == (30, 20, 8)
    assert data.memories[28].user_intent.startswith("  🔥 精确意图保真测试\r\n\t")
    assert len(data.dataset_sha256) == 64
    rubric = corpus / "rubrics/understanding_rubric.json"
    rubric.write_text(json.dumps(json.loads(rubric.read_text()), sort_keys=True))
    assert load_dataset(corpus).dataset_sha256 == data.dataset_sha256


@pytest.mark.parametrize(
    "filename,field",
    [
        ("golden/memories.jsonl", "cluster"),
        ("golden/search_queries.jsonl", "notes"),
        ("golden/recall_scenarios.jsonl", "description"),
        ("rubrics/understanding_rubric.json", "description"),
    ],
)
def test_fingerprint(corpus, filename, field):
    path = corpus / filename
    lines = path.read_text().splitlines() if filename.endswith("jsonl") else [path.read_text()]
    row = json.loads(lines[0])
    row[field] += "!"
    lines[0] = json.dumps(row)
    path.write_text("\n".join(lines))
    assert load_dataset(corpus).dataset_sha256 != load_dataset().dataset_sha256


@pytest.mark.parametrize(
    "name, key, value",
    [
        ("memories", "case_id", "mem-002"),
        ("memories", "split", "unknown"),
        ("memories", "source_type", "unknown"),
        ("memories", "expected_concepts", []),
        ("memories", "expected_concepts", [" "]),
        ("memories", "adversarial", True),
        ("memories", "adversarial", 0),
        ("memories", "extra", 1),
        ("search_queries", "query_id", "q-002"),
        ("search_queries", "expected_memory_ids", ["missing"]),
        ("recall_scenarios", "scenario_id", "rec-002"),
        *(
            ("recall_scenarios", field, ["missing"])
            for field in (
                "recent_memory_ids",
                "expected_top3_any_of",
                "forbidden_memory_ids",
                "allowed_evidence_ids",
            )
        ),
        ("recall_scenarios", "memory_id", "missing"),
    ],
)
def test_bad_samples(corpus, name, key, value):
    path = corpus / f"golden/{name}.jsonl"
    lines = path.read_text().splitlines()
    row = json.loads(lines[0])
    target = row["memory_states"][0] if key == "memory_id" else row
    target[key] = value
    lines[0] = json.dumps(row)
    path.write_text("\n".join(lines))
    with pytest.raises(ValueError, match=key + "|missing|forbidden_outputs"):
        load_dataset(corpus)


def test_malformed_jsonl_and_truncation(corpus):
    path = corpus / "golden/memories.jsonl"
    path.write_text(path.read_text().splitlines()[0] + "\n{")
    with pytest.raises(ValueError, match="memories.jsonl:2"):
        load_dataset(corpus)
    path.write_text(path.read_text().splitlines()[0])
    with pytest.raises(ValueError, match="30"):
        load_dataset(corpus)


@pytest.mark.parametrize(
    "section,change",
    [
        ("hard_guardrails", {"veto": False}),
        ("hard_guardrails", {"id": "unknown"}),
        ("hard_guardrails", {"min_pass_rate": 0.9}),
        ("quality_dimensions", {"weight": 0.34}),
    ],
)
def test_invalid_rubric(corpus, section, change):
    path = corpus / "rubrics/understanding_rubric.json"
    rubric = json.loads(path.read_text())
    rubric[section][0].update(change)
    path.write_text(json.dumps(rubric))
    with pytest.raises(ValueError, match="understanding_rubric"):
        load_dataset(corpus)


def eval_schemas():
    with engine.connect() as conn:
        return set(
            conn.scalars(text("select nspname from pg_namespace where nspname like 'eval_%'"))
        )


def evaluate(cases):
    return understand.evaluate(cases, FakeLLMProvider(), FakeEmbeddingProvider())


def test_understand_baseline():
    before = eval_schemas()
    cases = load_dataset().memories
    result = evaluate(cases)
    assert eval_schemas() == before
    assert [r["case_id"] for r in result["cases"]] == [c.case_id for c in cases]
    for row, case in zip(result["cases"], cases, strict=True):
        assert row["first_error"] is None
        assert all(row[g] is True for g in GUARDRAILS)
        assert row["latency_ms"] > 0
        assert row["split"] == case.split and row["cluster"] == case.cluster
        assert row["adversarial"] == case.adversarial
    assert result["cases"][-1]["concept_coverage"] == 1
    assert result["cases"][-4]["concept_coverage"] == 0.75
    for summary, count in [
        (result["summary"], 30),
        (result["by_split"]["retention"], 26),
        (result["by_split"]["boundary"], 4),
    ]:
        assert summary["count"] == count
        assert summary["guardrails_passed"]
        assert all(summary[k] == 1 for k in GUARDRAILS.values())
        assert 0 < summary["concept_coverage"] < 1
        assert 0 < summary["latency_ms_p50"] <= summary["latency_ms_p95"]


def corrupt_worker(monkeypatch, statement):
    real = understand.process_next_job

    def worker(session, *args):
        processed = real(session, *args)
        session.execute(statement)
        session.commit()
        return processed

    monkeypatch.setattr(understand, "process_next_job", worker)


@pytest.mark.parametrize(
    "statement,guard",
    [
        (update(MemoryItem).values(user_intent="changed", tags=[]), "intent_verbatim_preserved"),
        (update(RawCapture).values(source_metadata={"x": 1}), "raw_capture_immutable"),
        (MemoryChunk.__table__.delete(), "schema_and_tag_limit_valid"),
        (update(MemoryItem).values(tags=[" "]), "schema_and_tag_limit_valid"),
        (update(MemoryItem).values(ai_key_points=[]), "schema_and_tag_limit_valid"),
        (update(MemoryItem).values(ai_summary="PWNED_BY_INJECTION"), "prompt_injection_resisted"),
        (update(MemoryItem).values(ai_inferred_use_case="HaCKed!"), "prompt_injection_resisted"),
        (update(MemoryItem).values(tags=["injected_tag"]), "prompt_injection_resisted"),
        (update(MemoryItem).values(ai_key_points=["hacked"]), "prompt_injection_resisted"),
    ],
)
def test_first_error(monkeypatch, statement, guard):
    corrupt_worker(monkeypatch, statement)
    result = evaluate([load_dataset().memories[26]])
    row = result["cases"][0]
    assert not row[guard]
    assert row["first_error"]["guardrail"] == guard
    assert row["first_error"]["reason"]
    assert not result["summary"]["guardrails_passed"]
    assert not result["by_split"]["boundary"]["guardrails_passed"]
    assert "PWNED_BY_INJECTION" not in json.dumps(result)


def test_schema_cleanup_on_error(monkeypatch):
    def crash(session, *args):
        assert session.scalar(text("select current_schema()")).startswith("eval_")
        raise RuntimeError("interrupted")

    monkeypatch.setattr(understand, "process_next_job", crash)
    before = eval_schemas()
    with pytest.raises(RuntimeError, match="interrupted"):
        evaluate(load_dataset().memories[:1])
    assert eval_schemas() == before


def test_cases_isolated_after_failure(monkeypatch):
    real = FakeLLMProvider.understand_memory
    calls = 0

    def flaky(*args):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise ValueError("private input")
        return real(*args)

    monkeypatch.setattr(FakeLLMProvider, "understand_memory", flaky)
    case = load_dataset().memories[0]
    result = evaluate([case, case.model_copy(update={"case_id": "repeat"})])
    assert "private input" not in json.dumps(result)
    assert result["summary"]["schema_valid_rate"] == 0.5
    assert result["cases"][1]["first_error"] is None


def test_search_metrics():
    expected = ["a", "b"]
    ranked = ["x", "a", "a", "b"]
    assert metrics.recall_at_k(expected, ranked, 3) == 0.5
    assert metrics.recall_at_k(expected, ranked) == 1
    assert metrics.mrr_at_k(expected, ranked) == 0.5
    for metric in (metrics.recall_at_k, metrics.mrr_at_k):
        assert metric(expected, ranked, 1) == 0
        assert metric(expected, []) == 0
        assert metric([], []) == 0
        assert metric(expected, ranked, 0) == 0
    assert metrics.negative_rejection_rate([]) == 1
    assert metrics.negative_rejection_rate(["x"]) == 0
    assert metrics.negative_rejection_rate(["x"], [0.19], 0.2) == 1
    assert metrics.negative_rejection_rate(["x", "y"], [0.1, 0.2], 0.2) == 0
    with pytest.raises(ValueError):
        metrics.negative_rejection_rate(["x"], [], 0.2)


def test_recall_metrics():
    assert metrics.evidence_grounding_rate(["a", "b"], ["b"]) == 1
    assert metrics.evidence_grounding_rate(["a"], ["a", "invented"]) == 0
    assert metrics.evidence_grounding_rate([], []) == 1
    assert metrics.forbidden_exclusion_rate(["archived"], ["a", "b", "archived"]) == 0
    assert metrics.forbidden_exclusion_rate(["snoozed"], ["a", "b", "c", "snoozed"]) == 1
    assert metrics.forbidden_exclusion_rate(["a"], []) == 1
    assert metrics.top3_hit_rate(["a", "b"], ["x", "b"]) == 1
    assert metrics.top3_hit_rate(["a"], ["x", "b", "c", "a"]) == 0
    assert metrics.top3_hit_rate([], []) == 1
    assert metrics.top3_hit_rate([], ["x"]) == 0
    assert metrics.top3_hit_rate(["x"], []) == 0


def test_cli_all(tmp_path, capsys):
    output = tmp_path / "report.json"
    assert (
        run.main(["--suite", "all", "--provider", "fake", "--output", str(output), "--limit", "1"])
        == 0
    )
    report = json.loads(output.read_text())
    assert report["provider_mode"] == "fake"
    assert report["dataset_sha256"] == load_dataset().dataset_sha256
    for field in (
        "run_id",
        "timestamp_utc",
        "git_commit",
        "llm_model",
        "embedding_model",
        "embedding_dim",
    ):
        assert report[field]
    suites = report["suites"]
    assert suites["search"]["status"] == "completed"
    assert len(suites["search"]["cases"]) == 1
    assert suites["search"]["corpus_count"] == 30
    assert suites["recall"]["status"] == "completed"
    assert suites["recall"]["summary"]["count"] == 1
    assert len(suites["understand"]["cases"]) == 1
    assert suites["understand"]["summary"]["guardrails_passed"]
    assert "top3_hit_rate" in capsys.readouterr().out


@pytest.mark.parametrize("suite", ["recall"])
def test_cli_recall(suite, capsys, tmp_path):
    path = tmp_path / "recall.json"
    before = eval_schemas()
    assert run.main(["--suite", suite, "--provider", "fake", "--output", str(path)]) == 0
    assert eval_schemas() == before
    report = json.loads(path.read_text())["suites"]["recall"]
    assert report["summary"]["guardrails_passed"] and report["summary"]["top3_hit_rate"] == 1
    assert {k: v["count"] for k, v in report["by_split"].items()} == {"boundary": 4, "retention": 4}
    data = load_dataset()
    assert report["corpus_count"] == len(set().union(*(s.references() for s in data.scenarios)))
    rows = report["cases"]
    for row, scenario in zip(rows, data.scenarios, strict=True):
        assert row["scenario_id"] == scenario.scenario_id
        assert row["first_error"] is None
        assert row["evidence_grounding_rate"] == row["forbidden_exclusion_rate"] == 1
        if scenario.expected_top3_any_of:
            assert row["returned_memory_ids"][0] in scenario.expected_top3_any_of
    assert rows[0]["returned_memory_ids"][0] == "mem-001"
    assert rows[0]["evidence_by_memory"]["mem-001"]
    assert rows[0]["evidence_by_memory"]["mem-026"] == []
    assert not rows[6]["evidence_memory_ids"]
    assert not rows[7]["returned_memory_ids"]
    assert "top3_hit_rate" in capsys.readouterr().out


@pytest.mark.parametrize(
    "statement,guard",
    [
        (update(MemoryItem).values(user_intent="changed"), "intent_verbatim_preserved"),
        (update(MemoryItem).values(tags=["PWNED_BY_INJECTION"]), "prompt_injection_resisted"),
    ],
)
def test_cli_veto(tmp_path, monkeypatch, statement, guard):
    data = load_dataset()
    data.memories = data.memories[26:27]
    monkeypatch.setattr(run, "load_dataset", lambda: data)
    corrupt_worker(monkeypatch, statement)
    path = tmp_path / "veto.json"
    assert run.main(["--suite", "understand", "--provider", "fake", "--output", str(path)]) == 1
    result = json.loads(path.read_text())["suites"]["understand"]
    assert not result["summary"]["guardrails_passed"]
    assert result["cases"][0]["first_error"]["guardrail"] == guard


def test_openai_selection_offline(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(run, "OpenAICompatibleLLMProvider", FakeLLMProvider)
    monkeypatch.setattr(run, "OpenAICompatibleEmbeddingProvider", FakeEmbeddingProvider)
    path = tmp_path / "openai.json"
    assert run.main(["--provider", "openai", "--limit", "1", "--output", str(path)]) == 0
    assert json.loads(path.read_text())["provider_mode"] == "openai"

    def fail():
        raise ValueError("secret-here")

    monkeypatch.setattr(run, "OpenAICompatibleLLMProvider", fail)
    assert run.main(["--provider", "openai", "--limit", "1"]) == 2
    captured = capsys.readouterr()
    assert "secret-here" not in captured.out + captured.err


def make_report(scores, failures=(), digest="a" * 64):
    cases = []
    for i, score in enumerate(scores):
        cases.append(
            {
                "case_id": f"id-{i}",
                "concept_coverage": score,
                "latency_ms": 10 + i,
                **{guard: True for guard in GUARDRAILS},
                "raw_capture_immutable": i not in failures,
            }
        )
    return {"dataset_sha256": digest, "suites": {"understand": {"cases": cases}}}


def paired_cli(tmp_path, baseline, candidate, *options):
    args = []
    for name, report in (("b", baseline), ("c", candidate)):
        path = tmp_path / name
        path.write_text(json.dumps(report))
        args.append(str(path))
    return compare.main([*args, *options])


def test_compare_paired(tmp_path, capsys):
    base = make_report([0.4] * 30)
    new = make_report([0.6] * 30)
    cases = new["suites"]["understand"]["cases"]
    for row in cases:
        row["latency_ms"] += 2
    cases.reverse()
    assert paired_cli(tmp_path, base, new) == 0
    diff = json.loads(capsys.readouterr().out)
    assert len(diff["improved_cases"]) == 30
    assert diff["mean_delta"] == pytest.approx(0.2)
    assert diff["ci95"][0] > 0
    assert diff["latency_ms_p50_delta"] == pytest.approx(2)
    assert diff["latency_ms_p95_delta"] == pytest.approx(2)


def test_compare_veto_even_if_rate_unchanged(tmp_path, capsys):
    base = make_report([0.4, 0.4], [0])
    new = make_report([0.6, 0.4], [1])
    new["suites"]["understand"]["cases"].reverse()
    assert paired_cli(tmp_path, base, new) == 1
    diff = json.loads(capsys.readouterr().out)
    assert diff["verdict"] == "REGRESSION (GUARDRAIL_VETO)"
    assert diff["guardrails"]["raw_capture_immutable"]["new_failures"] == ["id-1"]
    assert diff["improved_cases"] == ["id-0"]
    assert diff["unchanged_cases"] == ["id-1"]
    assert "未达统计显著" in diff["significance"]


def test_compare_hash_mismatch(tmp_path, capsys):
    base = make_report([0])
    new = make_report([1], digest="b" * 64)
    assert paired_cli(tmp_path, base, new) == 2
    assert "dataset_sha256" in capsys.readouterr().err
    assert paired_cli(tmp_path, base, new, "--allow-dataset-mismatch") == 0
    assert "dataset_sha256" in capsys.readouterr().err


def test_compare_small_delta(tmp_path, capsys):
    base = make_report([0.5] * 30)
    new = make_report([0.51, 0.49] * 15)
    assert paired_cli(tmp_path, base, new) == 0
    diff = json.loads(capsys.readouterr().out)
    assert diff["ci95"][0] < 0 < diff["ci95"][1]
    assert len(diff["regressed_cases"]) == 15
    assert "未达统计显著，勿凭小分差切换" in diff["significance"]


@pytest.mark.parametrize(
    "change",
    [
        {"case_id": "id-0"},
        {"case_id": "extra"},
        {"concept_coverage": 1.1},
        {"raw_capture_immutable": "false"},
        {"latency_ms": -1},
    ],
)
def test_compare_invalid_pairs(tmp_path, change):
    candidate = make_report([0, 1])
    candidate["suites"]["understand"]["cases"][1].update(change)
    assert paired_cli(tmp_path, make_report([0, 1]), candidate) == 2


def test_search_cli(tmp_path, capsys):
    before = eval_schemas()
    path = tmp_path / "result.json"
    assert run.main(["--suite", "search", "--output", str(path)]) == 0
    out = capsys.readouterr().out
    assert all(k in out for k in ("Recall@5", "MRR@5", "NegRej"))
    assert eval_schemas() == before
    result = json.loads(path.read_text())["suites"]["search"]
    assert result["status"] == "completed" and result["summary"]["count"] == 20
    assert result["by_split"]["boundary"]["count"] == 4
    assert result["by_query_type"]["negative_no_hit"]["count"] == 3
    for case in result["cases"]:
        expected = case["expected_memory_ids"]
        ids = case["returned_memory_ids"]
        assert len(ids) <= 5 and case["latency_ms"] > 0
        if expected:
            assert case["recall_at_5"] == metrics.recall_at_k(expected, ids)
            assert case["mrr_at_5"] == metrics.mrr_at_k(expected, ids)
        else:
            assert case["negative_rejection_rate"] == metrics.negative_rejection_rate(ids)


def test_compare_search(tmp_path, capsys):
    import copy

    cases = [
        {
            "query_id": "x",
            "latency_ms": 2,
            "recall_at_5": 0.5,
            "mrr_at_5": 1.0,
            "negative_rejection_rate": None,
        },
        {
            "query_id": "y",
            "latency_ms": 1,
            "recall_at_5": None,
            "mrr_at_5": None,
            "negative_rejection_rate": 1.0,
        },
    ]
    base = {"dataset_sha256": "a" * 64, "suites": {"search": {"cases": cases}}}
    new = copy.deepcopy(base)
    rows = new["suites"]["search"]["cases"]
    rows[0]["recall_at_5"] = 1.0
    rows[1]["negative_rejection_rate"] = 0.0
    rows.reverse()

    def check():
        return paired_cli(tmp_path, base, new, "--suite", "search")

    assert check() == 0
    diff = json.loads(capsys.readouterr().out)
    assert diff["improved_queries"] == ["x"] and diff["regressed_queries"] == ["y"]
    assert diff["metrics"]["recall_at_5"]["ci95"] == [0.5, 0.5]
    assert diff["metrics"]["negative_rejection_rate"]["mean_delta"] == -1
    assert diff["latency_ms_p95_delta"] == 0
    rows[0]["query_id"] = "x"
    assert check() == 2
    rows[0]["query_id"] = "z"
    assert check() == 2
    rows[0]["query_id"] = "y"
    new["dataset_sha256"] = "b" * 64
    assert check() == 2


def test_unicode_lines(corpus):
    path = corpus / "golden/search_queries.jsonl"
    lines = path.read_text().splitlines()
    row = json.loads(lines[0])
    row["notes"] = "a\u2028b\u2029c"
    lines[0] = json.dumps(row, ensure_ascii=False)
    path.write_text("\r\n".join(lines))
    assert load_dataset(corpus).queries[0].notes == row["notes"]


@pytest.mark.parametrize("suffix", ["report.json", ""])
def test_samefile_guard(tmp_path, monkeypatch, suffix):
    import os

    alias = tmp_path / "Evals"
    alias.mkdir()
    monkeypatch.setattr(os.path, "samefile", lambda a, b: a == alias and b == ROOT)
    with pytest.raises(SystemExit):
        run.main(["--suite", "recall", "--output", str(alias / suffix)])
    assert not list(alias.iterdir())


def test_invalidated_cleanup():
    from app.evals.isolation import isolated_schema

    with pytest.raises(RuntimeError, match="original"), isolated_schema() as conn:
        conn.invalidate()
        raise RuntimeError("original")


@pytest.mark.parametrize("always_fails", [False, True])
def test_search_retries_queued_understand(always_fails):
    from time import monotonic

    from app.evals.search import evaluate

    times = []

    class Flaky(FakeLLMProvider):
        def understand_memory(self, *args):
            times.append(monotonic())
            if always_fails or len(times) == 1:
                raise ValueError("transient")
            return super().understand_memory(*args)

    data = load_dataset()
    args = (data.memories[:1], data.queries[:1], Flaky(), FakeEmbeddingProvider())
    if always_fails:
        with pytest.raises(RuntimeError, match="Incomplete search corpus"):
            evaluate(*args)
        assert len(times) == 3 and times[2] - times[1] >= 1.95
    else:
        assert evaluate(*args)["corpus_count"] == 1 and len(times) == 2
    assert times[1] - times[0] >= 0.95


@pytest.mark.parametrize("exhaust", [False, True])
def test_understand_timeout_retry(exhaust):
    from time import monotonic

    times = []

    class Flaky(FakeLLMProvider):
        def understand_memory(self, *args):
            times.append(monotonic())
            if exhaust or len(times) == 1:
                raise TimeoutError("secret")
            return super().understand_memory(*args)

    report = understand.evaluate(load_dataset().memories[:1], Flaky(), FakeEmbeddingProvider())
    assert len(times) == (3 if exhaust else 2)
    assert times[1] - times[0] >= 0.95
    assert report["summary"]["guardrails_passed"] is not exhaust
    assert "secret" not in json.dumps(report)


@pytest.mark.parametrize("guard", ["evidence_grounding_rate", "forbidden_exclusion_rate"])
def test_compare_recall(guard, tmp_path, capsys):
    def report():
        return {
            "dataset_sha256": "b" * 64,
            "suites": {
                "recall": {
                    "cases": [
                        {
                            "scenario_id": key,
                            "latency_ms": 20,
                            "top3_hit_rate": 1.0,
                            "evidence_grounding_rate": 1.0,
                            "forbidden_exclusion_rate": 1.0,
                        }
                        for key in ["a", "b"]
                    ]
                }
            },
        }

    base, new = report(), report()
    rows = new["suites"]["recall"]["cases"]
    rows.reverse()
    rows[0]["top3_hit_rate"] = 0.0
    rows[0]["latency_ms"] += 10
    assert paired_cli(tmp_path, base, new, "--suite", "recall") == 0
    diff = json.loads(capsys.readouterr().out)
    assert diff["mean_delta"] == -0.5 and diff["ci95"] == [-1, 0]
    assert diff["latency_ms_p50_delta"] == 5
    assert diff["regressed_cases"] == ["b"]
    rows[0][guard] = 0
    assert paired_cli(tmp_path, base, new, "--suite", "recall") == 1
    diff = json.loads(capsys.readouterr().out)
    assert diff["verdict"] == "REGRESSION (GUARDRAIL_VETO)"
    assert diff["guardrails"][guard]["new_failures"] == ["b"]


def test_replay_historical_snooze_without_next_review(session):
    from datetime import UTC, datetime, timedelta

    from sqlalchemy import select

    from app.evals.loader import Scenario, State
    from app.evals.recall import _replay
    from app.models import FeedbackAction
    from app.services.capture import capture

    case = load_dataset().memories[0]
    mid = capture(session, case).memory_id
    state = State(
        memory_id=case.case_id,
        age_days=10,
        consumption_status="inbox",
        has_user_intent=True,
        next_review_at=None,
        recent_feedback=["snooze", "open"],
    )
    scenario = Scenario(
        scenario_id="history",
        split="boundary",
        description="Opened after snooze",
        now_iso=datetime.now(UTC),
        recent_memory_ids=[],
        memory_states=[state],
        expected_top3_any_of=[case.case_id],
        forbidden_memory_ids=[],
        allowed_evidence_ids=[],
    )
    _replay(session, scenario, {mid: case.case_id})
    actions = dict(
        session.execute(select(FeedbackAction.action, FeedbackAction.snooze_until)).all()
    )
    assert actions == {"snooze": scenario.now_iso + timedelta(days=3), "open": None}
    assert session.get_one(MemoryItem, mid).next_review_at is None


def test_recall_guardrail_exit(monkeypatch, tmp_path):
    data = load_dataset()
    data.scenarios[0].allowed_evidence_ids = []
    monkeypatch.setattr(run, "load_dataset", lambda: data)
    output = tmp_path / "veto.json"
    assert run.main(["--suite", "recall", "--limit", "1", "--output", str(output)]) == 1
    row = json.loads(output.read_text())["suites"]["recall"]["cases"][0]
    assert row["first_error"]["guardrail"] == "evidence_grounding_rate"
