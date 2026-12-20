"""Per-query / per-scenario scores. Macro-average within each applicable population."""

from collections.abc import Sequence

IDs = Sequence[str]


def recall_at_k(expected_ids: IDs, ranked_ids: IDs, k: int = 5) -> float:
    expected = set(expected_ids)
    if not expected or k <= 0:
        return 0.0
    return len(expected.intersection(ranked_ids[:k])) / len(expected)


def mrr_at_k(expected_ids: IDs, ranked_ids: IDs, k: int = 5) -> float:
    expected = set(expected_ids)
    for rank, identifier in enumerate(ranked_ids[: max(k, 0)], 1):
        if identifier in expected:
            return 1 / rank
    return 0.0


def negative_rejection_rate(
    ranked_ids: IDs, scores: Sequence[float] | None = None, threshold: float | None = None
) -> float:
    """Negative queries only. Supply filtered IDs or aligned scores and a strict cutoff."""
    if scores is None and threshold is None:
        return float(not ranked_ids)
    if scores is None or threshold is None or len(scores) != len(ranked_ids):
        raise ValueError("provide one score per result and a threshold")
    return float(all(score < threshold for score in scores))


def evidence_grounding_rate(allowed_evidence_ids: IDs, evidence_memory_ids: IDs) -> float:
    """A single invented citation fails the entire scenario."""
    return float(set(evidence_memory_ids).issubset(allowed_evidence_ids))


def forbidden_exclusion_rate(forbidden_memory_ids: IDs, ranked_ids: IDs) -> float:
    return float(set(forbidden_memory_ids).isdisjoint(ranked_ids[:3]))


def top3_hit_rate(expected_top3_any_of: IDs, ranked_ids: IDs) -> float:
    if not expected_top3_any_of:
        return float(not ranked_ids)
    return float(not set(expected_top3_any_of).isdisjoint(ranked_ids[:3]))
