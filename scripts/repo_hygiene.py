"""Scan the whole git history for things a public competition repo must not contain.

Checks every blob in every ref (not just the current tree):

* media files: ``.mp4/.mov/.m4a/.wav/.3gp``, and ``.jpg/.png`` outside
  ``docs/screenshots/``, ``web/public/`` and the one architecture diagram
  (``docs/architecture.png``)
* blobs larger than 5 MB
* Gemini API keys (``AIza` + 35 URL-safe characters)
* committed ``.env`` files and ``service-account*.json``
* strings that look like a Sri Lankan NIC number

Run it from anywhere inside the repository::

    python scripts/repo_hygiene.py

Prints every finding and exits 1 if there are any, 0 when clean. Standard
library only, so CI needs no install step.
"""

from __future__ import annotations

import re
import subprocess
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import PurePosixPath

MAX_BYTES = 5 * 1024 * 1024
MAX_SCAN_BYTES = 2 * 1024 * 1024
MEDIA_ALWAYS = {".mp4", ".mov", ".m4a", ".wav", ".3gp"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png"}
IMAGE_ALLOWED_DIRS = ("docs/screenshots/", "web/public/")
# A rendered diagram, not a photograph; it belongs next to the architecture doc.
IMAGE_ALLOWED_FILES = {"docs/architecture.png", "docs/architecture-landscape.png"}
ENV_ALLOWED = {".env.example", ".env.sample", ".env.template"}

API_KEY_RE = re.compile(rb"AIza[0-9A-Za-z_-]{35}")
NIC_OLD_RE = re.compile(rb"\b[0-9]{9}[VvXx]\b")
NIC_NEW_RE = re.compile(rb"\b(?:19|20)[0-9]{10}\b")
SERVICE_ACCOUNT_RE = re.compile(r"^service-account.*\.json$")

# Blob-level exceptions, not path exemptions: each entry names one exact blob
# that was inspected by hand. Both contain deliberately fake, sequential-digit
# NIC values (old and new format) that tests use to assert rejection; they are
# not anyone's number. A new or edited file gets a new SHA and is scanned
# normally, so this cannot hide a real NIC. Suppression is printed, never silent.
KNOWN_SYNTHETIC_NIC_BLOBS = {
    "9a926572e7170f60878982ba3064747de52af942": "tests/api/test_api_validation.py: fake NICs used to assert rejection",
    "a4b58bdeaf436abbaaf82be09e3d2c228bfb8afc": "web/src/__tests__/api.test.ts: fake NIC used to assert the client error",
    "19a69121ae49afa1522847bffe11497d851dbecd": "web/src/__tests__/api.test.ts (upload progress PR #12): same fake NIC used to assert the client error",
}


@dataclass
class Finding:
    check: str
    detail: str
    paths: list[str] = field(default_factory=list)
    sha: str = ""


def git(*args: str, stdin: bytes | None = None) -> bytes:
    result = subprocess.run(
        ["git", *args], input=stdin, capture_output=True, check=False
    )
    if result.returncode != 0:
        raise SystemExit(
            "repo_hygiene: `git %s` failed: %s"
            % (" ".join(args), result.stderr.decode("utf-8", "replace").strip())
        )
    return result.stdout


def list_paths_by_blob() -> dict[str, set[str]]:
    """Every object reachable from every ref, mapped to the paths it appears at."""
    paths: dict[str, set[str]] = defaultdict(set)
    for line in git("rev-list", "--objects", "--all").splitlines():
        sha, _, path = line.partition(b" ")
        if path:
            paths[sha.decode("ascii")].add(path.decode("utf-8", "replace"))
    return paths


def blob_info(shas: list[str]) -> dict[str, tuple[str, int]]:
    """Object type and size for each sha, from one `git cat-file --batch-check`."""
    if not shas:
        return {}
    data = ("\n".join(shas) + "\n").encode("ascii")
    out = git(
        "cat-file",
        "--batch-check=%(objectname) %(objecttype) %(objectsize)",
        stdin=data,
    ).decode("ascii")
    info: dict[str, tuple[str, int]] = {}
    for line in out.splitlines():
        sha, kind, size = line.split(" ")
        info[sha] = (kind, int(size))
    return info


def blob_bytes(shas: list[str]) -> dict[str, bytes]:
    """Contents of the given blobs, fetched in one `git cat-file --batch` call."""
    if not shas:
        return {}
    data = ("\n".join(shas) + "\n").encode("ascii")
    out = git("cat-file", "--batch", stdin=data)
    blobs: dict[str, bytes] = {}
    pos = 0
    while pos < len(out):
        newline = out.index(b"\n", pos)
        header = out[pos:newline].split(b" ")
        if len(header) < 3:  # "<sha> missing"
            pos = newline + 1
            continue
        sha, _kind, size = header[0], header[1], int(header[2])
        start = newline + 1
        blobs[sha.decode("ascii")] = out[start : start + size]
        pos = start + size + 1  # trailing newline after the payload
    return blobs


def is_env_file(path: str) -> bool:
    name = PurePosixPath(path).name
    return name.startswith(".env") and name not in ENV_ALLOWED


def is_allowed_image(path: str) -> bool:
    return path in IMAGE_ALLOWED_FILES or path.startswith(IMAGE_ALLOWED_DIRS)


def looks_text(data: bytes) -> bool:
    sample = data[:8192]
    if b"\0" in sample:
        return False
    try:
        sample.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def scan(fetch_contents: bool = True) -> tuple[int, list[Finding], list[str]]:
    if git("rev-parse", "--is-inside-work-tree").strip() != b"true":
        raise SystemExit("repo_hygiene: run this inside the git repository")

    shallow = git("rev-parse", "--is-shallow-repository").strip() == b"true"
    if shallow:
        print(
            "WARNING: this is a shallow clone; only the fetched history is scanned. "
            "Use `git fetch --unshallow` (CI uses fetch-depth: 0)."
        )

    paths_by_blob = list_paths_by_blob()
    info = blob_info(list(paths_by_blob))
    blob_paths = [
        (sha, path)
        for sha, paths in paths_by_blob.items()
        if info.get(sha, ("", 0))[0] == "blob"
        for path in sorted(paths)
    ]

    findings: list[Finding] = []
    suppressed: list[str] = []
    by_sha: dict[str, set[str]] = defaultdict(set)
    for sha, path in blob_paths:
        by_sha[sha].add(path)

    for sha, paths in by_sha.items():
        size = info[sha][1]
        ordered = sorted(paths)
        for path in ordered:
            suffix = PurePosixPath(path).suffix.lower()
            if suffix in MEDIA_ALWAYS:
                findings.append(
                    Finding("media", "committed audio/video file", [path], sha)
                )
            elif suffix in IMAGE_EXTS and not is_allowed_image(path):
                findings.append(
                    Finding(
                        "media",
                        "image outside docs/screenshots/, web/public/ and the architecture diagram",
                        [path],
                        sha,
                    )
                )
            if is_env_file(path):
                findings.append(Finding("env file", "committed .env file", [path], sha))
            if SERVICE_ACCOUNT_RE.match(PurePosixPath(path).name):
                findings.append(
                    Finding("service account", "service-account JSON", [path], sha)
                )
        if size > MAX_BYTES:
            findings.append(
                Finding(
                    "large file",
                    "%.1f MB blob (limit 5 MB)" % (size / (1024 * 1024)),
                    ordered,
                    sha,
                )
            )

    if fetch_contents:
        to_scan = [
            sha
            for sha in by_sha
            if info[sha][1] <= MAX_SCAN_BYTES and info[sha][0] == "blob"
        ]
        for sha, data in blob_bytes(to_scan).items():
            ordered = sorted(by_sha[sha])
            keys = sorted(set(API_KEY_RE.findall(data)))
            if keys:
                findings.append(
                    Finding(
                        "api key",
                        "%d Gemini-key-like string(s)" % len(keys),
                        ordered,
                        sha,
                    )
                )
            if not looks_text(data):
                continue
            nics = sorted(set(NIC_OLD_RE.findall(data)) | set(NIC_NEW_RE.findall(data)))
            if nics:
                if sha in KNOWN_SYNTHETIC_NIC_BLOBS:
                    suppressed.append(
                        "suppressed [nic] %s (%s)"
                        % (sha, KNOWN_SYNTHETIC_NIC_BLOBS[sha])
                    )
                    continue
                findings.append(
                    Finding(
                        "nic",
                        "%d Sri Lankan NIC-like string(s)" % len(nics),
                        ordered,
                        sha,
                    )
                )

    return len(by_sha), findings, suppressed


def main() -> int:
    blobs, findings, suppressed = scan()
    print("repo_hygiene: scanned %d blobs across all refs" % blobs)
    for note in suppressed:
        print(note)
    if not findings:
        print("OK: no committed media, secrets, large files or NIC-like strings.")
        return 0
    for finding in findings:
        print(
            "FINDING [%s] %s\n  blob: %s\n  path: %s"
            % (finding.check, finding.detail, finding.sha, ", ".join(finding.paths))
        )
    print("%d finding(s). Remove them from history (see the report) before publishing." % len(findings))
    return 1


if __name__ == "__main__":
    sys.exit(main())
