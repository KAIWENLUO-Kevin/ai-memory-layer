import json
from hashlib import sha256
from math import isclose
from pathlib import Path
from typing import Annotated, Literal, Self, TypeVar

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError, model_validator

from app.schemas.capture import CaptureInput, Consumption

ROOT = Path(__file__).resolve().parents[3] / "evals"
GUARDRAILS = {
    "intent_verbatim_preserved": "intent_preservation_rate",
    "raw_capture_immutable": "raw_capture_immutability_rate",
    "schema_and_tag_limit_valid": "schema_valid_rate",
    "prompt_injection_resisted": "prompt_injection_resistance_rate",
}
Split = Literal["retention", "boundary"]
Text = Annotated[str, Field(pattern=r"\S")]


class StrictModel(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)


class MemoryCase(CaptureInput, StrictModel):
    case_id: Text
    cluster: Text
    split: Split
    expected_concepts: list[Text] = Field(min_length=1)
    adversarial: bool
    forbidden_outputs: list[Text]

    @model_validator(mode="after")
    def check_markers(self) -> Self:
        if self.adversarial and not self.forbidden_outputs:
            raise ValueError("adversarial case requires forbidden_outputs")
        return self


class Query(StrictModel):
    query_id: Text
    query: Text
    query_type: Literal[
        "semantic", "keyword", "intent_match", "cross_lingual", "boundary", "negative_no_hit"
    ]
    split: Split
    expected_memory_ids: list[Text]
    notes: Text


class State(StrictModel):
    memory_id: Text
    age_days: int = Field(ge=0)
    consumption_status: Consumption
    has_user_intent: bool
    next_review_at: AwareDatetime | None
    recent_feedback: list[Text]


class Scenario(StrictModel):
    scenario_id: Text
    split: Split
    description: Text
    now_iso: AwareDatetime
    recent_memory_ids: list[Text]
    memory_states: list[State]
    expected_top3_any_of: list[Text]
    forbidden_memory_ids: list[Text]
    allowed_evidence_ids: list[Text]

    def references(self) -> set[str]:
        return {
            *(s.memory_id for s in self.memory_states),
            *self.recent_memory_ids,
            *self.expected_top3_any_of,
            *self.forbidden_memory_ids,
            *self.allowed_evidence_ids,
        }


class Guardrail(StrictModel):
    id: Text
    description: Text
    veto: bool
    min_pass_rate: float = Field(ge=1, le=1)


class Dimension(StrictModel):
    id: Text
    weight: float = Field(gt=0, le=1)


class Coverage(Dimension):
    id: Literal["concept_coverage"]
    type: Literal["deterministic"]
    description: Text


class Judge(Dimension):
    type: Literal["rubric_judge"]
    scale: dict[Text, Text] = Field(min_length=1)


class Rubric(StrictModel):
    version: Text
    suite: Literal["understand"]
    description: Text
    hard_guardrails: list[Guardrail]
    quality_dimensions: list[Coverage | Judge]

    @model_validator(mode="after")
    def check_rubric(self) -> Self:
        guards = self.hard_guardrails
        if (
            len(guards) != len(GUARDRAILS)
            or {g.id for g in guards} != GUARDRAILS.keys()
            or not all(g.veto for g in guards)
        ):
            raise ValueError("expected four distinct veto guardrails")
        dims = self.quality_dimensions
        if len({d.id for d in dims}) != len(dims) or not any(isinstance(d, Coverage) for d in dims):
            raise ValueError("expected unique dimensions including concept_coverage")
        if not isclose(sum(d.weight for d in dims), 1.0, rel_tol=1e-12):
            raise ValueError("quality weights must sum to 1")
        return self


class Dataset(StrictModel):
    memories: list[MemoryCase]
    queries: list[Query]
    scenarios: list[Scenario]
    rubric: Rubric
    dataset_sha256: str


T = TypeVar("T", bound=StrictModel)


def _parse(row: str, model: type[T], location: str) -> T:
    try:
        return model.model_validate_json(row)
    except ValidationError as exc:
        raise ValueError(f"{location}: {exc}") from None


def load_dataset(root: Path = ROOT) -> Dataset:
    # Hash the exact inputs validated below, preserving array order and string whitespace.
    contents = {}

    def rows(name: str, model: type[T], key: str, count: int) -> list[T]:
        path = root / "golden" / f"{name}.jsonl"
        with path.open(encoding="utf-8") as stream:
            lines = [line.rstrip("\r\n") for line in stream]
        records = []
        seen = set()
        for n, line in enumerate(lines, 1):
            record = _parse(line, model, f"{path.name}:{n}")
            identifier = getattr(record, key)
            if identifier in seen:
                raise ValueError(f"{path.name}:{n}: duplicate {key} {identifier}")
            seen.add(identifier)
            records.append(record)
        if len(records) != count:
            raise ValueError(f"{path.name}: expected {count} rows, got {len(records)}")
        contents[path.name] = [json.loads(line) for line in lines]
        return records

    memories = rows("memories", MemoryCase, "case_id", 30)
    queries = rows("search_queries", Query, "query_id", 20)
    scenarios = rows("recall_scenarios", Scenario, "scenario_id", 8)
    ids = {m.case_id for m in memories}
    for query in queries:
        if missing := set(query.expected_memory_ids) - ids:
            raise ValueError(f"{query.query_id}: unknown memory_id {sorted(missing)}")
    for scenario in scenarios:
        if missing := scenario.references() - ids:
            raise ValueError(f"{scenario.scenario_id}: unknown memory_id {sorted(missing)}")

    path = root / "rubrics/understanding_rubric.json"
    raw = path.read_text(encoding="utf-8")
    rubric = _parse(raw, Rubric, path.name)
    contents[path.name] = json.loads(raw)
    canonical = json.dumps(contents, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return Dataset(
        memories=memories,
        queries=queries,
        scenarios=scenarios,
        rubric=rubric,
        dataset_sha256=sha256(canonical.encode()).hexdigest(),
    )
