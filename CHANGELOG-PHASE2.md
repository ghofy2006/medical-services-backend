# Backend update — pre-final package

This package builds on the verified Phase 1 source and adds:

- Migration `0004_cdd_features` (additive; preserves existing records).
- Doctor directory fields and filters for sector/convention status and teleconsultation.
- Pharmacy services field/filter and structured weekly opening schedules for doctors and pharmacies.
- Current Open/Closed status endpoints using the `Africa/Tunis` timezone; unknown schedule data is reported as unknown.
- Available-slot search now excludes slots overlapping active bookings.
- Professional TOTP MFA with encrypted secrets, required for doctor/pharmacist management actions and subsequent logins.
- Explicit privacy consent history, data export, password-confirmed account erasure, chatbot-history withdrawal/deletion.
- API access audit logging and admin audit-log review.
- Multilingual consent-based chatbot conversation/history APIs and an approval-gated knowledge-base workflow.
- Email/SMS notification queue, appointment confirmations/reminders, SendGrid/Twilio worker and admin retry endpoint.
- API integration documentation, updated traceability matrix, `.env.example`, and safer Docker ignore rules.
- Four additional API tests; test suite now contains 14 tests.

## Validation performed in the package-building environment

- Python source compilation (`compileall`) succeeded.
- Migration identifiers and chain were statically checked.
- ZIP contents are checked to exclude `.env`, `.venv`, caches and local database files.

The full pytest suite and PostgreSQL migration could not be executed in this package-building environment because it does not have the project's `geoalchemy2`, `psycopg` and `pwdlib` dependencies or the project's PostGIS database. Run the provided Windows verification commands after applying the ZIP. Do not treat this package as runtime-tested until those commands pass locally.

## Still dependent on external work/input

- Actual medical committee approval and the approved symptom decision tree/red-flag content/emergency contact details.
- Frontend, map rendering, responsive/mobile UI, WCAG 2.1 AA, SEO and Lighthouse acceptance.
- Real SendGrid/Twilio credentials and scheduled worker execution.
- TLS 1.3 termination, database/storage encryption at rest, certified HDS hosting, jurist RGPD validation.
- Load/availability tests (1000 concurrent users, <3-second response target, 99.5% availability) and 20-user acceptance.
