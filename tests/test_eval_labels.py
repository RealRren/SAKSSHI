"""Label validation and config loading (SPEC-007)."""

from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

from saakshi.eval.labels import LabelError, load_labels, load_labels_dir, load_tolerance

VALID = """
clip_id: staged-walls-01
source: staged
component: walls
building_type: load_bearing_wall_building
annotator: A
fps: 2
items:
  - indicator_code: wall_cracking_or_spalling
    frame_start: 4
    frame_end: 11
    visibility: visible
"""


def write(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / name
    path.write_text(textwrap.dedent(text), encoding="utf-8")
    return path


def test_valid_label_loads(tmp_path: Path) -> None:
    labels = load_labels(write(tmp_path, "a.yaml", VALID))
    assert labels.clip_id == "staged-walls-01"
    assert labels.source == "staged"
    assert labels.items[0].frame_start == 4
    assert labels.items[0].frame_end == 11


def test_unknown_indicator_code_is_rejected(tmp_path: Path) -> None:
    path = write(
        tmp_path,
        "bad.yaml",
        VALID.replace("wall_cracking_or_spalling", "made_up_damage"),
    )
    with pytest.raises(LabelError, match="unknown indicator_code"):
        load_labels(path)


def test_frame_start_after_frame_end_is_rejected(tmp_path: Path) -> None:
    path = write(tmp_path, "bad.yaml", VALID.replace("frame_end: 11", "frame_end: 3"))
    with pytest.raises(LabelError, match="frame_start must be <= frame_end"):
        load_labels(path)


def test_undamaged_must_have_no_items(tmp_path: Path) -> None:
    path = write(tmp_path, "bad.yaml", VALID.replace("source: staged", "source: undamaged"))
    with pytest.raises(LabelError, match="undamaged clip must have items"):
        load_labels(path)


def test_undamaged_with_empty_items_is_valid(tmp_path: Path) -> None:
    path = write(
        tmp_path,
        "clean.yaml",
        VALID.replace("source: staged", "source: undamaged").split("items:")[0]
        + "items: []\n",
    )
    assert load_labels(path).items == []


def test_damage_clip_needs_an_item(tmp_path: Path) -> None:
    path = write(
        tmp_path,
        "empty.yaml",
        VALID.split("items:")[0] + "items: []\n",
    )
    with pytest.raises(LabelError, match="needs at least one labelled item"):
        load_labels(path)


def test_unknown_component_is_rejected(tmp_path: Path) -> None:
    path = write(tmp_path, "bad.yaml", VALID.replace("component: walls", "component: chimney"))
    with pytest.raises(LabelError):
        load_labels(path)


def test_directory_rejects_duplicate_clip_ids(tmp_path: Path) -> None:
    write(tmp_path, "a.yaml", VALID)
    write(tmp_path, "b.yaml", VALID)
    with pytest.raises(LabelError, match="duplicate clip_id"):
        load_labels_dir(tmp_path)


def test_tolerance_comes_from_config() -> None:
    assert load_tolerance() == 1
