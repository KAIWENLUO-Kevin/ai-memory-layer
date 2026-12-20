import json
import shutil

import pytest

from app.evals.loader import ROOT, load_dataset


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
