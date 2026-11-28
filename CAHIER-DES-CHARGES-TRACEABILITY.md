# Cahier des Charges — Backend Traceability

This document distinguishes implemented backend functionality from frontend, external-service, medical-governance, legal and deployment responsibilities.

The chatbot conversation engine is owned by another team member and is outside this repository. Only the directory lookup APIs explicitly listed below remain available for integration.

| Requirement | Backend status | Remaining work / boundary |
|---|---|---|
| Patient, doctor, pharmacist and admin roles | Backend authentication and role-based access are implemented | End-to-end role workflows must be verified with the frontend |
| Doctor profile: name, specialty, address, diplomas, languages, fee and photo | Profile fields and API support are implemented | Photo storage/upload provider is not specified |
| Pharmacy profile: name, address, phone, hours, itinerary and photo | Profile fields and API support are implemented | Photo storage/upload provider is not specified |
| Pharmacy duty schedules by region and date | Duty calendar API and database support are implemented | Authorized users must maintain operational duty data |
| Professional profile and schedule management | Backend management and weekly schedule APIs are implemented | Frontend management interface remains |
| Doctor search and filters | Search and supported filters are implemented | Frontend search/filter interface remains |
| Pharmacy search, services, opening status and nearby search | Backend filters and PostGIS nearby endpoint are implemented | Map UI, geolocation permission and map provider remain frontend/integration work |
| Appointment booking | Availability slots and booking/cancellation APIs are implemented; overlapping active bookings are blocked by the database | Frontend booking UX and acceptance testing remain |
| Patient ratings/comments and moderation | Review submission and admin moderation are implemented | Moderation policy and operational moderation remain |
| Open/Closed status and weekly schedules | Weekly schedule and status APIs are implemented | Frontend calendar/status presentation remains |
| Email/SMS notifications | Queue and SendGrid/Twilio dispatch worker are implemented | Provider credentials and scheduled worker execution must be configured |
| Chatbot symptom dialogue and specialist orientation | Not implemented in this repository; assigned to the separate Chatbot Backend | Teammate must provide the service and API contract; clinical content requires medical committee approval |
| Chatbot decision tree and medical response generation | Not implemented in this repository | Separate chatbot service implementation and validation |
| Chatbot disclaimer and emergency/SAMU behavior | Not implemented in this repository | Separate chatbot service must use committee/legal-approved wording and validated emergency guidance; no clinical rules or phone numbers are invented here |
| Chatbot conversation history and consent | Not implemented in this repository | Separate chatbot service must implement consent, retention and deletion in coordination with project privacy requirements |
| Chatbot French, Arabic and English dialogue | Not implemented in this repository | Separate chatbot service must implement and validate supported languages |
| Chatbot access to doctor/pharmacy information | Directory lookup endpoints are retained: `/chatbot/doctors`, `/chatbot/pharmacies/nearby`, `/chatbot/pharmacies/duty` | Authentication, payload contract and end-to-end service integration must be agreed and tested |
| Explicit privacy consent and right to erasure | Backend consent records, personal-data export and account erasure are implemented | Full RGPD conformity and cross-service deletion must be reviewed by the project jurist |
| JWT authentication and professional 2FA | JWT Bearer and TOTP MFA are implemented | Production key management, recovery and operational security must be configured |
| Access audit logs | Backend access/action audit support is implemented | Retention and access policy must be configured for production |
| HTTPS/TLS 1.3 and sensitive data encryption at rest | Not certified by this backend repository | Requires deployment, infrastructure and hosting configuration |
| Response time under 3 seconds, 99.5% availability, 1000 concurrent users | Not verified | Requires production-like load tests, monitoring and availability evidence |
| WCAG 2.1 AA, responsive UI, SEO and browser/mobile compatibility | Outside backend-only scope | Requires frontend implementation and accessibility/browser/device testing |
| Delivery documentation and test reports | Backend source, migrations and API documentation are included | Formal acceptance, legal, accessibility and load-test reports remain separate deliverables |

## Migration history

- `0001_initial` — original schema.
- `0002_directory_duties_reviews` — doctor diplomas/photo, pharmacy itinerary/photo/ownership, duty calendar and moderated reviews.
- `0003_appt_overlap` — PostgreSQL GiST exclusion constraint for active appointment overlap.
- `0004_cdd_features` — weekly schedules, professional MFA fields, privacy consent, audit, notification queue and historical chatbot-related tables.

## Important implementation boundaries

- The applied migration history is preserved. Existing chatbot-related tables from `0004_cdd_features` are dormant in this backend; this documentation update does not drop tables or rewrite applied migrations.
- The directory routes under `/chatbot/` are lookup endpoints only. Their path does not mean that a chatbot conversation engine exists in this repository.
- The external chatbot API contract, base URL, authentication, payload formats and deployment details are not yet supplied. No integration is claimed until those details are agreed and tested.
- The Cahier des Charges does not require an approval-before-publication workflow for all doctor/pharmacy profiles. None is added here.
- Clinical decision rules, emergency phone numbers and medical content must come from authorized project/medical sources, not assumptions.
