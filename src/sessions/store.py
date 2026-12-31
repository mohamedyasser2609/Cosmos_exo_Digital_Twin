"""Append-only event and raw batch journal. Short write transactions serialize assignments."""
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
import json
import sqlite3
from uuid import uuid4

from src.ai.history import forecast_cadence
from src.contracts.context import SessionContext
from src.db import PatientNotFound
from .analysis import clinical, preliminary, window
from .contracts import Analysis, Batch, Device, synthetic


class Conflict(Exception):
    """A state change or out-of-order packet cannot safely be accepted."""


def now():
    return datetime.now(timezone.utc).isoformat()


TRANSITIONS = {"created": {"prepare":"preparing"}, "preparing":{"start":"active"},
               "active":{"pause":"paused","complete":"completed"},
               "paused":{"resume":"active","complete":"completed"}}


class Recorder:
    def __init__(self, path, devices, repo):
        path = Path(path)
        self.path, self.devices, self.repo = path, devices, repo
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if path.is_symlink() or path.resolve() == repo.db_path.resolve():
            raise ValueError("Use a separate recording file")
        if not path.exists():
            path.touch(mode=0o600, exist_ok=False)
        if path.stat().st_mode & 0o077:
            raise ValueError("Use private recording storage")
        with self.db(True) as db:
            names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if names and names - {"doctor_reports"} != {"visits","events","batches","windows"}:
                raise ValueError("Expected a dedicated session database")
            db.execute("""CREATE TABLE IF NOT EXISTS visits(
                sid TEXT PRIMARY KEY, org TEXT, actor TEXT, pid TEXT, device TEXT, open INTEGER, payload TEXT)""")
            # Reviewed drafts live in the private sidecar. Never mutate the
            # research database or attach local reports to its legacy IDs.
            db.execute("""CREATE TABLE IF NOT EXISTS doctor_reports(
                report_id TEXT PRIMARY KEY, org TEXT, actor TEXT, pid TEXT, sid TEXT,
                created_at TEXT, draft TEXT, clinician_status TEXT, reviewed_at TEXT,
                clinician_notes TEXT, amendment TEXT)""")
            for key in ("pid","device"):
                db.execute(f"CREATE UNIQUE INDEX IF NOT EXISTS busy_{key} ON visits(org,{key}) WHERE open=1")
            for table in ("events","batches","windows"):
                db.execute(f"""CREATE TABLE IF NOT EXISTS {table}(
                    sid TEXT, n INTEGER, payload TEXT, PRIMARY KEY(sid,n))""")

    @contextmanager
    def db(self, write=False):
        with closing(sqlite3.connect(self.path, timeout=3)) as db, db:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db

    def create(self, grant, pid, spec):
        d = self.devices.get(spec.device_id)
        if not grant.actor[0].isalnum():
            raise Conflict("Recording actor must start with a letter or digit")
        if not d or d.device_id not in grant.devices or pid not in grant.patients:
            raise PatientNotFound()
        if self.repo.get_patient(pid).provenance != "simulated":
            raise Conflict("Bench sources require a simulated patient")
        if spec.exercise not in d.exercises():
            raise Conflict("Unsupported exercise")
        sid = "LIVE_" + uuid4().hex
        binding = SessionContext(organization_id=grant.organization_id, clinician_id=grant.actor,
            patient_id=pid, session_id=sid, device_id=d.device_id, provenance="simulated")
        deltas, alerts = clinical(self.repo, pid)
        m = dict(**binding.model_dump(), device=d.model_dump(mode="json"), state="created",
                 created=now(), started=None, next_seq=0, elapsed_ms=0, missing=0, gaps=0,
                 frames=0, pending=0, events=0, windows=0, warnings=[], alerts=alerts,
                 exercise_summary={}, initial_selection=spec.model_dump(include={"exercise","requested_pct"}),
                 reported_event=False, prior_assessment_deltas=deltas, **spec.model_dump(exclude={"device_id"}))
        with self.db(True) as db:
            try:
                db.execute("INSERT INTO visits VALUES (?,?,?,?,?,1,?)",
                           (sid, grant.organization_id, grant.actor, pid, d.device_id, json.dumps(m)))
            except sqlite3.IntegrityError:
                raise Conflict("Patient or device already assigned") from None
        return m

    def sessions(self, grant, pid):
        if pid not in grant.patients:
            raise PatientNotFound()
        with self.db() as db:
            return [sid for sid, device in db.execute(
                """SELECT sid,device FROM visits WHERE org=? AND actor=? AND pid=?
                   ORDER BY open DESC,rowid DESC LIMIT 100""",
                (grant.organization_id, grant.actor, pid)) if device in grant.devices]

    def load(self, db, grant, pid, sid):
        row = db.execute("SELECT device,payload FROM visits WHERE sid=? AND org=? AND actor=? AND pid=?",
                         (sid, grant.organization_id, grant.actor, pid)).fetchone()
        if not row or row[0] not in grant.devices or pid not in grant.patients:
            raise PatientNotFound()
        return json.loads(row[1])

    def save(self, db, m):
        db.execute("UPDATE visits SET open=?, payload=? WHERE sid=?",
                   (int(m["state"] in TRANSITIONS), json.dumps(m), m["session_id"]))

    def page(self, grant, pid, sid, kind, offset, limit):
        if kind not in ("events","batches","windows"):
            raise ValueError("Unknown journal")
        with self.db() as db:
            self.load(db, grant, pid, sid)
            return [json.loads(r[0]) for r in db.execute(
                f"SELECT payload FROM {kind} WHERE sid=? AND n>=? ORDER BY n LIMIT ?", (sid, offset, limit))]

    @staticmethod
    def rows(db, m, start):
        # Sequence cursors bound reads even for a 90,000-frame visit.
        records = db.execute("SELECT payload FROM batches WHERE sid=? AND n>=? ORDER BY n",
                             (m["session_id"], start))
        return [row for (raw,) in records for row in Batch.model_validate_json(raw).rows(m["device"]["hz"])]

    def summarize(self, db, m):
        rows = self.rows(db, m, m["pending"])
        for row in rows:
            row["patient_id"] = m["patient_id"]
        return window(rows, m["exercise"], m["requested_pct"], m["device"]["hz"]) if rows else None

    def flush(self, db, m):
        w = self.summarize(db, m)
        if w:
            db.execute("INSERT INTO windows VALUES (?,?,?)", (m["session_id"], m["windows"], json.dumps(w)))
            # Keep a compact whole-session summary even after older windows
            # disappear from the dashboard preview. Never mix exercises.
            summary = m["exercise_summary"].setdefault(w["exercise"], {
                "frames": 0, "windows": 0, "assistance_observations": 0,
                "assistance_sum": 0., "peak_current_a": None, "peak_temperature_c": None,
                "first_cadence": None, "latest_cadence": None,
                "initial_requested_pct": w["requested_pct"], "conditions_changed": False,
                "first_delivered_pct": None, "latest_delivered_pct": None})
            summary["frames"] += w["sample_count"]
            summary["windows"] += 1
            for signal, name in (("motor_current_a","peak_current_a"), ("motor_temp_c","peak_temperature_c")):
                if signal in w["signals"]:
                    peak = w["signals"][signal]["max"]
                    summary[name] = peak if summary[name] is None else max(peak,summary[name])
            delivery = w["signals"].get("delivered_pct")
            if delivery:
                summary["assistance_sum"] += delivery["mean"] * delivery["count"]
                summary["assistance_observations"] += delivery["count"]
            mean = delivery["mean"] if delivery and delivery["count"] == w["sample_count"] else None
            if summary["windows"] == 1:
                summary["first_delivered_pct"] = mean
            summary["latest_delivered_pct"] = mean
            if (mean is None or summary["first_delivered_pct"] is None
                    or summary["initial_requested_pct"] != w["requested_pct"]
                    or abs(mean-summary["first_delivered_pct"]) > 1e-6):
                summary["conditions_changed"] = True
            cadence = (w["gait"] or {}).get("cadence_steps_min")
            if cadence is not None:
                if summary["first_cadence"] is None:
                    summary["first_cadence"] = cadence
                summary["latest_cadence"] = cadence
            m["windows"] += 1
            m["pending"] = m["next_seq"]
            m["warnings"] = sorted(set(m["warnings"] + w["warnings"]))
            # Retain every occurrence in the journal, first occurrence per rule in summary.
            for alert in w["alerts"]:
                if not any(a["id"] == alert["id"] for a in m["alerts"]):
                    m["alerts"].append(alert)

    def event(self, grant, pid, sid, event):
        with self.db(True) as db:
            m = self.load(db, grant, pid, sid)
            state, action = m["state"], event.action
            if state not in TRANSITIONS:
                raise Conflict("Session is closed")
            if action in ("pause","change","abort","complete"):
                self.flush(db, m)
            if action == "change":
                if event.selection.exercise not in Device(**m["device"]).exercises():
                    raise Conflict("Unsupported exercise")
                m.update(event.selection.model_dump())
            elif action == "abort":
                m["state"] = "aborted"
            elif action != "observe":
                if action not in TRANSITIONS[state]:
                    raise Conflict("Invalid session transition")
                m["state"] = TRANSITIONS[state][action]
                if action == "start":
                    m["started"] = now()
            payload = dict(at=now(), next_seq=m["next_seq"], elapsed_ms=m["elapsed_ms"],
                           **event.model_dump())
            if event.observation and event.observation.adverse_event:
                m["reported_event"] = True
            if action in ("complete", "abort"):
                m["closed"] = payload["at"]
            db.execute("INSERT INTO events VALUES (?,?,?)", (sid,m["events"],json.dumps(payload)))
            m["events"] += 1
            self.save(db, m)
            return m

    def record(self, grant, pid, sid, batch=None, seconds=1, expected_seq=None):
        with self.db(True) as db:
            m = self.load(db, grant, pid, sid)
            d = Device(**m["device"])
            if expected_seq is not None and expected_seq != m["next_seq"]:
                raise Conflict("Sequence changed. Refresh before simulating again.")
            if m["state"] != "active":
                raise Conflict("Start or resume the session first")
            if (batch is None) != (d.transport == "simulator"):
                raise Conflict("Wrong acquisition adapter")
            for _ in range(seconds if batch is None else 1):
                b = batch or synthetic(d, sid, m["next_seq"], m["elapsed_ms"], m["exercise"], m["requested_pct"])
                if b.session_id != sid or b.device_id != d.device_id or set(b.angles) != set(d.joints):
                    raise Conflict("Batch does not match session device and channels")
                if b.first < m["next_seq"]:
                    old = db.execute("SELECT payload FROM batches WHERE sid=? AND n=?", (sid,b.first)).fetchone()
                    if old and Batch.model_validate_json(old[0]) == b:
                        return m  # Lost acknowledgement. The batch is already durable.
                    raise Conflict("Overlapping or out-of-order samples")
                if b.elapsed_ms < m["elapsed_ms"]-1:
                    raise Conflict("Acquisition clock moved backwards")
                if b.first > m["next_seq"] or b.elapsed_ms > m["elapsed_ms"]+1:
                    self.flush(db, m)
                    m["missing"] += b.first-m["next_seq"]
                    m["gaps"] += 1
                    m["pending"] = b.first
                db.execute("INSERT INTO batches VALUES (?,?,?)", (sid,b.first,b.model_dump_json()))
                m["next_seq"] = b.first+b.size
                m["elapsed_ms"] = b.elapsed_ms+round(1000*b.size/d.hz)
                m["frames"] += b.size
                if m["next_seq"]-m["pending"] >= 10*d.hz:
                    self.flush(db, m)
            self.save(db,m)
            return m

    @staticmethod
    def _cadence_projection(db, m):
        # Screen against the authorized anchor. Never pool different devices, sites
        # or clinicians, even if two recordings have the same local patient ID.
        records = db.execute("""SELECT payload FROM visits
            WHERE org=? AND actor=? AND pid=? AND device=?
              AND rowid <= (SELECT rowid FROM visits WHERE sid=?)
            ORDER BY rowid DESC LIMIT 100""",
            (m["organization_id"], m["clinician_id"], m["patient_id"], m["device_id"], m["session_id"]))
        history = [json.loads(row[0]) for row in records][::-1]
        # Older M6-3 recordings stored adverse-event observations only in the journal.
        for item in history:
            if "reported_event" not in item:
                item["reported_event"] = bool(db.execute(
                    """SELECT 1 FROM events WHERE sid=? AND
                       json_extract(payload,'$.observation.adverse_event') IS NOT NULL LIMIT 1""",
                    (item["session_id"],)).fetchone())
        return forecast_cadence(history)

    def analyze(self, grant, pid, sid, *, include_projection=True):
        with self.db() as db:
            m = self.load(db, grant, pid, sid)
            if "reported_event" not in m:
                # Older journals predate the event flag. Preserve the same review
                # gate for hardware status, copilot and standalone forecasts.
                m["reported_event"] = bool(db.execute(
                    """SELECT 1 FROM events WHERE sid=? AND
                       json_extract(payload,'$.observation.adverse_event') IS NOT NULL LIMIT 1""",
                    (sid,)).fetchone())
            projection = None
            if include_projection and m["state"] == "completed":
                try:
                    projection = self._cadence_projection(db, m)
                except (ImportError, ArithmeticError, ValueError):
                    # An optional projection must never interrupt the recording review.
                    from src.ai.personalized import unavailable
                    projection = unavailable(pid, "cadence_steps_min", 0, "projection_unavailable", "simulated")
            latest = self.summarize(db,m)
            windows = [json.loads(r[0]) for r in db.execute(
                "SELECT payload FROM windows WHERE sid=? ORDER BY n DESC LIMIT 49",(sid,))][::-1]
            if latest:
                windows.append(latest)
            w = windows[-1] if windows else None
            rows = self.rows(db,m,w["first"])[-100:] if w else []
        warnings = ["Simulated hardware limits. Missing safety inputs do not imply clearance.",
                    "Device-wide signals. Intake ratings describe the start of the session."]
        if any(item["conditions_changed"] for item in m["exercise_summary"].values()):
            warnings.append("Assistance changed or is unknown. Performance comparisons are limited.")
        if m["gaps"]:
            warnings.append("Recording discontinuity. Check sequence and timing gaps.")
        if m["state"] == "aborted":
            warnings.append("Aborted session.")
        limited = bool(m["gaps"] or m["warnings"] or (w and w["warnings"]) or
                       any(x["conditions_changed"] for x in m["exercise_summary"].values()))
        warnings.extend(sorted(set(m["warnings"] + (w["warnings"] if w else []))))
        alerts = {a["id"]:a for a in m["alerts"] + (w["alerts"] if w else [])}
        if not w:
            warnings.append("No frames recorded.")
        packet = preliminary(m,w,list(alerts.values()),warnings) if w else None
        return Analysis(patient_id=pid, session_id=sid, state=m["state"], provenance="simulated",
            frames=m["frames"], missing_frames=m["missing"], telemetry=rows, windows=windows,
            gait_summary=w["gait"] if w else None, preliminary=packet, session=m,
            analysis_status="unavailable" if not w else "complete" if not limited and
                m["state"]=="completed" else "partial", safety_alerts=list(alerts.values()),
            warnings=warnings, mcid_deltas=[], cadence_projection=projection)
