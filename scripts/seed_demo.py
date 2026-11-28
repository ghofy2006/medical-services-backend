"""Seed demo data so the frontend displays real API data instead of mocks.

Idempotent: rows are matched on natural keys (email for users, name+city for
pharmacies, name for specialties) before being inserted, so re-running is safe.

Run from the backend root:
    .\\.venv\\Scripts\\python.exe scripts\\seed_demo.py
"""

import sys
from datetime import datetime, time, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import func, select  # noqa: E402

from app.db import SessionLocal  # noqa: E402
from app.models import (  # noqa: E402
    Doctor,
    Pharmacy,
    PharmacyDuty,
    ProfessionalSchedule,
    Role,
    Specialty,
    User,
)
from app.security import hash_password  # noqa: E402

DEMO_PASSWORD = "DemoPass123!"

SPECIALTIES = [
    "Cardiologue",
    "Médecin généraliste",
    "Dermatologue",
    "Pédiatre",
    "Gynécologue",
    "Ophtalmologue",
]

# (full_name, email, specialty, city, address, fee, sector, tele, languages, diplomas)
DOCTORS = [
    ("Dr Sami Ben Ali", "dr.benali@medlink.tn", "Cardiologue", "Tunis",
     "12 avenue Habib Bourguiba, Tunis", 60.0, "sector_1", True,
     "Français,Arabe,Anglais", "Doctorat en médecine, CHU La Rabta"),
    ("Dr Ines Trabelsi", "dr.trabelsi@medlink.tn", "Médecin généraliste", "Tunis",
     "5 rue de Rome, Tunis", 35.0, "sector_1", True,
     "Français,Arabe", "Doctorat en médecine, Faculté de Tunis"),
    ("Dr Karim Haddad", "dr.haddad@medlink.tn", "Dermatologue", "Ariana",
     "8 rue des Jasmins, Ariana", 50.0, "sector_2", False,
     "Français,Arabe", "Doctorat en médecine, DU dermatologie"),
    ("Dr Leila Mansour", "dr.mansour@medlink.tn", "Pédiatre", "La Marsa",
     "3 avenue de la Plage, La Marsa", 45.0, "sector_1", True,
     "Français,Arabe,Italien", "Doctorat en médecine, pédiatrie"),
    ("Dr Yassine Gharbi", "dr.gharbi@medlink.tn", "Gynécologue", "Ben Arous",
     "21 rue du Marché, Ben Arous", 70.0, "non_conventionne", False,
     "Français,Arabe", "Doctorat en médecine, gynécologie-obstétrique"),
    ("Dr Amel Cherif", "dr.cherif@medlink.tn", "Ophtalmologue", "Tunis",
     "44 rue de Marseille, Tunis", 55.0, "sector_2", False,
     "Français,Arabe,Anglais", "Doctorat en médecine, ophtalmologie"),
]

# (name, city, address, phone, hours, services, on_duty, lat, lon)
PHARMACIES = [
    ("Pharmacie Centrale", "Tunis", "1 avenue Habib Bourguiba, Tunis", "+21671000001",
     "08:00-22:00", "Garde, Vaccination", True, 36.8002, 10.1858),
    ("Pharmacie El Manar", "Tunis", "15 rue El Manar, Tunis", "+21671000002",
     "08:30-23:00", "Garde, Matériel médical", True, 36.8335, 10.1507),
    ("Pharmacie de Nuit", "Tunis", "7 rue de la Liberté, Tunis", "+21671000003",
     "24h/24", "Garde, 24h/24, Livraison", True, 36.8065, 10.1815),
    ("Pharmacie du Lac", "Ariana", "22 rue du Lac, Ariana", "+21671000004",
     "09:00-20:00", "Vaccination", False, 36.8321, 10.2345),
    ("Pharmacie La Marsa", "La Marsa", "5 avenue de la Plage, La Marsa", "+21671000005",
     "08:00-21:00", "Garde, 24h/24", True, 36.8782, 10.3247),
    ("Pharmacie Ben Arous", "Ben Arous", "9 rue du Marché, Ben Arous", "+21671000006",
     "08:00-19:30", "Matériel médical", False, 36.7531, 10.2189),
]


def get_or_create_specialty(db, name):
    specialty = db.scalar(select(Specialty).where(Specialty.name == name))
    if specialty is None:
        specialty = Specialty(name=name)
        db.add(specialty)
        db.flush()
    return specialty


def main() -> None:
    db = SessionLocal()
    created = {"doctors": 0, "pharmacies": 0, "specialties": 0, "duties": 0}
    try:
        for name in SPECIALTIES:
            if db.scalar(select(Specialty).where(Specialty.name == name)) is None:
                created["specialties"] += 1
            get_or_create_specialty(db, name)

        for full_name, email, specialty_name, city, address, fee, sector, tele, languages, diplomas in DOCTORS:
            user = db.scalar(select(User).where(User.email == email))
            if user is None:
                user = User(
                    full_name=full_name,
                    email=email,
                    password_hash=hash_password(DEMO_PASSWORD),
                    role=Role.doctor,
                    is_active=True,
                )
                db.add(user)
                db.flush()

            doctor = db.scalar(select(Doctor).where(Doctor.user_id == user.id))
            if doctor is None:
                doctor = Doctor(
                    user_id=user.id,
                    specialty_id=get_or_create_specialty(db, specialty_name).id,
                    city=city,
                    clinic_address=address,
                    consultation_fee=fee,
                    sector=sector,
                    teleconsultation_available=tele,
                    languages=languages,
                    diplomas=diplomas,
                    verified=True,
                )
                db.add(doctor)
                db.flush()
                created["doctors"] += 1
                # Weekday schedule: Monday-Friday 08:30-17:00, weekend closed.
                for weekday in range(7):
                    db.add(
                        ProfessionalSchedule(
                            doctor_id=doctor.id,
                            weekday=weekday,
                            opens_at=None if weekday >= 5 else time(8, 30),
                            closes_at=None if weekday >= 5 else time(17, 0),
                            is_closed=weekday >= 5,
                        )
                    )

        today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        for name, city, address, phone, hours, services, on_duty, lat, lon in PHARMACIES:
            pharmacy = db.scalar(
                select(Pharmacy).where(Pharmacy.name == name, Pharmacy.city == city)
            )
            if pharmacy is None:
                pharmacy = Pharmacy(
                    name=name,
                    address=address,
                    city=city,
                    phone=phone,
                    opening_hours=hours,
                    services=services,
                    is_on_duty=on_duty,
                    latitude=lat,
                    longitude=lon,
                )
                db.add(pharmacy)
                db.flush()
                pharmacy.location = func.ST_SetSRID(func.ST_MakePoint(lon, lat), 4326)
                created["pharmacies"] += 1

                for weekday in range(7):
                    db.add(
                        ProfessionalSchedule(
                            pharmacy_id=pharmacy.id,
                            weekday=weekday,
                            opens_at=time(8, 0),
                            closes_at=time(22, 0),
                            is_closed=False,
                        )
                    )

            if on_duty:
                existing = db.scalar(
                    select(PharmacyDuty).where(
                        PharmacyDuty.pharmacy_id == pharmacy.id,
                        PharmacyDuty.region == city,
                        PharmacyDuty.duty_date == today,
                    )
                )
                if existing is None:
                    db.add(
                        PharmacyDuty(
                            pharmacy_id=pharmacy.id,
                            region=city,
                            duty_date=today,
                            starts_at=today,
                            ends_at=today + timedelta(days=1),
                        )
                    )
                    created["duties"] += 1

        db.commit()
        print("Seed complete:", created)
        print(f"Demo doctors sign in with password: {DEMO_PASSWORD}")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
