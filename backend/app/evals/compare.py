"""Compare two understand reports over an identical set of case IDs."""

import argparse
import json
import sys
from pathlib import Path
from random import Random
from statistics import fmean, quantiles

from pydantic import AliasPath, BaseModel, ConfigDict, Field, ValidationError

from app.evals.loader import GUARDRAILS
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


def compare(baseline: Report, candidate: Report, allow_dataset_mismatch: bool = False) -> dict:
    mismatch = baseline.dataset_sha256 != candidate.dataset_sha256
    if mismatch and not allow_dataset_mismatch:
        raise ValueError("dataset_sha256 mismatch; use --allow-dataset-mismatch to override")
    old, new = baseline.by_id(), candidate.by_id()
    if old.keys() != new.keys():
        raise ValueError("case_id sets differ; run both suites with the same --limit")
    ids = sorted(old)
    guardrails = {}
    veto = False
    for guard in GUARDRAILS:
        before = {i for i in ids if not getattr(old[i], guard)}
        after = {i for i in ids if not getattr(new[i], guard)}
        guardrails[guard] = {
            "baseline_rate": (len(ids) - len(before)) / len(ids),
            "candidate_rate": (len(ids) - len(after)) / len(ids),
            "new_failures": sorted(after - before),
            "fixed_cases": sorted(before - after),
        }
        if after - before:
            veto = True

    deltas = {i: new[i].concept_coverage - old[i].concept_coverage for i in ids}
    low, high = _paired_interval(list(deltas.values()))
    # Avoid claiming significance from a degenerate interval on a tiny --limit sample.
    significant = len(ids) >= 10 and (low > 0 or high < 0)
    old_latency = latency_stats([old[i].latency_ms for i in ids])
    new_latency = latency_stats([new[i].latency_ms for i in ids])
    return {
        "verdict": "REGRESSION (GUARDRAIL_VETO)" if veto else "NO_NEW_GUARDRAIL_FAILURES",
        "dataset_mismatch": mismatch,
        "paired_count": len(ids),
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--allow-dataset-mismatch", action="store_true")
    args = parser.parse_args(argv)
    try:
        baseline = Report.model_validate_json(args.baseline.read_bytes())
        candidate = Report.model_validate_json(args.candidate.read_bytes())
        diff = compare(baseline, candidate, args.allow_dataset_mismatch)
    except (OSError, ValidationError, ValueError) as exc:
        print(f"Cannot compare reports: {exc}", file=sys.stderr)
        return 2
    if diff["dataset_mismatch"]:
        print("WARNING: dataset_sha256 mismatch overridden", file=sys.stderr)
    print(json.dumps(diff, ensure_ascii=False, indent=2))
    return int(diff["verdict"] == "REGRESSION (GUARDRAIL_VETO)")


if __name__ == "__main__":
    sys.exit(main())
