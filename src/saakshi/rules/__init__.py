"""Deterministic rules engine for Guideline 10/2026 section 5 (no LLM).

Rules live in `config/rules/*.yaml`; this package only reads and applies them.
"""

from __future__ import annotations

from .engine import REFERRAL_TEXT, RuleInputError, evaluate, known_inputs
from .loader import DEFAULT_RULESET_PATH, OPERATORS, Ruleset, RulesetError, load_ruleset
from .models import (
    AssessmentInput,
    AssessmentResult,
    COMPUTED_INPUTS,
    CriterionResult,
    IndicatorResult,
    STATUSES,
    Status,
    WeightedDamage,
)

__all__ = [
    "AssessmentInput",
    "AssessmentResult",
    "COMPUTED_INPUTS",
    "CriterionResult",
    "DEFAULT_RULESET_PATH",
    "IndicatorResult",
    "OPERATORS",
    "REFERRAL_TEXT",
    "RuleInputError",
    "Ruleset",
    "RulesetError",
    "STATUSES",
    "Status",
    "WeightedDamage",
    "evaluate",
    "known_inputs",
    "load_ruleset",
]
