"""One-shot dispatcher for due appointment email/SMS notifications.
Run periodically with Task Scheduler/cron; provider credentials are read only from environment.
"""
import base64
import json
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from app.core.config import settings
from app.db import SessionLocal
from app.models import NotificationQueue

MAX_ATTEMPTS = 5
RETRY_BASE_SECONDS = 300


def send_email(item: NotificationQueue):
    if not settings.sendgrid_api_key or not settings.sendgrid_from_email:
        raise RuntimeError("SendGrid is not configured")
    body = {"personalizations": [{"to": [{"email": item.recipient}]}],
            "from": {"email": settings.sendgrid_from_email},
            "subject": item.subject or "Medical Services notification",
            "content": [{"type": "text/plain", "value": item.body}]}
    req = urllib.request.Request("https://api.sendgrid.com/v3/mail/send", data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {settings.sendgrid_api_key}", "Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=15) as response:
        if response.status not in (200, 202):
            raise RuntimeError(f"SendGrid returned HTTP {response.status}")


def send_sms(item: NotificationQueue):
    if not all((settings.twilio_account_sid, settings.twilio_auth_token, settings.twilio_from_number)):
        raise RuntimeError("Twilio is not configured")
    url = f"https://api.twilio.com/2010-04-01/Accounts/{settings.twilio_account_sid}/Messages.json"
    data = urllib.parse.urlencode({"From": settings.twilio_from_number, "To": item.recipient, "Body": item.body}).encode()
    token = base64.b64encode(f"{settings.twilio_account_sid}:{settings.twilio_auth_token}".encode()).decode()
    req = urllib.request.Request(url, data=data, headers={"Authorization": f"Basic {token}", "Content-Type": "application/x-www-form-urlencoded"}, method="POST")
    with urllib.request.urlopen(req, timeout=15) as response:
        if response.status not in (200, 201):
            raise RuntimeError(f"Twilio returned HTTP {response.status}")


def dispatch_due(limit: int = 50, session_factory=SessionLocal):
    db = session_factory()
    sent = failed = 0
    try:
        due = db.query(NotificationQueue).filter(NotificationQueue.status == "pending",
            NotificationQueue.scheduled_at <= datetime.now(timezone.utc)).order_by(NotificationQueue.scheduled_at).limit(limit).all()
        for item in due:
            try:
                (send_email if item.channel == "email" else send_sms)(item)
                item.status = "sent"
                item.sent_at = datetime.now(timezone.utc)
                item.last_error = None
                sent += 1
            except Exception as exc:
                item.attempts = (item.attempts or 0) + 1
                item.last_error = str(exc)[:2000]
                if item.attempts >= MAX_ATTEMPTS:
                    item.status = "failed"
                else:
                    delay = RETRY_BASE_SECONDS * (2 ** (item.attempts - 1))
                    item.scheduled_at = datetime.now(timezone.utc) + timedelta(seconds=delay)
                failed += 1
        db.commit()
    finally:
        db.close()
    return {"sent": sent, "failed": failed}


if __name__ == "__main__":
    print(dispatch_due())
