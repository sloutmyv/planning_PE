# API Specification — Planning PE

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

Format erreur :
```json
{
  "detail": "Message explicite",
  "code": "CONFLICT_DOUBLE_ASSIGNMENT",
  "field": "date",
  "context": {}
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
    "manager": true,
    "cadre": false,
    "acces_planning": "ecriture_equipe",
    "equipe_id": 5,
    "departement_id": 2,
    "site_id": 1,
    "eligible_derogation_60h": false,
    "quotite": 100,
    "contrat_heures": 2100,
    "is_cadre_astreinte": false,
    "is_chef_centrale": false,
    "is_delegataire_chef": false,
    "is_top5": false
  }
}
```

**Note** : Le refresh token est renvoyé dans un **cookie httpOnly** (`Set-Cookie: refresh_token=...; HttpOnly; Secure; SameSite=Strict`), jamais dans le body JSON.

**Response 401**
```json
{
  "detail": "Matricule ou mot de passe incorrect",
  "code": "AUTH_INVALID"
}
```

### POST /auth/refresh

Refresh access token. Le refresh token est lu depuis le cookie httpOnly.

**Request** : Cookie `refresh_token` (automatique)

**Response 200** : nouveau access_token

### POST /auth/logout

Invalide les tokens (blacklist Redis + suppression cookie).

---

## 2. Planning

### GET /planning/departement

Vue département (page d'accueil).

**Query params**
| Param | Type | Défaut | Description |
|-------|------|--------|-------------|
| date | date | aujourd'hui | Jour de référence |
| departement_id | int | user.departement_id | Département |
| period | string | `1m` | `1j`, `1w`, `1m`, `3m` |
| equipe_id | int | — | Filtre équipe |
| poste_id | int | — | Filtre poste |
| type_horaire_id | int | — | Filtre type horaire |

**Response 200**
```json
{
  "period_start": "2026-12-01",
  "period_end": "2026-12-31",
  "departement": {"id": 2, "nom": "Exploitation", "code": "EXP"},
  "equipes": [
    {
      "id": 5,
      "nom": "Équipe A",
      "code": "EA",
      "couleur": "#3B82F6",
      "postes": [
        {
          "id": 10,
          "nom": "Opérateur",
          "agents": [
            {
              "id": 1,
              "matricule": "E2884",
              "nom": "Dupont",
              "prenom": "Jean",
              "n_chambre": "B204",
              "arret_navette": "Centre-ville",
              "assignments": [
                {"date": "2026-12-01", "demi_journee": "07-19", "type_horaire_code": "JT", "type_horaire_nom": "Jour travaillé", "type_horaire_couleur": "#3B82F6", "statut": "confirme"},
                {"date": "2026-12-01", "demi_journee": "19-07", "type_horaire_code": "REPOS", "type_horaire_nom": "Repos", "type_horaire_couleur": "#6B7280", "statut": "planifie"}
              ]
            }
          ]
        }
      ]
    }
  ],
  "deviations": [
    {"user_id": 1, "date": "2026-12-05", "regle": "REPOS_MIN", "detail": "Repos 10h non respecté"}
  ]
}
```

**Note** : `n_chambre` et `arret_navette` sont calculés par jointure sur les tables d'affectation périodiques (`AffectationAgentChambre`, `AffectationAgentArret`) à la date du planning.

### GET /planning/user/{user_id}

Planning individuel.

**Query params** : `start_date`, `end_date`

### POST /planning/generate

Générer planning à partir des plans roulement.

**Request**
```json
{
  "equipe_id": 5,
  "date_debut": "2026-01-01",
  "date_fin": "2026-12-31"
}
```

**Response 200**
```json
{
  "generated": 3650,
  "conflicts": []
}
```

### POST /planning/regenerate

Régénérer planning à partir d'une date.

**Request**
```json
{
  "equipe_id": 5,
  "date_debut": "2026-12-21",
  "conserver_modifications": true
}
```

**Response 200**
```json
{
  "regenerated": 180,
  "preserved": 12,
  "conflicts": []
}
```

---

## 3. Affectations (Assignments)

### POST /assignments

Créer/modifier une affectation (demi-journée).

**Request**
```json
{
  "user_id": 1,
  "date": "2026-12-22",
  "demi_journee": "07-19",
  "type_horaire_id": 3,
  "statut": "planifie",
  "override": false,
  "override_reason": null
}
```

**Response 201**
```json
{
  "id": 102,
  "user_id": 1,
  "date": "2026-12-22",
  "demi_journee": "07-19",
  "type_horaire": {"id": 3, "code": "JT", "nom": "Jour travaillé", "couleur": "#3B82F6"},
  "statut": "planifie",
  "created_by": 5,
  "created_at": "2026-12-20T10:30:00Z"
}
```

**Response 409** (conflit, override possible)
```json
{
  "detail": "Conflit : repos minimum 10h non respecté",
  "code": "CONFLICT_REST_MIN",
  "override_possible": true,
  "context": {
    "previous_end": "2026-12-21T23:00:00",
    "new_start": "2026-12-22T07:00:00",
    "rest_hours": 8
  }
}
```

**Override** : Renvoyer la requête avec `"override": true, "override_reason": "Urgence opérationnelle"`.

### PUT /assignments/{id}

Modifier une affectation.

### DELETE /assignments/{id}

Supprimer (soft delete).

---

## 4. Administration — Référentiels

### CRUD /admin/sites

Gestion sites.

**Champs** : code, nom, fuseau_horaire, adresse

### CRUD /admin/departements

Gestion départements.

**Champs** : code, nom, site_id, couleur, date_cloture

### CRUD /admin/equipes

Gestion équipes.

**Champs** : code, nom, description, departement_id, couleur, date_cloture, manager_id, effectif_cible

### CRUD /admin/postes

Gestion postes.

**Champs** : code, nom, description, couleur, date_cloture

### CRUD /admin/agents

Gestion agents.

**Champs** : matricule, nom, prenom, email, statut, type_agent, manager, cadre, acces_planning, eligible_derogation_60h, quotite, contrat_heures, is_cadre_astreinte, is_chef_centrale, is_delegataire_chef, is_top5, date_depart

**Note** : `n_chambre` et `arret_navette` ne sont PAS sur Agent. Utiliser les affectations périodiques.

### CRUD /admin/types-horaire

Gestion types horaire.

**Champs** : code, nom, couleur, utilisable_dans_roulement

### CRUD /admin/plans-journalier

Gestion plans roulement journalier.

**Champs** : nom, description, type_horaire_id, heure_debut, heure_fin, site_id

### CRUD /admin/plans-roulement

Gestion plans roulement.

**Champs** : nom, description, type, temps_pause, duree_semaines, sequence, site_id

---

## 5. Affectations périodiques

### POST /admin/affectations/agent-poste

Affecter agent à poste + équipe.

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

### POST /admin/affectations/plan-poste

Affecter plan roulement à poste + équipe.

### POST /admin/affectations/agent-arret

Affecter agent à arrêt navette.

**Request**
```json
{
  "user_id": 1,
  "arret_navette_id": 3,
  "date_debut": "2026-01-01",
  "date_fin": null
}
```

### POST /admin/affectations/agent-chambre

Affecter agent à chambre.

### GET /admin/affectations

Liste affectations avec filtres.

---

## 6. Jours fériés

### CRUD /admin/jours-feries

Gestion jours fériés.

**Champs** : nom, date, type (`date_annuel` / `chome_specifique`), poste_id (nullable)

---

## 7. Transport (optionnel)

### CRUD /admin/arrets-navette

Gestion arrêts.

**Champs** : nom, adresse, site_id, actif

### CRUD /admin/trajets

Gestion trajets.

**Champs** : nom, direction, arrets_ordonnes, site_id

### GET /transport

Liste transports planifiés.

**Query params** : `date_debut`, `date_fin`, `user_id`

### POST /transport/generate

Générer transports selon roulement.

---

## 8. Base Vie (optionnel)

### CRUD /admin/chambres

Gestion chambres.

**Champs** : nom, site_id, actif

### GET /base-vie/mises-a-blanc

Liste mises à blanc.

**Query params** : `date_debut`, `date_fin`

### POST /base-vie/generate

Générer mises à blanc selon roulement.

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

**Query params** : `type` (planning/transport/base-vie), `equipe_id`, `start_date`, `end_date`

**Response** : PDF binaire

### GET /export/excel

**Query params** : `equipe_id`, `start_date`, `end_date`

**Response** : XLSX binaire

### GET /export/ics

**Query params** : `user_id`

**Response** : ICS text/calendar

### GET /export/json

Dump complet base de données.

**Sécurité** : Admin uniquement. Exclusion secrets LDAP chiffrés.

**Response** : JSON avec toutes les entités

### POST /export/json/import

Restaurer depuis dump JSON.

**Sécurité** : Admin uniquement. Validation format. Log audit.

---

## 12. Suivi activité

### GET /suivi/heures

Compteurs heures.

**Query params** : `user_id`, `equipe_id`, `type_horaire_id`, `start_date`, `end_date`

**Response 200**
```json
{
  "user_id": 1,
  "periode": {"start": "2026-12-01", "end": "2026-12-31"},
  "compteurs": [
    {"type_horaire": "JT", "heures": 168, "jours": 14},
    {"type_horaire": "CP", "heures": 24, "jours": 2},
    {"type_horaire": "RC", "heures": 8, "jours": 1}
  ],
  "total_heures": 200,
  "hs": {"normal": 8, "derogation_60h": 0}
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

*Dernière mise à jour : 2026-12-21*
