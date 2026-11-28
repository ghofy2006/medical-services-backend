from datetime import datetime, timezone, time
from zoneinfo import ZoneInfo
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import and_

from app.db import get_db
from app.core.config import settings
from app.audit import log_api_access
from app.models import (User, Role, Doctor, Pharmacy, ProfessionalSchedule,
                         PrivacyConsent, AuditLog, NotificationQueue)
from app.schemas import (WeeklyScheduleReplace, PrivacyConsentIn,
                         MfaVerifyIn, AccountEraseIn)
from app.security import (get_current_user, require_roles, new_totp_secret, encrypt_totp_secret,
                          decrypt_totp_secret, verify_totp)

router = APIRouter(dependencies=[Depends(log_api_access)])


def audit(db: Session, user: User | None, action: str, resource: str, method: str = "POST", status_code: int = 200):
    db.add(AuditLog(user_id=user.id if user else None, action=action, resource=resource,
                    method=method, status_code=status_code))


def replace_schedule(db: Session, owner_field: str, owner_id: str, payload: WeeklyScheduleReplace):
    if len({d.weekday for d in payload.days}) != 7:
        raise HTTPException(422, "Provide exactly one schedule entry for each weekday (0-6)")
    db.query(ProfessionalSchedule).filter(getattr(ProfessionalSchedule, owner_field) == owner_id).delete(synchronize_session=False)
    for day in payload.days:
        db.add(ProfessionalSchedule(**{owner_field: owner_id, **day.model_dump()}))
    db.flush()


def schedule_payload(db: Session, owner_field: str, owner_id: str):
    rows = db.query(ProfessionalSchedule).filter(getattr(ProfessionalSchedule, owner_field) == owner_id).order_by(ProfessionalSchedule.weekday).all()
    return [{"weekday": r.weekday, "opens_at": r.opens_at, "closes_at": r.closes_at, "is_closed": r.is_closed} for r in rows]


def open_status(db: Session, owner_field: str, owner_id: str):
    local_now = datetime.now(ZoneInfo("Africa/Tunis"))
    day = db.query(ProfessionalSchedule).filter(
        getattr(ProfessionalSchedule, owner_field) == owner_id,
        ProfessionalSchedule.weekday == local_now.weekday()).first()
    if day is None:
        return {"is_open": None, "status": "unknown", "reason": "Weekly schedule not configured"}
    if day.is_closed:
        return {"is_open": False, "status": "closed", "weekday": local_now.weekday()}
    current = local_now.timetz().replace(tzinfo=None)
    is_open = bool(day.opens_at <= current < day.closes_at)
    return {"is_open": is_open, "status": "open" if is_open else "closed",
            "weekday": local_now.weekday(), "opens_at": day.opens_at, "closes_at": day.closes_at,
            "timezone": "Africa/Tunis"}


@router.put("/doctors/me/schedule")
def set_doctor_schedule(payload: WeeklyScheduleReplace, db: Session = Depends(get_db), user: User = Depends(require_roles("doctor"))):
    doctor = db.query(Doctor).filter(Doctor.user_id == user.id).first()
    if not doctor:
        raise HTTPException(404, "Create doctor profile first")
    replace_schedule(db, "doctor_id", doctor.id, payload)
    audit(db, user, "schedule.update", f"doctor:{doctor.id}")
    db.commit()
    return schedule_payload(db, "doctor_id", doctor.id)


@router.put("/pharmacies/me/{pharmacy_id}/schedule")
def set_pharmacy_schedule(pharmacy_id: str, payload: WeeklyScheduleReplace, db: Session = Depends(get_db), user: User = Depends(require_roles("pharmacist"))):
    pharmacy = db.get(Pharmacy, pharmacy_id)
    if not pharmacy:
        raise HTTPException(404, "Pharmacy not found")
    if pharmacy.owner_user_id != user.id:
        raise HTTPException(403, "You can only manage your own pharmacy")
    replace_schedule(db, "pharmacy_id", pharmacy.id, payload)
    audit(db, user, "schedule.update", f"pharmacy:{pharmacy.id}")
    db.commit()
    return schedule_payload(db, "pharmacy_id", pharmacy.id)


@router.get("/doctors/{doctor_id}/schedule")
def get_doctor_schedule(doctor_id: str, db: Session = Depends(get_db)):
    if not db.get(Doctor, doctor_id):
        raise HTTPException(404, "Doctor not found")
    return schedule_payload(db, "doctor_id", doctor_id)


@router.get("/pharmacies/{pharmacy_id}/schedule")
def get_pharmacy_schedule(pharmacy_id: str, db: Session = Depends(get_db)):
    if not db.get(Pharmacy, pharmacy_id):
        raise HTTPException(404, "Pharmacy not found")
    return schedule_payload(db, "pharmacy_id", pharmacy_id)


@router.get("/doctors/{doctor_id}/status")
def doctor_open_status(doctor_id: str, db: Session = Depends(get_db)):
    if not db.get(Doctor, doctor_id):
        raise HTTPException(404, "Doctor not found")
    return open_status(db, "doctor_id", doctor_id)


@router.get("/pharmacies/{pharmacy_id}/status")
def pharmacy_open_status(pharmacy_id: str, db: Session = Depends(get_db)):
    if not db.get(Pharmacy, pharmacy_id):
        raise HTTPException(404, "Pharmacy not found")
    return open_status(db, "pharmacy_id", pharmacy_id)


@router.post("/auth/mfa/setup")
def mfa_setup(payload: MfaVerifyIn | None = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if user.role not in {Role.doctor, Role.pharmacist}:
        raise HTTPException(403, "Two-factor authentication setup is for professionals")
    if user.totp_enabled:
        if not payload or not user.totp_secret_encrypted or not verify_totp(decrypt_totp_secret(user.totp_secret_encrypted), payload.otp):
            raise HTTPException(403, "Current authenticator code is required to rotate MFA")
    secret = new_totp_secret()
    user.totp_secret_encrypted = encrypt_totp_secret(secret)
    user.totp_enabled = False
    audit(db, user, "mfa.setup", "user")
    db.commit()
    uri = f"otpauth://totp/{quote('MedicalServices:' + user.email)}?secret={secret}&issuer=MedicalServices&algorithm=SHA1&digits=6&period=30"
    return {"secret": secret, "otpauth_uri": uri, "message": "Add this account to an authenticator app, then verify the first code at /auth/mfa/enable. Store the secret securely."}


@router.post("/auth/mfa/enable")
def mfa_enable(payload: MfaVerifyIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if user.role not in {Role.doctor, Role.pharmacist} or not user.totp_secret_encrypted:
        raise HTTPException(400, "Start MFA setup first")
    if not verify_totp(decrypt_totp_secret(user.totp_secret_encrypted), payload.otp):
        raise HTTPException(400, "Invalid authenticator code")
    user.totp_enabled = True
    audit(db, user, "mfa.enabled", "user")
    db.commit()
    return {"enabled": True}


@router.get("/auth/mfa/status")
def mfa_status(user: User = Depends(get_current_user)):
    return {"enabled": bool(user.totp_enabled), "required_for_professional_actions": user.role in {Role.doctor, Role.pharmacist}}


@router.post("/privacy/consent", status_code=201)
def record_consent(payload: PrivacyConsentIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = PrivacyConsent(user_id=user.id, **payload.model_dump())
    db.add(row)
    audit(db, user, "privacy.consent", payload.consent_type)
    db.commit()
    return {"recorded": True, "consent_type": row.consent_type, "granted": row.granted, "policy_version": row.policy_version}


@router.get("/privacy/export")
def export_personal_data(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    from app.models import Appointment, Review, NotificationQueue
    consents = db.query(PrivacyConsent).filter(PrivacyConsent.user_id == user.id).all()
    appointments = db.query(Appointment).filter(Appointment.patient_id == user.id).all()
    reviews = db.query(Review).filter(Review.patient_id == user.id).all()
    notifications = db.query(NotificationQueue).filter(NotificationQueue.recipient == user.email).all()
    return {
        "user": {
            "id": user.id,
            "full_name": user.full_name,
            "email": user.email,
            "phone": user.phone,
            "role": user.role.value,
            "created_at": user.created_at,
        },
        "consents": [
            {
                "consent_type": c.consent_type,
                "granted": c.granted,
                "policy_version": c.policy_version,
                "created_at": c.created_at,
            }
            for c in consents
        ],
        "appointments": [
            {"id": a.id, "doctor_id": a.doctor_id, "starts_at": a.starts_at, "ends_at": a.ends_at, "status": a.status.value, "reason": a.reason}
            for a in appointments
        ],
        "reviews": [
            {"doctor_id": r.doctor_id, "rating": r.rating, "comment": r.comment, "status": r.status.value, "created_at": r.created_at}
            for r in reviews
        ],
        "notifications": [
            {"channel": n.channel, "recipient": n.recipient, "subject": n.subject, "body": n.body, "scheduled_at": n.scheduled_at, "status": n.status}
            for n in notifications
        ],
    }


@router.delete("/privacy/account")
def erase_account(payload: AccountEraseIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    from app.security import verify_password
    if not payload.confirm:
        raise HTTPException(400, "Set confirm=true to confirm permanent account erasure")
    if not verify_password(payload.password, user.password_hash):
        raise HTTPException(403, "Password confirmation failed")
    if user.totp_enabled and (not payload.otp or not user.totp_secret_encrypted or not verify_totp(decrypt_totp_secret(user.totp_secret_encrypted), payload.otp)):
        raise HTTPException(403, "A valid authenticator code is required for account erasure")
    audit(db, user, "privacy.account_erasure", "user", method="DELETE")
    from sqlalchemy import or_
    from app.models import NotificationQueue
    db.query(NotificationQueue).filter(or_(NotificationQueue.user_id == user.id, NotificationQueue.recipient == user.email)).delete(synchronize_session=False)
    db.flush()
    db.delete(user)
    db.commit()
    return {"erased": True, "message": "Account and linked personal records were deleted according to configured database cascades."}


@router.get("/admin/audit-logs")
def get_audit_logs(limit: int = Query(default=100, ge=1, le=500), db: Session = Depends(get_db), _: User = Depends(require_roles("admin"))):
    return db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit).all()


@router.get("/admin/notifications")
def list_notifications(limit: int = Query(default=100, ge=1, le=500), db: Session = Depends(get_db), _: User = Depends(require_roles("admin"))):
    return db.query(NotificationQueue).order_by(NotificationQueue.scheduled_at.desc()).limit(limit).all()


@router.patch("/admin/notifications/{notification_id}/retry")
def retry_notification(notification_id: str, db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))):
    item = db.get(NotificationQueue, notification_id)
    if not item:
        raise HTTPException(404, "Notification not found")
    if item.status == "sent":
        raise HTTPException(409, "A sent notification cannot be retried")
    item.status = "pending"
    item.last_error = None
    item.scheduled_at = datetime.now(timezone.utc)
    audit(db, user, "notification.retry", f"notification:{item.id}")
    db.commit()
    return {"queued": True, "id": item.id}
