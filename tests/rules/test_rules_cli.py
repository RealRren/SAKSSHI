"""`python -m saakshi.cli rules` on the fixtures and on bad input."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from saakshi.rules import DEFAULT_RULESET_PATH, load_ruleset

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = sorted((ROOT / "tests" / "fixtures" / "assessments").glob("*.json"))
RULESET = load_ruleset(ROOT / DEFAULT_RULESET_PATH)


def run_cli(*args: str, cwd: Path = ROOT) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "saakshi.cli", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


@pytest.mark.parametrize("fixture", FIXTURES, ids=lambda path: path.name)
def test_rules_cli_prints_valid_json(fixture: Path) -> None:
    result = run_cli("rules", "--input", str(fixture))
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] in RULESET.allowed_outputs
    assert payload["ruleset_id"] == RULESET.ruleset_id
    assert payload["criteria"]
    assert "eligible" not in result.stdout
    assert "unsafe" not in result.stdout


def test_rules_cli_accepts_an_explicit_ruleset() -> None:
    result = run_cli(
        "rules",
        "--input",
        str(FIXTURES[0]),
        "--ruleset",
        str(ROOT / DEFAULT_RULESET_PATH),
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["ruleset_id"] == "ndrsc_drs_10_2026"


def test_rules_cli_rejects_bad_input(tmp_path: Path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text(
        json.dumps(
            {
                "building_type": "load_bearing_wall_building",
                "component_damage_percent": {"roof": 101},
            }
        ),
        encoding="utf-8",
    )
    result = run_cli("rules", "--input", str(bad))
    assert result.returncode == 1
    assert "0-100" in result.stderr


def test_rules_cli_reports_a_missing_input_file(tmp_path: Path) -> None:
    result = run_cli("rules", "--input", str(tmp_path / "absent.json"))
    assert result.returncode == 1
    assert "absent.json" in result.stderr
