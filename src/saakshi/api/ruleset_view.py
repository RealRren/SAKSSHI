"""The ruleset as the web app needs it: weights, materials, fields, statuses.

Everything here is read from `config/rules/*.yaml`; the UI hard-codes nothing
about thresholds, weights or material codes.
"""

from __future__ import annotations

from typing import Any

from ..rules import load_ruleset
from ..rules.models import COMPUTED_INPUTS, PERMANENT_MATERIAL
from ..schemas import COMPONENTS, allowed_indicator_codes, non_indicator_codes

WEIGHT_INPUT = "component_damage_percent"


def build_ruleset_view() -> dict[str, Any]:
    """A JSON-safe view of the ruleset for `GET /ruleset`."""
    ruleset = load_ruleset()
    materials = ruleset.material_codes
    measurements: list[dict[str, Any]] = []
    booleans: list[dict[str, Any]] = []
    seen: set[str] = set()

    def collect(
        input_name: str,
        section: str,
        *,
        operator: str | None,
        value: Any,
        unit: str | None,
        indicator_id: str,
        notes: str | None,
        measurable_from_video: bool | str | None,
    ) -> None:
        if input_name in seen or input_name in materials:
            return
        if input_name in COMPUTED_INPUTS or input_name == WEIGHT_INPUT:
            return
        seen.add(input_name)
        if isinstance(value, bool):
            booleans.append(
                {
                    "input": input_name,
                    "section": section,
                    "indicator_id": indicator_id,
                    "expected": value,
                    "nbro": input_name.startswith("nbro_"),
                    "notes": notes,
                    "measurable_from_video": measurable_from_video,
                }
            )
        else:
            measurements.append(
                {
                    "input": input_name,
                    "section": section,
                    "indicator_id": indicator_id,
                    "operator": operator,
                    "threshold": value,
                    "unit": unit,
                    "notes": notes,
                    "measurable_from_video": measurable_from_video,
                }
            )

    for criterion in ruleset.criteria:
        if criterion.input is not None:
            collect(
                criterion.input,
                criterion.section,
                operator=criterion.operator,
                value=criterion.value,
                unit=criterion.unit,
                indicator_id=criterion.id,
                notes=criterion.notes,
                measurable_from_video=None,
            )
        for indicator in criterion.children:
            collect(
                indicator.input,
                criterion.section,
                operator=indicator.operator,
                value=indicator.value,
                unit=indicator.unit,
                indicator_id=indicator.id,
                notes=indicator.notes,
                measurable_from_video=indicator.measurable_from_video,
            )

    weights = {
        building_type: [
            {"key": key, "percent": percent}
            for key, percent in ruleset.weights_for(building_type).items()
        ]
        for building_type in ruleset.building_types
    }

    return {
        "ruleset_id": ruleset.ruleset_id,
        "title": ruleset.title,
        "issuer": ruleset.issuer,
        "effective_from": ruleset.effective_from.isoformat(),
        "source_url": ruleset.source_url,
        "decision_authority": ruleset.decision_authority,
        "allowed_outputs": list(ruleset.allowed_outputs),
        "components": list(COMPONENTS),
        "indicator_codes": list(allowed_indicator_codes()),
        # Recorded as evidence; never read by the rules engine (SPEC-010).
        "non_indicator_codes": list(non_indicator_codes()),
        "weights_advisory": ruleset.weights_advisory,
        "weights": weights,
        "weight_input": WEIGHT_INPUT,
        "materials": {
            name: [*codes, PERMANENT_MATERIAL] for name, codes in materials.items()
        },
        "measurements": measurements,
        "booleans": booleans,
    }
