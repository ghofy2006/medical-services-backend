# Rapport de tests — MedLink backend

Dernière exécution : 28/11/2026 · `verify.ps1` → **RESULT: OK (6/6)**

## 1. Portée

| Suite | Fichier | Objet |
|---|---|---|
| API | `tests/test_api.py` | inscription, connexion, consentement, doublons, rendez-vous |
| Limitation de débit | `tests/test_login_rate_limit.py` | blocage après 20 tentatives (429 + `Retry-After`) |
| Contrat d'erreurs | `tests/test_error_contract.py` | codes 401/403/404/409 déclarés dans OpenAPI, 401 sur échec d'authentification |
| Chatbot (ancien module) | `tests/test_chatbot_triage.py` | avertissement légal, détection d'urgence, validation du message |

Total : **25 tests**, tous verts sur `medical_services_test` (PostGIS 16).

```powershell
$env:TEST_DATABASE_URL = & .\.venv\Scripts\python.exe -c "from app.core.config import settings; from sqlalchemy.engine import make_url; print(make_url(settings.database_url).set(database='medical_services_test').render_as_string(hide_password=False))"
.\.venv\Scripts\python.exe -m pytest -q
Remove-Item Env:TEST_DATABASE_URL
```

Les tests refusent désormais de s'exécuter sans `TEST_DATABASE_URL` : SQLite ne peut pas compiler la contrainte `ExcludeConstraint` de `app/models.py` (protection anti-chevauchement des rendez-vous), et l'ancien repli silencieux produisait 13 erreurs incompréhensibles.

## 2. Vérifications statiques et système

| Contrôle | Outil | Résultat |
|---|---|---|
| Compilation byte-code | `compileall app tests migrations` | ✅ exit 0 |
| Migrations | `alembic current` | ✅ `0009_notification_attempts (head)` |
| Santé API | `GET /health` | ✅ `{"status":"ok","database":"connected"}` |
| Hygiène des secrets | `git check-ignore .env .venv` | ✅ ignorés et non suivis |
| Espaces blancs | `git diff --check` | ✅ propre |
| Dépendance à la base | `connect_timeout=5` | ✅ échec en ~6 s au lieu de >180 s |

## 3. Tests de charge

Outil : Locust (`tests/loadtest_locustfile.py`), 60 s, endpoints `GET /doctors`, `GET /pharmacies`, `GET /pharmacies/nearby`. API uvicorn monoprocessus, PostGIS via Docker, générateur sur la même machine.

| Utilisateurs | Requêtes | Erreurs | Débit | p50 | p95 | p99 |
|---|---|---|---|---|---|---|
| 200 | 5 499 | **0** | 92 req/s | 20 ms | 63 ms | 130 ms |
| 500 | 11 471 | **0** | 193 req/s | 380 ms | 890 ms | 1 100 ms |
| 1 000 | — | **échec** | — | — | — | — |

À 1 000 utilisateurs, le pool de connexions (`pool_size=20`, `max_overflow=40`) sature : `QueuePool limit ... reached, timeout 10.00`, puis erreurs 500. L'API retrouve son état normal dès la fin du test (20 connexions inactives, `/health` en 0 s).

**Conclusion :** environ 190 req/s sans erreur jusqu'à 500 utilisateurs simultanés ; le plafond au-delà n'est ni le CPU ni la base mais la taille du pool. Remèdes : augmenter `pool_size`, exécuter plusieurs workers uvicorn, ou interposer PgBouncer. Avec plusieurs workers, la limitation de connexions (`app/rate_limit.py`, en mémoire et par processus) doit migrer vers Redis.

**Réserve :** le générateur, l'API et la base partageaient le même ordinateur (15,7 Go de RAM). Le palier 1 000 utilisateurs n'est pas revendiqué.

## 4. Couverture fonctionnelle vérifiée manuellement

- Inscription avec consentement RGPD obligatoire, export des données, effacement du compte.
- Connexion JWT, MFA TOTP obligatoire pour médecins/pharmaciens.
- Recherche médecins (tarif, secteur conventionné, téléconsultation), prise de rendez-vous, annulation.
- Recherche pharmacies + proximité PostGIS + gardes.
- Journal d'audit alimenté à chaque requête.

## 5. Limites connues

- Aucun test end-to-end navigateur (le frontend n'a pas de suite de tests).
- Les notifications e-mail/SMS sont implémentées (SendGrid/Twilio) mais non testées faute de clés.
- Le chatbot LLM n'est pas testé en conditions réelles (clé Groq absente) ; seule la détection d'urgence déterministe l'est.
