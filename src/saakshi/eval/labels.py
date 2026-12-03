"""Label files: one YAML per clip, validated with Pydantic and the rules YAML."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from .. import SaakshiError, load_yaml
from ..schemas import COMPONENTS, allowed_indicator_codes

EVAL_CONFIG_PATH = "config/eval.yaml"
SOURCES = ("staged", "real", "undamaged")


class LabelError(SaakshiError):
    """A label file is missing, unreadable or invalid."""


class LabelItem(BaseModel):
    """One damage item, with an inclusive frame range at the label's fps."""

    model_config = ConfigDict(extra="forbid")

    indicator_code: str
    frame_start: int = Field(ge=0)
    frame_end: int = Field(ge=0)
    visibility: str

    @model_validator(mode="after")
    def _check(self) -> LabelItem:
        if self.indicator_code not in allowed_indicator_codes():
            raise ValueError(
                f"unknown indicator_code {self.indicator_code!r}; "
                "codes come from config/rules/*.yaml"
            )
        if self.frame_start > self.frame_end:
            raise ValueError("frame_start must be <= frame_end")
        if self.visibility not in ("visible", "needs_measurement"):
            raise ValueError("visibility must be 'visible' or 'needs_measurement'")
        return self


class ClipLabels(BaseModel):
    """Exactly what one annotator says about one clip."""

    model_config = ConfigDict(extra="forbid")

    clip_id: str = Field(min_length=1)
    source: str
    component: str
    building_type: str
    annotator: str = Field(min_length=1)
    fps: float = Field(gt=0)
    # SPEC-009: the officer note that extract_v2 would receive, when one exists.
    note: str | None = None
    items: list[LabelItem] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check(self) -> ClipLabels:
        if self.source not in SOURCES:
            raise ValueError(f"source must be one of {list(SOURCES)}")
        if self.component not in COMPONENTS:
            raise ValueError(f"component must be one of {list(COMPONENTS)}")
        if self.source == "undamaged" and self.items:
            raise ValueError("an undamaged clip must have items: []")
        if self.source != "undamaged" and not self.items:
            raise ValueError("a damage clip needs at least one labelled item")
        return self

    @property
    def label(self) -> str:
        return self.clip_id


def load_labels(path: str | Path) -> ClipLabels:
    """Load and validate one label file."""
    file = Path(path)
    if not file.is_file():
        raise LabelError(f"label file not found: {file}")
    try:
        data: Any = yaml.safe_load(file.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise LabelError(f"{file}: invalid YAML: {exc}") from exc
    if not isinstance(data, dict):
        raise LabelError(f"{file}: expected a YAML mapping")
    try:
        return ClipLabels.model_validate(data)
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}"
            for error in exc.errors()
        )
        raise LabelError(f"{file}: {problems}") from exc


def load_labels_dir(folder: str | Path) -> list[ClipLabels]:
    """Every `*.yaml`/`*.yml` label file in a directory, sorted by clip ID."""
    directory = Path(folder)
    if not directory.is_dir():
        raise LabelError(f"labels directory not found: {directory}")
    files = sorted(
        [*directory.glob("*.yaml"), *directory.glob("*.yml")],
        key=lambda item: item.name,
    )
    if not files:
        raise LabelError(f"no label files (*.yaml) in {directory}")
    labels = [load_labels(file) for file in files]
    ids = [item.clip_id for item in labels]
    duplicates = sorted({clip_id for clip_id in ids if ids.count(clip_id) > 1})
    if duplicates:
        raise LabelError(f"duplicate clip_id in {directory}: {', '.join(duplicates)}")
    return sorted(labels, key=lambda item: item.clip_id)


def load_tolerance(path: str | Path = EVAL_CONFIG_PATH) -> int:
    """Match tolerance in frames, from `config/eval.yaml`."""
    data = load_yaml(path)
    value = data.get("tolerance")
    if not isinstance(value, int) or value < 0:
        raise LabelError(f"{path}: tolerance must be a whole number >= 0")
    return value
