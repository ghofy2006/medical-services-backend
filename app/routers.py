from datetime import datetime, timezone, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, or_
from zoneinfo import ZoneInfo
from app.core.config import settings
from app.audit import log_api_access
from app.errors import ERROR_RESPONSES, LOGIN_RATE_LIMIT_RESPONSE
from app.models import ProfessionalSchedule
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload
from app.db import get_db
from app.models import User, Role, Doctor, Specialty, Pharmacy, PharmacyDuty, Review, ReviewStatus, DoctorAvailability, Appointment, AppointmentStatus, NotificationQueue, PrivacyConsent
from app.schemas import *
from app.security import hash_password, verify_password, create_access_token, get_current_user, require_roles, verify_totp, decrypt_totp_secret

from app.rate_limit import login_rate_limit

router = APIRouter(dependencies=[Depends(log_api_access)], responses=ERROR_RESPONSES)


def _effective_pharmacy_on_duty(db: Session):
    """Use the dated duty calendar when a pharmacy has one; retain the legacy flag only for pharmacies without calendar records."""
    now = datetime.now(timezone.utc)
    has_calendar = db.query(PharmacyDuty.id).filter(PharmacyDuty.pharmacy_id == Pharmacy.id).exists()
    has_active_duty = db.query(PharmacyDuty.id).filter(
        PharmacyDuty.pharmacy_id == Pharmacy.id,
        PharmacyDuty.starts_at <= now,
        PharmacyDuty.ends_at > now,
    ).exists()
    return or_(has_active_duty, and_(~has_calendar, Pharmacy.is_on_duty.is_(True)))

@router.post("/auth/register", response_model=UserOut, status_code=201)
def register(payload: RegisterIn, db: Session = Depends(get_db)):
    if not payload.privacy_consent:
        raise HTTPException(400, "Explicit privacy consent is required to register")
    if db.query(User).filter(User.email == payload.email.lower()).first():
        raise HTTPException(409, "Email already registered")
    user = User(full_name=payload.full_name, email=payload.email.lower(), password_hash=hash_password(payload.password), phone=payload.phone, role=Role.patient)
    db.add(user)
    db.flush()
    db.add(PrivacyConsent(user_id=user.id, consent_type="privacy_policy", granted=True, policy_version=settings.privacy_policy_version))
    db.commit(); db.refresh(user)
    return user

@router.post("/auth/login", response_model=TokenOut, dependencies=[Depends(login_rate_limit)], responses=LOGIN_RATE_LIMIT_RESPONSE)
def login(payload: LoginIn, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if not user or not verify_password(payload.password, user.password_hash) or not user.is_active:
        raise HTTPException(401, "Incorrect email or password")
    if user.totp_enabled:
        if not payload.otp or not user.totp_secret_encrypted or not verify_totp(decrypt_totp_secret(user.totp_secret_encrypted), payload.otp):
            raise HTTPException(401, "A valid authenticator code is required", headers={"WWW-Authenticate": "Bearer"})
    return TokenOut(access_token=create_access_token(user.id, user.role.value), mfa_required=user.role in {Role.doctor, Role.pharmacist} and not user.totp_enabled)

@router.get("/auth/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user

@router.get("/specialties")
def list_specialties(db: Session = Depends(get_db)):
    return db.query(Specialty).order_by(Specialty.name).all()

@router.post("/specialties", status_code=201)
def create_specialty(name: str, db: Session = Depends(get_db), _: User = Depends(require_roles("admin"))):
    specialty = Specialty(name=name.strip())
    db.add(specialty); db.commit(); db.refresh(specialty)
    return specialty

@router.post("/doctors", response_model=DoctorOut, status_code=201)
def create_doctor(payload: DoctorCreate, db: Session = Depends(get_db), user: User = Depends(require_roles("doctor", "admin"))):
    data = payload.model_dump(exclude={"user_id"})
    if user.role == Role.doctor:
        if payload.user_id is not None:
            raise HTTPException(403, "Doctors can only create their own profile")
        if user.doctor:
            raise HTTPException(409, "Doctor profile already exists")
        target_user = user
    else:
        if not payload.user_id:
            raise HTTPException(422, "user_id is required when an administrator creates a doctor profile")
        target_user = db.get(User, payload.user_id)
        if not target_user or target_user.role != Role.doctor:
            raise HTTPException(404, "Target doctor account not found")
        if target_user.doctor:
            raise HTTPException(409, "Doctor profile already exists for this account")
    doctor = Doctor(user_id=target_user.id, **data)
    db.add(doctor)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Doctor profile could not be created for this account")
    db.refresh(doctor)
    return doctor

@router.patch("/doctors/me", response_model=DoctorOut)
def update_my_doctor_profile(payload: DoctorUpdate, db: Session = Depends(get_db), user: User = Depends(require_roles("doctor"))):
    doctor = db.query(Doctor).filter(Doctor.user_id == user.id).first()
    if not doctor:
        raise HTTPException(404, "Create doctor profile first")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(doctor, key, value)
    db.commit(); db.refresh(doctor)
    return doctor

@router.get("/doctors", response_model=list[DoctorOut])
def search_doctors(q: str | None = None, city: str | None = None, specialty_id: str | None = None,
                  min_fee: float | None = Query(default=None, ge=0), max_fee: float | None = Query(default=None, ge=0),
                  sector: str | None = None, teleconsultation: bool | None = None, open_now: bool | None = None,
                  db: Session = Depends(get_db)):
    query = db.query(Doctor).options(joinedload(Doctor.user), joinedload(Doctor.specialty)).join(Doctor.user)
    if q: query = query.filter(or_(User.full_name.ilike(f"%{q}%"), Doctor.bio.ilike(f"%{q}%")))
    if city: query = query.filter(Doctor.city.ilike(f"%{city}%"))
    if specialty_id: query = query.filter(Doctor.specialty_id == specialty_id)
    if min_fee is not None: query = query.filter(Doctor.consultation_fee >= min_fee)
    if max_fee is not None: query = query.filter(Doctor.consultation_fee <= max_fee)
    if sector:
        if sector not in {"sector_1", "sector_2", "conventionne", "non_conventionne"}:
            raise HTTPException(422, "Invalid sector filter")
        if sector == "conventionne":
            query = query.filter(Doctor.sector.in_(["sector_1", "sector_2"]))
        else:
            query = query.filter(Doctor.sector == sector)
    if teleconsultation is not None: query = query.filter(Doctor.teleconsultation_available.is_(teleconsultation))
    if open_now is not None:
        local_now = datetime.now(ZoneInfo("Africa/Tunis"))
        schedule_exists = db.query(ProfessionalSchedule.id).filter(ProfessionalSchedule.doctor_id == Doctor.id,
            ProfessionalSchedule.weekday == local_now.weekday(), ProfessionalSchedule.is_closed.is_(False),
            ProfessionalSchedule.opens_at <= local_now.timetz().replace(tzinfo=None),
            ProfessionalSchedule.closes_at > local_now.timetz().replace(tzinfo=None)).exists()
        query = query.filter(schedule_exists if open_now else ~schedule_exists)
    return query.order_by(Doctor.verified.desc(), Doctor.consultation_fee).limit(100).all()

@router.get("/doctors/{doctor_id}", response_model=DoctorOut)
def get_doctor(doctor_id: str, db: Session = Depends(get_db)):
    doctor = db.query(Doctor).options(joinedload(Doctor.user), joinedload(Doctor.specialty)).filter(Doctor.id == doctor_id).first()
    if not doctor: raise HTTPException(404, "Doctor not found")
    return doctor

@router.post("/pharmacies", response_model=PharmacyOut, status_code=201)
def create_pharmacy(payload: PharmacyCreate, db: Session = Depends(get_db), user: User = Depends(require_roles("pharmacist", "admin"))):
    data = payload.model_dump()
    pharmacy = Pharmacy(**data, owner_user_id=user.id)
    if data.get("latitude") is not None and data.get("longitude") is not None:
        from geoalchemy2 import WKTElement
        pharmacy.location = WKTElement(f"POINT({data['longitude']} {data['latitude']})", srid=4326)
    db.add(pharmacy); db.commit(); db.refresh(pharmacy)
    return pharmacy

@router.patch("/pharmacies/me/{pharmacy_id}", response_model=PharmacyOut)
def update_my_pharmacy(pharmacy_id: str, payload: PharmacyUpdate, db: Session = Depends(get_db), user: User = Depends(require_roles("pharmacist"))):
    pharmacy = db.get(Pharmacy, pharmacy_id)
    if not pharmacy:
        raise HTTPException(404, "Pharmacy not found")
    if pharmacy.owner_user_id != user.id:
        raise HTTPException(403, "You can only update your own pharmacy")
    data = payload.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(pharmacy, key, value)
    if "latitude" in data or "longitude" in data:
        if pharmacy.latitude is not None and pharmacy.longitude is not None:
            from geoalchemy2 import WKTElement
            pharmacy.location = WKTElement(f"POINT({pharmacy.longitude} {pharmacy.latitude})", srid=4326)
        else:
            pharmacy.location = None
    db.commit(); db.refresh(pharmacy)
    return pharmacy

@router.get("/pharmacies", response_model=list[PharmacyOut])
def search_pharmacies(q: str | None = None, city: str | None = None, on_duty: bool | None = None,
                      service: str | None = None, open_now: bool | None = None, db: Session = Depends(get_db)):
    query = db.query(Pharmacy)
    if q: query = query.filter(or_(Pharmacy.name.ilike(f"%{q}%"), Pharmacy.address.ilike(f"%{q}%")))
    if city: query = query.filter(Pharmacy.city.ilike(f"%{city}%"))
    if service: query = query.filter(Pharmacy.services.ilike(f"%{service}%"))
    if open_now is not None:
        local_now = datetime.now(ZoneInfo("Africa/Tunis"))
        schedule_exists = db.query(ProfessionalSchedule.id).filter(ProfessionalSchedule.pharmacy_id == Pharmacy.id,
            ProfessionalSchedule.weekday == local_now.weekday(), ProfessionalSchedule.is_closed.is_(False),
            ProfessionalSchedule.opens_at <= local_now.timetz().replace(tzinfo=None),
            ProfessionalSchedule.closes_at > local_now.timetz().replace(tzinfo=None)).exists()
        query = query.filter(schedule_exists if open_now else ~schedule_exists)
    effective_on_duty = _effective_pharmacy_on_duty(db)
    if on_duty is True:
        query = query.filter(effective_on_duty)
    elif on_duty is False:
        query = query.filter(~effective_on_duty)
    return query.order_by(effective_on_duty.desc(), Pharmacy.name).limit(100).all()

@router.get("/pharmacies/nearby", response_model=list[PharmacyOut])
def nearby_pharmacies(lat: float = Query(ge=-90, le=90), lon: float = Query(ge=-180, le=180), radius_m: int = Query(default=5000, ge=100, le=50000), db: Session = Depends(get_db)):
    from sqlalchemy import func
    from geoalchemy2 import WKTElement
    point = WKTElement(f"POINT({lon} {lat})", srid=4326)
    return db.query(Pharmacy).filter(Pharmacy.location.is_not(None), func.ST_DWithin(Pharmacy.location, point, radius_m)).order_by(func.ST_Distance(Pharmacy.location, point)).limit(100).all()

@router.get("/pharmacies/duties")
def search_pharmacy_duties(region: str = Query(..., min_length=2), duty_date: datetime = Query(...), db: Session = Depends(get_db)):
    if duty_date.tzinfo is None:
        raise HTTPException(422, "duty_date must include timezone")
    start = duty_date.replace(hour=0, minute=0, second=0, microsecond=0)
    end = start.replace(day=start.day) + timedelta(days=1)
    rows = db.query(PharmacyDuty).options(joinedload(PharmacyDuty.pharmacy)).filter(
        PharmacyDuty.region.ilike(region), PharmacyDuty.duty_date >= start,
        PharmacyDuty.duty_date < end
    ).order_by(PharmacyDuty.starts_at).all()
    return [{"id": row.id, "region": row.region, "duty_date": row.duty_date,
             "starts_at": row.starts_at, "ends_at": row.ends_at,
             "pharmacy": PharmacyOut.model_validate(row.pharmacy).model_dump()} for row in rows]

@router.get("/pharmacies/{pharmacy_id}", response_model=PharmacyOut)
def get_pharmacy(pharmacy_id: str, db: Session = Depends(get_db)):
    item = db.get(Pharmacy, pharmacy_id)
    if not item: raise HTTPException(404, "Pharmacy not found")
    return item

@router.put("/doctors/me/availability", status_code=201)
def add_availability(payload: AvailabilityCreate, db: Session = Depends(get_db), user: User = Depends(require_roles("doctor"))):
    doctor = db.query(Doctor).filter(Doctor.user_id == user.id).first()
    if not doctor: raise HTTPException(404, "Create doctor profile first")
    if payload.starts_at.tzinfo is None or payload.ends_at.tzinfo is None: raise HTTPException(422, "Timestamps must include timezone")
    item = DoctorAvailability(doctor_id=doctor.id, **payload.model_dump())
    db.add(item); db.commit(); db.refresh(item)
    return item

@router.get("/doctors/{doctor_id}/slots")
def doctor_slots(doctor_id: str, date_from: datetime, date_to: datetime, db: Session = Depends(get_db)):
    if date_from.tzinfo is None or date_to.tzinfo is None or date_to <= date_from:
        raise HTTPException(422, "Provide valid timezone-aware date_from and date_to")
    booked_overlap = db.query(Appointment.id).filter(
        Appointment.doctor_id == DoctorAvailability.doctor_id,
        Appointment.status == AppointmentStatus.booked,
        Appointment.starts_at < DoctorAvailability.ends_at,
        Appointment.ends_at > DoctorAvailability.starts_at,
    ).exists()
    return db.query(DoctorAvailability).filter(DoctorAvailability.doctor_id == doctor_id,
        DoctorAvailability.is_available.is_(True), DoctorAvailability.starts_at >= date_from,
        DoctorAvailability.ends_at <= date_to, ~booked_overlap).order_by(DoctorAvailability.starts_at).all()

@router.post("/appointments", response_model=AppointmentOut, status_code=201)
def book_appointment(payload: AppointmentCreate, db: Session = Depends(get_db), user: User = Depends(require_roles("patient"))):
    if payload.starts_at.tzinfo is None or payload.ends_at.tzinfo is None:
        raise HTTPException(422, "Timestamps must include timezone")
    if payload.ends_at <= payload.starts_at:
        raise HTTPException(422, "ends_at must be after starts_at")
    if payload.starts_at <= datetime.now(timezone.utc):
        raise HTTPException(422, "Appointments must be booked for a future time")
    doctor = db.get(Doctor, payload.doctor_id)
    if not doctor: raise HTTPException(404, "Doctor not found")
    slot = db.query(DoctorAvailability).filter(DoctorAvailability.doctor_id == doctor.id, DoctorAvailability.is_available.is_(True), DoctorAvailability.starts_at == payload.starts_at, DoctorAvailability.ends_at == payload.ends_at).first()
    if not slot: raise HTTPException(409, "Requested time is not an available slot")
    conflict = db.query(Appointment).filter(Appointment.doctor_id == doctor.id, Appointment.status == AppointmentStatus.booked, Appointment.starts_at < payload.ends_at, Appointment.ends_at > payload.starts_at).first()
    if conflict: raise HTTPException(409, "Time slot already booked")
    item = Appointment(patient_id=user.id, **payload.model_dump())
    db.add(item)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Time slot already booked")
    db.refresh(item)
    patient = user
    doctor_user = db.query(User).join(Doctor, Doctor.user_id == User.id).filter(Doctor.id == doctor.id).first()
    notice_body = f"Your appointment is booked for {item.starts_at.isoformat()} (UTC)."
    if patient.email:
        db.add(NotificationQueue(user_id=patient.id, channel="email", recipient=patient.email, subject="Appointment confirmation", body=notice_body, scheduled_at=datetime.now(timezone.utc)))
    if patient.phone:
        db.add(NotificationQueue(user_id=patient.id, channel="sms", recipient=patient.phone, subject=None, body=notice_body, scheduled_at=datetime.now(timezone.utc)))
    if doctor_user and doctor_user.email:
        db.add(NotificationQueue(user_id=doctor_user.id, channel="email", recipient=doctor_user.email, subject="New appointment", body=f"A patient booked an appointment for {item.starts_at.isoformat()} (UTC).", scheduled_at=datetime.now(timezone.utc)))
    if doctor_user and doctor_user.phone:
        db.add(NotificationQueue(user_id=doctor_user.id, channel="sms", recipient=doctor_user.phone, subject=None, body=f"New appointment for {item.starts_at.isoformat()} (UTC).", scheduled_at=datetime.now(timezone.utc)))
    reminder_at = max(datetime.now(timezone.utc), item.starts_at - timedelta(hours=settings.appointment_reminder_hours))
    reminder_body = f"Reminder: your appointment is scheduled for {item.starts_at.isoformat()} (UTC)."
    if patient.email:
        db.add(NotificationQueue(user_id=patient.id, channel="email", recipient=patient.email, subject="Appointment reminder", body=reminder_body, scheduled_at=reminder_at))
    if patient.phone:
        db.add(NotificationQueue(user_id=patient.id, channel="sms", recipient=patient.phone, subject=None, body=reminder_body, scheduled_at=reminder_at))
    db.commit()
    return item

@router.get("/appointments/me", response_model=list[AppointmentOut])
def my_appointments(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    query = db.query(Appointment)
    if user.role == Role.patient: query = query.filter(Appointment.patient_id == user.id)
    elif user.role == Role.doctor:
        doctor = db.query(Doctor).filter(Doctor.user_id == user.id).first()
        if not doctor: return []
        query = query.filter(Appointment.doctor_id == doctor.id)
    elif user.role != Role.admin: raise HTTPException(403, "Forbidden")
    return query.order_by(Appointment.starts_at.desc()).all()

@router.patch("/appointments/{appointment_id}/cancel", response_model=AppointmentOut)
def cancel_appointment(appointment_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    item = db.get(Appointment, appointment_id)
    if not item: raise HTTPException(404, "Appointment not found")
    owns = item.patient_id == user.id
    if user.role == Role.doctor:
        doctor = db.query(Doctor).filter(Doctor.user_id == user.id).first()
        owns = bool(doctor and doctor.id == item.doctor_id)
    if not owns and user.role != Role.admin: raise HTTPException(403, "Forbidden")
    if item.status != AppointmentStatus.booked: raise HTTPException(409, "Appointment is not active")
    item.status = AppointmentStatus.cancelled
    db.commit(); db.refresh(item)
    return item

@router.get("/admin/users", response_model=list[UserOut])
def admin_users(db: Session = Depends(get_db), _: User = Depends(require_roles("admin"))):
    return db.query(User).order_by(User.created_at.desc()).limit(200).all()

@router.patch("/admin/doctors/{doctor_id}/verify", response_model=DoctorOut)
def verify_doctor(doctor_id: str, db: Session = Depends(get_db), _: User = Depends(require_roles("admin"))):
    doctor = db.get(Doctor, doctor_id)
    if not doctor: raise HTTPException(404, "Doctor not found")
    doctor.verified = True
    db.commit(); db.refresh(doctor)
    return doctor

@router.post("/pharmacies/duties", status_code=201)
def create_pharmacy_duty(payload: PharmacyDutyCreate, db: Session = Depends(get_db), user: User = Depends(require_roles("pharmacist", "admin"))):
    pharmacy = db.get(Pharmacy, payload.pharmacy_id)
    if not pharmacy:
        raise HTTPException(404, "Pharmacy not found")
    if user.role == Role.pharmacist and pharmacy.owner_user_id != user.id:
        raise HTTPException(403, "You can only manage your own pharmacy")
    if any(value.tzinfo is None for value in (payload.duty_date, payload.starts_at, payload.ends_at)):
        raise HTTPException(422, "Duty timestamps must include timezone")
    item = PharmacyDuty(**payload.model_dump())
    db.add(item); db.commit(); db.refresh(item)
    return item

@router.post("/reviews", response_model=ReviewOut, status_code=201)
def create_review(payload: ReviewCreate, db: Session = Depends(get_db), user: User = Depends(require_roles("patient"))):
    if not db.get(Doctor, payload.doctor_id):
        raise HTTPException(404, "Doctor not found")
    item = Review(patient_id=user.id, **payload.model_dump(), status=ReviewStatus.pending)
    db.add(item); db.commit(); db.refresh(item)
    return item

@router.get("/doctors/{doctor_id}/reviews", response_model=list[ReviewOut])
def doctor_reviews(doctor_id: str, db: Session = Depends(get_db)):
    if not db.get(Doctor, doctor_id):
        raise HTTPException(404, "Doctor not found")
    return db.query(Review).filter(Review.doctor_id == doctor_id, Review.status == ReviewStatus.published).order_by(Review.created_at.desc()).all()

@router.get("/admin/reviews", response_model=list[ReviewOut])
def admin_reviews(db: Session = Depends(get_db), _: User = Depends(require_roles("admin"))):
    return db.query(Review).filter(Review.status == ReviewStatus.pending).order_by(Review.created_at).all()

@router.patch("/admin/reviews/{review_id}/{decision}", response_model=ReviewOut)
def moderate_review(review_id: str, decision: str, db: Session = Depends(get_db), _: User = Depends(require_roles("admin"))):
    if decision not in {"publish", "reject"}:
        raise HTTPException(422, "decision must be publish or reject")
    item = db.get(Review, review_id)
    if not item:
        raise HTTPException(404, "Review not found")
    item.status = ReviewStatus.published if decision == "publish" else ReviewStatus.rejected
    db.commit(); db.refresh(item)
    return item

@router.get("/chatbot/doctors")
def chatbot_doctors(q: str | None = None, city: str | None = None, db: Session = Depends(get_db)):
    # Directory data only; this endpoint does not diagnose or expose patient records.
    query = db.query(Doctor).join(Doctor.user).filter(Doctor.verified.is_(True))
    if q: query = query.filter(or_(User.full_name.ilike(f"%{q}%"), Doctor.bio.ilike(f"%{q}%")))
    if city: query = query.filter(Doctor.city.ilike(f"%{city}%"))
    return [{"doctor_id": d.id, "name": d.user.full_name, "city": d.city, "specialty_id": d.specialty_id, "fee": d.consultation_fee} for d in query.limit(50).all()]

@router.get("/chatbot/pharmacies/nearby")
def chatbot_pharmacies(lat: float, lon: float, radius_m: int = 5000, db: Session = Depends(get_db)):
    return nearby_pharmacies(lat, lon, radius_m, db)

@router.get("/chatbot/pharmacies/duty")
def chatbot_duty(region: str | None = None, duty_date: datetime | None = None, city: str | None = None, db: Session = Depends(get_db)):
    if region and duty_date:
        if duty_date.tzinfo is None:
            raise HTTPException(422, "duty_date must include timezone")
        start = duty_date.replace(hour=0, minute=0, second=0, microsecond=0)
        end = start + timedelta(days=1)
        rows = db.query(PharmacyDuty).options(joinedload(PharmacyDuty.pharmacy)).filter(
            PharmacyDuty.region.ilike(region), PharmacyDuty.duty_date >= start,
            PharmacyDuty.duty_date < end).all()
        return [{"name": r.pharmacy.name, "address": r.pharmacy.address, "city": r.pharmacy.city,
                 "phone": r.pharmacy.phone, "region": r.region, "starts_at": r.starts_at,
                 "ends_at": r.ends_at} for r in rows]
    query = db.query(Pharmacy).filter(_effective_pharmacy_on_duty(db))
    if city: query = query.filter(Pharmacy.city.ilike(f"%{city}%"))
    return [{"name": p.name, "address": p.address, "city": p.city, "phone": p.phone} for p in query.limit(100).all()]
