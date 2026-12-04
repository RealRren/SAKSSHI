"""Pre-demo checklist: `python -m saakshi.doctor [--offline]` (SPEC-011).

Prints one line per check and exits non-zero if any check fails. The live
step makes one tiny structured call per model chain through FallbackClient,
so it shows which model actually answers right now and how fast.
"""

from __future__ import annotations

import argparse
import os
import shutil
import socket
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

from pydantic import BaseModel

OK, BAD, WARN = "[ok]  ", "[FAIL]", "[warn]"
LIVE_ROLES = ("extraction", "recheck", "translation")


class Ping(BaseModel):
    ok: bool


def lan_ip(connect: Callable[[], str] | None = None) -> str | None:
    """Best-effort LAN address: the source IP of a UDP 'connection' (no packet is sent)."""
    if connect is not None:
        return connect()
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("10.255.255.255", 1))
        address = sock.getsockname()[0]
    except OSError:
        return None
    finally:
        sock.close()
    return None if address.startswith("127.") else address


def _check(results: list[bool], ok: bool, good: str, bad: str, *, warn: bool = False) -> None:
    print(f"{OK if ok else (WARN if warn else BAD)} {good if ok else bad}")
    results.append(ok or warn)


def run(offline: bool, root: Path = Path(".")) -> int:
    results: list[bool] = []
    version = sys.version_info
    _check(results, version >= (3, 11), f"Python {version.major}.{version.minor}", "Python 3.11+ required")
    for tool in ("ffmpeg", "ffprobe"):
        _check(results, shutil.which(tool) is not None, f"{tool} found", f"{tool} not on PATH")
    _check(
        results,
        (root / "web" / "dist" / "index.html").is_file(),
        "web app built (web/dist)",
        "web app not built: run scripts/setup.ps1 (or setup.sh)",
    )
    fonts = list((root / "web" / "public" / "fonts").glob("*.ttf")) + list(
        (root / "web" / "public" / "fonts").glob("*.woff2")
    )
    _check(results, bool(fonts), f"{len(fonts)} report font file(s)", "report fonts missing")

    data_dir = Path(os.environ.get("SAAKSHI_DATA_DIR") or root / "data" / "raw")
    try:
        data_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=data_dir):
            pass
        writable = True
    except OSError:
        writable = False
    _check(results, writable, f"data dir writable ({data_dir})", f"cannot write {data_dir}")

    fake = bool((os.environ.get("SAAKSHI_FAKE_LLM") or "").strip())
    _check(
        results,
        not fake,
        "real model mode (SAAKSHI_FAKE_LLM not set)",
        "TEST MODE is ON (SAAKSHI_FAKE_LLM) - do NOT record the demo",
    )
    key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    _check(
        results,
        bool(key) or offline,
        f"GEMINI_API_KEY set (...{key[-4:]})" if key else "GEMINI_API_KEY not needed (--offline)",
        "GEMINI_API_KEY not set",
    )

    if offline:
        print(f"{WARN} live model check skipped (--offline)")
    elif key and not fake:
        results.extend(_live_checks())

    address = lan_ip()
    if address:
        print(f"{OK} phone URL (same Wi-Fi): http://{address}:8000  (start: python -m saakshi.serve --lan)")
    else:
        print(f"{WARN} no LAN address found; the phone needs the PC's Wi-Fi IP")

    failed = results.count(False)
    print("\nAll checks passed." if not failed else f"\n{failed} check(s) failed.")
    return 0 if not failed else 1


def _live_checks() -> list[bool]:
    from .llm import FallbackClient, GeminiClient, LLMError, TextPart, load_model_chains

    chains = load_model_chains()
    client = FallbackClient(GeminiClient(), chains)
    results: list[bool] = []
    for role in LIVE_ROLES:
        chain = chains.get(role)
        if chain is None:
            continue
        started = time.monotonic()
        try:
            client.generate_structured(
                [TextPart('Reply with {"ok": true}.')], Ping, chain
            )
            seconds = time.monotonic() - started
            retries = len(client.last_attempts)
            note = f", {retries} retr{'y' if retries == 1 else 'ies'}" if retries else ""
            print(f"{OK} {role}: {client.last_model} answered in {seconds:.1f}s{note}")
            results.append(True)
        except LLMError as exc:
            print(f"{BAD} {role}: no model answered ({str(exc).splitlines()[0][:120]})")
            results.append(False)
    return results


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Check Saakshi is ready for a demo.")
    parser.add_argument("--offline", action="store_true", help="skip the live model calls")
    args = parser.parse_args(argv)
    raise SystemExit(run(args.offline))


if __name__ == "__main__":
    main()
