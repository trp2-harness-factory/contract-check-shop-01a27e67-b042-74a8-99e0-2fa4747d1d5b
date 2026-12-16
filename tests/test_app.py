"""Product-local unit tests (kept separate from holdout checks)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app import app


def test_health_and_duplicate_approval_event() -> None:
    client = TestClient(app)
    h = client.get("/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"

    ev = {
        "request_id": "req-local-1",
        "kind": "approval.decided",
        "virtual_now": "2026-12-14T10:00:00Z",
        "payload": {"event_id": "ev-1", "approval_id": "ap-1", "approved": True},
    }
    r1 = client.post("/deliver", json=ev)
    r2 = client.post("/deliver", json={**ev, "request_id": "req-local-2"})
    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r1.json()["status"] == "handled"
    assert r2.json()["status"] == "handled"
