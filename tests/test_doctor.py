"""SPEC-011: the doctor runs offline in CI and finds the LAN address."""

from __future__ import annotations

from pathlib import Path

from saakshi import doctor


def test_lan_ip_uses_injected_probe() -> None:
    assert doctor.lan_ip(lambda: "192.168.1.23") == "192.168.1.23"


def test_offline_doctor_flags_test_mode(monkeypatch, tmp_path: Path, capsys) -> None:
    monkeypatch.setenv("SAAKSHI_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("SAAKSHI_FAKE_LLM", "1")
    code = doctor.run(offline=True, root=tmp_path)
    out = capsys.readouterr().out
    assert code == 1
    assert "TEST MODE is ON" in out
    assert "live model check skipped" in out


def test_offline_doctor_never_prints_the_full_key(monkeypatch, tmp_path: Path, capsys) -> None:
    monkeypatch.setenv("SAAKSHI_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("SAAKSHI_FAKE_LLM", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "SECRET-KEY-VALUE-1234")
    doctor.run(offline=True, root=tmp_path)
    out = capsys.readouterr().out
    assert "SECRET-KEY-VALUE" not in out
    assert "...1234" in out
