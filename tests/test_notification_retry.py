import os
from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import notification_worker
from app.models import NotificationQueue

engine = create_engine(os.environ["TEST_DATABASE_URL"], pool_pre_ping=True)
TestSession = sessionmaker(bind=engine, autoflush=False)


def _queue(scheduled_at, attempts=0):
    db = TestSession()
    try:
        item = NotificationQueue(channel="email", recipient="retry@example.com", subject="s", body="b",
                                 scheduled_at=scheduled_at, attempts=attempts)
        db.add(item)
        db.commit()
        return item.id
    finally:
        db.close()


def _read(item_id):
    db = TestSession()
    try:
        return db.get(NotificationQueue, item_id)
    finally:
        db.close()


def _past():
    return datetime.now(timezone.utc) - timedelta(minutes=1)


def _boom(item):
    raise RuntimeError("provider down")


def test_successful_send_marks_sent(client, monkeypatch):
    monkeypatch.setattr(notification_worker, "send_email", lambda item: None)
    item_id = _queue(_past())
    result = notification_worker.dispatch_due(session_factory=TestSession)
    assert result == {"sent": 1, "failed": 0}
    assert _read(item_id).status == "sent"


def test_failure_schedules_retry_with_backoff(client, monkeypatch):
    monkeypatch.setattr(notification_worker, "send_email", _boom)
    item_id = _queue(_past())
    before = datetime.now(timezone.utc)
    result = notification_worker.dispatch_due(session_factory=TestSession)
    assert result == {"sent": 0, "failed": 1}
    row = _read(item_id)
    assert row.status == "pending"
    assert row.attempts == 1
    assert row.last_error == "provider down"
    delay = (row.scheduled_at - before).total_seconds()
    assert 290 <= delay <= 310


def test_gives_up_after_max_attempts(client, monkeypatch):
    monkeypatch.setattr(notification_worker, "send_email", _boom)
    item_id = _queue(_past(), attempts=notification_worker.MAX_ATTEMPTS - 1)
    notification_worker.dispatch_due(session_factory=TestSession)
    row = _read(item_id)
    assert row.status == "failed"
    assert row.attempts == notification_worker.MAX_ATTEMPTS
