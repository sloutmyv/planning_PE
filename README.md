# Planning PE

Application web de planning d'équipes pour entreprises industrielles et tertiaires.

## Fonctionnalités

- Planning d'équipes postées (jour/nuit/week-end)
- Rotations cycliques configurables (3x8, 2x12, etc.)
- Gestion des conflits et contraintes (repos minimum, heures max)
- Échanges de shifts entre utilisateurs
- Validation manager
- Authentification LDAP/AD (matricule + mot de passe Windows)
- Export PDF, Excel, ICS
- Multi-sites, multi-fuseaux

## Stack technique

- **Backend** : FastAPI, SQLAlchemy 2.0 async, PostgreSQL 16, Redis 7
- **Frontend** : React 18, TypeScript, Tailwind CSS, Vite
- **Déploiement** : Docker Compose
- **Auth** : LDAP/AD + fallback local

## Démarrage rapide

```bash
# 1. Configurer
cp .env.example .env
nano .env

# 2. Lancer
docker compose up -d

# 3. Accéder
# http://localhost
```

## Structure

```
planning_pe/
├── plan.md                 # Cadrage projet
├── docs/                   # Spécifications
│   ├── spec-fonctionnelle.md
│   ├── ux-flows.md
│   ├── api.md
│   └── deployment.md
├── backend/                # FastAPI + SQLAlchemy
│   ├── app/
│   ├── alembic/
│   └── tests/
├── frontend/               # React + Vite
│   └── src/
├── deploy/                 # Config Nginx, Supervisor
└── docker-compose.yml
```

## Documentation

- [plan.md](plan.md) — Vision, stack, phases
- [docs/spec-fonctionnelle.md](docs/spec-fonctionnelle.md) — Règles métier
- [docs/ux-flows.md](docs/ux-flows.md) — Parcours utilisateurs
- [docs/api.md](docs/api.md) — Contrats d'API
- [docs/deployment.md](docs/deployment.md) — Ops, backup, monitoring

## Développement

```bash
# Backend
cd backend
pip install -e ".[dev]"
uvicorn app.main:app --reload

# Frontend
cd frontend
npm install
npm run dev

# Tests
cd backend && pytest
cd frontend && npm test
```

## Licence

Propriétaire — Enercal / Prony Energies
