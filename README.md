# Planning PE

Application web de planning d'équipes pour entreprises industrielles et tertiaires.

## Fonctionnalités

- Planning d'équipes postées (jour/nuit/week-end)
- Rotations cycliques configurables via plans de roulement journaliers
- Gestion des conflits et contraintes (repos minimum, heures max)
- Échanges de shifts entre utilisateurs
- Validation manager
- Authentification LDAP/AD (matricule + mot de passe Windows)
- Export PDF, Excel, ICS, JSON (dump/restauration DB)
- Modules optionnels : transport navettes, base vie (Prony Energies)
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

# 3. Migrer
docker compose exec app alembic upgrade head

# 4. Accéder
# http://localhost
```

## Structure

```
planning_pe/
├── plan.md                 # Vision et cadrage projet
├── docs/                   # Spécifications
│   ├── spec-fonctionnelle.md
│   ├── ux-flows.md
│   ├── api.md
│   ├── deployment.md
│   └── roadmap.md          # Feuille de route agile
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
- [docs/spec-fonctionnelle.md](docs/spec-fonctionnelle.md) — Règles métier, entités
- [docs/ux-flows.md](docs/ux-flows.md) — Parcours utilisateurs, UI
- [docs/api.md](docs/api.md) — Contrats d'API
- [docs/deployment.md](docs/deployment.md) — Ops, backup, monitoring
- [docs/roadmap.md](docs/roadmap.md) — Feuille de route implémentation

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
