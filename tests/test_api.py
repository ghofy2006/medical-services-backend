def _totp_code(secret: str) -> str:
    import base64, hashlib, hmac, struct, time
    key = base64.b32decode(secret + "=" * ((8 - len(secret) % 8) % 8))
    counter = int(time.time() // 30)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7fffffff
    return str(value % 1_000_000).zfill(6)

def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200

def test_register_login_and_me(client):
    register = client.post("/api/v1/auth/register", json={
        "full_name": "Test Patient", "email": "patient@example.com", "password": "VeryStrongPass123", "privacy_consent": True
    })
    assert register.status_code == 201, register.text
    login = client.post("/api/v1/auth/login", json={
        "email": "patient@example.com", "password": "VeryStrongPass123"
    })
    assert login.status_code == 200, login.text
    token = login.json()["access_token"]
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "patient@example.com"

def test_duplicate_registration_rejected(client):
    no_consent = client.post("/api/v1/auth/register", json={"full_name": "No Consent", "email": "no-consent@example.com", "password": "VeryStrongPass123", "privacy_consent": False})
    assert no_consent.status_code == 400
    payload = {"full_name":"Test Patient","email":"same@example.com","password":"VeryStrongPass123", "privacy_consent":True}
    assert client.post("/api/v1/auth/register", json=payload).status_code == 201
    assert client.post("/api/v1/auth/register", json=payload).status_code == 409



def test_doctor_profile_fields_and_update(client, db_session):
    from app.models import User, Role
    from app.security import hash_password
    db_session.add(User(full_name="Doctor One", email="doctor@example.com", password_hash=hash_password("VeryStrongPass123"), role=Role.doctor))
    db_session.commit()
    login = client.post("/api/v1/auth/login", json={"email":"doctor@example.com","password":"VeryStrongPass123"})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    setup = client.post("/api/v1/auth/mfa/setup", headers=headers)
    secret = setup.json()["secret"]
    enabled = client.post("/api/v1/auth/mfa/enable", headers=headers, json={"otp": _totp_code(secret)})
    assert enabled.status_code == 200, enabled.text
    assert client.post("/api/v1/auth/login", json={"email":"doctor@example.com","password":"VeryStrongPass123"}).status_code == 401
    assert client.post("/api/v1/auth/login", json={"email":"doctor@example.com","password":"VeryStrongPass123","otp":_totp_code(secret)}).status_code == 200
    created = client.post("/api/v1/doctors", headers=headers, json={"city":"Tunis","clinic_address":"Centre Tunis","consultation_fee":50,"diplomas":"MD","photo":"https://example.test/doctor.jpg"})
    assert created.status_code == 201, created.text
    assert created.json()["diplomas"] == "MD"
    updated = client.patch("/api/v1/doctors/me", headers=headers, json={"diplomas":"MD, Specialist"})
    assert updated.status_code == 200
    assert updated.json()["diplomas"] == "MD, Specialist"


def test_patient_review_requires_admin_moderation(client, db_session):
    from app.models import User, Role, Doctor
    from app.security import hash_password
    patient = User(full_name="Patient", email="reviewer@example.com", password_hash=hash_password("VeryStrongPass123"), role=Role.patient)
    doctor_user = User(full_name="Doctor", email="reviewdoctor@example.com", password_hash=hash_password("VeryStrongPass123"), role=Role.doctor)
    db_session.add_all([patient, doctor_user]); db_session.flush()
    doctor = Doctor(user_id=doctor_user.id, city="Tunis", clinic_address="Clinic", consultation_fee=40)
    db_session.add(doctor); db_session.commit(); doctor_id = doctor.id
    login = client.post("/api/v1/auth/login", json={"email":"reviewer@example.com","password":"VeryStrongPass123"})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    created = client.post("/api/v1/reviews", headers=headers, json={"doctor_id":doctor_id,"rating":5,"comment":"Excellent"})
    assert created.status_code == 201, created.text
    assert created.json()["status"] == "pending"
    assert client.get(f"/api/v1/doctors/{doctor_id}/reviews").json() == []


def test_admin_creates_doctor_profile_for_target_doctor_account(client, db_session):
    from app.models import User, Role
    from app.security import hash_password

    admin = User(full_name="Admin", email="admin-create@example.com", password_hash=hash_password("VeryStrongPass123"), role=Role.admin)
    doctor_user = User(full_name="Target Doctor", email="target-doctor@example.com", password_hash=hash_password("VeryStrongPass123"), role=Role.doctor)
    db_session.add_all([admin, doctor_user])
    db_session.commit()

    login = client.post("/api/v1/auth/login", json={"email": admin.email, "password": "VeryStrongPass123"})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    response = client.post("/api/v1/doctors", headers=headers, json={
        "user_id": doctor_user.id, "city": "Tunis", "clinic_address": "Clinic", "consultation_fee": 60
    })
    assert response.status_code == 201, response.text
    assert response.json()["user_id"] == doctor_user.id


def test_overlapping_active_appointments_are_rejected(client, db_session):
    from datetime import datetime, timezone
    from app.models import User, Role, Doctor, DoctorAvailability
    from app.security import hash_password

    patient = User(full_name="Booking Patient", email="booking-patient@example.com", password_hash=hash_password("VeryStrongPass123"), role=Role.patient)
    doctor_user = User(full_name="Booking Doctor", email="booking-doctor@example.com", password_hash=hash_password("VeryStrongPass123"), role=Role.doctor)
    db_session.add_all([patient, doctor_user])
    db_session.flush()
    doctor = Doctor(user_id=doctor_user.id, city="Tunis", clinic_address="Clinic", consultation_fee=50)
    db_session.add(doctor)
    db_session.flush()

    start1 = datetime(2030, 1, 1, 10, 0, tzinfo=timezone.utc)
    end1 = datetime(2030, 1, 1, 11, 0, tzinfo=timezone.utc)
    start2 = datetime(2030, 1, 1, 10, 30, tzinfo=timezone.utc)
    end2 = datetime(2030, 1, 1, 11, 30, tzinfo=timezone.utc)
    db_session.add_all([
        DoctorAvailability(doctor_id=doctor.id, starts_at=start1, ends_at=end1, is_available=True),
        DoctorAvailability(doctor_id=doctor.id, starts_at=start2, ends_at=end2, is_available=True),
    ])
    db_session.commit()

    login = client.post("/api/v1/auth/login", json={"email": patient.email, "password": "VeryStrongPass123"})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    first = client.post("/api/v1/appointments", headers=headers, json={
        "doctor_id": doctor.id, "starts_at": start1.isoformat(), "ends_at": end1.isoformat()
    })
    assert first.status_code == 201, first.text
    from app.models import NotificationQueue
    assert db_session.query(NotificationQueue).count() == 3
    slots = client.get(f"/api/v1/doctors/{doctor.id}/slots", params={
        "date_from": "2030-01-01T00:00:00+00:00", "date_to": "2030-01-02T00:00:00+00:00"
    })
    assert slots.status_code == 200, slots.text
    assert slots.json() == []
    second = client.post("/api/v1/appointments", headers=headers, json={
        "doctor_id": doctor.id, "starts_at": start2.isoformat(), "ends_at": end2.isoformat()
    })
    assert second.status_code == 409, second.text


def test_openapi_uses_http_bearer_for_json_login(client):
    schema = client.get("/openapi.json").json()
    schemes = schema["components"]["securitySchemes"]
    assert any(value.get("type") == "http" and value.get("scheme") == "bearer" for value in schemes.values())


def test_database_constraint_rejects_overlapping_active_appointments(db_session):
    from datetime import datetime, timezone, timedelta
    from sqlalchemy.exc import IntegrityError
    from app.models import User, Role, Doctor, Appointment, AppointmentStatus

    patient = User(full_name="Constraint Patient", email="constraint-patient@example.com", password_hash="unused", role=Role.patient)
    doctor_user = User(full_name="Constraint Doctor", email="constraint-doctor@example.com", password_hash="unused", role=Role.doctor)
    db_session.add_all([patient, doctor_user])
    db_session.flush()
    doctor = Doctor(user_id=doctor_user.id, city="Tunis", clinic_address="Clinic", consultation_fee=50)
    db_session.add(doctor)
    db_session.flush()
    start = datetime(2031, 1, 1, 10, 0, tzinfo=timezone.utc)
    db_session.add(Appointment(patient_id=patient.id, doctor_id=doctor.id, starts_at=start, ends_at=start + timedelta(hours=1), status=AppointmentStatus.booked))
    db_session.commit()

    db_session.add(Appointment(patient_id=patient.id, doctor_id=doctor.id, starts_at=start + timedelta(minutes=30), ends_at=start + timedelta(hours=1, minutes=30), status=AppointmentStatus.booked))
    try:
        db_session.commit()
        assert False, "The PostgreSQL exclusion constraint should reject overlapping appointments"
    except IntegrityError:
        db_session.rollback()


def test_pharmacy_search_prefers_current_duty_calendar_over_legacy_flag(client, db_session):
    from datetime import datetime, timezone, timedelta
    from app.models import User, Role, Pharmacy, PharmacyDuty
    from app.security import hash_password

    pharmacist = User(full_name="Pharmacist", email="duty-owner@example.com", password_hash=hash_password("VeryStrongPass123"), role=Role.pharmacist)
    db_session.add(pharmacist)
    db_session.flush()
    now = datetime.now(timezone.utc)
    scheduled = Pharmacy(name="Scheduled Pharmacy", address="Address 1", city="Tunis", owner_user_id=pharmacist.id, is_on_duty=False)
    stale_legacy = Pharmacy(name="Legacy Pharmacy", address="Address 2", city="Tunis", owner_user_id=pharmacist.id, is_on_duty=True)
    db_session.add_all([scheduled, stale_legacy])
    db_session.flush()
    db_session.add(PharmacyDuty(pharmacy_id=scheduled.id, region="Tunis", duty_date=now.replace(hour=0, minute=0, second=0, microsecond=0), starts_at=now - timedelta(minutes=10), ends_at=now + timedelta(minutes=10)))
    db_session.commit()

    response = client.get("/api/v1/pharmacies", params={"on_duty": "true"})
    assert response.status_code == 200, response.text
    names = {item["name"] for item in response.json()}
    assert "Scheduled Pharmacy" in names
    assert "Legacy Pharmacy" in names

    # Once a pharmacy has calendar entries, its dated schedule takes precedence over the stale boolean flag.
    scheduled.is_on_duty = True
    db_session.commit()
    db_session.query(PharmacyDuty).filter(PharmacyDuty.pharmacy_id == scheduled.id).update({"starts_at": now - timedelta(hours=2), "ends_at": now - timedelta(hours=1)})
    db_session.commit()
    response = client.get("/api/v1/pharmacies", params={"on_duty": "true"})
    names = {item["name"] for item in response.json()}
    assert "Scheduled Pharmacy" not in names
    assert "Legacy Pharmacy" in names


def test_doctor_weekly_schedule_and_directory_filters(client, db_session):
    from app.models import User, Role
    from app.security import hash_password

    doctor_user = User(full_name="Schedule Doctor", email="schedule-doctor@example.com",
                       password_hash=hash_password("VeryStrongPass123"), role=Role.doctor)
    db_session.add(doctor_user)
    db_session.commit()
    login = client.post("/api/v1/auth/login", json={"email": doctor_user.email, "password": "VeryStrongPass123"})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    setup = client.post("/api/v1/auth/mfa/setup", headers=headers)
    secret = setup.json()["secret"]
    assert client.post("/api/v1/auth/mfa/enable", headers=headers, json={"otp": _totp_code(secret)}).status_code == 200
    created = client.post("/api/v1/doctors", headers=headers, json={
        "city": "Tunis", "clinic_address": "Centre", "consultation_fee": 70,
        "sector": "sector_1", "teleconsultation_available": True
    })
    assert created.status_code == 201, created.text
    days = [{"weekday": i, "is_closed": i == 6,
             "opens_at": None if i == 6 else "09:00:00",
             "closes_at": None if i == 6 else "17:00:00"} for i in range(7)]
    saved = client.put("/api/v1/doctors/me/schedule", headers=headers, json={"days": days})
    assert saved.status_code == 200, saved.text
    assert len(saved.json()) == 7
    search = client.get("/api/v1/doctors", params={"sector": "sector_1", "teleconsultation": "true"})
    assert search.status_code == 200, search.text
    assert any(x["id"] == created.json()["id"] for x in search.json())


def test_privacy_consent_and_data_export(client):
    register = client.post("/api/v1/auth/register", json={
        "full_name": "Privacy Patient", "email": "privacy@example.com", "password": "VeryStrongPass123", "privacy_consent": True
    })
    assert register.status_code == 201
    login = client.post("/api/v1/auth/login", json={"email": "privacy@example.com", "password": "VeryStrongPass123"})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    consent = client.post("/api/v1/privacy/consent", headers=headers, json={
        "consent_type": "privacy_policy", "granted": True, "policy_version": "1.0"
    })
    assert consent.status_code == 201
    exported = client.get("/api/v1/privacy/export", headers=headers)
    assert exported.status_code == 200
    assert exported.json()["user"]["email"] == "privacy@example.com"


def test_pharmacy_services_weekly_hours_and_status(client, db_session):
    from app.models import User, Role
    from app.security import hash_password

    pharmacist = User(full_name="Schedule Pharmacist", email="schedule-pharmacist@example.com",
                      password_hash=hash_password("VeryStrongPass123"), role=Role.pharmacist)
    db_session.add(pharmacist)
    db_session.commit()
    login = client.post("/api/v1/auth/login", json={"email": pharmacist.email, "password": "VeryStrongPass123"})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    setup = client.post("/api/v1/auth/mfa/setup", headers=headers)
    secret = setup.json()["secret"]
    assert client.post("/api/v1/auth/mfa/enable", headers=headers, json={"otp": _totp_code(secret)}).status_code == 200
    created = client.post("/api/v1/pharmacies", headers=headers, json={
        "name": "Test Pharmacy", "address": "Main Street", "city": "Tunis", "services": "vaccination, delivery"
    })
    assert created.status_code == 201, created.text
    days = [{"weekday": i, "is_closed": i == 6,
             "opens_at": None if i == 6 else "00:00:00",
             "closes_at": None if i == 6 else "23:59:00"} for i in range(7)]
    saved = client.put(f"/api/v1/pharmacies/me/{created.json()['id']}/schedule", headers=headers, json={"days": days})
    assert saved.status_code == 200, saved.text
    status_response = client.get(f"/api/v1/pharmacies/{created.json()['id']}/status")
    assert status_response.status_code == 200
    assert status_response.json()["status"] in {"open", "closed"}
    filtered = client.get("/api/v1/pharmacies", params={"service": "vaccination"})
    assert filtered.status_code == 200
    assert any(item["id"] == created.json()["id"] for item in filtered.json())
