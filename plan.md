# Planning PE — Plan de développement

## 1. Vision

Application web de planning d'équipes pour entreprises industrielles et tertiaires. Outil de management opérationnel : projection sur plusieurs mois/années avec plans de roulement définis en amont, puis modification en temps réel pour coller à la réalité terrain. Réutilisable et modulable. Modules optionnels transport et base vie pour Prony Energies.

## 2. Objectifs techniques

| Critère | Cible |
|---------|-------|
| Déploiement | Docker Compose, image unique |
| Performance | < 200ms p95 sur les vues planning |
| Concurrence | < 500 utilisateurs simultanés |
| DB concurrente | Transactions ACID, pas de corruption sous charge |
| UI | Moderne, responsive, accessible (WCAG AA) |
| Environnement | Test + Prod (validation avant push prod) |

## 3. Stack technique retenue

### Backend
- **Framework** : FastAPI (Python 3.12+) — rapide, async natif, OpenAPI auto-généré
- **ORM** : SQLAlchemy 2.0 avec async — transactions robustes, pool de connexions
- **Base de données** : PostgreSQL 16 — MVCC, row-level locking, pas de corruption concurrente
- **Cache** : Redis 7 — sessions, cache planning, files d'attente
- **Migrations** : Alembic — versioning DB structuré

### Frontend
- **Framework** : React 18 + TypeScript
- **Build** : Vite — rapide, HMR
- **UI** : Tailwind CSS + shadcn/ui — beau par défaut, accessible
- **Calendrier** : Custom (Grid CSS + demi-journées 07:00-19:00 / 19:00-07:00)
- **State** : TanStack Query (React Query) — cache optimiste, sync auto

### Infrastructure
- **Container** : Docker multi-stage (Python + Node build, runtime slim)
- **Reverse proxy** : Nginx intégré au container
- **WSGI** : Uvicorn workers + Gunicorn
- **Auth** : LDAP/AD via `ldap3` (matricule + mot de passe Windows)

### Pourquoi ces choix
- **FastAPI async** : 500 users parallèles = I/O bound, async gère mieux que sync
- **PostgreSQL MVCC** : écritures concurrentes sans verrou global, isolation snapshot
- **React + Tailwind** : écosystème mature, composants accessibles, design moderne
- **LDAP** : standard entreprise, matricule Windows natif

## 4. Architecture

```
┌─────────────────────────────────────────┐
│  Nginx (reverse proxy + static)         │
├─────────────────────────────────────────┤
│  FastAPI (Uvicorn workers)              │
│  ├── /api/v1/planning                   │
│  ├── /api/v1/transport                  │
│  ├── /api/v1/base-vie                   │
│  ├── /api/v1/users                      │
│  ├── /api/v1/auth                       │
│  └── /api/v1/export                     │
├─────────────────────────────────────────┤
│  Redis (cache + sessions)               │
├─────────────────────────────────────────┤
│  PostgreSQL (données persistantes)      │
└─────────────────────────────────────────┘
```

## 5. Modèle de données (high-level)

### Hiérarchie organisationnelle

```
Site
└── Département
    └── Équipe
        └── Poste
            └── Agent (affecté sur période)
```

### Entités principales

| Entité | Description |
|--------|-------------|
| `User` | Matricule, nom, prénom, email, statut (encadrant/maitrise/executant), type (enercal/externe), manager, cadre, accès planning, date départ, photo, téléphone, n° chambre, arrêt navette |
| `Departement` | Département (Encadrement, Exploitation, Maintenance, Support), couleur, date clôture |
| `Team` | Équipe, département, description, couleur, date clôture, manager |
| `Poste` | Poste, description, couleur, date clôture |
| `ShiftType` | Type d'horaire (25 types : JT, JTC, AS_SITE, AS_DOM, CP, RC, etc.) |
| `PlanRoulementJournalier` | Plan journalier (nom, description, type horaire, heures début/fin) |
| `PlanRoulement` | Cycle de roulement (nom, type journee/quart, temps pause, durée semaines, séquence) |
| `Assignment` | Affectation user/shift/date/demi-journée, statut (planifié/confirmé/absent) |
| `Site` | Site géographique, fuseau horaire |
| `RCCounter` | Compteur RC par user (heures accumulées, jours transformés, solde CP) |
| `ArretNavette` | Arrêt de navette (nom, adresse) |
| `Trajet` | Trajet navette (nom, direction, arrêts ordonnés) |
| `Transport` | Transport planifié (user, date, type aller/retour, arrêt, trajet, heure) |
| `Chambre` | Chambre base vie (nom) |
| `MiseABlanc` | Mise à blanc chambre (date, statut) |
| `JourFerie` | Jour férié (nom, date) |

### Affectations périodiques

| Relation | Description |
|----------|-------------|
| Agent → Poste + Équipe | Affectation agent à un poste dans une équipe sur période |
| PlanRoulement → Poste + Équipe | Affectation plan roulement à un poste dans une équipe sur période |
| Agent → ArrêtNavette | Affectation agent à un arrêt sur période |
| Agent → Chambre | Affectation agent à une chambre sur période |

## 6. Fonctionnalités prioritaires

### Phase 1 — MVP (Semaines 1-4)
- [ ] Auth LDAP (matricule + mdp Windows)
- [ ] CRUD Agents, Types horaire, Plans roulement journalier, Plans roulement, Départements, Équipes, Postes
- [ ] Affectations périodiques (agent→poste+équipe, plan→poste+équipe)
- [ ] Génération planning auto (application plans roulement)
- [ ] Calendrier département (vue multi-équipes, 1 mois par défaut, demi-journées)
- [ ] Modification manuelle demi-journée (click cellule)
- [ ] Gestion des conflits (double affectation, repos minimum)
- [ ] Suivi heures travaillées par type horaire
- [ ] Gestion RC (compteur, transformation CP)
- [ ] Indicateurs déviations règles métier
- [ ] Export/Import JSON config

### Phase 2 — Roulements + Modules Prony (Semaines 5-8)
- [ ] Régénération planning à partir d'une date
- [ ] Vue mensuelle / trimestrielle / annuelle
- [ ] Export PDF/Excel/ICS
- [ ] Détection déviations règles métier avancée
- [ ] Module Transport (CRUD arrêts, trajets, génération auto selon roulement)
- [ ] Module Base Vie (CRUD chambres, mises à blanc auto)

### Phase 3 — Avancé (Semaines 9-12)
- [ ] Demandes d'échange de shift
- [ ] Validation manager workflow
- [ ] Statistiques avancées (heures, couverture)
- [ ] API publique (REST + webhooks)
- [ ] Multi-sites, multi-fuseaux
- [ ] Notifications email (transporteur, rappels)

## 7. Concurrence et intégrité DB

### Stratégie PostgreSQL
- **Isolation level** : `READ COMMITTED` (défaut) ou `REPEATABLE READ` pour rapports
- **Verrous** : `SELECT FOR UPDATE` sur affectations conflictuelles
- **Contraintes** : `UNIQUE(user_id, date, demi_journee)` pour éviter double booking
- **Retry** : backoff exponentiel sur deadlock (SQLAlchemy)

### Pool de connexions
- Min 5, max 50 connexions
- Timeout 30s, recycle 3600s
- Health check intégré

## 8. Sécurité

- **Auth** : LDAPS (TLS) obligatoire pour LDAP, session JWT courte durée (15min) + refresh
- **Autorisation** : RBAC (admin > manager > cadre > user), scopes par département
- **CORS** : restreint au domaine de déploiement
- **Rate limiting** : 100 req/min par IP sur /api
- **Audit** : log toutes modifications planning (qui, quand, quoi)

## 9. Déploiement

### Environnements
- **Dev** : VM112 (test direct)
- **Test** : VM de test (Docker)
- **Prod** : serveur ENERCAL, accessible web avec/sans VPN interne (Docker)

### Docker Compose (single node)
```yaml
services:
  app:
    build: .
    ports: ["80:80"]
    environment:
      - DATABASE_URL=postgresql://...
      - REDIS_URL=redis://...
      - LDAP_SERVER=ldaps://ad.entreprise.local
    depends_on: [db, redis]
  
  db:
    image: postgres:16-alpine
    volumes: [pgdata:/var/lib/postgresql/data]
  
  redis:
7-alpine
```

### Volumes
- `pgdata` : persistance DB
- `app/static` : assets frontend buildés

## 10. Tests

| Type | Outil | Couverture cible |
|------|-------|------------------|
| Unit | pytest | 80%+ |
| Intégration | pytest + testcontainers | API + DB |
| E2E | Playwright | parcours critiques |
| Charge | Locust | 500 users, 95% < 200ms |

## 11. Structure du repo

```
planning_pe/
├── plan.md                 # Ce fichier
├── docker-compose.yml
├── Dockerfile
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── models/
│   │   ├── routers/
│   │   ├── services/
│   │   └── core/
│   ├── alembic/
│   ├── tests/
│   └── pyproject.toml
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── hooks/
│   │   └── lib/
│   ├── package.json
│   └── vite.config.ts
└── docs/
    ├── api.md
    └── deployment.md
```

## 12. Prochaines étapes

1. Valider ce plan
2. Initialiser le repo (backend + frontend skeleton)
3. Setup Docker Compose dev
4. Implémenter auth LDAP
5. Première vue calendrier statique

---

*Dernière mise à jour : 2026-12-21*
