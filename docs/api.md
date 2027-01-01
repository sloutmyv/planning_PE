# API Specification — Planning PE

> Application multi-services (en-tête admin : **`Planning - Admin`**).

## Base

- URL : `/api/v1`
- Format : JSON
- Auth : Bearer JWT (sauf /auth/*)
- Content-Type : `application/json`

## Codes d'erreur standard

| Code | Signification |
|------|---------------|
| 400 | Validation échouée |
| 401 | Non authentifié |
| 403 | Non autorisé |
| 404 | Ressource non trouvée |
| 409 | Conflit (double affectation, contrainte violée) |
| 422 | Erreur métier |
| 429 | Rate limit |
| 500 | Erreur serveur |

Format erreur `409 CONFLICT_IN_USE` enrichi (verrouillage strict des suppressions) :
```json
{
  "detail": "Suppression impossible : des enregistrements sont liés.",
  "code": "CONFLICT_IN_USE",
  "field": "equipe_id",
  "context": {
    "entity": "equipe",
    "entity_id": 5,
    "can_close": false,
    "links": [
      {
        "type": "postes",
        "label": "Postes rattachés",
        "count": 2,
        "items": [{"id": 1, "label": "Opérateur"}]
      }
    ]
  }
}
```

---

## 0. Health

### GET /health

Health check (pas d'auth requise).

**Response 200**
```json
{"status": "ok", "db": "connected", "redis": "connected"}
```

---

## 1. Authentification

### POST /auth/login

Login LDAP (matricule + mot de passe Windows).

**Request**
```json
{
  "matricule": "E2884",
  "password": "..."
}
```

**Response 200**
```json
{
  "access_token": "eyJ...",
  "token_type": "bearer",
  "expires_in": 900,
  "user": {
    "id": 1,
    "matricule": "E2884",
    "nom": "Dupont",
    "prenom": "Jean",
    "email": "j.dupont@entreprise.com",
    "statut": "encadrant",
    "type_agent": "enercal",
    "role": "manager",
    "acces_planning": "ecriture_equipe",
    "equipe_id": 5,
    "departement_id": 2,
    "service_id": 1,
    "service_nom": "Centrale Prony"
  }
}
```

**Note** : Dans `UserAuthOut`, `acces_planning` est une **propriété dérivée lecture seule** calculée depuis `role` (`admin` → `ecriture_tout`, `cadre` → `ecriture_service`, `manager` → `ecriture_equipe`, `agent` → `lecture_seul`). Le refresh token est renvoyé dans un **cookie httpOnly** (`Set-Cookie: refresh_token=...; HttpOnly; Secure; SameSite=Strict`), jamais dans le body JSON.

**Response 401**
```json
{
  "detail": "Matricule ou mot de passe incorrect",
  "code": "AUTH_INVALID"
}
```
Note : le compte système `POSTE_VACANT` (`is_vacant_placeholder = true`) ne peut pas s'authentifier (`401`).

### POST /auth/refresh

Refresh access token. Le refresh token est lu depuis le cookie httpOnly.

**Request** : Cookie `refresh_token` (automatique)

**Response 200** : nouveau access_token

### POST /auth/logout

Invalide les tokens (blacklist Redis + suppression cookie).

---

## 2. Planning

### GET /planning/meta

Retourne les référentiels légers nécessaires aux filtres et sélecteurs de la vue planning. Accessible à **tous les rôles authentifiés** (contourne `/admin/*`, protégé par `AdminGuardMiddleware`).

- **Cloisonnement** : pour les profils non `admin` (`cadre`, `manager`, `agent`), `services`, `departements`, `equipes`, `postes` et `agents` sont strictement filtrés sur `current_user.service_id` (listes vides si `service_id` est `null`). Pour `admin`, tous les services sont retournés.
- **Valeurs par défaut** : `default_service_id` (service de l'utilisateur ou premier service accessible) et `default_departement_id` (département de l'utilisateur s'il est dans le périmètre).
- **`agents` (`list[PlanningMetaAgentOut]`)** : liste des agents actifs non partis (`date_depart` nulle), cloisonnée par service, exposant pour chacun `can_edit` selon les droits de l'utilisateur courant. L'agent système `POSTE_VACANT` (`is_vacant_placeholder = true`) est **exclu** de `meta.agents`.
- **`plans_journalier` (`list[PlanningMetaPlanJournalierOut]`)** : liste des roulements journaliers disponibles pour le mode pré-rempli des modales de créneau (`id`, `nom`, `service_id`, `type_horaire_id`, `heure_debut`, `heure_fin`, `pause_debut`, `pause_fin`, `duree_travail_minutes`, `duree_pause_minutes`).
- **`shift_types`** : expose `est_heure_repos` (`bool`, défaut `false`) sur chaque type d'horaire.

**Response 200 (`PlanningMetaOut`)**
```json
{
  "services": [{"id": 1, "code": "PRONY", "nom": "Centrale Prony"}],
  "departements": [{"id": 2, "code": "EXP", "nom": "Exploitation", "service_id": 1, "ordre": 10}],
  "equipes": [{"id": 5, "nom": "Équipe A", "departement_id": 2, "service_id": 1, "couleur": "#3B82F6", "ordre": 10}],
  "postes": [{"id": 10, "nom": "Opérateur"}],
  "shift_types": [{"id": 3, "code": "JT", "nom": "Jour travaillé", "couleur": "#3B82F6", "utilisable_dans_roulement": true, "est_heure_repos": false}],
  "plans_journalier": [
    {
      "id": 10,
      "nom": "PE01",
      "service_id": 1,
      "type_horaire_id": 3,
      "heure_debut": "07:00:00",
      "heure_fin": "19:00:00",
      "pause_debut": null,
      "pause_fin": null,
      "duree_travail_minutes": 720,
      "duree_pause_minutes": 0
    }
  ],
  "agents": [
    {
      "id": 1,
      "matricule": "E2884",
      "nom": "Dupont",
      "prenom": "Jean",
      "service_id": 1,
      "departement_id": 2,
      "equipe_id": 5,
      "can_edit": true
    }
  ],
  "default_service_id": 1,
  "default_departement_id": 2
}
```

### GET /planning/departement

Vue planning par service / département (page d'accueil `/planning`). Cloisonnée par `service_id` pour les profils non `admin`.

**Query params**
| Param | Type | Défaut | Description |
|-------|------|--------|-------------|
| date | date | aujourd'hui | Jour de référence (`reference_date`) |
| period | string | `1m` (`custom` si `start_date`/`end_date` fournis sans `period`) | `1j`, `1w`, `1m` (mois calendaire complet), `3m` (3 mois calendaires complets), `1y` (année calendaire complète), `custom` |
| start_date | date | — | Date de début inclusive (à fournir avec `end_date`, max 366 jours inclus) |
| end_date | date | — | Date de fin inclusive (`>= start_date`, max 366 jours inclus) |
| service_id | int | service de l'utilisateur | Service |
| departement_id | int | — | Filtre département |
| equipe_id | int | — | Filtre équipe |
| poste_id | int | — | Filtre poste |
| type_horaire_id | int | — | Filtre type horaire |
| include_deviations | bool | `true` | Inclut le calcul de `deviations` dans la réponse (l'UI passe `false` tant que les alertes de dépassement d'heures sont temporairement suspendues) |

**Bornes calendaires sur `reference_date` (hors `start_date`/`end_date`)** :
- `1m` : mois calendaire complet contenant `reference_date` (du 1er au dernier jour du mois).
- `3m` : 3 mois calendaires complets à partir du mois de `reference_date` (du 1er du mois `M` au dernier jour du mois `M+2`).
- `1y` : année calendaire complète (`01/01` → `31/12`, 366 jours en année bissextile).
- `start_date` / `end_date` : bornes explicites inclusives (validation `422` si une seule borne est fournie, si `end_date < start_date`, si l'amplitude dépasse 366 jours ou si `period=custom` sans bornes).

**Jours fériés (`holidays: list[PlanningHolidayOut]`)** : liste des jours fériés (`date`, `nom`) développés sur la plage `[period_start, period_end]`, même si aucun plan de roulement ne remplace le férié.

**Response 200 (`PlanningGridOut`)**
```json
{
  "period": "1m",
  "reference_date": "2026-12-15",
  "period_start": "2026-12-01",
  "period_end": "2026-12-31",
  "service": {"id": 1, "code": "PRONY", "nom": "Centrale Prony"},
  "departement": {"id": 2, "code": "EXP", "nom": "Exploitation", "service_id": 1, "ordre": 10},
  "holidays": [
    {"date": "2026-12-25", "nom": "Noël"}
  ],
  "rows": [
    {
      "user_id": 1,
      "matricule": "E2884",
      "nom": "Dupont",
      "prenom": "Jean",
      "departement_id": 2,
      "departement_nom": "Exploitation",
      "equipe_id": 5,
      "equipe_nom": "Équipe A",
      "equipe_couleur": "#3B82F6",
      "poste_id": 10,
      "poste_nom": "Opérateur",
      "poste_ordre": 10,
      "can_edit": true,
      "is_vacant_placeholder": false,
      "n_chambre": null,
      "arret_navette": null,
      "assignments": [
        {
          "id": 102,
          "date": "2026-12-01",
          "demi_journee": "07-19",
          "type_horaire_id": 3,
          "type_horaire_code": "JT",
          "type_horaire_nom": "Jour travaillé",
          "type_horaire_couleur": "#3B82F6",
          "plan_journalier_id": 10,
          "est_heure_repos": false,
          "custom_group_id": null,
          "heure_debut": "07:00:00",
          "heure_fin": "19:00:00",
          "statut": "confirme",
          "is_manual": false,
          "override_reason": null,
          "poste_id": 10,
          "equipe_id": 5,
          "duree_travail_minutes": 720,
          "duree_pause_minutes": 0
        }
      ]
    }
  ],
  "deviations": [
    {
      "user_id": 1,
      "date": "2026-12-05",
      "regle": "REPOS_MIN",
      "libelle": "Repos quotidien minimum",
      "detail": "Repos 10h non respecté",
      "scope": "jour",
      "week_start": null,
      "week_end": null
    }
  ]
}
```

**Note** : `can_edit` reflète les droits d'écriture de l'utilisateur courant sur la ligne. `is_vacant_placeholder` (`bool`) identifie les lignes rattachées à l'agent système `POSTE_VACANT` : elles sont retournées en **lignes séparées par `(equipe_id, poste_id)`** (une ligne par poste vacant d'équipe). `n_chambre` et `arret_navette` restent présents dans le contrat mais valent `null` en Phase 4 (affectations périodiques chambre/navette différées en Phase 6). `PlanningCellAssignmentOut` (ainsi que `AssignmentOut`) expose `plan_journalier_id`, `est_heure_repos`, `custom_group_id` ainsi que les champs calculés `duree_travail_minutes` et `duree_pause_minutes` (en minutes entières).

### GET /planning/deviations

Calcule et retourne les déviations visuelles détectées sur les règles métier globales pour un agent et une plage de dates.

**Query params**
| Param | Type | Défaut | Description |
|-------|------|--------|-------------|
| user_id | int | requis | Identifiant de l'agent |
| date_debut | date | requis | Début de la période analysée |
| date_fin | date | requis | Fin de la période analysée |

**Règles vérifiées (5 seuils globaux)** :
- `DUREE_JOUR_MAX` : durée travaillée max/jour (12h)
- `REPOS_MIN` : repos quotidien minimum entre deux créneaux travaillés (10h)
- `DUREE_SEMAINE_MAX` : durée travaillée max/semaine ISO (48h)
- `JOURS_CONSECUTIFS_MAX` : nombre maximal de jours travaillés consécutifs (6 jours)
- `REPOS_HEBDO_MIN` : repos hebdomadaire consécutif minimum (24h)

**Response 200 (`list[PlanningDeviationOut]`)**
```json
[
  {
    "user_id": 1,
    "date": "2026-12-05",
    "regle": "REPOS_MIN",
    "libelle": "Repos quotidien minimum",
    "detail": "Repos 10h non respecté (8h00)",
    "scope": "jour",
    "week_start": null,
    "week_end": null
  }
]
```

### GET /planning/user/{user_id}

Planning individuel.

**Query params** : `start_date`, `end_date`

### GET /planning/assignments

Liste paginée des créneaux de planning (`Assignment`), filtrée selon les droits de lecture (cloisonnement par service pour les profils non `admin`).

**Query params**
| Param | Type | Défaut | Description |
|-------|------|--------|-------------|
| equipe_id | int | — | Filtre équipe |
| user_id | int | — | Filtre agent |
| date_debut | date | — | Date de début incluse |
| date_fin | date | — | Date de fin incluse |
| page | int | `1` | Numéro de page (`>= 1`) |
| page_size | int | `50` | Taille de page (`1..500`) |

**Response 200** : `PaginatedResponse[AssignmentOut]` contenant pour chaque créneau : `id`, `user_id`, `user_matricule`, `user_nom`, `user_prenom`, `equipe_id`, `equipe_nom`, `poste_id`, `poste_nom`, `date`, `demi_journee` (`"07-19"` ou `"19-07"`), `type_horaire_id`, `type_horaire_code`, `type_horaire_nom`, `type_horaire_couleur`, `plan_journalier_id`, `heure_debut`, `heure_fin`, `duree_travail_minutes`, `duree_pause_minutes`, `statut`, `is_manual`, `override_reason`, `created_at`, `updated_at`.

### POST /planning/generate

Générer (ou simuler avec `dry_run: true`) les créneaux de planning `Assignment` d'une ou plusieurs équipes à partir des affectations périodiques et des plans de roulement. L'opération est **atomique** sur l'ensemble du lot demandé.

**Droits** : contrôle d'écriture équipe/service sur chaque équipe ciblée (`admin` : tout, `cadre` : son service, `manager` : son équipe, `agent` : `403 PLANNING_WRITE_DENIED`).

**Request**
| Champ | Type | Défaut | Description |
|-------|------|--------|-------------|
| equipe_ids | list[int] | requis* | Liste non vide d'identifiants d'équipes (dédupliquée, traitement atomique) |
| equipe_id | int | requis* | Équipe cible unique (conservé pour rétrocompatibilité si `equipe_ids` n'est pas fourni) |
| date_debut | date | requis | Début de la période |
| date_fin | date | requis | Fin de la période (`>= date_debut`, max **730 jours**) |
| jours_feries_mode | `"poste" \| "tous" \| "aucun"` | `"poste"` | Mode d'application des jours fériés |
| dry_run | bool | `false` | Simulation sans écriture en base |

\* Au moins `equipe_ids` (non vide) ou `equipe_id` doit être fourni.

```json
{
  "equipe_ids": [5, 6],
  "date_debut": "2026-01-01",
  "date_fin": "2026-12-31",
  "jours_feries_mode": "poste",
  "dry_run": false
}
```

**Response 200**
- `equipe_id` (`int | null`) : `equipe_ids[0]` si une seule équipe est ciblée, `null` si plusieurs équipes sont ciblées.
- `equipe_ids` (`list[int]`) : liste dédupliquée des équipes traitées.
- `per_team` (`list[TeamGenerateSummaryOut]`) : bilan détaillé par équipe (`equipe_id`, `equipe_nom`, `generated`, `holidays_applied`, `skipped_existing`, `conflicts`).
- `conflicts` (`list[PlanningConflictOut]`) : conflits éventuels ; chaque entrée inclut un champ `equipe_id` optionnel identifiant l'équipe concernée.

```json
{
  "equipe_id": null,
  "equipe_ids": [5, 6],
  "date_debut": "2026-01-01",
  "date_fin": "2026-12-31",
  "dry_run": false,
  "generated": 7300,
  "holidays_applied": 24,
  "skipped_existing": 0,
  "per_team": [
    {
      "equipe_id": 5,
      "equipe_nom": "Équipe A",
      "generated": 3650,
      "holidays_applied": 12,
      "skipped_existing": 0,
      "conflicts": []
    },
    {
      "equipe_id": 6,
      "equipe_nom": "Équipe B",
      "generated": 3650,
      "holidays_applied": 12,
      "skipped_existing": 0,
      "conflicts": []
    }
  ],
  "conflicts": []
}
```

### POST /planning/regenerate

Régénérer (ou prévisualiser avec `dry_run: true`) le planning d'une ou plusieurs équipes à partir de `date_debut`. L'opération est **atomique** sur l'ensemble du lot demandé.

**Droits** : contrôle d'écriture équipe/service sur chaque équipe ciblée, identique à `POST /planning/generate`.

**Request**
| Champ | Type | Défaut | Description |
|-------|------|--------|-------------|
| equipe_ids | list[int] | requis* | Liste non vide d'identifiants d'équipes (dédupliquée, traitement atomique) |
| equipe_id | int | requis* | Équipe cible unique (conservé pour rétrocompatibilité si `equipe_ids` n'est pas fourni) |
| date_debut | date | requis | Date de début de régénération (le passé strict `< date_debut` n'est jamais lu pour modification ni supprimé) |
| date_fin | date \| null | optionnel | Par défaut `max(max_existing_assignment_date_for_teams_ge_start, dernier_jour_du_mois(date_debut))` (max **730 jours**) |
| conserver_modifications | bool | `true` | Préserve les créneaux `is_manual = true` |
| jours_feries_mode | `"poste" \| "tous" \| "aucun"` | `"poste"` | Mode d'application des jours fériés |
| dry_run | bool | `false` | Aperçu d'impact sans écriture en base |

\* Au moins `equipe_ids` (non vide) ou `equipe_id` doit être fourni.

```json
{
  "equipe_ids": [5, 6],
  "date_debut": "2026-12-21",
  "date_fin": null,
  "conserver_modifications": true,
  "jours_feries_mode": "poste",
  "dry_run": true
}
```

**Règles métier** :
- **Invariant du passé** : aucune ligne `Assignment.date < date_debut` n'est lue pour modification ni supprimée.
- **Préservation manuelle** : si `conserver_modifications = true`, les créneaux avec `is_manual = true` sont conservés (`preserved`).
- **Conflits inter-équipes** : si un créneau `(user_id, date, demi_journee)` appartient déjà à une autre équipe (hors lot en cours de régénération), le conflit est signalé par le code `OTHER_TEAM_ASSIGNMENT` dans `conflicts` (aucune erreur 500 `UniqueViolation`).
- **Réconciliation en 2 passes (multi-équipes)** :
  - *Passe 1 (libération / suppression)* : les créneaux obsolètes à supprimer sur l'ensemble des équipes du lot sont identifiés et libérés avant toute écriture de création ou de réaffectation.
  - *Passe 2 (création / mise à jour)* : les créneaux cibles sont créés ou mis à jour sur l'ensemble des équipes du lot.
  - Ce traitement rend le résultat **indépendant de l'ordre des équipes** dans `equipe_ids` : en cas de mutation d'un agent entre deux équipes incluses dans le même lot, aucun faux conflit `OTHER_TEAM_ASSIGNMENT` n'est déclenché.

**Response 200**
- `equipe_id` (`int | null`) : `equipe_ids[0]` si une seule équipe est ciblée, `null` si plusieurs équipes sont ciblées.
- `equipe_ids` (`list[int]`) : liste dédupliquée des équipes traitées.
- `per_team` (`list[TeamRegenerateSummaryOut]`) : bilan détaillé par équipe (`equipe_id`, `equipe_nom`, `to_create`, `to_update`, `to_delete`, `preserved`, `holidays_applied`, `regenerated`, `conflicts`).
- `conflicts` (`list[PlanningConflictOut]`) : conflits éventuels ; chaque entrée inclut un champ `equipe_id` optionnel identifiant l'équipe concernée.

```json
{
  "equipe_id": null,
  "equipe_ids": [5, 6],
  "date_debut": "2026-12-21",
  "date_fin": "2026-12-31",
  "conserver_modifications": true,
  "jours_feries_mode": "poste",
  "dry_run": true,
  "to_create": 40,
  "to_update": 120,
  "to_delete": 10,
  "preserved": 12,
  "holidays_applied": 2,
  "regenerated": 170,
  "per_team": [
    {
      "equipe_id": 5,
      "equipe_nom": "Équipe A",
      "to_create": 20,
      "to_update": 60,
      "to_delete": 5,
      "preserved": 6,
      "holidays_applied": 1,
      "regenerated": 85,
      "conflicts": []
    },
    {
      "equipe_id": 6,
      "equipe_nom": "Équipe B",
      "to_create": 20,
      "to_update": 60,
      "to_delete": 5,
      "preserved": 6,
      "holidays_applied": 1,
      "regenerated": 85,
      "conflicts": []
    }
  ],
  "conflicts": []
}
```

### POST /planning/clear

Effacer (ou prévisualiser avec `dry_run: true`) les créneaux de planning d'une ou plusieurs équipes entre deux dates (`date_debut` et `date_fin` incluses, plage maximale de `730` jours).

**Droits** : contrôle d'écriture équipe/service sur chaque équipe ciblée, identique à `POST /planning/generate`.

**Body** :
```json
{
  "equipe_ids": [5, 6],
  "date_debut": "2026-12-01",
  "date_fin": "2026-12-31",
  "conserver_modifications": true,
  "dry_run": true
}
```

**Règles métier** :
- Si `conserver_modifications = true` (défaut), seuls les créneaux auto-générés (`is_manual = false`) sont supprimés ; les créneaux manuels sont comptabilisés dans `preserved`.
- Si `conserver_modifications = false`, tous les créneaux de la période pour les équipes ciblées sont supprimés.
- Si `dry_run = true`, aucune suppression n'est effectuée en base.

**Response 200** :
```json
{
  "equipe_id": null,
  "equipe_ids": [5, 6],
  "date_debut": "2026-12-01",
  "date_fin": "2026-12-31",
  "conserver_modifications": true,
  "dry_run": true,
  "deleted": 120,
  "preserved": 4,
  "per_team": [
    {
      "equipe_id": 5,
      "equipe_nom": "Équipe A",
      "deleted": 60,
      "preserved": 2
    },
    {
      "equipe_id": 6,
      "equipe_nom": "Équipe B",
      "deleted": 60,
      "preserved": 2
    }
  ]
}
```

---

## 3. Affectations (Assignments)

**Droits RBAC** appliqués sur tous les endpoints d'écriture et de pré-vérification (`/assignments/check`, `POST /assignments`, `POST /assignments/bulk`, `PUT /assignments/{id}`, `DELETE /assignments/{id}`) :
| Rôle | Périmètre d'écriture | Erreur hors périmètre |
|------|----------------------|-----------------------|
| `admin` | Tous les services | — |
| `cadre` | Son service de rattachement (`service_id`) | `403 SERVICE_ACCESS_DENIED` |
| `manager` | Ses équipes (`equipe_id == team.id`, `team.manager_id == current_user.id` ou présence dans `team_managers`) | `403 TEAM_ACCESS_DENIED` |
| `agent` | Lecture seule (aucune écriture) | `403 PLANNING_WRITE_DENIED` |

**Multi-créneaux par demi-journée (migration `0010_assignments_multi_slot`)** : la contrainte d'unicité `uq_assignments_user_date_demi` est remplacée par l'index non unique `ix_assignments_user_date_demi` sur `(user_id, date, demi_journee)` afin d'autoriser le fractionnement multi-créneaux au sein d'une même demi-journée.

### POST /assignments/check

Vérification temps réel des conflits d'un créneau avant enregistrement (ignore les types non travaillés et les statuts `annule` / `absent`).

**Règles vérifiées** :
- `CONFLICT_MAX_DAILY_HOURS` : amplitude journalière maximale dépassée (12h / 720 min) ;
- `CONFLICT_REST_MIN` : repos quotidien insuffisant entre deux créneaux travaillés (10h / 600 min).

**Request (`AssignmentCheckRequest`)**
```json
{
  "user_id": 1,
  "date": "2026-12-22",
  "demi_journee": "07-19",
  "type_horaire_id": 3,
  "statut": "planifie",
  "heure_debut": "07:00:00",
  "heure_fin": "19:00:00",
  "assignment_id": null
}
```

**Response 200 (`AssignmentCheckOut`)**
```json
{
  "has_conflicts": true,
  "conflicts": [
    {
      "code": "CONFLICT_REST_MIN",
      "detail": "Repos quotidien insuffisant (8h00 < 10h00 requis) par rapport au créneau du 2026-12-21 (19-07)",
      "context": {
        "rest_minutes": 480,
        "min_rest_minutes": 600,
        "conflict_date": "2026-12-21",
        "conflict_demi_journee": "19-07"
      }
    }
  ]
}
```

### POST /assignments

Crée ou met à jour manuellement une affectation (simple ou multi-tranches). Positionne systématiquement `is_manual = true`.

- **Découpage strict par demi-journée de 12h (`slice_interval_to_half_days`)** : tout intervalle horaire (`date` + `heure_debut` → `date_fin` + `heure_fin`) est automatiquement découpé selon les bornes fixes `07:00–19:00` (`"07-19"`) et `19:00–07:00` (`"19-07"`). Par exemple, `07:00–21:00` génère automatiquement `07:00–19:00` (jour) et `19:00–21:00` (nuit).
- **Auto-rognage / fractionnement & règle additive `HS`** : en cas de chevauchement partiel avec un ou plusieurs créneaux existants de la même demi-journée, les créneaux existants sont automatiquement rognés ou fractionnés autour du nouveau créneau (ex. `JTC 07-19` + `RC 12-19` → `JTC 07-12` + `RC 12-19`). **Exception `HS`** : la saisie d'heures supplémentaires (`HS`) est **additive** et ne rogne pas les créneaux non-`HS` déjà présents sur la demi-journée (ex. `JTC` 10h + `HS` 2h = 12h).
- **Mode pré-rempli journalier vs mode sur mesure** :
  - `plan_journalier_id` (`int | null`, optionnel) : renseigné lorsque le créneau provient d'un **roulement journalier** (mode pré-rempli). Un créneau basé sur un roulement journalier s'affiche **sans rond jaune**.
  - `custom_group_id` (`string | null`, optionnel) : identifiant de groupe généré/partagé pour les créneaux **sur mesure multi-jours** (affichés en rectangle unique fusionné sur la période, avec rond jaune).
- **Création** : retourne **`201 Created`**.
- **Mise à jour (upsert)** : retourne **`200 OK`**.
- **Réponse enrichie** : retourne `cell_assignments` (tous les créneaux résultants de la demi-journée principale) et `affected_assignments` (ensemble des créneaux impactés/créés lorsque l'intervalle s'étend sur plusieurs demi-journées).

**Request (`AssignmentCreateRequest`)**
```json
{
  "user_id": 1,
  "date": "2026-12-22",
  "date_fin": "2026-12-22",
  "demi_journee": "07-19",
  "type_horaire_id": 3,
  "plan_journalier_id": null,
  "custom_group_id": null,
  "equipe_id": 5,
  "poste_id": 10,
  "heure_debut": "07:00:00",
  "heure_fin": "19:00:00",
  "statut": "planifie",
  "check_conflicts": true,
  "override": false,
  "override_reason": null
}
```
- `date_fin` (`date | null`, optionnel) : si renseigné et postérieur à `date`, permet de saisir un intervalle continu sur plusieurs jours.
- `plan_journalier_id` (`int | null`, optionnel) : référence au roulement journalier source en mode pré-rempli (sinon mode sur mesure avec rond jaune).
- `custom_group_id` (`string | null`, optionnel) : rattachement explicite à un groupe de créneaux sur mesure multi-jours.
- `check_conflicts` (`bool`, défaut `true`) : active la détection temps réel des conflits (`CONFLICT_MAX_DAILY_HOURS`, `CONFLICT_REST_MIN`). L'UI passe temporairement `false` tant que les règles de dépassement d'heures sont suspendues.

**Response 201 / 200 (`AssignmentOut`)**
```json
{
  "id": 102,
  "user_id": 1,
  "user_matricule": "E2884",
  "user_nom": "Dupont",
  "user_prenom": "Jean",
  "equipe_id": 5,
  "equipe_nom": "Équipe A",
  "poste_id": 10,
  "poste_nom": "Opérateur",
  "date": "2026-12-22",
  "demi_journee": "07-19",
  "type_horaire_id": 3,
  "type_horaire_code": "JT",
  "type_horaire_nom": "Jour travaillé",
  "type_horaire_couleur": "#3B82F6",
  "plan_journalier_id": null,
  "heure_debut": "07:00:00",
  "heure_fin": "19:00:00",
  "duree_travail_minutes": 720,
  "duree_pause_minutes": 0,
  "statut": "planifie",
  "is_manual": true,
  "override_reason": null,
  "created_at": "2026-12-20T10:30:00Z",
  "updated_at": "2026-12-20T10:30:00Z",
  "cell_assignments": [
    {
      "id": 102,
      "date": "2026-12-22",
      "demi_journee": "07-19",
      "type_horaire_id": 3,
      "type_horaire_code": "JT",
      "type_horaire_nom": "Jour travaillé",
      "type_horaire_couleur": "#3B82F6",
      "heure_debut": "07:00:00",
      "heure_fin": "19:00:00",
      "duree_travail_minutes": 720,
      "duree_pause_minutes": 0,
      "statut": "planifie",
      "is_manual": true,
      "override_reason": null,
      "poste_id": 10,
      "equipe_id": 5
    }
  ],
  "affected_assignments": []
}
```

**Response 409** (conflit `CONFLICT_MAX_DAILY_HOURS` ou `CONFLICT_REST_MIN`, override possible)
```json
{
  "detail": "Repos quotidien insuffisant (8h00 < 10h00 requis) par rapport au créneau du 2026-12-21 (19-07)",
  "code": "CONFLICT_REST_MIN",
  "field": null,
  "context": {
    "override_possible": true,
    "conflicts": [
      {
        "code": "CONFLICT_REST_MIN",
        "detail": "Repos quotidien insuffisant (8h00 < 10h00 requis) par rapport au créneau du 2026-12-21 (19-07)",
        "context": {
          "rest_minutes": 480,
          "min_rest_minutes": 600,
          "conflict_date": "2026-12-21",
          "conflict_demi_journee": "19-07"
        }
      }
    ]
  }
}
```

**Override** : renvoyer la requête avec `"override": true, "override_reason": "Urgence opérationnelle"`. Si `override = true` et que `override_reason` est vide ou absent, l'API renvoie **`422 OVERRIDE_REASON_REQUIRED`** (`field: "override_reason"`).

### POST /assignments/bulk

Crée ou met à jour en masse des créneaux manuels sur une période pour un agent donné (max **366 jours**).

**Request (`AssignmentBulkRequest`)**
| Champ | Type | Défaut | Description |
|-------|------|--------|-------------|
| user_id | int | requis | Identifiant de l'agent |
| date_debut | date | requis | Date de début incluse |
| date_fin | date | requis | Date de fin incluse (max **366 jours**) |
| demi_journees | list[string] | requis | Demi-journées ciblées (`"07-19"`, `"19-07"`) |
| type_horaire_id | int | requis | Type d'horaire à affecter |
| plan_journalier_id | int \| null | optionnel | Roulement journalier source (mode pré-rempli, sans rond jaune) |
| custom_group_id | string \| null | optionnel | Identifiant de groupe pour un créneau sur mesure multi-jours |
| heure_debut | time | — | Heure de début |
| heure_fin | time | — | Heure de fin |
| mode | `"per_day" \| "continuous"` | `"per_day"` | `"per_day"` répète les créneaux sur chaque jour de la plage ; `"continuous"` découpe un intervalle continu `date_debut + heure_debut → date_fin + heure_fin` par demi-journée de 12h via `slice_interval_to_half_days` |
| ecraser_existants | bool | `false` | Écrase les créneaux planifiés existants sur la période (la règle additive `HS` reste appliquée : un créneau `HS` ne rogne pas les créneaux non-`HS`) |

```json
{
  "user_id": 1,
  "date_debut": "2026-12-22",
  "date_fin": "2026-12-26",
  "demi_journees": ["07-19"],
  "type_horaire_id": 10,
  "heure_debut": "07:00:00",
  "heure_fin": "19:00:00",
  "mode": "per_day",
  "ecraser_existants": true
}
```

**Response 200 (`AssignmentBulkOut`)**
```json
{
  "created": 3,
  "updated": 2,
  "skipped": 0,
  "assignments": [
    {
      "id": 105,
      "user_id": 1,
      "date": "2026-12-22",
      "demi_journee": "07-19",
      "type_horaire_id": 10,
      "heure_debut": "07:00:00",
      "heure_fin": "19:00:00",
      "statut": "planifie",
      "is_manual": true
    }
  ]
}
```

### PUT /assignments/{id}

Modifie partiellement un créneau existant (`type_horaire_id?`, `plan_journalier_id?`, `custom_group_id?`, `apply_to_group?`, `statut?`, `date_debut?`, `date_fin?`, `heure_debut?`, `heure_fin?`, `check_conflicts?`, `override`, `override_reason?`).

- Positionne `is_manual = true`.
- `plan_journalier_id` : permet de basculer entre un **roulement journalier** (pré-rempli, sans rond jaune) et un créneau **sur mesure** (`null`, avec rond jaune).
- `apply_to_group` (`bool`, optionnel) : lorsqu'il vaut `true` sur un créneau portant un `custom_group_id`, applique la modification à l'ensemble du groupe de créneaux sur mesure multi-jours.
- Applique le découpage automatique strict par demi-journée de 12h (`07:00–19:00` et `19:00–07:00`) via `slice_interval_to_half_days` lorsque l'intervalle modifié déborde sur une autre demi-journée ou plusieurs jours.
- Applique l'auto-rognage/fractionnement en cas de chevauchement partiel avec d'autres créneaux de la même demi-journée (hors `HS`, qui reste additif et ne rogne pas les créneaux non-`HS`).
- `check_conflicts` (`bool`, défaut `true`) permet de contrôler la détection de conflits et la justification d'override (`409` / `422 OVERRIDE_REASON_REQUIRED`) ; l'UI passe temporairement `false`.
- Retourne `200 OK` (`AssignmentOut`) incluant `cell_assignments` (créneaux résultants de la demi-journée) et `affected_assignments` (ensemble des créneaux affectés sur l'intervalle).

### DELETE /assignments/{id}

Supprime le créneau de planning existant et retourne **`204 No Content`**.

**Query param optionnel** : `delete_group=true` — supprime l'ensemble des créneaux partageant le même `custom_group_id` (créneau sur mesure multi-jours groupé).

---

## 4. Administration — Référentiels

### GET /admin/setup-status

État d'avancement du parcours administrateur (`/admin/parcours`) et vérification des prérequis des chaînes **Organisation** (`Service → Département → Équipe → Postes → Agents`) et **Roulements** (`Types d'horaire → Roulements journaliers → Plans de roulement`).

**Note dashboard** : L'objet `AdminDashboardCounts` expose le compteur `services` (remplace `sites`).

### CRUD /admin/services

Gestion services (table `services`).

**Champs** : code, nom, fuseau_horaire, adresse

### CRUD /admin/departements

Gestion départements. **Prérequis** : ≥ 1 Service.

**Champs** : code, nom, service_id, `ordre` (`int >= 0`, saisie libre `step=1`, défaut `10`), date_cloture (tri : `(service_nom ASC, ordre ASC, nom ASC, id ASC)` ; `couleur` retiré)

### CRUD /admin/equipes

Gestion équipes. **Prérequis** : ≥ 1 Département.

**Champs** : nom (unique par `(departement_id, nom)`), description, departement_id, departement_nom, `service_id`, `service_nom`, couleur, `ordre` (`int >= 0`, saisie libre `step=1`, défaut `10`), `manager_ids` (`list[int]`, multi-managers via `team_managers`), `managers` (`list[{id, matricule, nom, prenom}]`), `manager_id` / `manager_nom` (rétrocompatibilité : premier manager et noms joints par `, `), effectif_cible (tri : `(ordre ASC, nom ASC, id ASC)` ; filtre query param `service_id` disponible sur `GET /admin/equipes` ; `code`, `date_cloture` et filtre `include_closed` retirés)

#### Composition d'équipe (`EquipePoste`, `AffectationAgentPoste`, `AffectationPlanPoste`)

Depuis la migration `0018_ep_multi_and_jf_flag`, un même poste peut être associé plusieurs fois à une même équipe. Chaque instance est identifiée par `equipe_poste_id` (`equipe_postes.id`) et porte la case `appliquer_jours_feries` (remplaçant l'association unitaire des jours fériés).

- `GET /admin/equipes/{id}/composition` — liste enrichie des instances de postes rattachées (`equipe_postes`, tri `(ordre ASC, nom ASC, id ASC)`) avec, pour chaque instance :
  - `id` (`equipe_poste_id`), `poste_id`, `nom`, `ordre` (`int >= 0`), `appliquer_jours_feries` (`bool`)
  - `agents` — affectations actives / à venir (`date_fin` null ou `>= today`)
  - `agents_historique` — affectations passées (`date_fin < today`)
  - `plans_roulement` — affectations de plan actives / à venir (sans champ `type`)
  - `plans_roulement_historique` — affectations de plan passées (`date_fin < today`, sans champ `type`)
- `POST /admin/equipes/{id}/postes` — rattacher une nouvelle instance d'un poste existant à l'équipe (`{"poste_id": 10, "ordre": 10, "appliquer_jours_feries": false}` ; doublons autorisés)
- `PUT /admin/equipes/{id}/equipe-postes/{equipe_poste_id}` — mettre à jour `ordre` et/ou `appliquer_jours_feries` (déclenche une synchronisation immédiate des créneaux auto-générés si `appliquer_jours_feries` change ; retourne `synced_assignments`)
- `DELETE /admin/equipes/{id}/equipe-postes/{equipe_poste_id}` — détacher une instance de poste de l'équipe
- `POST /admin/equipes/{id}/equipe-postes/{equipe_poste_id}/agents` — affecter un agent à une instance de poste (`user_id`, `date_debut`, `date_fin` nullable ; anti-chevauchement **par agent** ET **par `equipe_poste_id`** → `409 CONFLICT_OVERLAP`)
- `PUT /admin/equipes/{id}/affectations/{affectation_id}` — modifier ou clôturer une période d'affectation agent↔poste sans supprimer l'historique (anti-chevauchement par agent et par `equipe_poste_id` → `409 CONFLICT_OVERLAP`)
- `DELETE /admin/equipes/{id}/affectations/{affectation_id}` — supprimer une affectation agent↔poste d'équipe
- `POST /admin/equipes/{id}/equipe-postes/{equipe_poste_id}/plans-roulement` — affecter un plan de roulement à une instance de poste (`plan_roulement_id`, `date_debut`, `date_fin` nullable ; anti-chevauchement par `equipe_poste_id`, même `service_id`)
- `PUT /admin/equipes/{id}/affectations-plan/{id}` — modifier ou clôturer une période d'affectation plan↔poste sans supprimer l'historique
- `DELETE /admin/equipes/{id}/affectations-plan/{id}` — supprimer une affectation plan↔poste
- **Compatibilité legacy** : `PUT/DELETE /admin/equipes/{id}/postes/{poste_id}` et `POST .../agents` / `.../plans-roulement` restent acceptés uniquement s'il n'existe qu'une seule instance du poste dans l'équipe ; sinon → `409 AMBIGUOUS_POSTE`.

### CRUD /admin/postes

Gestion postes (indépendants et réutilisables entre équipes).

**Champs** : nom (unique), description (`code`, `date_cloture`, filtre `include_closed` et `couleur` retirés ; l'ordre d'affichage est porté par `EquipePoste.ordre`)

### CRUD /admin/agents

Gestion agents.

**Champs** : matricule, nom, prenom, email, `statut` (`executant` « Agent » / `maitrise` « Maîtrise » / `encadrant` « Cadre »), type_agent, `role` (`admin` « Admin » / `cadre` « Cadre » / `manager` « Manager » / `agent` « Exécutant »), `service_id`, `departement_id`, `equipe_id`, `date_depart`

**Propriétés lecture seule en réponse** : `service_nom`, `acces_planning` (dérivé automatiquement du `role`).

**Note** : Les valeurs techniques `statut` et `role` sont inchangées côté API/DB (seuls les libellés affichés côté UI changent). `date_depart` reste strictement réservée au départ de l'entreprise (utiliser `/transfer` pour une mutation). Les champs `manager` (bool), `cadre` (bool), `eligible_derogation_60h`, `quotite`, `contrat_heures`, `is_cadre_astreinte`, `is_chef_centrale`, `is_delegataire_chef`, `is_top5`, `n_chambre` et `arret_navette` ne sont PAS présents sur Agent.

#### Agent système `POSTE_VACANT`

Compte spécial protégé matérialisant les postes non pourvus dans les équipes (`User.is_vacant_placeholder = true`, matricule `POSTE_VACANT`) :
- **Multi-équipes / multi-postes** : sur `affectations_agent_poste`, `allow_multi_poste = true` permet à `POSTE_VACANT` d'être affecté simultanément à plusieurs couples `(equipe_id, poste_id)`. La contrainte d'exclusion GiST `ex_aff_agent_poste_user_period` est une **contrainte partielle** qui exclut les lignes `allow_multi_poste = true` (la contrainte `ex_aff_agent_poste_slot_period` reste active pour garantir un seul occupant par poste).
- **Génération automatique** : lors de la génération / régénération du planning, tous les créneaux présents dans le plan de roulement appliqué par défaut pour `POSTE_VACANT` (quelle que soit leur catégorie : `travail`, `astreinte` ou `repos`) sont automatiquement remplacés par le type d'horaire **`PV`** (Poste Vacant) ; seuls les jours sans roulement restent vides et les surcharges manuelles sont conservées selon `conserver_modifications`.
- **Exposition planning** : exclu de `GET /planning/meta` → `agents`, affiché dans `GET /planning/departement` en **lignes séparées par `(equipe_id, poste_id)`** portant `is_vacant_placeholder = true`.
- **Protections** : authentification refusée (`401` sur `POST /auth/login`), **suppression et mutation refusées** côté API admin.

#### Historique et mutation d'agent (Option A)

- `GET /api/v1/admin/agents/{id}/affectations` : retourne l'historique et les affectations en cours d'un agent (avec `service`, `departement`, `equipe`, `poste`, `date_debut`, `date_fin`, `active`).
- `POST /api/v1/admin/agents/{id}/transfer` : mute un agent vers un nouveau service (et optionnellement département, équipe, poste) à une date d'effet.
  - **Request** :
    ```json
    {
      "service_id": 2,
      "departement_id": 5,
      "equipe_id": 8,
      "poste_id": 12,
      "date_effet": "2027-01-01"
    }
    ```
    (`departement_id`, `equipe_id` et `poste_id` sont optionnels.)
  - **Règles métier** :
    - clôture automatique à `date_effet - 1 jour` des affectations actives débutant `< date_effet` ;
    - rejet `409 CONFLICT_OVERLAP` si une affectation débute `>= date_effet` ou si le poste cible est déjà occupé ;
    - création optionnelle de la nouvelle affectation à `date_effet` (si `poste_id` est fourni) ;
    - mise à jour du rattachement courant (`effective_immediately = true` si `poste_id` est nul ou `date_effet <= today`).
    - `date_depart` reste strictement réservée au départ de l'entreprise.

### Verrouillage des suppressions & détachement de liaisons

Les FKs `users.service_id`, `users.departement_id` et `users.equipe_id` sont en `RESTRICT` (plus de `SET NULL` silencieux). En cas de liaison active, `DELETE` retourne `409 CONFLICT_IN_USE` enrichi (`context.entity`, `context.entity_id`, `context.can_close`, `context.links`). Sur `equipe` et `poste`, `can_close` vaut `false` et les libellés d'éléments liés (`items[].label`) utilisent `nom` au lieu de `code`.

Endpoints de détachement / réaffectation préalable :
- `POST /admin/services/{id}/detach-links`
- `POST /admin/departements/{id}/detach-links`
- `POST /admin/equipes/{id}/detach-links`
- `POST /admin/postes/{id}/detach-links`
- `POST /admin/agents/{id}/detach-links`
- `POST /admin/plans-roulement/{id}/detach-links`
- `POST /admin/jours-feries/{id}/detach-links`

### CRUD /admin/types-horaire

Gestion types horaire.

**Champs** : `code`, `nom`, `couleur`, `utilisable_dans_roulement`, `categorie` (`"travail"` | `"repos"` | `"astreinte"`, migration `0019_shift_type_categorie`), `est_heure_repos` (`bool`, synchronisé automatiquement avec `categorie == "repos"`).

**Migration `0019_shift_type_categorie`** : les astreintes (`AD`, `AS`, `AS_SITE`, `AS_DOM`) sont classées en `categorie = "astreinte"` (`est_heure_repos = false`) ; les types précédemment marqués `est_heure_repos = true` passent en `categorie = "repos"` (`CP`, `JF`, `RC`, `AI`, `M`, `NS`, `CPP`, `CS`, `G`, `PV`, `FERIE`).

### CRUD /admin/plans-journalier

Gestion des **roulements journaliers** (route technique `/api/v1/admin/plans-journalier` et UI `/admin/plans-journalier` conservées, intitulé affiché : **Roulements journaliers**). **Prérequis** : ≥ 1 Service et ≥ 1 Type d'horaire.

**Champs** : `nom`, `description`, `type_horaire_id` (doit avoir `utilisable_dans_roulement = true`, sinon `422 SHIFT_TYPE_NOT_ROTATION_ELIGIBLE`), `heure_debut`, `heure_fin`, `pause_debut` (`time | null`, optionnel), `pause_fin` (`time | null`, optionnel), `service_id`

**Validation de la pause** :
- Les **2 bornes** (`pause_debut` et `pause_fin`) doivent être renseignées ensemble ou laissées toutes deux à `null` (`422` si une seule borne est fournie).
- La plage de pause doit être strictement incluse dans l'intervalle `[heure_debut, heure_fin]` du roulement journalier, y compris pour un créneau de nuit traversant minuit (ex. `19:00 → 07:00`).
- La durée de travail effective (`durée totale - durée pause`) doit être strictement supérieure à `0`.

**Propriétés lecture seule en réponse (`PlanJournalierOut`)** : `service_code` (en plus des autres informations de service), `duree_pause_minutes` (`int`), `duree_travail_minutes` (`int`).

### CRUD /admin/plans-roulement

Gestion des plans de roulement (multi-semaines `1–52`, exploitation 24h/24). **Prérequis** : ≥ 1 Service et ≥ 1 Roulement journalier éligible roulement.

**Champs** : `nom`, `description`, `duree_semaines`, `sequence`, `service_id` (les champs `type` et `temps_pause`, ainsi que le filtre `type`, sont supprimés — les pauses sont portées par les roulements journaliers).

**Format de `sequence`** :
```json
[
  {
    "semaine": 1,
    "jours": [
      {"jour": 1, "plan_journalier_ids": [10, 12]},
      {"jour": 2, "plan_journalier_ids": []}
    ]
  }
]
```
- Chaque jour accepte 0, 1 ou plusieurs roulements journaliers dans `plan_journalier_ids`, sans doublon d'ID sur un même jour.
- **Compatibilité legacy** : côté validation d'entrée, `plan_journalier_id` est automatiquement converti en `plan_journalier_ids`.

---

## 5. Affectations périodiques (`/api/v1/admin/affectations`)

Accès réservé à `admin`. L'intégrité temporelle est garantie en base PostgreSQL par l'extension `btree_gist` et 3 contraintes `EXCLUDE USING gist` (migration `0008_affectations_exclusions`) :
- `ex_aff_agent_poste_user_period` : un seul poste à la fois par agent sur une période (**contrainte partielle** : ignore les lignes `allow_multi_poste = true` réservées à l'agent système `POSTE_VACANT`) ;
- `ex_aff_agent_poste_slot_period` : un seul agent à la fois par `(equipe_id, poste_id)` sur une période ;
- `ex_aff_plan_poste_slot_period` : un seul plan de roulement à la fois par `(equipe_id, poste_id)` sur une période.

Tout chevauchement (détecté en applicatif ou via `IntegrityError` d'exclusion DB) renvoie **`409 CONFLICT_OVERLAP`**.

### GET /admin/affectations

Liste paginée et filtrée des affectations périodiques `agent_postes` et `plan_postes`.

**Query params** : `kind` (`"all" | "agent_poste" | "plan_poste"`), `service_id`, `departement_id`, `equipe_id`, `poste_id`, `user_id`, `plan_roulement_id`, `status` (`"all" | "active" | "upcoming" | "past"`), `search`, `page` (`1`), `page_size` (`20`, max `200`).

### POST /admin/affectations/agent-poste

Affecter un agent à un poste d'équipe sur période (`201 Created`). Met également à jour le rattachement courant de l'agent si la période couvre la date du jour.

**Request**
```json
{
  "user_id": 1,
  "poste_id": 10,
  "equipe_id": 5,
  "date_debut": "2026-01-01",
  "date_fin": null
}
```

### PUT /admin/affectations/agent-poste/{affectation_id}

Modifier les dates (`date_debut`, `date_fin`) d'une affectation agent→poste existante (`409 CONFLICT_OVERLAP` en cas de chevauchement, `422 VALIDATION_ERROR` si `date_fin < date_debut`).

### DELETE /admin/affectations/agent-poste/{affectation_id}

Supprimer une affectation agent→poste (`204 No Content`).

### POST /admin/affectations/plan-poste

Affecter un plan de roulement à un poste d'équipe sur période (`201 Created`). Le plan doit appartenir au même `service_id` que l'équipe (`422 PLAN_ROULEMENT_SERVICE_MISMATCH` sinon).

### PUT /admin/affectations/plan-poste/{affectation_id}

Modifier les dates (`date_debut`, `date_fin`) d'une affectation plan→poste existante (`409 CONFLICT_OVERLAP` en cas de chevauchement).

### DELETE /admin/affectations/plan-poste/{affectation_id}

Supprimer une affectation plan→poste (`204 No Content`).

### CRUD /admin/affectations/agent-arret

Affectation périodique agent → arrêt navette (table `affectations_agent_arret`, contrainte d'exclusion GiST `ex_aff_agent_arret_user_period`). Réservé à `admin`. Rejette `POSTE_VACANT` (`422 VACANT_AGENT_NOT_ALLOWED`), `date_fin < date_debut` (`422 VALIDATION_ERROR`) et tout chevauchement pour un agent (`409 CONFLICT_OVERLAP`).

- `GET /admin/affectations/agent-arret` (filtres `service_id`, `user_id`, `arret_navette_id`, `status`: `active`/`upcoming`/`past`, `search`, `page`, `page_size`)
- `POST /admin/affectations/agent-arret` (`201 Created`)
- `PUT /admin/affectations/agent-arret/{id}` (`arret_navette_id`, `date_debut`, `date_fin`)
- `DELETE /admin/affectations/agent-arret/{id}` (`204 No Content`)

**Request (`POST`)**
```json
{
  "user_id": 1,
  "arret_navette_id": 3,
  "date_debut": "2026-01-01",
  "date_fin": null
}
```

### CRUD /admin/affectations/agent-chambre

Affectation périodique agent → chambre (table `affectations_agent_chambre`, 2 contraintes d'exclusion GiST : `ex_aff_agent_chambre_user_period` — 1 chambre max par agent, et `ex_aff_agent_chambre_room_period` — 1 agent max par chambre). Réservé à `admin`. Rejette `POSTE_VACANT` (`422 VACANT_AGENT_NOT_ALLOWED`), `date_fin < date_debut` (`422`) et tout chevauchement (`409 CONFLICT_OVERLAP`).

- `GET /admin/affectations/agent-chambre` (filtres `service_id`, `user_id`, `chambre_id`, `status`, `search`, `page`, `page_size`)
- `POST /admin/affectations/agent-chambre` (`201 Created`)
- `PUT /admin/affectations/agent-chambre/{id}`
- `DELETE /admin/affectations/agent-chambre/{id}` (`204 No Content`)

---

## 6. Jours fériés

### CRUD /admin/jours-feries

Gestion du référentiel des jours fériés (table `jours_feries`), répartis en **2 catégories distinctes** :
- **`date_annuel`** (fixe annuel récurrent sans année) : `jour` (`1..31`), `mois` (`1..12`), `date: null`. Validation calendaire sur année bissextile `2024` (`29/02` autorisé ; `30/02`, `31/02`, `31/04` rejetés en `422`).
- **`chome_specifique`** (spécifique daté) : `date` (`YYYY-MM-DD`), `jour: null`, `mois: null`.

- `GET /admin/jours-feries` — liste paginée des jours fériés, triée : `date_annuel` d'abord par `(mois ASC, jour ASC, nom ASC, id ASC)`, puis `chome_specifique` par `(date ASC, nom ASC, id ASC)`
- `POST /admin/jours-feries` — créer un jour férié et synchroniser immédiatement les créneaux auto-générés (`synced_assignments` dans la réponse ; auto-crée le type d'horaire `FERIE` si absent)
- `GET /admin/jours-feries/{id}` — détail d'un jour férié
- `PUT /admin/jours-feries/{id}` — modifier un jour férié et synchroniser immédiatement les créneaux auto-générés (`synced_assignments`)
- `DELETE /admin/jours-feries/{id}` — supprimer un jour férié (`204`, restaure automatiquement les créneaux `FERIE` auto-générés vers leur `plan_journalier.type_horaire_id`)
- `POST /admin/jours-feries/{id}/detach-links` — nettoyage éventuel d'anciens liens résiduels

**Champs** : `nom`, `type` (`date_annuel` / `chome_specifique`), `jour` (`1..31` ou `null`), `mois` (`1..12` ou `null`), `date` (`YYYY-MM-DD` ou `null`), `service_id` (`int` ou `null`), `synced_assignments` (`int`, en écriture)

**Application aux postes** : pilotée par la case `appliquer_jours_feries` sur chaque instance `equipe_postes` (`PUT /admin/equipes/{id}/equipe-postes/{equipe_poste_id}`).

**Seed CLI Nouvelle-Calédonie (Code du travail NC art. Lp. 232-1)** :
- `python -m app.cli seed-jours-feries [--start-year 2026 --end-year 2030]` (idempotent)
- Charge les **12 jours fériés légaux NC** :
  - **9 fixes annuels (`date_annuel`, globaux)** : 1er janvier (Jour de l'An), 1er mai (Fête du Travail), 8 mai (Victoire 1945), 14 juillet (Fête nationale), 15 août (Assomption), 24 septembre (Fête de la Citoyenneté), 1er novembre (Toussaint), 11 novembre (Armistice 1918), 25 décembre (Noël).
  - **3 mobiles spécifiques (`chome_specifique`, globaux, calculés depuis Pâques)** : Lundi de Pâques (+1j), Jeudi de l'Ascension (+39j), Lundi de Pentecôte (+50j).

---

## 7. Transport (optionnel)

### CRUD /admin/arrets-navette

Gestion des arrêts navette (table `arrets_navette`, unicité `(service_id, nom)`, `admin` uniquement). Garde `409 CONFLICT_IN_USE` si référencé par une affectation agent→arrêt ou un trajet.

**Champs** : `nom`, `adresse`, `service_id`, `actif` (réponse inclut `service_nom`, `service_code`).

### CRUD /admin/trajets

Gestion des trajets navette (tables `trajets`, `trajet_parents`, `trajet_arrets`, `trajet_horaires`, unicité `(service_id, nom)`, `admin` uniquement). Les chargements de référentiels côté UI respectent la limite backend `page_size <= 200` via pagination complète (`fetchAllPages`).

**Champs création / mise à jour** :
- `nom`, `direction` (`vers_centrale` — affiché « Vers service » / `vers_domicile` — affiché « Vers domicile »), `service_id`, `actif`.
- `parent_trajet_ids` (`int[] | null`, prioritaire sur `parent_trajet_id` legacy) : un ou plusieurs trajets parents de même service et même direction (ex. deux navettes convergeant vers un même relais ; 1 niveau max ; erreurs `404 NOT_FOUND`, `422 TRAJET_PARENT_CYCLE`, `422 TRAJET_PARENT_DEPTH_EXCEEDED`, `422 TRAJET_PARENT_HAS_CHILDREN`, `422 TRAJET_PARENT_SERVICE_MISMATCH`, `422 TRAJET_PARENT_DIRECTION_MISMATCH`, `422 TRAJET_PARENT_MODIFICATION_BLOCKED`). `trajets.parent_trajet_id` reste synchronisé sur le premier parent.
- `temps_vers_service_minutes` (`int`, `0..1440`) : conservé côté schéma/API (défaut `0`, utilisé pour le temps `Relais parent → 1er arrêt` en `vers_domicile` pour un trajet fille). L'enchaînement horaire est chronologique (`Parent(s) → Relais → Enfant`) dans les deux sens : la correspondance au relais vaut l'arrivée du parent (`heure_depart_effective + duree_totale`), ou l'arrivée la plus tardive en cas de multi-parents convergeant sur la même `heure_sur_site`.
- `arrets` (`{arret_navette_id, ordre?, temps_precedent_minutes}[]`) : prioritaire sur `arrets_ordonnes` (legacy) ; sans doublon (`422`), même service (`422 ARRET_SERVICE_MISMATCH`), 1er arrêt normalisé à `0 min`.
- `horaires` (`{heure_sur_site, heure_depart_theorique?}[]`) : sans doublon d'`heure_sur_site` à la minute près (`422`) ; `heure_depart` (legacy) conservé synchronisé.

**Réponse (`TrajetOut`)** : inclut en plus de `arrets_ordonnes`/`arrets_details` (`{id, nom, actif, ordre, temps_precedent_minutes}[]`) les champs `parent_trajet_id`, `parent_trajet_nom`, `parent_trajet_ids`, `parents` (`{id, nom, actif}[]`), `enfants`, `temps_vers_service_minutes`, `duree_totale_minutes`, `horaires` (horaires propres) et `horaires_effectifs` (propres ou hérités de l'union triée des parents avec `heure_depart_calculee`, `heure_depart_effective`, `is_manual_override`, `inherited_from_parent`, `heure_correspondance`, `passages_arrets[]`).

**Suppression (`DELETE /admin/trajets/{id}`)** : verrouillée en `409 CONFLICT_IN_USE` (groupe `trajets_filles`) si le trajet est référencé comme parent (via `trajet_parents` ou `parent_trajet_id`) par au moins un trajet fille.

### CRUD /admin/affectations/agent-arret

Gestion des affectations périodiques agent → arrêt navette (table `affectations_agent_arret`, contrainte GiST anti-chevauchement `ex_aff_agent_arret_user_period`, `admin` uniquement).

- **`POST /admin/affectations/agent-arret`** : accepte `user_id`, `arret_navette_id`, `date_debut`, `date_fin?` et `close_previous` (`bool`, défaut `false`). Lorsque `close_previous=true`, si l'agent possède une affectation ouverte (`date_fin IS NULL`) débutant strictement avant `date_debut`, celle-ci est clôturée atomiquement à `date_debut - 1 jour` avant l'insertion (après vérification préalable de tout autre conflit).
- **Conflit `409 CONFLICT_OVERLAP`** : retourne un message détaillé citant l'agent, le nom de l'arrêt navette et les dates exactes de la période en conflit (`à partir du DD/MM/YYYY` ou `du DD/MM/YYYY au DD/MM/YYYY`).

### GET /admin/transport/config & PUT /admin/transport/config/{service_id}

Configuration e-mails et planification de génération automatique transport par service (table `transport_configs`, `admin` uniquement).
- `GET` accepte `?service_id=` et retourne les valeurs par défaut non persistées si le service n'est pas encore configuré, incluant `service_fuseau_horaire`, `auto_generate_enabled` (`true`), `auto_generate_frequency` (`daily` | `every_12h` | `every_6h` | `weekly`, défaut `daily`), `auto_generate_time` (défaut `00:00:00`), `auto_generate_weekday` (`0=lundi..6=dimanche`), `horizon_mois` (défaut `2`, `M` et `M+1`), `purge_previous_months` (défaut `true`), `last_auto_generated_at`, `last_auto_generate_summary` et `next_auto_generate_at`.
- `PUT` effectue un upsert **partiel** (`exclude_unset=True`) afin que l'onglet Emails et l'onglet Règles de génération ne s'écrasent pas mutuellement.

### POST /admin/transport/auto-generate/run

Exécute immédiatement la régénération automatique (bypass du planificateur) pour un service (`service_id`) ou tous les services actifs (`service_id: null`), sur `[jour J, fin M+horizon_mois-1]`, avec purge optionnelle des mois antérieurs (`< 1er du mois M`) et conservation des modifications manuelles (`conserver_modifications`, défaut `true`). **RBAC** : `admin` uniquement.

### GET /transport

Liste des transports planifiés triée par `(date ASC, type ASC, user_nom ASC, user_prenom ASC, id ASC)` (défaut : mois courant, max 366j).

**Query params** : `service_id`, `equipe_id`, `user_id`, `arret_navette_id`, `type` (`aller` / `retour`), `statut` (`planifie` / `confirme` / `annule`), `date_debut`, `date_fin`.

**RBAC** : `admin` (global), `cadre` (son service), `manager` (ses équipes), `agent` (soi-même uniquement).

### POST /transport/generate

Génère (ou simule avec `dry_run=true`) les navettes `aller` et `retour` à partir des créneaux **sur site** (hors `annule`/`absent`, hors `POSTE_VACANT`, `categorie == 'travail'` hors `JTT`/`FE`/`MI` ou code `AS`/`NS` ; `AD` est considéré hors site) et des affectations `affectations_agent_arret`.
- **Flag `PlanRoulement.est_quart`** :
  - `true` (`QUART`, ou repli si aucun plan rattaché) : aller au début de la série (`J-1` hors site), retour à la date/heure réelle de fin de série (`J+1` hors site, ex. `J+1 07:00` après une nuit), ancré visuellement sur `display_date` / `display_demi_journee`.
  - `false` (hors `QUART`) : aller si `J-1` hors site ou nuit `J-1` hors site avec début `07:45` ; retour si `J+1` hors site ou nuit `J` hors site avec fin en journée (`07:01`–`18:59`) correspondant à une `heure_sur_site` de trajet `vers_domicile`.
- **Relais partagés** : priorité aux trajets fille en `vers_centrale` et aux trajets parent en `vers_domicile`.
- **Mode strict** : lorsqu'un service dispose de trajets avec `TrajetHoraire`, les créneaux sans `heure_sur_site` correspondante ne génèrent pas de navette (`skipped_no_trajet`, `unmatched_samples`). Les trajets legacy sans `horaires` restent en repli.

**RBAC** : `admin` / `cadre` (son service) / `manager` (ses équipes) ; `agent` → `403`.

**Body** : `service_id`, `date_debut`, `date_fin` (max 366j), `equipe_ids?`, `conserver_modifications` (défaut `true`), `dry_run` (défaut `false`).

**Response 200 (`TransportGenerateOut`)** : `service_id`, `date_debut`, `date_fin`, `dry_run`, `to_create`, `to_update`, `to_delete`, `preserved`, `skipped_no_arret`, `skipped_no_trajet`, `unmatched_samples`, `total_targeted`.

### GET /transport/daily-lists

Retourne les listes journalières regroupées par `date` (uniquement les jours ayant au moins un transport non annulé, avec `temporal_status`: `past` | `today` | `future`) → créneau `(heure_sur_site, type, is_past)` → `trajets` (parents puis filles, avec `correspondance_count` / `correspondance_sources` parent ↔ fille ; libellé `Navette manuelle` pour les trajets manuels hors ligne) → `arrets` ordonnés avec **uniquement les arrêts desservis (≥ 1 passager)**, `heure_passage` et `passagers`. Mêmes filtres et RBAC strict que `GET /transport`.

### POST /transport, PUT /transport/{id}, DELETE /transport/{id}

CRUD manuel (`is_manual = true`, RBAC Manager+, `409 CONFLICT_DUPLICATE` sur `(user_id, date, type)`, rejet `POSTE_VACANT` `422`, cohérence `service_id` de l'arrêt/trajet). Accepte aussi `heure_sur_site`, `display_date`, `display_demi_journee` (à défaut `display_date = date` et `display_demi_journee` déduite de `heure_sur_site`/`heure_estimee`).

*(Note : `GET /planning/meta` expose aussi `arrets_navette`, `trajets` et `agents[].arret_navette_id` pour la saisie manuelle de navette depuis `/planning`. `GET /planning/departement` expose `transports: PlanningTransportIndicatorOut[]` incluant `heure_sur_site`, `display_date`, `display_demi_journee`, `is_manual`, `commentaire` pour les trajets non annulés ; `GET /export/pdf?type=transport` génère les listes journalières structurées dès qu'il existe des `Transport` persistés, avec repli sur l'ancien tableau si aucun transport persisté.)*

---

## 8. Base Vie (optionnel)

### CRUD /admin/chambres

Gestion des chambres (table `chambres`, unicité `(service_id, nom)`, `admin` uniquement). Garde `409 CONFLICT_IN_USE` si utilisée par `affectations_agent_chambre` ou `mises_a_blanc`.

**Champs** : `nom`, `service_id`, `actif` (réponse inclut `service_nom`, `service_code`).

### GET /base-vie/mises-a-blanc

Liste des mises à blanc triée par `(date ASC, chambre_nom ASC, id ASC)` (défaut : mois courant, max 366j).

**Query params** : `service_id`, `chambre_id`, `user_id`, `statut` (`planifie` / `realise` / `annule`), `date_debut`, `date_fin`.

**RBAC** : `admin` (global), `cadre` (son service), `manager` (ses équipes), `agent` (soi-même uniquement).

### POST /base-vie/generate

Génère (ou simule avec `dry_run=true`) les mises à blanc de nettoyage la veille d'arrivée (`M` quand `A = M + 1j` travaillé et `M` non travaillé, hors `annule`/`absent`, `est_heure_repos = false`, hors `POSTE_VACANT`) en résolvant la chambre active via `affectations_agent_chambre` au jour `A`.

**RBAC** : `admin` / `cadre` (son service) / `manager` (ses équipes) ; `agent` → `403`.

**Body** : `service_id`, `date_debut`, `date_fin` (max 366j), `equipe_ids?`, `conserver_modifications` (défaut `true`), `dry_run` (défaut `false`).

**Response 200 (`BaseVieGenerateOut`)** : `service_id`, `date_debut`, `date_fin`, `dry_run`, `to_create`, `to_update`, `to_delete`, `preserved`, `skipped_no_chambre`, `total_targeted`.

### POST /base-vie/mises-a-blanc, PUT /base-vie/mises-a-blanc/{id}, DELETE /base-vie/mises-a-blanc/{id}

CRUD manuel (`is_manual = true`, RBAC Manager+, `409 CONFLICT_DUPLICATE` sur `(chambre_id, date)`).

*(Note : `GET /export/pdf?type=base-vie` résout la vraie chambre depuis `affectations_agent_chambre` et intègre les `MiseABlanc` persistées avec repli `"Non renseignée (Phase 6)"`.)*

---

## 9. Échanges et absences

### POST /exchanges

Créer demande échange.

### POST /exchanges/{id}/accept

Accepter échange.

### POST /exchanges/{id}/validate

Valider échange (manager).

### POST /absences

Déclarer absence.

### POST /absences/{id}/validate

Valider absence (manager).

---

## 10. RC

### GET /rc/{user_id}

Consulter compteur RC.

### POST /rc/transform

Transformer RC en CP (automatique ou manuel).

---

## 11. Exports

### GET /export/pdf

Exporte le planning, le listing transport, le listing base vie ou le suivi d'heures au format PDF binaire (ReportLab).

**Query params** :
- `type` : `"planning"` (défaut) | `"transport"` | `"base-vie"` | `"suivi"`
- `start_date` (`YYYY-MM-DD`, défaut : 1er jour du mois courant)
- `end_date` (`YYYY-MM-DD`, défaut : dernier jour du mois courant ; max **93 jours** pour `planning`, **366 jours** pour les autres types)
- Filtres de périmètre : `service_id`, `departement_id`, `equipe_id`, `poste_id`, `user_id`, `user_ids` (paramètre répétable pour `type=suivi`), `categorie` (`travail` | `repos` | `astreinte`, pour `type=suivi`)

**RBAC** : authentification obligatoire (`401`). Périmètre strict appliqué selon le rôle : `admin` (global), `cadre` (son service), `manager` (ses équipes), `agent` (ses propres données uniquement pour `planning` / `transport` / `base-vie` ; **`403 SUIVI_ACCESS_DENIED`** pour `type=suivi`). Tout filtre hors périmètre renvoie `403`.

**Templates PDF** :
- `planning` : A4 paysage, tableau agents × jours (`J`/`N`), pagination **14 jours max/page**, week-ends (`#e2e8f0`), jours fériés (`#fef3c7`), légende.
- `transport` : A4 portrait, colonnes date, créneau, agent, équipe, poste, arrêt navette (`"Non renseigné (Phase 6)"`), heure.
- `base-vie` : A4 portrait, colonnes date, chambre (`"Non renseignée (Phase 6)"`), agent, équipe, statut (`"Mise à blanc prévue"` / `"Présence"`).
- `suivi` : A4 paysage, 7 colonnes (`Agent`, `Matricule`, `Équipe`, `Travaillées (h)`, `Repos (h)`, `Total (h)`, `Détail types` au format `CODE: X.XXh (N cr.)`) et ligne **Totaux** (sans seuil hebdo HS).

**Response** : `200 OK`, `Content-Type: application/pdf`, `Content-Disposition: attachment; filename="..."`, `X-Content-Type-Options: nosniff`. Erreurs `422 VALIDATION_ERROR` si `end_date < start_date` ou période dépassée.

### GET /export/excel

**Query params** : `equipe_id`, `start_date`, `end_date`

**Response** : XLSX binaire

### GET /export/ics

**Query params** : `user_id`

**Response** : ICS text/calendar

### GET /export/json

Dump complet de la base de données au format JSON strict `v1.0` (`format_version: "1.0"`, `exported_at`, `exported_by`, `config` non sensible, `data` contenant les 14 tables en ordre topologique : `services`, `departements`, `postes`, `shift_types`, `jours_feries`, `teams`, `users`, `plans_roulement_journalier`, `plans_roulement`, `equipe_postes`, `equipe_poste_jours_feries`, `affectations_agent_poste`, `affectations_plan_poste`, `assignments`).

**Sécurité** : Admin uniquement (`require_admin`, `401`/`403`). Whitelist stricte (`extra="forbid"`), **zéro secret** (`password_hash`, `ldap_bind_password`, `LDAP_BIND_PASSWORD`, `SECRET_KEY`, `DATABASE_URL`, `REDIS_URL` exclus). Log d'audit structuré `EXPORT_JSON` (`planning_pe.audit`).

**Response** : `200 OK`, `Content-Type: application/json; charset=utf-8`, `Content-Disposition: attachment; filename="planning_pe_export_YYYY-MM-DD.json"`, `X-Content-Type-Options: nosniff`, `Cache-Control: no-store`.

### POST /export/json/import

Restaure ou fusionne un dump JSON `v1.0` dans la base de données de façon atomique (`begin_nested()`).

**Sécurité** : Admin uniquement (`require_admin`, `401`/`403`). Validation stricte du schéma (`extra="forbid"`) et des références internes (doublons d'IDs, FKs, IDs dans `plans_roulement.sequence` → `422 INVALID_IMPORT_REFERENCES`). Log d'audit structuré `IMPORT_JSON` (`planning_pe.audit`).

**Query params** :
- `mode` : `"merge"` (défaut — upsert idempotent par clé naturelle avec remapping d'IDs et préservation des `password_hash`) | `"replace"` (exige ≥ 1 admin actif non-vacant sinon `422 IMPORT_NO_ADMIN`, préserve les `password_hash` par `matricule`, supprime en ordre inverse des FK, réinsère en 2 passes en conservant les IDs, puis réinitialise les séquences PostgreSQL via `setval`)
- `dry_run` : `bool` (défaut `false` — simule et annule systématiquement la transaction via rollback)

**Body** : dump JSON `v1.0` complet (`JsonExportDump`).

**Response 200 (`JsonImportOut`)** : `mode`, `dry_run`, `total_created`, `total_updated`, `total_skipped`, `tables` (`dict[table_name, {created, updated, skipped}]`). Erreurs `409 IMPORT_CONFLICT` (unicité/GiST) ou `422` (`INVALID_IMPORT_REFERENCES`, `IMPORT_NO_ADMIN`, `IMPORT_INTEGRITY_ERROR`).

---

## 12. Suivi activité

### GET /suivi/heures

Compteurs d'heures et de créneaux par agent, par équipe et par type d'horaire (les heures supplémentaires sont comptabilisées directement sous le type d'horaire `HS`, sans seuil hebdomadaire ni calcul de dépassement).

**Query params** : `start_date` (défaut : 1er du mois courant), `end_date` (défaut : dernier jour du mois courant, max 366j), `service_id`, `departement_id`, `equipe_id`, `user_id`, `user_ids` (paramètre répétable pour filtrer plusieurs agents), `type_horaire_id`, `categorie` (`travail` | `repos` | `astreinte`).

**RBAC** : **`manager`**, **`cadre`**, **`admin`** uniquement (`require_suivi_access`). `agent` reçoit **`403 SUIVI_ACCESS_DENIED`**. Exclut `POSTE_VACANT` et les statuts `annule` / `absent`.

**Règle repos sur mesure multi-jours** : tout créneau de repos (`categorie = "repos"`) saisi sans roulement journalier (`plan_journalier_id = null`) est intersecté avec le plan de roulement attendu de l'agent (hors jours OFF, pauses et jours fériés), et dédupliqué par quart couvert afin qu'un congé continu couvrant un quart de nuit ne compte qu'1 créneau. Les astreintes (`categorie = "astreinte"`) ne sont pas soumises à cette intersection et sont agrégées dans `heures_astreinte`.

**Response 200 (`SuiviHeuresOut`)**
```json
{
  "periode": {"start": "2026-12-01", "end": "2026-12-31"},
  "agents": [
    {
      "user_id": 1,
      "matricule": "E1001",
      "nom": "Dupont",
      "prenom": "Jean",
      "service_id": 1,
      "service_nom": "Centrale",
      "departement_id": 1,
      "departement_nom": "Conduite",
      "equipe_id": 1,
      "equipe_nom": "Quart A",
      "heures_travaillees": 156.0,
      "heures_repos": 12.0,
      "total_heures": 168.0,
      "jours_travailles": 15,
      "compteurs": [
        {"type_horaire_id": 1, "type_horaire_code": "JT", "type_horaire_nom": "Jour travaillé", "type_horaire_couleur": "#3B82F6", "est_heure_repos": false, "heures": 156.0, "minutes": 9360, "jours": 15, "creneaux": 15}
      ]
    }
  ],
  "par_equipe": [],
  "par_type_horaire": [],
  "totaux": {"nb_agents": 1, "heures_travaillees": 156.0, "heures_repos": 12.0, "total_heures": 168.0}
}
```

### GET /suivi/deviations

Liste déviations règles métier.

---

## 13. Administration système

### GET /admin/settings/ldap

Lire config LDAP.

### PUT /admin/settings/ldap

Modifier config LDAP.

### POST /admin/settings/ldap/test

Tester connexion LDAP.

### GET /admin/journal

Logs d'audit.

**Query params** : `user_id`, `date_debut`, `date_fin`, `action`

---

*Dernière mise à jour : 2026-12-23*
