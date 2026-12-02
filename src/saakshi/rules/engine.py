"""Deterministic evaluation of a ruleset against officer-confirmed input.

No LLM, no network, no thresholds in code: every number comes from the YAML.
"""

from __future__ import annotations

from typing import Any, Iterable

from .. import SaakshiError
from .loader import Criterion, Indicator, Ruleset
from .models import (
    AssessmentInput,
    AssessmentResult,
    COMPUTED_INPUTS,
    CriterionResult,
    IndicatorResult,
    PERMANENT_MATERIAL,
    Status,
    WeightedDamage,
)

REFERRAL_TEXT = (
    "Final decision rests with the Divisional Valuation Committee"
    " (Guideline 10/2026 s5.VIII)"
)

_SHORT_STATUS = {
    "criterion_met": "met",
    "criterion_not_met": "not met",
    "needs_measurement": "needs measurement",
    "needs_nbro_certificate": "needs NBRO certificate",
    "insufficient_evidence": "insufficient evidence",
    "refer_to_divisional_valuation_committee": "refer to committee",
}


class RuleInputError(SaakshiError):
    """The input does not fit the ruleset (building type, component keys, materials)."""


def known_inputs() -> frozenset[str]:
    """Every input name the engine can supply, computed ones included."""
    return frozenset(AssessmentInput.model_fields) | COMPUTED_INPUTS


def _render(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return f"{value:g}"
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(_render(item) for item in value) + "]"
    return str(value)


def _short(status: str) -> str:
    return _SHORT_STATUS.get(status, status)


def _compare(value: Any, operator: str, threshold: Any, label: str) -> bool:
    if operator == "in":
        if not isinstance(threshold, (list, tuple, set, frozenset)):
            raise RuleInputError(f"{label}: 'in' needs a list threshold, got {threshold!r}")
        return value in threshold
    if operator == "==":
        if isinstance(value, bool) or isinstance(threshold, bool):
            # Strict: True must not satisfy a 1 threshold.
            return isinstance(value, bool) and isinstance(threshold, bool) and value is threshold
        return value == threshold
    if operator in (">", ">="):
        try:
            left, right = float(value), float(threshold)
        except (TypeError, ValueError) as exc:
            raise RuleInputError(
                f"{label}: cannot compare {value!r} with {threshold!r} using {operator}"
            ) from exc
        return left >= right if operator == ">=" else left > right
    raise RuleInputError(f"{label}: unsupported operator {operator!r}")


def _check_component_keys(
    weights: dict[str, float], damage: dict[str, float]
) -> None:
    unknown = sorted(set(damage) - set(weights))
    if unknown:
        raise RuleInputError(
            f"unknown component_damage_percent keys: {unknown}; allowed {list(weights)}"
        )


def _check_materials(ruleset: Ruleset, assessment: AssessmentInput) -> None:
    allowed = ruleset.material_codes
    for field_name in ("wall_material", "roof_material"):
        value = getattr(assessment, field_name)
        if value is None or value == PERMANENT_MATERIAL:
            continue
        codes = allowed.get(field_name)
        if codes is None:
            raise RuleInputError(f"the ruleset has no {field_name} codes; cannot check {value!r}")
        if value not in codes:
            raise RuleInputError(
                f"unknown {field_name} {value!r}; use one of {list(codes)} or "
                f"{PERMANENT_MATERIAL!r}"
            )


def _input_value(
    assessment: AssessmentInput, weighted: WeightedDamage, name: str
) -> Any:
    if name == "weighted_damage_percent":
        return weighted.percent
    if name not in AssessmentInput.model_fields:
        raise RuleInputError(f"the ruleset uses input {name!r}, which AssessmentInput lacks")
    return getattr(assessment, name)


def _weighted_damage(
    ruleset: Ruleset, assessment: AssessmentInput, weights: dict[str, float]
) -> WeightedDamage:
    damage = assessment.component_damage_percent
    missing = [component for component in weights if component not in damage]
    percent = None
    if not missing:
        percent = sum(weights[component] * damage[component] for component in weights) / 100
    return WeightedDamage(
        building_type=assessment.building_type,
        percent=percent,
        weights={component: float(weight) for component, weight in weights.items()},
        component_damage_percent={
            component: float(damage[component]) for component in weights if component in damage
        },
        missing_components=missing,
        advisory=True,
        advisory_note="interpretation unresolved",
    )


def _pending_status(statuses: Iterable[str]) -> Status:
    statuses = list(statuses)
    if "needs_measurement" in statuses:
        return "needs_measurement"
    if "needs_nbro_certificate" in statuses:
        return "needs_nbro_certificate"
    raise RuleInputError("no pending status to report")


def _leaf(
    criterion: Criterion,
    indicator: Indicator,
    assessment: AssessmentInput,
    weighted: WeightedDamage,
) -> IndicatorResult:
    value = _input_value(assessment, weighted, indicator.input)
    if value is None:
        status: Status = (
            "needs_nbro_certificate"
            if indicator.input.startswith("nbro_")
            else "needs_measurement"
        )
    else:
        met = _compare(value, indicator.operator, indicator.value, indicator.id)
        status = "criterion_met" if met else "criterion_not_met"
    return IndicatorResult(
        id=indicator.id,
        section=criterion.section,
        input=indicator.input,
        inputs_used=[indicator.input],
        operator=indicator.operator,
        threshold=indicator.value,
        value=value,
        status=status,
        explanation=(
            f"{indicator.input} {_render(value)} {indicator.operator} "
            f"{_render(indicator.value)} → {_short(status)} (s{criterion.section})"
        ),
    )


def _leaf_criterion(
    criterion: Criterion,
    assessment: AssessmentInput,
    weighted: WeightedDamage,
) -> CriterionResult:
    assert criterion.input is not None and criterion.operator is not None
    value = _input_value(assessment, weighted, criterion.input)
    missing: list[str] = []
    if criterion.input == "weighted_damage_percent" and weighted.missing_components:
        missing = list(weighted.missing_components)
    if value is None:
        status: Status = (
            "needs_nbro_certificate"
            if criterion.input.startswith("nbro_")
            else "needs_measurement"
        )
        detail = (
            f"missing component_damage_percent for {', '.join(missing)}"
            if missing
            else f"{criterion.input} not supplied"
        )
        explanation = f"{detail} → {_short(status)} (s{criterion.section})"
    else:
        met = _compare(value, criterion.operator, criterion.value, criterion.id)
        status = "criterion_met" if met else "criterion_not_met"
        explanation = (
            f"{criterion.input} {_render(value)} {criterion.operator} "
            f"{_render(criterion.value)} → {_short(status)} (s{criterion.section})"
        )

    inputs_used = [criterion.input]
    if criterion.input == "weighted_damage_percent":
        inputs_used = ["component_damage_percent", "weighted_damage_percent"]
    return CriterionResult(
        id=criterion.id,
        section=criterion.section,
        kind=criterion.kind,
        status=status,
        inputs_used=inputs_used,
        operator=criterion.operator,
        threshold=criterion.value,
        value=value,
        explanation=explanation,
        missing_inputs=missing,
        advisory=criterion.kind == "threshold"
        and criterion.input == "weighted_damage_percent",
        advisory_note="interpretation unresolved"
        if criterion.input == "weighted_damage_percent"
        else None,
    )


def _any_criterion(
    criterion: Criterion,
    assessment: AssessmentInput,
    weighted: WeightedDamage,
) -> CriterionResult:
    children = [_leaf(criterion, indicator, assessment, weighted) for indicator in criterion.children]
    met = [child for child in children if child.status == "criterion_met"]
    pending = [child for child in children if child.status in ("needs_measurement", "needs_nbro_certificate")]
    if met:
        status: Status = "criterion_met"
        explanation = (
            f"{len(met)} of {len(children)} children met, first {met[0].id} → "
            f"{_short(status)} (s{criterion.section})"
        )
    elif pending:
        status = _pending_status(child.status for child in pending)
        explanation = (
            f"no child met; {len(pending)} of {len(children)} pending → "
            f"{_short(status)} (s{criterion.section})"
        )
    else:
        status = "criterion_not_met"
        explanation = (
            f"none of {len(children)} children met → {_short(status)} "
            f"(s{criterion.section})"
        )
    return CriterionResult(
        id=criterion.id,
        section=criterion.section,
        kind=criterion.kind,
        status=status,
        inputs_used=sorted({child.input for child in children}),
        operator="any_of",
        threshold=None,
        value=None,
        explanation=explanation,
        indicators=children,
        missing_inputs=sorted(
            {child.input for child in pending}
        ),
    )


def _check_status(ruleset: Ruleset, status: str) -> Status:
    if status not in ruleset.allowed_outputs:
        raise RuleInputError(
            f"status {status!r} is not in the ruleset allowed_outputs "
            f"{ruleset.allowed_outputs}"
        )
    return status  # type: ignore[return-value]


def _overall(results: list[CriterionResult]) -> Status:
    statuses = [result.status for result in results]
    if "criterion_met" in statuses:
        return "criterion_met"
    pending = [status for status in statuses if status in ("needs_measurement", "needs_nbro_certificate")]
    if pending:
        return _pending_status(pending)
    return "criterion_not_met"


def evaluate(ruleset: Ruleset, assessment: AssessmentInput) -> AssessmentResult:
    """Evaluate every criterion and return the per-criterion trace."""
    weights = ruleset.weights_for(assessment.building_type)
    _check_component_keys(weights, assessment.component_damage_percent)
    _check_materials(ruleset, assessment)

    weighted = _weighted_damage(ruleset, assessment, weights)
    results: list[CriterionResult] = []
    for criterion in ruleset.criteria:
        if criterion.kind in ("threshold", "document"):
            result = _leaf_criterion(criterion, assessment, weighted)
        else:
            result = _any_criterion(criterion, assessment, weighted)
        _check_status(ruleset, result.status)
        for indicator in result.indicators:
            _check_status(ruleset, indicator.status)
        results.append(result)

    status = _check_status(ruleset, _overall(results))
    return AssessmentResult(
        ruleset_id=ruleset.ruleset_id,
        ruleset_effective_from=ruleset.effective_from,
        building_type=assessment.building_type,
        status=status,
        referral=REFERRAL_TEXT,
        weighted_damage=weighted,
        criteria=results,
        inputs_used=sorted({name for result in results for name in result.inputs_used}),
    )
