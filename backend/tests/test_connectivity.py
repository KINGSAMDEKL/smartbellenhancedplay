"""Live connectivity awareness: snapshot counts + ring_bell delivery reporting."""
from __future__ import annotations
from sqlalchemy import select
from app.models.db_models import User
from app.services import notifier
from app.services.agent import _h_ring_bell_commit


def _acad(db):
    return db.scalar(select(User).where(User.username == "academic"))


def test_connection_snapshot_shape():
    snap = notifier.connection_snapshot()
    assert set(snap) >= {"bell_monitors", "displays_total", "display_classes", "notification_clients"}


def test_bell_listeners_reflect_registry():
    before = notifier.bell_listeners()
    dummy = object()
    notifier.bell_monitor_connections.append(dummy)
    try:
        assert notifier.bell_listeners() == before + 1
    finally:
        notifier.bell_monitor_connections.remove(dummy)


def test_ring_bell_reports_no_device(seeded_db):
    notifier.bell_monitor_connections.clear()
    r = _h_ring_bell_commit(seeded_db, _acad(seeded_db), {"pattern": "SINGLE"})
    assert r["success"] is True
    assert r["delivered"] is False and r["listeners"] == 0
    assert "NO bell device" in r["message"]


def test_ring_bell_reports_delivered(seeded_db):
    notifier.bell_monitor_connections.clear()
    dummy = object()
    notifier.bell_monitor_connections.append(dummy)
    try:
        r = _h_ring_bell_commit(seeded_db, _acad(seeded_db), {"pattern": "DOUBLE"})
        assert r["success"] is True
        assert r["delivered"] is True and r["listeners"] == 1
        assert "delivered to 1" in r["message"]
    finally:
        notifier.bell_monitor_connections.remove(dummy)

