"""Frame-ID grounding: the four rejection reasons plus a passing case."""

from __future__ import annotations

from saakshi.grounding import (
    COMPONENT_MISMATCH,
    EMPTY_FRAME_IDS,
    FRAME_ID_NOT_SENT,
    UNKNOWN_FRAME_ID,
    parse_frame_id,
    validate_frame_ids,
)
from saakshi.schemas import Observation

SENT = ["INS-1-walls-0000", "INS-1-walls-0001", "INS-1-roof-0000"]


def make_observation(frame_ids: list[str], component: str = "walls") -> Observation:
    return Observation(
        component=component,
        indicator_code="wall_cracking_or_spalling",
        description_en="Vertical crack over the door.",
        frame_ids=frame_ids,
        visibility="visible",
        confidence="low",
    )


def test_parse_frame_id() -> None:
    assert parse_frame_id("INS-1-walls-0007") == ("INS-1", "walls", 7)
    assert parse_frame_id("not-a-frame") is None
    assert parse_frame_id("INS-1-walls-7") is None


def test_valid_observation_passes() -> None:
    valid, rejected = validate_frame_ids([make_observation(["INS-1-walls-0001"])], SENT)
    assert len(valid) == 1 and rejected == []


def test_empty_frame_ids_rejected() -> None:
    # Bypass the schema's min_length so validation is exercised directly.
    observation = make_observation(["INS-1-walls-0000"])
    object.__setattr__(observation, "frame_ids", [])
    valid, rejected = validate_frame_ids([observation], SENT)
    assert valid == []
    assert rejected[0].reason == EMPTY_FRAME_IDS


def test_unknown_frame_id_rejected() -> None:
    valid, rejected = validate_frame_ids([make_observation(["INVENTED-FRAME"])], SENT)
    assert valid == []
    assert rejected[0].reason.startswith(UNKNOWN_FRAME_ID)


def test_unsent_frame_id_rejected() -> None:
    valid, rejected = validate_frame_ids([make_observation(["INS-1-walls-0009"])], SENT)
    assert valid == []
    assert rejected[0].reason.startswith(FRAME_ID_NOT_SENT)


def test_wrong_component_rejected() -> None:
    valid, rejected = validate_frame_ids([make_observation(["INS-1-roof-0000"])], SENT)
    assert valid == []
    assert rejected[0].reason.startswith(COMPONENT_MISMATCH)


def test_one_bad_id_rejects_the_whole_observation() -> None:
    observation = make_observation(["INS-1-walls-0000", "INS-1-walls-0099"])
    valid, rejected = validate_frame_ids([observation], SENT)
    assert valid == []
    assert rejected[0].reason.startswith(FRAME_ID_NOT_SENT)
