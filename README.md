# Medical Services Backend

FastAPI backend for the Medical Services website, built with PostgreSQL/PostGIS, SQLAlchemy, Alembic, JWT Bearer authentication, TOTP MFA and Pytest.

## Project architecture

The application is composed of three parts:

1. **Medical Services Backend (this repository):** users, authentication, doctor and pharmacy directories, schedules, appointments, reviews, privacy, audit logs and notifications.
2. **Chatbot Backend (separate team service):** owned and developed by another team member. The chatbot conversation engine, symptom dialogue, medical decision flow and conversation history are not implemented in this repository.
3. **Frontend:** consumes the Medical Services API and integrates with the chatbot service.

The intended integration is:

`Frontend -> Medical Services Backend`

`Frontend -> Chatbot Backend -> Medical Services Directory APIs`

The exact chatbot API contract, authentication method, deployment address and request/response formats must be agreed with the chatbot service owner before integration. They are intentionally not assumed here.

## Implemented backend capabilities

- Patient registration/login and JWT Bearer authentication.
- Doctor and pharmacy directories and search filters.
- Doctor profiles, diplomas, languages, consultation fees and photo references.
- Pharmacy profiles, opening hours, itinerary and photo references.
- Weekly professional schedules and Open/Closed status.
- Doctor availability slots and appointment booking/cancellation.
- Database protection against overlapping active appointments.
- Pharmacy duty calendar by region and date.
- Patient ratings/comments with admin moderation.
- Professional TOTP MFA.
- Privacy consent, personal data export and account erasure.
- API access audit logs.
- Email/SMS notification queue and dispatch worker.
- PostGIS nearby pharmacy search.

## Directory APIs available to the chatbot service

The backend retains these directory lookup endpoints:

- `GET /api/v1/chatbot/doctors`
- `GET /api/v1/chatbot/pharmacies/nearby`
- `GET /api/v1/chatbot/pharmacies/duty`

These endpoints provide directory information only. They do not implement chatbot conversations, symptom analysis, medical decision trees or chatbot conversation storage.

## Windows setup

1. Install Python 3.12+ and Docker Desktop (Linux containers).
2. Open PowerShell in this folder.
3. Run `Set-ExecutionPolicy -Scope Process Bypass` if scripts are blocked.
4. Run `.\bootstrap.ps1`.
5. Open `http://127.0.0.1:8000/docs`.

The bootstrap script creates local configuration from `.env.example`, starts PostGIS, applies migrations and runs tests against the separate `medical_services_test` database.

## Migrations

- `0001_initial`
- `0002_directory_duties_reviews`
- `0003_appt_overlap`
- `0004_cdd_features`

The applied migration history is retained. Existing chatbot-related database tables from migration `0004_cdd_features` are historical/dormant in this backend; they are not used as a local chatbot engine and are not dropped by this documentation update.

## Security and operational notes

- Keep `.env`, credentials and encryption keys out of version control.
- Use a separate test database for automated tests.
- Keep `JWT_SECRET` and `MFA_ENCRYPTION_KEY` stable and backed up securely.
- Production TLS, hosting compliance, database encryption at rest, load testing and availability certification require deployment-level work.
- Do not claim the external chatbot is integrated until its API contract and end-to-end connection have been tested.

## Local testing helpers

- `scripts/smoke_test.ps1`: registers a patient, logs in, and checks core endpoints. Run with the API on port 8000: `.\scripts\smoke_test.ps1`
- `scripts/totp_dev.py`: prints the current authenticator code for a TOTP secret, for testing MFA locally: `.\.venv\Scripts\python.exe scripts\totp_dev.py <SECRET>`
