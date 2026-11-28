# Guide de déploiement — MedLink

Trois services : `medical-services-backend` (API métier, port 8000), `MedLink-Project/backend` (chatbot, port 8001), `MedLink-Project/frontend` (Next.js, port 3000).

## 1. Prérequis

- Python 3.12, Node.js 20+, Docker Desktop (PostgreSQL 16 + PostGIS 3.4)
- Un fichier `.env` à la racine du backend métier, dérivé de `.env.example`

## 2. Base de données

```powershell
docker compose up -d db
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe scripts\seed_demo.py   # données de démonstration (idempotent)
```

Base de test isolée (obligatoire pour pytest) :

```powershell
docker exec medical-services-db psql -U medical -d postgres -c "CREATE DATABASE medical_services_test"
docker exec medical-services-db psql -U medical -d medical_services_test -c "CREATE EXTENSION IF NOT EXISTS postgis; CREATE EXTENSION IF NOT EXISTS btree_gist;"
```

## 3. API métier (port 8000)

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Variables d'environnement obligatoires en production (`app/core/config.py` refuse de démarrer sinon) :

| Variable | Contrainte |
|---|---|
| `DATABASE_URL` | hôte non-localhost |
| `JWT_SECRET` | ≥ 32 caractères, sans `REPLACE_WITH` |
| `MFA_ENCRYPTION_KEY` | ≥ 32 caractères, dédié |
| `CORS_ORIGINS` | pas de `*` |
| `ENVIRONMENT` | `production` |

## 4. Chatbot (port 8001)

```powershell
Set-Location "$env:USERPROFILE\Desktop\MedLink-Project\backend"
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
"GROQ_API_KEY=<clé>" | Out-File -Encoding utf8 .env
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8001 --reload
```

Sans `GROQ_API_KEY`, seules les réponses d'urgence déterministes fonctionnent ; les autres renvoient `503`.

## 5. Frontend (port 3000)

```powershell
Set-Location "$env:USERPROFILE\Desktop\MedLink-Project\frontend"
npm install
npm run dev
```

`.env.local` :

```
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_CHATBOT_URL=http://localhost:8001
NEXT_PUBLIC_SITE_URL=http://localhost:3000
```

## 6. Vérification

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health            # {"status":"ok",...}
Invoke-RestMethod http://127.0.0.1:8001/health            # {"status":"online",...}
(Invoke-WebRequest http://localhost:3000/medecins -UseBasicParsing).StatusCode
(Invoke-WebRequest http://localhost:3000/sitemap.xml -UseBasicParsing).StatusCode
```

## 7. CI/CD

`.github/workflows/ci.yml` : compilation, création de la base de test, `alembic upgrade head`, pytest, sur un service PostGIS.

## 8. Écarts à combler avant une mise en production réelle

Le cahier des charges exige des éléments que l'environnement de développement ne fournit pas :

1. **HTTPS / TLS 1.3** — terminer TLS au niveau du reverse proxy (nginx, Caddy, ou l'équilibreur du fournisseur cloud).
2. **Chiffrement au repos** — activer le chiffrement du volume PostgreSQL et les sauvegardes chiffrées.
3. **Hébergement HDS** — déployer chez un hébergeur certifié HDS (France) : OVHcloud HDS, Scaleway HDS, AWS/Azure avec option HDS.
4. **Passage à l'échelle** — `uvicorn --workers N` derrière un reverse proxy, `pool_size` ajusté ou PgBouncer, et limitation de connexions déplacée vers Redis.
5. **Sauvegardes** — `pg_dump` quotidien + test de restauration mensuel (exigence de maintenance).
