"""Exercise the public ASGI boundary using synthetic credentials and read-only data."""
import asyncio
import logging
import sqlite3

import httpx
import pytest

from src.api.access import Grant, digest, issue, load_grants
from src.api.main import create_app
from src.db import PatientIsolatedRepository, PatientNotFound, ReadLimit
from src.ui import data_access

PID = "EXOSTIM_S01"
OTHER = "EXOSTIM_S03"
TOKEN = "only-for-local-tests"
GRANT = Grant(actor="client1", patients=frozenset([PID]), digest=digest(TOKEN), expires=4102444800)


def call(app, path, token=TOKEN, host="127.0.0.1", method="GET", **kwargs):
    async def run():
        transport = httpx.ASGITransport(app=app, client=(host, 1234))
        headers = kwargs.pop("headers", {})
        if token:
            headers["Authorization"] = "Bearer " + token
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            return await client.request(method, path, headers=headers, **kwargs)
    return asyncio.run(run())


def test_credentials_and_readiness(tmp_path, monkeypatch):
    monkeypatch.delenv("COSMOS_GRANTS_DIR", raising=False)
    locked = create_app()
    assert call(locked, "/patients").status_code == 503
    assert call(locked, "/health/live", None).status_code == 200
    assert call(locked, "/health/ready", None).status_code == 503
    path = issue(tmp_path, "local", GRANT.patients)
    monkeypatch.setenv("COSMOS_GRANTS_DIR", str(tmp_path / "grants"))
    app = create_app()
    assert call(app, "/health/ready", None).status_code == 200
    assert call(app, "/patients", path.read_text().strip()).status_code == 200
    assert call(create_app(tmp_path / "absent"), "/health/ready").status_code == 503
    assert not (tmp_path / "absent").exists()
    assert path.stat().st_mode & 0o077 == 0
    with pytest.raises(FileExistsError):
        issue(tmp_path, "local", GRANT.patients)
    (tmp_path / "grants/local.json").chmod(0o644)
    with pytest.raises(ValueError):
        load_grants()


def test_access_checks_and_audit(caplog):
    app = create_app(grants=(GRANT,))
    caplog.set_level(logging.INFO, logger="cosmos.audit")
    for path in ("/patients", "/api/v1/measurements/features", "/openapi.json"):
        for bad in (None, "bogus"):
            res = call(app, path, bad)
            assert res.status_code == 401 and res.headers["www-authenticate"] == "Bearer"
    assert call(app, "/patients", host="10.1.1.1").status_code == 403
    assert call(app, "/patients", headers={"Host": "example.com"}).status_code == 400
    expired = create_app(grants=(GRANT.model_copy(update={"expires": 1}),))
    assert call(expired, "/patients").status_code == 401
    for prefix in ("", "/api/v1"):
        assert [r["patient_id"] for r in call(app, prefix + "/patients").json()] == [PID]
        for route in ("overview", "history/interim", "sessions", "assessments"):
            ok = call(app, f"{prefix}/patients/{PID}/{route}")
            denied = call(app, f"{prefix}/patients/{OTHER}/{route}")
            assert ok.status_code == 200 and denied.status_code == 404
            assert denied.headers["cache-control"] == "no-store" and OTHER not in denied.text
            assert denied.headers["x-request-id"] in caplog.text
    assert "client1" in caplog.text
    assert not any(s in caplog.text for s in (PID, OTHER, TOKEN))


def test_pagination_and_rate():
    app = create_app(grants=(GRANT,))
    base = f"/api/v1/patients/{PID}/sessions"
    assert call(app, base + "?limit=1&offset=1").json() == call(app, base).json()[1:2]
    for query in ("limit=101", "offset=-1", "limit=1&limit=2", "patient_id=other"):
        assert call(app, base + "?" + query).status_code == 422
    app = create_app(grants=(GRANT,), requests_per_minute=1)
    assert call(app, "/patients").status_code == 200
    limited = call(app, "/api/v1/patients")
    assert limited.status_code == 429 and int(limited.headers["retry-after"]) > 0


def test_body_limits_and_disconnect():
    app = create_app(grants=(GRANT,), concurrency=1)
    path = "/api/v1/measurements/normalize"
    async def chunks():
        yield b" " * 10000
        yield b" " * 10000
    for body in (b"x" * 16500, chunks()):
        res = call(app, path, method="POST", content=body, headers={"Content-Type": "application/json"})
        assert res.status_code == 413
    assert call(app, path, method="POST", content=b"{}").status_code == 415

    async def interrupted():
        started, release = asyncio.Event(), asyncio.Event()
        async def receive():
            started.set()
            await release.wait()
            return {"type": "http.disconnect"}
        async def send(message):
            pytest.fail("No response expected after disconnect")
        scope = dict(type="http", method="GET", path="/patients", headers=[], client=("127.0.0.1", 1))
        pending = asyncio.create_task(app(scope, receive, send))
        await asyncio.wait_for(started.wait(), timeout=2)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1") as c:
            assert (await c.get("/health/live")).status_code == 503
        release.set()
        await pending
    asyncio.run(interrupted())
    assert call(app, "/patients").status_code == 200


def test_database_handles_returned_even_on_failure(monkeypatch):
    repo = PatientIsolatedRepository(row_limit=2)
    opened = []
    connect = repo._connect
    def track():
        conn = connect()
        opened.append(conn)
        return conn
    monkeypatch.setattr(repo, "_connect", track)
    for _ in range(30):
        repo.get_patient(PID)
        with pytest.raises(PatientNotFound):
            repo.get_patient("UNKNOWN")
        with pytest.raises(ReadLimit):
            repo.get_overview(PID)
    assert len(opened) == 90
    for conn in opened:
        with pytest.raises(sqlite3.ProgrammingError, match="closed"):
            conn.execute("SELECT 1")


def test_client_refuses_remote_and_missing_token(monkeypatch):
    monkeypatch.delenv("COSMOS_TOKEN_FILE", raising=False)
    with pytest.raises(ValueError, match="TOKEN_FILE"):
        data_access.list_active_sci_patients(api_url="http://127.0.0.1:8000")
    with pytest.raises(ValueError, match="local"):
        data_access.list_active_sci_patients(api_url="http://example.org")


def test_timeout_and_oversized_response(monkeypatch):
    from src.api.guard import LocalGuard
    from starlette.responses import JSONResponse

    async def large(scope, receive, send):
        await JSONResponse({"secret": "x" * (2 * 1024 * 1024)})(scope, receive, send)

    res = call(LocalGuard(large), "/large")
    assert res.status_code == 409 and "secret" not in res.text

    async def slow():
        await asyncio.sleep(0.1)
        yield b"{}"

    res = call(LocalGuard(large, body_timeout=0.01), "/slow", method="POST",
               content=slow(), headers={"Content-Type": "application/json"})
    assert res.status_code == 408


def test_credential_not_forwarded_or_logged(tmp_path, monkeypatch):
    path = issue(tmp_path, "demo", GRANT.patients)
    monkeypatch.setenv("COSMOS_TOKEN_FILE", str(path))
    def check(url, **kwargs):
        assert kwargs["headers"]["Authorization"] == "Bearer " + path.read_text().strip()
        assert not kwargs["follow_redirects"] and not kwargs["trust_env"]
        return httpx.Response(200, json=[], request=httpx.Request("GET", url))
    monkeypatch.setattr(httpx, "get", check)
    assert data_access.list_active_sci_patients(api_url="http://127.0.0.1:8000/api/v1") == []
    path.chmod(0o644)
    with pytest.raises(ValueError):
        data_access.list_active_sci_patients(api_url="http://127.0.0.1:8000")
