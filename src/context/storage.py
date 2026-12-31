"""Private sidecar for contextual snapshots. No writes to the clinical import database."""
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol

from src.contracts.context import AccessGrant, ContextSnapshot, SessionContext
from src.db import PatientIsolatedRepository


class ContextStore(Protocol):
    def append(self, grant: AccessGrant, snapshot: ContextSnapshot) -> None: ...
    def read(self, grant: AccessGrant, session: SessionContext,
             as_of: datetime) -> ContextSnapshot | None: ...


def check_import(repo: PatientIsolatedRepository, snapshot: ContextSnapshot) -> None:
    """Verify an existing M6-2 visit without inventing dates for EXOSTIM checkpoints."""
    s = snapshot.session
    patient = repo.get_patient(s.patient_id)
    if patient.provenance != s.provenance or patient.condition != snapshot.patient.condition:
        raise ValueError("Imported patient context mismatch")
    if not any(row.session_id == s.session_id and row.provenance == s.provenance
               for row in repo.get_sessions(s.patient_id)):
        raise ValueError("No matching imported session")


def _utc(t: datetime) -> str:
    if t.utcoffset() is None:
        raise ValueError("Expected timezone-aware timestamp")
    # Fixed precision and UTC keep SQLite text ordering independent of client offsets.
    return t.astimezone(timezone.utc).isoformat(timespec="microseconds")


def authorize(grant: AccessGrant, s: SessionContext, action: str) -> None:
    if (grant.expires_at <= datetime.now(timezone.utc) or action not in grant.actions
            or grant.organization_id != s.organization_id or grant.clinician_id != s.clinician_id
            or s.patient_id not in grant.patients or s.device_id not in grant.devices):
        raise PermissionError("Context access denied")


class SQLiteContextStore:
    """One trusted application owns this file. Call initialize once before first use."""
    def __init__(self, path: Path):
        self.path = path.resolve()

    def _connect(self):
        # mode=rw prevents a missing sidecar from silently becoming an empty database.
        return sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True, timeout=3)

    def initialize(self) -> None:
        try:
            self.path.touch(mode=0o600, exist_ok=False)
        except FileExistsError:
            pass
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if tables and tables != {"bindings", "snapshots"}:
                raise ValueError("Expected a dedicated context database")
            if db.execute("PRAGMA user_version").fetchone()[0] != (1 if tables else 0):
                raise ValueError("Unsupported context database version")
            db.execute("""CREATE TABLE IF NOT EXISTS bindings (
                org TEXT, sid TEXT, identity TEXT NOT NULL, PRIMARY KEY(org,sid))""")
            db.execute("""CREATE TABLE IF NOT EXISTS snapshots (
                org TEXT, sid TEXT, observed TEXT, recorded TEXT, payload TEXT NOT NULL,
                PRIMARY KEY(org,sid,observed))""")
            db.execute("PRAGMA user_version=1")

    @staticmethod
    def _binding(db, s, *, create=False):
        key = (s.organization_id, s.session_id)
        if create:
            db.execute("INSERT OR IGNORE INTO bindings VALUES (?,?,?)", (*key, s.model_dump_json()))
        row = db.execute("SELECT identity FROM bindings WHERE org=? AND sid=?", key).fetchone()
        if row and SessionContext.model_validate_json(row[0]) != s:
            raise PermissionError("Context access denied")
        return key

    def append(self, grant, snapshot):
        snapshot = ContextSnapshot.model_validate(snapshot.model_dump())
        s = snapshot.session
        authorize(grant, s, "append")
        with closing(self._connect()) as db, db:
            # Serialize first binding and insertion to prevent racing reassignments.
            db.execute("BEGIN IMMEDIATE")
            key = self._binding(db, s, create=True)
            now = datetime.now(timezone.utc)
            if snapshot.window.end > now:
                raise ValueError("Cannot record a future window")
            db.execute("INSERT INTO snapshots VALUES (?,?,?,?,?)",
                       (*key, _utc(snapshot.window.end), _utc(now), snapshot.model_dump_json()))

    def read(self, grant, session, as_of):
        authorize(grant, session, "read")
        # A future cutoff would produce a different replay as new records arrive.
        cutoff = _utc(as_of)
        if as_of > datetime.now(timezone.utc):
            raise ValueError("Cannot reconstruct a future decision")
        with closing(self._connect()) as db:
            db.execute("BEGIN")
            key = self._binding(db, session)
            # Late documentation must not influence a reconstruction of an earlier decision.
            row = db.execute("""SELECT payload FROM snapshots WHERE org=? AND sid=?
                AND observed<=? AND recorded<=? ORDER BY observed DESC LIMIT 1""",
                (*key, cutoff, cutoff)).fetchone()
        if not row:
            return None
        result = ContextSnapshot.model_validate_json(row[0])
        if result.session != session or result.window.end > as_of:
            raise ValueError("Stored context does not match request")
        return result
