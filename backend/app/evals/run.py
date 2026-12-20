"""Run the versioned evaluation suites. Defaults to offline providers."""

import argparse
import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from app.core.config import settings
from app.evals.loader import GUARDRAILS, ROOT, load_dataset
from app.evals.recall import evaluate as evaluate_recall
from app.evals.search import evaluate as evaluate_search
from app.evals.understand import evaluate
from app.services.llm import (
    FakeEmbeddingProvider,
    FakeLLMProvider,
    OpenAICompatibleEmbeddingProvider,
    OpenAICompatibleLLMProvider,
)


def _commit() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT.parent, text=True, stderr=subprocess.DEVNULL
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def run(suite: str, provider: str, limit: int | None) -> dict:
    data = load_dataset()
    fake = provider == "fake"
    suites = {}
    report = {
        "run_id": str(uuid4()),
        "timestamp_utc": datetime.now(UTC).isoformat(),
        "git_commit": _commit(),
        "dataset_sha256": data.dataset_sha256,
        "provider_mode": provider,
        "llm_model": "FakeLLMProvider" if fake else settings.llm_model,
        "embedding_model": "fake-v1" if fake else settings.embedding_model,
        "embedding_dim": settings.embedding_dim,
        "suites": suites,
    }
    llm = FakeLLMProvider() if fake else OpenAICompatibleLLMProvider()
    embedder = FakeEmbeddingProvider() if fake else OpenAICompatibleEmbeddingProvider()
    if suite in ("all", "understand"):
        suites["understand"] = evaluate(data.memories[:limit], llm, embedder)
    if suite in ("all", "search"):
        suites["search"] = evaluate_search(data.memories, data.queries[:limit], llm, embedder)
    if suite in ("all", "recall"):
        suites["recall"] = evaluate_recall(data.memories, data.scenarios[:limit], llm, embedder)
    return report


def _display(report: dict) -> None:
    print(
        f"run_id={report['run_id']}  provider={report['provider_mode']}  dim={report['embedding_dim']}"
    )
    print(f"dataset_sha256={report['dataset_sha256']}")
    print(f"{'suite':<14} {'status':<18} count  guardrails  coverage  p50(ms)  p95(ms)")
    for name, result in report["suites"].items():
        if name == "search":
            s = result["summary"]

            def metric(key, summary=s):
                return "N/A" if summary[key] is None else f"{summary[key]:.4f}"

            print(
                f"{name:<14} {result['status']:<18} {s['count']:>5} "
                f"Recall@5={metric('recall_at_5')} MRR@5={metric('mrr_at_5')} "
                f"NegRej={metric('negative_rejection_rate')} "
                f"p50(ms)={s['latency_ms_p50']:.2f} p95(ms)={s['latency_ms_p95']:.2f}"
            )
            continue
        if name == "recall":
            s = result["summary"]
            verdict = "PASS" if s["guardrails_passed"] else "FAIL"
            print(
                f"{name:<14} {result['status']:<18} {s['count']:>5} {verdict:>11} "
                f"evidence_grounding_rate={s['evidence_grounding_rate']:.4f} "
                f"forbidden_exclusion_rate={s['forbidden_exclusion_rate']:.4f} "
                f"top3_hit_rate={s['top3_hit_rate']:.4f} "
                f"p50(ms)={s['latency_ms_p50']:.2f} p95(ms)={s['latency_ms_p95']:.2f}"
            )
            for row in result["cases"]:
                if failure := row["first_error"]:
                    print(f"  {row['scenario_id']}  {failure['guardrail']}  {failure['reason']}")
            continue
        for label, s in [(name, result["summary"]), *result["by_split"].items()]:
            verdict = "PASS" if s["guardrails_passed"] else "FAIL"
            print(
                f"{label:<14} {result['status']:<18} {s['count']:>5} {verdict:>11}"
                f" {s['concept_coverage']:>9.4f} {s['latency_ms_p50']:>8.2f} {s['latency_ms_p95']:>8.2f}"
            )
        for rate in GUARDRAILS.values():
            print(f"  {rate} = {result['summary'][rate]:.4f}")
        for row in result["cases"]:
            if failure := row["first_error"]:
                print(f"  {row['case_id']}  {failure['guardrail']}  {failure['reason']}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", choices=["all", "understand", "search", "recall"], default="all")
    parser.add_argument("--provider", choices=["fake", "openai"], default="fake")
    parser.add_argument(
        "--limit", type=int, help="Run the first N cases, queries or scenarios per suite"
    )
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be positive")
    if args.output:
        target = args.output.resolve()
        if target.is_relative_to(ROOT.resolve()) or any(
            parent.exists() and os.path.samefile(parent, ROOT)
            for parent in (target, *target.parents)
        ):
            parser.error("cannot write to the evaluation trust root")
    try:
        report = run(args.suite, args.provider, args.limit)
        if args.output:
            args.output.write_text(
                json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
    except Exception as exc:  # noqa: BLE001 - redact at the CLI boundary
        # Do not echo third-party exception messages, connection strings or input text.
        print(
            f"Evaluation failed ({type(exc).__name__}). Check dataset, database, provider settings and output path.",
            file=sys.stderr,
        )
        return 2
    _display(report)
    return int(
        any(
            not result["summary"]["guardrails_passed"]
            for key, result in report["suites"].items()
            if key in ("understand", "recall")
        )
    )


if __name__ == "__main__":
    sys.exit(main())
