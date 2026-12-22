# Planning PE — Plan de développement

> **Note** : Application multi-services — l'en-tête de l'interface d'administration affiche **`Planning - Admin`** (remplace l'ancien titre spécifique « Planning PE — Admin »).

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
- **Reverse proxy** : Nginx intégré au conteneur app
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
│  Nginx (reverse proxy + static)         │  ← intégré au conteneur app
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
Service
└── Département
    └── Équipe
        ↔ Poste (indépendant, réutilisable entre équipes via EquipePoste)
            ↔ Agent (affecté sur période via AffectationAgentPoste)
```

**Note** : Un poste n'appartient pas à une équipe par FK directe. Il est rattaché aux équipes via la table d'association `EquipePoste` (`equipe_postes`) et lié aux agents via la table d'affectation périodique `AffectationAgentPoste` (`affectations_agent_poste`). Les plans de roulement sont liés via `AffectationPlanPoste`. Le schéma ci-dessus est une vue logique.

### Entités principales

| Entité | Description |
|--------|-------------|
| `User` | Matricule, nom, prénom, email, `statut` (`executant` « Agent » / `maitrise` « Maîtrise » / `encadrant` « Cadre »), type_agent, `role` (`admin` « Admin » / `cadre` « Cadre » / `manager` « Manager » / `agent` « Exécutant »), `service_id`, `departement_id`, `equipe_id`, `date_depart` (réservée au départ de l'entreprise, jamais pour une mutation ; `acces_planning` exposé en propriété dérivée lecture seule) |
| `Service` | Service organisationnel (table `services`), code, nom, fuseau horaire, adresse |
| `Departement` | Département, `service_id`, `ordre` (`int >= 0`, `step=1`, défaut `10`), date_cloture (sans `couleur` ; tri `(service_nom ASC, ordre ASC, nom ASC, id ASC)`) |
| `Team` | Équipe, département, `nom` unique par département `(departement_id, nom)`, description, `couleur`, `ordre` (`int >= 0`, `step=1`, défaut `10`), manager, effectif_cible (sans `code` ni `date_cloture`) |
| `Poste` | Poste indépendant et réutilisable entre équipes, `nom` unique, description (sans `code`, `date_cloture` ni `couleur` ; l'ordre est porté par `EquipePoste`) |
| `EquipePoste` | Association réutilisable Équipe ↔ Poste (table `equipe_postes` : `id`, `equipe_id`, `poste_id`, `ordre` `int >= 0`, `step=1`, défaut `10`, unique `(equipe_id, poste_id)`) |
| `ShiftType` | Type d'horaire (25 types : JT, JTC, AS_SITE, AS_DOM, CP, RC, FERIE, REPOS, etc.) |
| `PlanRoulementJournalier` | Roulement journalier (nom, description, type horaire avec `utilisable_dans_roulement = true`, heures début/fin, `service_id`) |
| `PlanRoulement` | Cycle de roulement multi-semaines 1–52 (nom, description, temps_pause, duree_semaines, sequence multi-créneaux 24h/24 via `plan_journalier_ids`, `service_id` ; sans champ `type`) |
| `Assignment` | Créneau de planning par demi-journée (`0009_assignments_table`) : `user_id`, `equipe_id`, `poste_id`, `date`, `demi_journee` (`DemiJournee` : `jour="07-19"`, `nuit="19-07"`), `type_horaire_id`, `plan_journalier_id`, `heure_debut`, `heure_fin`, `statut` (`AssignmentStatut`), `is_manual`, `override_reason`, `override_by`, `created_by`, `updated_by` ; unicité `uq_assignments_user_date_demi` |
| `RCCounter` | Compteur RC par user |
| `ArretNavette` | Arrêt de navette (nom, adresse, `service_id`) |
| `Trajet` | Trajet navette (nom, direction, arrets_ordonnes, `service_id`) |
| `Transport` | Transport planifié |
| `Chambre` | Chambre base vie (nom, `service_id`) |
| `MiseABlanc` | Mise à blanc chambre |
| `JourFerie` | Jour férié en 2 catégories distinctes (table `jours_feries` : `nom`, `type`: `date_annuel` avec `jour`/`mois` récurrents sans année et `date: null`, ou `chome_specifique` avec `date: YYYY-MM-DD` et `jour`/`mois: null` ; associable optionnellement aux couples équipe/poste via `equipe_poste_jours_feries`) |

**Couleurs et ordre d'affichage** :
- Le champ `couleur` est conservé **uniquement** sur **`Team` (Équipes)** et **`ShiftType` (Types d'horaire)** ; il est retiré de `Departement` et `Poste`.
- La colonne `ordre` (`int >= 0`, saisie libre `step=1`, défaut `10`, ex. `10, 20, 30…`) pilote l'ordre d'affichage du planning sur `Departement`, `Team` et `EquipePoste` (un même poste pouvant figurer dans plusieurs équipes dans un ordre différent). Tri par `(service_nom ASC, ordre ASC, nom ASC, id ASC)` pour les départements et `(ordre ASC, nom ASC, id ASC)` pour les équipes et postes d'équipe.
- `Team` et `Poste` n'ont plus de champs `code` ni `date_cloture` (unicité : `(departement_id, nom)` sur `teams`, `nom` unique sur `postes`).

### Affectations périodiques (source unique de vérité)

| Relation | Table | Description |
|----------|-------|-------------|
| Équipe ↔ Poste | `equipe_postes` (`EquipePoste`) | Rattachement réutilisable d'un poste à une équipe (`ordre`, `unique (equipe_id, poste_id)`) |
| Agent → Poste + Équipe | `affectations_agent_poste` (`AffectationAgentPoste`) | Affectation agent à un poste dans une équipe sur période (contraintes DB `EXCLUDE USING gist` via `btree_gist` — migration `0008_affectations_exclusions` : `ex_aff_agent_poste_user_period` et `ex_aff_agent_poste_slot_period` → `409 CONFLICT_OVERLAP` ; actifs/à venir séparés de l'historique `date_fin < today`) |
| PlanRoulement → Poste + Équipe | `affectations_plan_poste` (`AffectationPlanPoste`) | Affectation plan de roulement à un poste dans une équipe sur période (contrainte DB `EXCLUDE USING gist` `ex_aff_plan_poste_slot_period`, même `service_id`, actifs + historique) |
| Équipe+Poste ↔ Jour férié | `equipe_poste_jours_feries` | Association optionnelle de jours fériés (`jours_feries`) à un poste d'une équipe |
| Agent → ArrêtNavette | `AffectationAgentArret` | Affectation agent à un arrêt sur période |
| Agent → Chambre | `AffectationAgentChambre` | Affectation agent à une chambre sur période |

### Import JSON initial & seed référentiel (CLI idempotente)

- `python -m app.cli import-postes <chemin|->` (déduplication par `nom` uniquement, sans `code` ni `date_cloture`)
- `python -m app.cli import-agents <chemin|-> [--service-code CODE]`
- `python -m app.cli seed-jours-feries [--start-year 2026 --end-year 2030]` (12 jours fériés légaux Nouvelle-Calédonie — art. Lp. 232-1 : 9 `date_annuel` fixes + 3 `chome_specifique` mobiles calculés depuis Pâques)

**Note** : Les champs `n_chambre` et `arret_navette` sur `User` sont supprimés. La source unique de vérité est les tables d'affectation périodiques. Les vues planning affichent la chambre/navette via jointure sur la période courante.

## 6. Phases (alignées sur roadmap.md)

| Phase | Contenu | Durée |
|-------|---------|-------|
| 1 | Fondations (setup, DB, auth) | Sem 1-2 |
| 2 | Référentiels (CRUD) | Sem 3-4 |
| 3 | Affectations + génération planning | Sem 5-6 |
| 4 | Vue planning (grille, modif, filtres) | Sem 7-8 |
| 5 | Suivi + exports | Sem 9-10 |
| 6 | Modules Prony (transport, base vie) | Sem 11-12 |
| 7 | Avancé (échanges, absences, RC, multi-services) | Sem 13-16 |
| 8 | Production (E2E, déploiement) | Sem 17-18 |

**Détail** : Voir `docs/roadmap.md` pour les blocs vérifiables.

## 7. Concurrence et intégrité DB

### Stratégie PostgreSQL
- **Isolation level** : `READ COMMITTED` (défaut) ou `REPEATABLE READ` pour rapports
- **Verrous** : `SELECT FOR UPDATE` sur affectations conflictuelles
- **Contraintes** :
  - `uq_assignments_user_date_demi` : `UNIQUE(user_id, date, demi_journee)` pour éviter toute double affectation sur une même demi-journée
  - Exclusions temporelles PostgreSQL `EXCLUDE USING gist` (extension `btree_gist`, migration `0008_affectations_exclusions`) : `ex_aff_agent_poste_user_period`, `ex_aff_agent_poste_slot_period` et `ex_aff_plan_poste_slot_period`
- **Verrouillage référentiel** : FKs `users.service_id`, `users.departement_id`, `users.equipe_id` ainsi que `assignments.user_id` et `assignments.type_horaire_id` en `RESTRICT` (plus de `SET NULL` silencieux ; garde-fous de suppression sur agents et types d'horaire). Toute suppression bloquée renvoie `409 CONFLICT_IN_USE` enrichi avec les liaisons actives et permet un détachement explicite (`detach-links`).
- **Retry** : backoff exponentiel sur deadlock (SQLAlchemy)

### Pool de connexions
- Min 5, max 50 connexions
- Timeout 30s, recycle 3600s
- Health check intégré

## 8. Sécurité

- **Auth** : LDAPS (TLS) obligatoire pour LDAP, session JWT courte durée (15min) + refresh
- **Autorisation** : RBAC (`admin > cadre > manager > agent`) déterminant automatiquement `acces_planning` :
  - `admin` : accès administration multi-services + `ecriture_tout`
  - `cadre` : modification de tous les plannings de **son service** (`ecriture_service`)
  - `manager` : modification de tous les plannings de **son équipe** (`ecriture_equipe`)
  - `agent` : lecture seule sur le planning de **son service** (`lecture_seul`)
- **Cloisonnement par service** : sur le planning, les profils `cadre`, `manager` et `agent` ne voient que le service auquel ils sont rattachés ; l'interface d'administration reste multi-services.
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
      - DATABASE_URL=postgresql://planning:${DB_PASSWORD}@db:5432/planning_pe
      - REDIS_URL=redis://redis:6379/0
      - LDAP_SERVER=ldaps://ad.enercal.local:636
    depends_on:
      db:
        condition: service_healthy
      redis:
        condition: service_started
  
  db:
    image: postgres:16-alpine
    environment:
      - POSTGRES_USER=planning
      - POSTGRES_PASSWORD=${DB_PASSWORD}
      - POSTGRES_DB=planning_pe
    volumes:
      - pgdata:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U planning"]
      interval: 10s
      timeout: 5s
      retries: 5
  
  redis:
    image: redis:7-alpine
    volumes:
      - redisdata:/data
```

### Volumes
- `pgdata` : persistance DB
- `redisdata` : persistance Redis
- `app_static` : assets frontend buildés (dans conteneur app)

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
    ├── deployment.md
    ├── roadmap.md
    ├── spec-fonctionnelle.md
    ├── strategie-ia.md
    └── ux-flows.md
```

## 12. Prochaines étapes

1. Valider ce plan
2. Initialiser le repo (backend + frontend skeleton)
3. Setup Docker Compose dev
4. Implémenter auth LDAP
5. Première vue calendrier statique

---

*Dernière mise à jour : 2026-12-22*
