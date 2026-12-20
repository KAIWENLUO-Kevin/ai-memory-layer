"""Compare paired understand, search or recall reports."""

import argparse
import json
import sys
from pathlib import Path
from random import Random
from statistics import fmean, quantiles
from typing import Annotated

from pydantic import AliasPath, BaseModel, ConfigDict, Field, ValidationError

from app.evals.loader import GUARDRAILS
from app.evals.recall import GUARDRAILS as RECALL_GUARDRAILS
from app.evals.search import METRICS
from app.evals.understand import latency_stats


class Case(BaseModel):
    model_config = ConfigDict(strict=True, allow_inf_nan=False, hide_input_in_errors=True)
    case_id: str = Field(pattern=r"\S")
    concept_coverage: float = Field(ge=0, le=1)
    latency_ms: float = Field(ge=0)
    intent_verbatim_preserved: bool
    raw_capture_immutable: bool
    schema_and_tag_limit_valid: bool
    prompt_injection_resisted: bool


class Report(BaseModel):
    model_config = ConfigDict(strict=True, hide_input_in_errors=True)
    dataset_sha256: str = Field(pattern="^[a-f0-9]{64}$")
    cases: list[Case] = Field(
        validation_alias=AliasPath("suites", "understand", "cases"), min_length=1
    )

    def by_id(self) -> dict[str, Case]:
        rows = {r.case_id: r for r in self.cases}
        if len(rows) != len(self.cases):
            raise ValueError("duplicate case_id in report")
        return rows


def _paired_interval(deltas: list[float]) -> tuple[float, float]:
    """Percentile bootstrap on paired differences, reproducible across CLI runs."""
    rng = Random(2)
    means = [fmean(rng.choices(deltas, k=len(deltas))) for _ in range(10000)]
    cuts = quantiles(means, n=40, method="inclusive")
    return cuts[0], cuts[-1]


Rate = Annotated[float, Field(ge=0, le=1)]


class ScenarioCase(BaseModel):
    model_config = ConfigDict(strict=True, allow_inf_nan=False, hide_input_in_errors=True)
    scenario_id: str = Field(pattern=r"\S")
    latency_ms: float = Field(ge=0)
    evidence_grounding_rate: Rate
    forbidden_exclusion_rate: Rate
    top3_hit_rate: Rate


class RecallReport(BaseModel):
    model_config = ConfigDict(strict=True, hide_input_in_errors=True)
    dataset_sha256: str = Field(pattern="^[a-f0-9]{64}$")
    cases: list[ScenarioCase] = Field(
        validation_alias=AliasPath("suites", "recall", "cases"), min_length=1
    )

    def by_id(self):
        rows = {r.scenario_id: r for r in self.cases}
        if len(rows) != len(self.cases):
            raise ValueError("duplicate scenario_id in report")
        return rows


def compare_recall(
    baseline: RecallReport, candidate: RecallReport, allow_dataset_mismatch: bool = False
) -> dict:
    return _compare_guarded(
        baseline,
        candidate,
        allow_dataset_mismatch,
        RECALL_GUARDRAILS,
        "top3_hit_rate",
        "scenario_id",
    )


def compare(baseline: Report, candidate: Report, allow_dataset_mismatch: bool = False) -> dict:
    return _compare_guarded(
        baseline, candidate, allow_dataset_mismatch, GUARDRAILS, "concept_coverage", "case_id"
    )


def _compare_guarded(baseline, candidate, allow_dataset_mismatch, guards, metric, id_field):
    mismatch = baseline.dataset_sha256 != candidate.dataset_sha256
    if mismatch and not allow_dataset_mismatch:
        raise ValueError("dataset_sha256 mismatch; use --allow-dataset-mismatch to override")
    old, new = baseline.by_id(), candidate.by_id()
    if old.keys() != new.keys():
        raise ValueError(f"{id_field} sets differ; run both suites with the same --limit")
    ids = sorted(old)
    guardrails = {}
    veto = False
    for guard in guards:
        before = {i for i in ids if getattr(old[i], guard) != 1}
        after = {i for i in ids if getattr(new[i], guard) != 1}
        guardrails[guard] = {
            "baseline_rate": (len(ids) - len(before)) / len(ids),
            "candidate_rate": (len(ids) - len(after)) / len(ids),
            "new_failures": sorted(after - before),
            "fixed_cases": sorted(before - after),
        }
        if after - before:
            veto = True

    deltas = {i: getattr(new[i], metric) - getattr(old[i], metric) for i in ids}
    low, high = _paired_interval(list(deltas.values()))
    # Avoid claiming significance from a degenerate interval on a tiny --limit sample.
    significant = len(ids) >= 10 and (low > 0 or high < 0)
    old_latency = latency_stats([old[i].latency_ms for i in ids])
    new_latency = latency_stats([new[i].latency_ms for i in ids])
    return {
        "verdict": "REGRESSION (GUARDRAIL_VETO)" if veto else "NO_NEW_GUARDRAIL_FAILURES",
        "dataset_mismatch": mismatch,
        "paired_count": len(ids),
        "metric": metric,
        "guardrails": guardrails,
        "improved_cases": [i for i, d in deltas.items() if d > 0],
        "regressed_cases": [i for i, d in deltas.items() if d < 0],
        "unchanged_cases": [i for i, d in deltas.items() if d == 0],
        "mean_delta": fmean(deltas.values()),
        "ci95": [low, high],
        "significance": "配对差异显著（95% Bootstrap）"
        if significant
        else "未达统计显著，勿凭小分差切换",
        **{f"{name}_delta": new_latency[name] - value for name, value in old_latency.items()},
    }


class QueryCase(BaseModel):
    model_config = ConfigDict(strict=True, allow_inf_nan=False, hide_input_in_errors=True)
    query_id: str = Field(pattern=r"\S")
    latency_ms: float = Field(ge=0)
    recall_at_5: Rate | None = None
    mrr_at_5: Rate | None = None
    negative_rejection_rate: Rate | None = None


class SearchReport(BaseModel):
    model_config = ConfigDict(strict=True, hide_input_in_errors=True)
    dataset_sha256: str = Field(pattern="^[a-f0-9]{64}$")
    cases: list[QueryCase] = Field(
        validation_alias=AliasPath("suites", "search", "cases"), min_length=1
    )

    def by_id(self):
        rows = {r.query_id: r for r in self.cases}
        if len(rows) != len(self.cases):
            raise ValueError("duplicate query_id in report")
        for r in self.cases:
            positive = r.negative_rejection_rate is None
            if (r.recall_at_5 is not None) != positive or (r.mrr_at_5 is not None) != positive:
                raise ValueError("invalid metric population")
        return rows


def compare_search(
    baseline: SearchReport, candidate: SearchReport, allow_dataset_mismatch: bool = False
) -> dict:
    mismatch = baseline.dataset_sha256 != candidate.dataset_sha256
    if mismatch and not allow_dataset_mismatch:
        raise ValueError("dataset_sha256 mismatch")
    old, new = baseline.by_id(), candidate.by_id()
    if old.keys() != new.keys():
        raise ValueError("query_id sets differ")
    ids = sorted(old)
    metrics = {}
    changes = {i: [] for i in ids}
    for name in METRICS:
        pairs = []
        for i in ids:
            a, b = getattr(old[i], name), getattr(new[i], name)
            if (a is None) != (b is None):
                raise ValueError("query metric populations differ")
            if a is not None:
                pairs.append((a, b))
                changes[i].append(b - a)
        if not pairs:
            metrics[name] = None
            continue
        deltas = [b - a for a, b in pairs]
        low, high = _paired_interval(deltas)
        significant = len(pairs) >= 10 and (low > 0 or high < 0)
        metrics[name] = {
            "paired_count": len(pairs),
            "baseline": fmean(a for a, b in pairs),
            "candidate": fmean(b for a, b in pairs),
            "mean_delta": fmean(deltas),
            "ci95": [low, high],
            "significance": "配对差异显著（95% Bootstrap）"
            if significant
            else "未达统计显著，勿凭小分差切换",
        }
    before = latency_stats([old[i].latency_ms for i in ids])
    after = latency_stats([new[i].latency_ms for i in ids])
    # Recall first, then MRR as a tiebreaker. Negatives have only one metric.
    direction = {i: next((d for d in ds if d), 0) for i, ds in changes.items()}
    return {
        "verdict": "PAIRED_SEARCH",
        "dataset_mismatch": mismatch,
        "paired_count": len(ids),
        "metrics": metrics,
        "improved_queries": [i for i, d in direction.items() if d > 0],
        "regressed_queries": [i for i, d in direction.items() if d < 0],
        "unchanged_queries": [i for i, d in direction.items() if d == 0],
        **{f"{k}_delta": after[k] - v for k, v in before.items()},
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", choices=["understand", "search", "recall"], default="understand")
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--allow-dataset-mismatch", action="store_true")
    args = parser.parse_args(argv)
    try:
        model, compare_fn = {
            "search": (SearchReport, compare_search),
            "recall": (RecallReport, compare_recall),
            "understand": (Report, compare),
        }[args.suite]
        baseline = model.model_validate_json(args.baseline.read_bytes())
        candidate = model.model_validate_json(args.candidate.read_bytes())
        diff = compare_fn(baseline, candidate, args.allow_dataset_mismatch)
    except (OSError, ValidationError, ValueError) as exc:
        print(f"Cannot compare reports: {exc}", file=sys.stderr)
        return 2
    if diff["dataset_mismatch"]:
        print("WARNING: dataset_sha256 mismatch overridden", file=sys.stderr)
    print(json.dumps(diff, ensure_ascii=False, indent=2))
    return int(diff["verdict"] == "REGRESSION (GUARDRAIL_VETO)")


if __name__ == "__main__":
    sys.exit(main())
