"""SQLite persistence for inspections, frames, observations and the audit log.

Deliberately plain `sqlite3` (no ORM): the schema is small, the queries are
explicit, and every write can be paired with an `events` row.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Sequence

SCHEMA = """
CREATE TABLE IF NOT EXISTS inspections (
    id TEXT PRIMARY KEY,
    household_ref TEXT NOT NULL,
    gn_division TEXT NOT NULL,
    building_type TEXT NOT NULL,
    language TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS clips (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    inspection_id TEXT NOT NULL REFERENCES inspections(id),
    component TEXT NOT NULL,
    path TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    metadata_json TEXT NOT NULL,
    uploaded_at TEXT NOT NULL,
    media_kind TEXT NOT NULL DEFAULT 'video',
    active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS frames (
    frame_id TEXT PRIMARY KEY,
    clip_id INTEGER NOT NULL REFERENCES clips(id),
    t_ms INTEGER NOT NULL,
    path TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    phash TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS observations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    inspection_id TEXT NOT NULL REFERENCES inspections(id),
    component TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    source TEXT NOT NULL,
    recheck_json TEXT,
    review_status TEXT NOT NULL,
    review_reason TEXT,
    reviewer TEXT,
    reviewed_at TEXT,
    model TEXT,
    prompt_sha256 TEXT
);

CREATE TABLE IF NOT EXISTS notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    inspection_id TEXT NOT NULL REFERENCES inspections(id),
    component TEXT NOT NULL,
    kind TEXT NOT NULL,
    text TEXT,
    lang TEXT,
    audio_path TEXT,
    audio_sha256 TEXT,
    summary_json TEXT,
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS rejected_observations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    inspection_id TEXT NOT NULL REFERENCES inspections(id),
    component TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    reason TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS assessment_inputs (
    inspection_id TEXT PRIMARY KEY REFERENCES inspections(id),
    payload_json TEXT NOT NULL,
    updated_by TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS assessments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    inspection_id TEXT NOT NULL REFERENCES inspections(id),
    result_json TEXT NOT NULL,
    ruleset_id TEXT NOT NULL,
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    inspection_id TEXT NOT NULL REFERENCES inspections(id),
    report_ref TEXT NOT NULL,
    version INTEGER NOT NULL,
    lang TEXT NOT NULL,
    assessment_id INTEGER NOT NULL REFERENCES assessments(id),
    html_sha256 TEXT NOT NULL,
    html TEXT NOT NULL,
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(inspection_id, version)
);

CREATE TABLE IF NOT EXISTS integrity_flags (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    inspection_id TEXT NOT NULL REFERENCES inspections(id),
    code TEXT NOT NULL,
    severity TEXT NOT NULL,
    component TEXT,
    evidence_json TEXT NOT NULL,
    explanation TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    ack_by TEXT,
    ack_reason TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    inspection_id TEXT NOT NULL,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    target TEXT,
    before_json TEXT,
    after_json TEXT,
    at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_clips_inspection ON clips(inspection_id, component);
CREATE INDEX IF NOT EXISTS idx_frames_clip ON frames(clip_id);
CREATE INDEX IF NOT EXISTS idx_observations_inspection ON observations(inspection_id);
CREATE INDEX IF NOT EXISTS idx_rejected_inspection ON rejected_observations(inspection_id);
CREATE INDEX IF NOT EXISTS idx_assessments_inspection ON assessments(inspection_id);
CREATE INDEX IF NOT EXISTS idx_reports_inspection ON reports(inspection_id);
CREATE INDEX IF NOT EXISTS idx_events_inspection ON events(inspection_id);
CREATE INDEX IF NOT EXISTS idx_notes_inspection ON notes(inspection_id, component);
CREATE INDEX IF NOT EXISTS idx_integrity_inspection ON integrity_flags(inspection_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_integrity_unique
    ON integrity_flags(inspection_id, code, evidence_json);
"""

SCHEMA_VERSION = 4
NOTE_KINDS: tuple[str, ...] = ("typed", "voice")

# Review statuses an observation can hold (docs/03_MVP_SPEC.md section 3).
REVIEW_STATUSES: tuple[str, ...] = (
    "proposed",
    "unverified",
    "accepted",
    "edited",
    "rejected",
    "officer_added",
    "superseded",
)
PENDING_REVIEW_STATUSES: tuple[str, ...] = ("proposed", "unverified")
INTEGRITY_STATUSES: tuple[str, ...] = ("open", "acknowledged")
INTEGRITY_SEVERITIES: tuple[str, ...] = ("info", "warning")
SUPERSEDED_REASON = "superseded_by_reextraction"


def utcnow() -> str:
    """Timestamp strings are ISO-8601 UTC, second precision."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _dumps(value: Any) -> str | None:
    if value is None:
        return None
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


class Store:
    """One connection, opened for the lifetime of a request."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")

    # --- lifecycle -----------------------------------------------------
    def initialise(self) -> None:
        with self._conn:
            self._conn.executescript(SCHEMA)
            self._conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> Store:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    # --- inspections ---------------------------------------------------
    def create_inspection(
        self,
        *,
        inspection_id: str,
        household_ref: str,
        gn_division: str,
        building_type: str,
        language: str,
        status: str = "draft",
    ) -> dict[str, Any]:
        created_at = utcnow()
        with self._conn:
            self._conn.execute(
                "INSERT INTO inspections"
                " (id, household_ref, gn_division, building_type, language, status, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    inspection_id,
                    household_ref,
                    gn_division,
                    building_type,
                    language,
                    status,
                    created_at,
                ),
            )
        return self.get_inspection(inspection_id)  # type: ignore[return-value]

    def get_inspection(self, inspection_id: str) -> dict[str, Any] | None:
        return _row(
            self._conn.execute(
                "SELECT * FROM inspections WHERE id = ?", (inspection_id,)
            ).fetchone()
        )

    def list_inspections(self, status: str | None = None) -> list[dict[str, Any]]:
        if status:
            rows = self._conn.execute(
                "SELECT * FROM inspections WHERE status = ? ORDER BY created_at, id",
                (status,),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM inspections ORDER BY created_at, id"
            ).fetchall()
        return [dict(row) for row in rows]

    def set_status(self, inspection_id: str, status: str) -> None:
        with self._conn:
            self._conn.execute(
                "UPDATE inspections SET status = ? WHERE id = ?", (status, inspection_id)
            )

    # --- clips and frames ----------------------------------------------
    def add_clip(
        self,
        *,
        inspection_id: str,
        component: str,
        path: str,
        sha256: str,
        metadata: dict[str, Any],
        media_kind: str,
    ) -> int:
        with self._conn:
            cursor = self._conn.execute(
                "INSERT INTO clips"
                " (inspection_id, component, path, sha256, metadata_json, uploaded_at,"
                "  media_kind, active)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, 1)",
                (
                    inspection_id,
                    component,
                    path,
                    sha256,
                    _dumps(metadata) or "{}",
                    utcnow(),
                    media_kind,
                ),
            )
        return int(cursor.lastrowid)

    def active_clips(
        self, inspection_id: str, component: str | None = None
    ) -> list[dict[str, Any]]:
        sql = "SELECT * FROM clips WHERE inspection_id = ? AND active = 1"
        params: list[Any] = [inspection_id]
        if component is not None:
            sql += " AND component = ?"
            params.append(component)
        return [dict(row) for row in self._conn.execute(sql + " ORDER BY id", params)]

    def retire_clips(self, clip_ids: Sequence[int]) -> list[dict[str, Any]]:
        """Mark clips inactive and drop their frame rows (the media is replaced)."""
        retired: list[dict[str, Any]] = []
        if not clip_ids:
            return retired
        placeholders = ",".join("?" for _ in clip_ids)
        with self._conn:
            rows = self._conn.execute(
                f"SELECT * FROM clips WHERE id IN ({placeholders})", list(clip_ids)
            ).fetchall()
            retired = [dict(row) for row in rows]
            self._conn.execute(
                f"DELETE FROM frames WHERE clip_id IN ({placeholders})", list(clip_ids)
            )
            self._conn.execute(
                f"UPDATE clips SET active = 0 WHERE id IN ({placeholders})", list(clip_ids)
            )
        return retired

    def delete_retired_frames(self, inspection_id: str, component: str) -> None:
        """Remove frame rows left behind by inactive clips of one component."""
        with self._conn:
            self._conn.execute(
                "DELETE FROM frames WHERE clip_id IN ("
                " SELECT id FROM clips WHERE inspection_id = ? AND component = ?"
                " AND active = 0)",
                (inspection_id, component),
            )

    def add_frame(
        self,
        *,
        frame_id: str,
        clip_id: int,
        t_ms: int,
        path: str,
        sha256: str,
        phash: str,
    ) -> None:
        with self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO frames"
                " (frame_id, clip_id, t_ms, path, sha256, phash)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (frame_id, clip_id, t_ms, path, sha256, phash),
            )

    def frames_for_component(
        self, inspection_id: str, component: str
    ) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT f.* FROM frames f JOIN clips c ON c.id = f.clip_id"
            " WHERE c.inspection_id = ? AND c.component = ? AND c.active = 1"
            " ORDER BY f.frame_id",
            (inspection_id, component),
        ).fetchall()
        return [dict(row) for row in rows]

    def frame_ids_for_clip(self, clip_id: int) -> list[str]:
        rows = self._conn.execute(
            "SELECT frame_id FROM frames WHERE clip_id = ? ORDER BY frame_id",
            (clip_id,),
        ).fetchall()
        return [str(row["frame_id"]) for row in rows]

    def frame(self, frame_id: str) -> dict[str, Any] | None:
        return _row(
            self._conn.execute(
                "SELECT * FROM frames WHERE frame_id = ?", (frame_id,)
            ).fetchone()
        )

    def clip_inspection_id(self, clip_id: int) -> str | None:
        row = self._conn.execute(
            "SELECT inspection_id FROM clips WHERE id = ?", (clip_id,)
        ).fetchone()
        return str(row["inspection_id"]) if row else None

    def clip_frame_count(self, clip_id: int) -> int:
        row = self._conn.execute(
            "SELECT COUNT(*) AS n FROM frames WHERE clip_id = ?", (clip_id,)
        ).fetchone()
        return int(row["n"]) if row else 0

    # --- observations --------------------------------------------------
    def add_observation(
        self,
        *,
        inspection_id: str,
        component: str,
        payload: dict[str, Any],
        source: str,
        review_status: str,
        recheck: dict[str, Any] | None = None,
        model: str | None = None,
        prompt_sha256: str | None = None,
        reviewer: str | None = None,
    ) -> int:
        if review_status not in REVIEW_STATUSES:
            raise ValueError(f"unknown review status {review_status!r}")
        if source not in ("model", "officer"):
            raise ValueError(f"unknown observation source {source!r}")
        with self._conn:
            cursor = self._conn.execute(
                "INSERT INTO observations"
                " (inspection_id, component, payload_json, source, recheck_json,"
                "  review_status, reviewer, reviewed_at, model, prompt_sha256)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    inspection_id,
                    component,
                    _dumps(payload) or "{}",
                    source,
                    _dumps(recheck),
                    review_status,
                    reviewer,
                    utcnow() if reviewer else None,
                    model,
                    prompt_sha256,
                ),
            )
        return int(cursor.lastrowid)

    def observation(self, observation_id: int) -> dict[str, Any] | None:
        return _row(
            self._conn.execute(
                "SELECT * FROM observations WHERE id = ?", (observation_id,)
            ).fetchone()
        )

    def observations(self, inspection_id: str) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT * FROM observations WHERE inspection_id = ? ORDER BY id",
            (inspection_id,),
        ).fetchall()
        return [dict(row) for row in rows]

    def pending_model_observations(
        self, inspection_id: str, component: str
    ) -> list[dict[str, Any]]:
        placeholders = ",".join("?" for _ in PENDING_REVIEW_STATUSES)
        rows = self._conn.execute(
            "SELECT * FROM observations WHERE inspection_id = ? AND component = ?"
            f" AND source = 'model' AND review_status IN ({placeholders})",
            (inspection_id, component, *PENDING_REVIEW_STATUSES),
        ).fetchall()
        return [dict(row) for row in rows]

    def supersede_observations(self, observation_ids: Sequence[int]) -> int:
        """Keep earlier pending model rows, marked superseded by a later extraction.

        Nothing is deleted: the audit trail still shows what the model proposed
        and that a re-run replaced it.
        """
        if not observation_ids:
            return 0
        placeholders = ",".join("?" for _ in observation_ids)
        with self._conn:
            cursor = self._conn.execute(
                "UPDATE observations SET review_status = 'superseded', review_reason = ?"
                f" WHERE id IN ({placeholders})",
                (SUPERSEDED_REASON, *observation_ids),
            )
        return int(cursor.rowcount)

    def update_observation(
        self,
        observation_id: int,
        *,
        payload: dict[str, Any],
        review_status: str,
        reason: str | None,
        reviewer: str,
    ) -> None:
        if review_status not in REVIEW_STATUSES:
            raise ValueError(f"unknown review status {review_status!r}")
        with self._conn:
            self._conn.execute(
                "UPDATE observations SET payload_json = ?, review_status = ?,"
                " review_reason = ?, reviewer = ?, reviewed_at = ? WHERE id = ?",
                (_dumps(payload) or "{}", review_status, reason, reviewer, utcnow(), observation_id),
            )

    def add_rejected(
        self,
        *,
        inspection_id: str,
        component: str,
        payload: dict[str, Any],
        reason: str,
    ) -> int:
        with self._conn:
            cursor = self._conn.execute(
                "INSERT INTO rejected_observations"
                " (inspection_id, component, payload_json, reason, created_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (inspection_id, component, _dumps(payload) or "{}", reason, utcnow()),
            )
        return int(cursor.lastrowid)

    # --- officer notes (typed and voice) -------------------------------
    def add_note(
        self,
        *,
        inspection_id: str,
        component: str,
        kind: str,
        text: str | None = None,
        lang: str | None = None,
        audio_path: str | None = None,
        audio_sha256: str | None = None,
        summary: dict[str, Any] | None = None,
        created_by: str,
    ) -> int:
        """Every save inserts a row: edits keep the previous note for the audit."""
        if kind not in NOTE_KINDS:
            raise ValueError(f"unknown note kind {kind!r}")
        with self._conn:
            cursor = self._conn.execute(
                "INSERT INTO notes"
                " (inspection_id, component, kind, text, lang, audio_path,"
                "  audio_sha256, summary_json, created_by, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    inspection_id,
                    component,
                    kind,
                    text,
                    lang,
                    audio_path,
                    audio_sha256,
                    _dumps(summary),
                    created_by,
                    utcnow(),
                ),
            )
        return int(cursor.lastrowid)

    def notes(self, inspection_id: str) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT * FROM notes WHERE inspection_id = ? ORDER BY id",
            (inspection_id,),
        ).fetchall()
        return [dict(row) for row in rows]

    def note(self, note_id: int) -> dict[str, Any] | None:
        return _row(
            self._conn.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()
        )

    def latest_note(self, inspection_id: str, component: str) -> dict[str, Any] | None:
        """The newest note for a component is the one that counts."""
        return _row(
            self._conn.execute(
                "SELECT * FROM notes WHERE inspection_id = ? AND component = ?"
                " ORDER BY id DESC LIMIT 1",
                (inspection_id, component),
            ).fetchone()
        )

    def latest_notes(self, inspection_id: str) -> list[dict[str, Any]]:
        """Newest note per component, in component order, for the report."""
        rows = self._conn.execute(
            "SELECT * FROM notes WHERE inspection_id = ? AND id IN ("
            "  SELECT MAX(id) FROM notes WHERE inspection_id = ? GROUP BY component"
            ") ORDER BY component",
            (inspection_id, inspection_id),
        ).fetchall()
        return [dict(row) for row in rows]

    def rejected(self, inspection_id: str) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT * FROM rejected_observations WHERE inspection_id = ? ORDER BY id",
            (inspection_id,),
        ).fetchall()
        return [dict(row) for row in rows]

    # --- assessment input and snapshots --------------------------------
    def set_assessment_input(
        self, inspection_id: str, payload: dict[str, Any], updated_by: str
    ) -> None:
        with self._conn:
            self._conn.execute(
                "INSERT INTO assessment_inputs"
                " (inspection_id, payload_json, updated_by, updated_at)"
                " VALUES (?, ?, ?, ?)"
                " ON CONFLICT(inspection_id) DO UPDATE SET"
                " payload_json = excluded.payload_json,"
                " updated_by = excluded.updated_by,"
                " updated_at = excluded.updated_at",
                (inspection_id, _dumps(payload) or "{}", updated_by, utcnow()),
            )

    def get_assessment_input(self, inspection_id: str) -> dict[str, Any] | None:
        row = self._conn.execute(
            "SELECT * FROM assessment_inputs WHERE inspection_id = ?", (inspection_id,)
        ).fetchone()
        if row is None:
            return None
        record = dict(row)
        record["payload"] = json.loads(record["payload_json"])
        return record

    def add_assessment(
        self,
        *,
        inspection_id: str,
        result: dict[str, Any],
        ruleset_id: str,
        created_by: str,
    ) -> int:
        with self._conn:
            cursor = self._conn.execute(
                "INSERT INTO assessments"
                " (inspection_id, result_json, ruleset_id, created_by, created_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (inspection_id, _dumps(result) or "{}", ruleset_id, created_by, utcnow()),
            )
        return int(cursor.lastrowid)

    def latest_assessment(self, inspection_id: str) -> dict[str, Any] | None:
        row = self._conn.execute(
            "SELECT * FROM assessments WHERE inspection_id = ?"
            " ORDER BY id DESC LIMIT 1",
            (inspection_id,),
        ).fetchone()
        if row is None:
            return None
        record = dict(row)
        record["result"] = json.loads(record["result_json"])
        return record

    # --- evidence reports ----------------------------------------------
    def next_report_version(self, inspection_id: str) -> int:
        row = self._conn.execute(
            "SELECT COALESCE(MAX(version), 0) AS v FROM reports WHERE inspection_id = ?",
            (inspection_id,),
        ).fetchone()
        return int(row["v"]) + 1 if row else 1

    def add_report(
        self,
        *,
        inspection_id: str,
        report_ref: str,
        version: int,
        lang: str,
        assessment_id: int,
        html: str,
        html_sha256: str,
        created_by: str,
    ) -> int:
        """Reports are immutable: a regeneration always inserts a new version."""
        with self._conn:
            cursor = self._conn.execute(
                "INSERT INTO reports"
                " (inspection_id, report_ref, version, lang, assessment_id,"
                "  html_sha256, html, created_by, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    inspection_id,
                    report_ref,
                    version,
                    lang,
                    assessment_id,
                    html_sha256,
                    html,
                    created_by,
                    utcnow(),
                ),
            )
        return int(cursor.lastrowid)

    def report(self, report_id: int) -> dict[str, Any] | None:
        return _row(
            self._conn.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
        )

    def reports(self, inspection_id: str) -> list[dict[str, Any]]:
        """Version list without the stored HTML, newest first."""
        rows = self._conn.execute(
            "SELECT id, inspection_id, report_ref, version, lang, assessment_id,"
            " html_sha256, created_by, created_at FROM reports"
            " WHERE inspection_id = ? ORDER BY version DESC",
            (inspection_id,),
        ).fetchall()
        return [dict(row) for row in rows]

    # --- audit log -----------------------------------------------------
    def add_event(
        self,
        *,
        inspection_id: str,
        actor: str,
        action: str,
        target: str | None = None,
        before: Any = None,
        after: Any = None,
    ) -> int:
        with self._conn:
            cursor = self._conn.execute(
                "INSERT INTO events"
                " (inspection_id, actor, action, target, before_json, after_json, at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (inspection_id, actor, action, target, _dumps(before), _dumps(after), utcnow()),
            )
        return int(cursor.lastrowid)

    def events(self, inspection_id: str) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT * FROM events WHERE inspection_id = ? ORDER BY id", (inspection_id,)
        ).fetchall()
        result: list[dict[str, Any]] = []
        for row in rows:
            record = dict(row)
            record["before"] = json.loads(record["before_json"]) if record["before_json"] else None
            record["after"] = json.loads(record["after_json"]) if record["after_json"] else None
            result.append(record)
        return result

    def viewed_frame_ids(self, inspection_id: str, reviewer: str) -> set[str]:
        rows = self._conn.execute(
            "SELECT DISTINCT target FROM events WHERE inspection_id = ?"
            " AND actor = ? AND action = 'frame_viewed'",
            (inspection_id, reviewer),
        ).fetchall()
        return {str(row["target"]) for row in rows if row["target"]}

    def missing_views(
        self, inspection_id: str, reviewer: str, frame_ids: Iterable[str]
    ) -> list[str]:
        viewed = self.viewed_frame_ids(inspection_id, reviewer)
        return [frame_id for frame_id in frame_ids if frame_id not in viewed]

    # --- integrity flags ------------------------------------------------
    def add_integrity_flag(
        self,
        *,
        inspection_id: str,
        code: str,
        severity: str,
        component: str | None,
        evidence: dict[str, Any],
        explanation: str,
    ) -> int:
        if severity not in INTEGRITY_SEVERITIES:
            raise ValueError(f"unknown integrity severity {severity!r}")
        with self._conn:
            cursor = self._conn.execute(
                "INSERT INTO integrity_flags"
                " (inspection_id, code, severity, component, evidence_json, explanation,"
                "  status, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, 'open', ?)",
                (
                    inspection_id,
                    code,
                    severity,
                    component,
                    _dumps(evidence) or "{}",
                    explanation,
                    utcnow(),
                ),
            )
        return int(cursor.lastrowid)

    def integrity_flags(self, inspection_id: str) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT * FROM integrity_flags WHERE inspection_id = ?"
            " ORDER BY CASE severity WHEN 'warning' THEN 0 ELSE 1 END, id",
            (inspection_id,),
        ).fetchall()
        return [dict(row) for row in rows]

    def integrity_flag(self, flag_id: int) -> dict[str, Any] | None:
        return _row(
            self._conn.execute(
                "SELECT * FROM integrity_flags WHERE id = ?", (flag_id,)
            ).fetchone()
        )

    def delete_open_integrity_flags(self, inspection_id: str) -> int:
        with self._conn:
            cursor = self._conn.execute(
                "DELETE FROM integrity_flags WHERE inspection_id = ? AND status = 'open'",
                (inspection_id,),
            )
        return int(cursor.rowcount)

    def acknowledge_integrity_flag(
        self, flag_id: int, *, reviewer: str, reason: str
    ) -> None:
        with self._conn:
            self._conn.execute(
                "UPDATE integrity_flags SET status = 'acknowledged', ack_by = ?,"
                " ack_reason = ? WHERE id = ?",
                (reviewer, reason, flag_id),
            )

    def all_active_clips(self) -> list[dict[str, Any]]:
        """Every active clip of every inspection (used by the integrity checks)."""
        rows = self._conn.execute(
            "SELECT * FROM clips WHERE active = 1 ORDER BY inspection_id, id"
        ).fetchall()
        return [dict(row) for row in rows]

    def all_frames(self) -> list[dict[str, Any]]:
        """Every frame row with its clip's inspection and component."""
        rows = self._conn.execute(
            "SELECT f.*, c.inspection_id AS inspection_id, c.component AS component"
            " FROM frames f JOIN clips c ON c.id = f.clip_id"
            " WHERE c.active = 1 ORDER BY f.frame_id"
        ).fetchall()
        return [dict(row) for row in rows]

    # --- dashboard counts ----------------------------------------------
    def counts(self, inspection_id: str) -> dict[str, int]:
        observations = self.observations(inspection_id)
        counts = {status: 0 for status in REVIEW_STATUSES}
        for observation in observations:
            counts[observation["review_status"]] = counts.get(observation["review_status"], 0) + 1
        rejected = self._conn.execute(
            "SELECT COUNT(*) AS n FROM rejected_observations WHERE inspection_id = ?",
            (inspection_id,),
        ).fetchone()
        warnings = self._conn.execute(
            "SELECT COUNT(*) AS n FROM integrity_flags WHERE inspection_id = ?"
            " AND status = 'open' AND severity = 'warning'",
            (inspection_id,),
        ).fetchone()
        return {
            "observations": len(observations),
            "proposed": counts.get("proposed", 0),
            "unverified": counts.get("unverified", 0),
            "accepted": counts.get("accepted", 0),
            "edited": counts.get("edited", 0),
            "officer_added": counts.get("officer_added", 0),
            "rejected": counts.get("rejected", 0),
            "superseded": counts.get("superseded", 0),
            "flagged": int(rejected["n"]) if rejected else 0,
            "integrity_warnings": int(warnings["n"]) if warnings else 0,
        }
