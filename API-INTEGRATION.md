# API integration notes

Base URL: `http://127.0.0.1:8000/api/v1` (local development). Interactive OpenAPI documentation: `/docs`.

All authenticated endpoints use `Authorization: Bearer <access_token>`. Patient registration at `POST /auth/register` requires `privacy_consent: true`; the backend records the accepted privacy-policy version.

## Directory and schedules

- `GET /doctors?q=&city=&specialty_id=&min_fee=&max_fee=&sector=sector_1&teleconsultation=true&open_now=true`
- `GET /doctors/{doctor_id}`
- `GET /doctors/{doctor_id}/slots?date_from=<ISO-8601>&date_to=<ISO-8601>`
- `GET /doctors/{doctor_id}/schedule`
- `GET /doctors/{doctor_id}/status`
- `PUT /doctors/me/schedule` (doctor; requires enabled MFA)
- `GET /pharmacies?q=&city=&on_duty=true&service=&open_now=true`
- `GET /pharmacies/nearby?lat=<lat>&lon=<lon>&radius_m=5000`
- `GET /pharmacies/{pharmacy_id}/schedule`
- `GET /pharmacies/{pharmacy_id}/status`
- `PUT /pharmacies/me/{pharmacy_id}/schedule` (owner pharmacist; requires enabled MFA)
- `GET /pharmacies/duties?region=&duty_date=<ISO-8601>`

Weekly schedule uses Monday `0` through Sunday `6`. Submit exactly seven entries. Closed days use `{"weekday": 6, "is_closed": true, "opens_at": null, "closes_at": null}`. Open days require `opens_at` and `closes_at` (`HH:MM:SS`). Status uses `Africa/Tunis`; missing schedule returns `status: unknown`.

## Professional MFA

Professional users can enroll using:

1. `POST /auth/mfa/setup`
2. Add the returned `otpauth_uri` or setup secret to an authenticator app.
3. `POST /auth/mfa/enable` with `{"otp":"123456"}`.
4. Subsequent logins must include `otp` in the JSON body of `/auth/login`.

Professional management actions are blocked until MFA is enabled. Keep `JWT_SECRET` and `MFA_ENCRYPTION_KEY` stable and backed up securely.

## Privacy

- `POST /privacy/consent` records explicit consent/revocation and policy version.
- `GET /privacy/export` exports the personal data supported by this backend.
- `DELETE /privacy/account` requires JSON `{"confirm":true,"password":"..."}` and permanently deletes the account and linked personal records through configured FK cascades.

This repository does not provide chatbot conversation storage or a chatbot-history revocation endpoint. Chatbot conversation retention, consent and deletion must be handled by the separate Chatbot Backend and coordinated with the overall project privacy requirements.

Account erasure is irreversible. Validate retention and legal exceptions with the project jurist before production use.

## Chatbot service integration boundary

The chatbot conversation engine is owned by another team member and is not implemented in this repository.

The following existing routes are directory lookup APIs retained for use by the external chatbot service:

- `GET /chatbot/doctors`
- `GET /chatbot/pharmacies/nearby`
- `GET /chatbot/pharmacies/duty`

These routes are relative to the `/api/v1` base URL.

They provide doctor/pharmacy directory and duty information only. They do not accept chat messages, create conversations, store conversation history, analyze symptoms or make medical decisions.

Before connecting the two backends, the teams must agree on:

- Chatbot service base URL and deployment environment.
- Authentication and service-to-service authorization.
- Exact request and response schemas.
- Timeout, error and retry behavior.
- Consent, retention and deletion responsibilities.
- Approved medical content, emergency wording and escalation behavior.

No chatbot URL, credentials, payload schema or clinical decision rules are invented in this document. The integration remains pending until the teammate's API contract is available and end-to-end tests pass.

## Notifications

Appointment creation queues email and SMS confirmations and reminders. Configure SendGrid/Twilio variables in `.env`, then run `powershell -ExecutionPolicy Bypass -File .\scripts\dispatch_notifications.ps1` periodically (for example via Windows Task Scheduler). `APPOINTMENT_REMINDER_HOURS` controls reminder lead time. Missing provider credentials cause queue items to be marked failed.

## Operational notes

- Apply database migrations only when a new migration is intentionally introduced and the target database needs it.
- Run tests against the isolated PostGIS test database using `TEST_DATABASE_URL`; do not point tests at the application database.
- This backend does not itself provide TLS termination, HDS hosting, database/storage encryption at rest, frontend accessibility/SEO, map rendering or production load/availability certification.
