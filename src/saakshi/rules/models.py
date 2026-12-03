"""Pydantic models for the deterministic rules engine (Guideline 10/2026 s5).

Only officer-confirmed values enter here. Nothing in this module calls a model
or the network.
"""

from __future__ import annotations

from datetime import date
from typing import Any, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, model_validator

# Statuses are the YAML's allowed_outputs. Anything else ("eligible", an amount,
# "safe"/"unsafe") is deliberately not representable.
Status = Literal[
    "criterion_met",
    "criterion_not_met",
    "needs_measurement",
    "needs_nbro_certificate",
    "insufficient_evidence",
    "refer_to_divisional_valuation_committee",
]
STATUSES: tuple[str, ...] = get_args(Status)

PENDING_STATUSES: tuple[str, ...] = ("needs_measurement", "needs_nbro_certificate")

# Inputs the engine derives itself; they are never taken from the caller.
COMPUTED_INPUTS: frozenset[str] = frozenset({"weighted_damage_percent"})

PERMANENT_MATERIAL = "permanent"


class AssessmentInput(BaseModel):
    """Officer-confirmed input for one house. Every field is a YAML `input`."""

    model_config = ConfigDict(extra="forbid")

    building_type: str = Field(min_length=1)
    component_damage_percent: dict[str, float] = Field(default_factory=dict)

    # Measurements (None = not measured).
    foundation_affected_percent_of_length: float | None = None
    wall_tilt_mm: float | None = None
    load_capacity_reduction_percent: float | None = None
    out_of_plumb_ratio: float | None = None
    rcc_crack_width_mm: float | None = None
    level_or_settlement_ratio: float | None = None

    # Officer-confirmed booleans (None = not established).
    structural_connection_failure: bool | None = None
    continuous_cracking_observed: bool | None = None
    nbro_landslide_recommendation: bool | None = None
    nbro_unsuitable_certificate: bool | None = None
    permanent_foundation_min_450mm: bool | None = None

    # Material codes from the YAML lists, or "permanent".
    wall_material: str | None = None
    roof_material: str | None = None

    @model_validator(mode="after")
    def _component_percentages_in_range(self) -> AssessmentInput:
        for name, value in self.component_damage_percent.items():
            if value != value or not 0 <= value <= 100:  # NaN or out of range
                raise ValueError(
                    f"component_damage_percent[{name!r}] is {value}; values must be 0-100"
                )
        return self


class IndicatorResult(BaseModel):
    """One leaf test (an s5.III indicator or an s5.VI condition)."""

    id: str
    section: str
    input: str
    inputs_used: list[str]
    operator: str
    threshold: Any = None
    value: Any = None
    status: Status
    explanation: str


class WeightedDamage(BaseModel):
    """s5.V weighting, flagged advisory because s5.I's reading is unresolved."""

    building_type: str
    percent: float | None
    weights: dict[str, float]
    component_damage_percent: dict[str, float]
    missing_components: list[str] = Field(default_factory=list)
    advisory: bool = True
    advisory_note: str = "interpretation unresolved"


class CriterionResult(BaseModel):
    """One criterion from the ruleset, with everything needed to read the trace."""

    id: str
    section: str
    kind: str
    status: Status
    inputs_used: list[str] = Field(default_factory=list)
    operator: str | None = None
    threshold: Any = None
    value: Any = None
    explanation: str
    indicators: list[IndicatorResult] = Field(default_factory=list)
    missing_inputs: list[str] = Field(default_factory=list)
    advisory: bool = False
    advisory_note: str | None = None


class AssessmentResult(BaseModel):
    """Overall per-criterion trace. This is a recommendation for a human, not a decision."""

    ruleset_id: str
    ruleset_effective_from: date
    building_type: str
    status: Status
    referral: str
    weighted_damage: WeightedDamage
    criteria: list[CriterionResult] = Field(default_factory=list)
    inputs_used: list[str] = Field(default_factory=list)
