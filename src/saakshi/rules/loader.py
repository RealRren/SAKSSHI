"""Load and structurally validate a ruleset YAML. Fails loudly, never fills gaps."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from .. import SaakshiError, load_yaml
from .models import STATUSES

DEFAULT_RULESET_PATH = "config/rules/ndrsc_drs_10_2026.yaml"

# The only comparison operators the engine implements.
Operator = Literal[">=", ">", "==", "in"]
OPERATORS: tuple[str, ...] = (">=", ">", "==", "in")

CriterionKind = Literal["threshold", "document", "any_indicator", "any_of"]
CRITERION_KINDS: tuple[str, ...] = ("threshold", "document", "any_indicator", "any_of")

# Keys inside weights_s5_V that are metadata, not building types.
WEIGHT_META_KEYS = frozenset({"advisory", "note", "notes"})


class RulesetError(SaakshiError):
    """The ruleset is structurally wrong. Loading stops; no defaults are invented."""


class Indicator(BaseModel):
    """A leaf test inside an any_indicator or any_of criterion."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    group: str | None = None
    input: str = Field(min_length=1)
    operator: Operator
    value: Any = None
    unit: str | None = None
    measurable_from_video: bool | str | None = None
    notes: str | None = None

    @model_validator(mode="after")
    def _has_value(self) -> Indicator:
        if "value" not in self.model_fields_set:
            raise ValueError(f"indicator {self.id!r} has no value")
        return self


class Criterion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    section: str = Field(min_length=1)
    kind: CriterionKind
    input: str | None = None
    operator: Operator | None = None
    value: Any = None
    unit: str | None = None
    notes: str | None = None
    indicators: list[Indicator] = Field(default_factory=list)
    conditions: list[Indicator] = Field(default_factory=list)
    visible_only_signals: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _shape_matches_kind(self) -> Criterion:
        if self.kind in ("threshold", "document"):
            if not self.input:
                raise ValueError(f"section {self.section!r} ({self.kind}) has no input")
            if self.operator is None:
                raise ValueError(f"section {self.section!r} ({self.kind}) has no operator")
            if "value" not in self.model_fields_set:
                raise ValueError(f"section {self.section!r} ({self.kind}) has no value")
        else:
            children = self.indicators if self.kind == "any_indicator" else self.conditions
            if not children:
                raise ValueError(f"section {self.section!r} ({self.kind}) has no children")
        return self

    @property
    def children(self) -> list[Indicator]:
        if self.kind == "any_indicator":
            return self.indicators
        if self.kind == "any_of":
            return self.conditions
        return []


class Ruleset(BaseModel):
    """A versioned rules file, loaded as data. No threshold lives in Python."""

    model_config = ConfigDict(extra="forbid")

    ruleset_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    issuer: str = Field(min_length=1)
    effective_from: date
    source_url: str = Field(min_length=1)
    source_file: str | None = None
    decision_authority: str = Field(min_length=1)
    combination: Literal["any_of"] = "any_of"
    criteria: list[Criterion] = Field(min_length=1)
    weights_s5_V: dict[str, Any]
    out_of_scope: list[dict[str, Any]] = Field(default_factory=list)
    allowed_outputs: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def _outputs_are_known(self) -> Ruleset:
        unknown = [item for item in self.allowed_outputs if item not in STATUSES]
        if unknown:
            raise ValueError(f"unknown allowed_outputs: {unknown}")
        return self

    @property
    def building_types(self) -> tuple[str, ...]:
        return tuple(
            key for key in self.weights_s5_V if key not in WEIGHT_META_KEYS
        )

    def weights_for(self, building_type: str) -> dict[str, float]:
        if building_type in WEIGHT_META_KEYS or building_type not in self.weights_s5_V:
            raise RulesetError(
                f"unknown building_type {building_type!r}; ruleset allows "
                f"{list(self.building_types)}"
            )
        weights = self.weights_s5_V[building_type]
        if not isinstance(weights, dict) or not weights:
            raise RulesetError(f"weights for {building_type!r} are not a mapping")
        parsed: dict[str, float] = {}
        for component, weight in weights.items():
            if not isinstance(weight, (int, float)) or isinstance(weight, bool):
                raise RulesetError(
                    f"weight {component!r} for {building_type!r} is not a number"
                )
            parsed[str(component)] = float(weight)
        total = sum(parsed.values())
        if abs(total - 100) > 1e-9:
            raise RulesetError(
                f"weights for {building_type!r} sum to {total}, not 100"
            )
        return parsed

    @property
    def weights_advisory(self) -> bool:
        return bool(self.weights_s5_V.get("advisory", False))

    @property
    def material_codes(self) -> dict[str, tuple[str, ...]]:
        """Allowed wall/roof material codes, taken from the any_of conditions."""
        codes: dict[str, tuple[str, ...]] = {}
        for criterion in self.criteria:
            for condition in criterion.children:
                if condition.input in ("wall_material", "roof_material"):
                    if not isinstance(condition.value, list):
                        raise RulesetError(
                            f"{condition.input} must be an 'in' list in section "
                            f"{criterion.section}"
                        )
                    codes[condition.input] = tuple(str(item) for item in condition.value)
        return codes


def _describe(exc: ValidationError) -> str:
    parts = []
    for error in exc.errors():
        location = ".".join(str(item) for item in error["loc"]) or "<ruleset>"
        parts.append(f"{location}: {error['msg']}")
    return "; ".join(parts)


def load_ruleset(path: str | Path | None = None) -> Ruleset:
    """Read a ruleset YAML and validate it. Raises RulesetError with the reason."""
    target = path or DEFAULT_RULESET_PATH
    data = load_yaml(target)
    try:
        ruleset = Ruleset.model_validate(data)
    except ValidationError as exc:
        raise RulesetError(f"{target} is not a valid ruleset: {_describe(exc)}") from exc
    for building_type in ruleset.building_types:
        ruleset.weights_for(building_type)
    return ruleset
