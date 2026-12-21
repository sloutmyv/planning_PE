# API Specification — Planning PE

## Base

- URL : `/api/v1`
- Format : JSON
- Auth : Bearer JWT (sauf /auth/*)
- Content-Type : `application/json`

## Codes d'erreur standard

| Code | Signification |
|------|---------------|
| 400 | Validation échouée (champ manquant, format) |
| 401 | Non authentifié (token expiré ou absent) |
| 403 | Non autorisé (rôle insuffisant) |
| 404 | Ressource non trouvée |
| 409 | Conflit (double affectation, contrainte violée) |
| 422 | Erreur métier (règle de gestion) |
| 429 | Rate limit dépassé |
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
  "refresh_token": "eyJ...",
  "token_type": "bearer",
  "expires_in": 900,
  "user": {
    "id": 1,
    "matricule": "E2884",
    "nom": "Dupont",
    "prenom": "Jean",
    "email": "j.dupont@entreprise.com",
    "role": "user",
    "team_id": 5,
    "service_id": 2,
    "site_id": 1
  }
}
```

**Response 401**
```json
{
  "detail": "Matricule ou mot de passe incorrect",
  "code": "AUTH_INVALID"
}
```

### POST /auth/refresh

Refresh access token.

**Request**
```json
{
  "refresh_token": "eyJ..."
}
```

**Response 200** : nouveau access_token

### POST /auth/logout

Invalide les tokens (blacklist Redis).

---

## 2. Planning

### GET /planning/service

Vue service (page d'accueil) : toutes les équipes d'un service.

**Query params**
| Param | Type | Défaut | Description |
|-------|------|--------|-------------|
| date | date | aujourd'hui | N'importe quel jour de la période cible |
| service_id | int | user.service_id | Service |
| period | string | `1m` | `1w`, `2w`, `1m`, `3m`, `1y` |
| team_id | int | — | Filtre équipe optionnel |
| shift_type_id | int | — | Filtre type d'horaire optionnel |

**Response 200**
```json
{
  "period_start": "2026-12-01",
  "period_end": "2026-12-31",
  "service": {"id": 2, "nom": "Production", "code": "PROD"},
  "teams": [
    {
      "id": 5,
      "nom": "Équipe A",
      "code": "EA",
      "users": [
        {
          "id": 1,
          "matricule": "E2884",
          "nom": "Dupont",
          "prenom": "Jean",
          "assignments": [
            {"date": "2026-12-01", "shift_id": 1, "shift_code": "MAT", "shift_type_code": "JOUR", "shift_type_color": "#3B82F6", "statut": "confirme"}
          ]
        }
      ]
    }
  ],
  "coverage": {
    "2026-12-01": {"MAT": {"present": 3, "cible": 4}, "SOI": {"present": 2, "cible": 3}}
  }
}
```

### GET /planning/week

Vue hebdomadaire (alias /planning/service avec period=1w).

### GET /planning/month

Vue mensuelle condensée.

**Query params** : `year`, `month`, `team_id`

**Response** : similaire mais format condensé (pastilles par jour)

### GET /planning/user/{user_id}

Planning individuel.

**Query params** : `start_date`, `end_date`

**Response** : liste assignments avec détails shifts

---

## 3. Affectations

### POST /assignments

Créer une affectation.

**Request**
```json
{
  "user_id": 1,
  "shift_id": 2,
  "date": "2026-12-22",
  "statut": "planifie"
}
```

**Response 201**
```json
{
  "id": 102,
  "user_id": 1,
  "shift_id": 2,
  "date": "2026-12-22",
  "statut": "planifie",
  "created_by": 5,
  "created_at": "2026-12-20T10:30:00Z"
}
```

**Response 409**
```json
{
  "detail": "Conflit : repos minimum 11h non respecté (shift précédent finit à 23:00)",
  "code": "CONFLICT_REST_MIN",
  "context": {
    "previous_shift_end": "2026-12-21T23:00:00",
    "new_shift_start": "2026-12-22T06:00:00",
    "rest_hours": 7
  }
}
```

### PUT /assignments/{id}

Modifier une affectation (changement shift, date, statut).

**Request** : champs modifiables uniquement

### DELETE /assignments/{id}

Supprimer une affectation (soft delete : statut `annule`).

---

## 4. Rotations

### GET /rotations

Liste des rotations.

**Response 200**
```json
[
  {
    "id": 1,
    "nom": "3x8 continu",
    "cycle_jours": 8,
    "sequence": [
      {"shift_id": 1, "jour_debut": 1, "jour_fin": 2},
      {"shift_id": 2, "jour_debut": 3, "jour_fin": 4},
      {"shift_id": 3, "jour_debut": 5, "jour_fin": 6},
      {"shift_id": null, "jour_debut": 7, "jour_fin": 8}
    ],
    "contraintes": {
      "repos_min_heures": 11,
      "max_shifts_consecutifs": 6,
      "max_nuits_consecutives": 4
    }
  }
]
```

### POST /rotations/{id}/apply

Appliquer une rotation à une équipe.

**Request**
```json
{
  "team_id": 5,
  "date_debut": "2026-01-01",
  "date_fin": "2026-03-31",
  "decalages": {"1": 0, "2": 2, "3": 4},
  "force": false
}
```

**Response 200**
```json
{
  "created": 180,
  "conflicts": [
    {
      "user_id": 2,
      "date": "2026-01-15",
      "reason": "Repos minimum non respecté",
      "resolution": "override_possible"
    }
  ],
  "assignments": [...]
}
```

**Response 422** (si force=false et conflits bloquants)

---

## 5. Échanges

### POST /exchanges

Créer une demande d'échange.

**Request**
```json
{
  "assignment_id_a": 101,
  "user_id_b": 3,
  "message": "Dispo pour échange ?"
}
```

**Response 201**
```json
{
  "id": 55,
  "assignment_a": {"id": 101, "date": "2026-12-22", "shift": "MAT"},
  "user_a": {"id": 1, "nom": "Dupont"},
  "user_b": {"id": 3, "nom": "Martin"},
  "statut": "en_attente_b",
  "created_at": "..."
}
```

### POST /exchanges/{id}/accept

User B accepte.

**Response 200** : statut passe `en_attente_manager`

### POST /exchanges/{id}/reject

User B refuse.

### POST /exchanges/{id}/validate

Manager valide.

**Response 200** : échange effectué, deux assignments modifiés

### POST /exchanges/{id}/cancel

Annulation (par A ou B tant que pas validé).

---

## 6. Absences / Congés

### POST /absences

Déclarer une absence.

**Request**
```json
{
  "user_id": 1,
  "type": "conge",
  "date_debut": "2026-12-25",
  "date_fin": "2026-12-26",
  "commentaire": "Congé Noël"
}
```

**Response 201**
```json
{
  "id": 12,
  "statut": "en_attente",
  "assignments_affected": [103, 104]
}
```

### POST /absences/{id}/validate

Manager valide → assignments passent `absent`.

### GET /absences/{id}/replacements

Proposition remplaçants pour une absence.

**Response 200**
```json
{
  "absence": {...},
  "shifts_to_cover": [
    {
      "date": "2026-12-25",
      "shift": {"code": "MAT", "cible": 4, "presents": 2},
      "candidats": [
        {"user_id": 5, "nom": "Bernard", "heures_planifiees_semaine": 32, "dispo": true}
      ]
    }
  ]
}
```

---

## 7. Exports

### GET /export/pdf

**Query params** : `team_id`, `start_date`, `end_date`, `format` (hebdo/mensuel)

**Response** : PDF binaire (Content-Type: application/pdf)

### GET /export/excel

**Query params** : `team_id`, `start_date`, `end_date`

**Response** : XLSX binaire

### GET /export/ics

**Query params** : `user_id` (ou self)

**Response** : ICS text/calendar

---

## 8. Administration

### GET /admin/users

Liste users (pagination, filtres).

### PUT /admin/users/{id}

Modifier rôle, équipe, site.

### GET /admin/ldap/test

Tester connexion LDAP.

**Response 200**
```json
{
  "connected": true,
  "users_found": 142,
  "server": "ldaps://ad.entreprise.local:636"
}
```

### GET /admin/audit

Logs d'audit (filtres : user, date, action).

---

## 9. Webhooks (Phase 3)

### POST /webhooks

Enregistrer un webhook.

**Request**
```json
{
  "url": "https://erp.entreprise.com/hooks/planning",
  "events": ["assignment.created", "assignment.updated", "exchange.validated"],
  "secret": "whsec_..."
}
```

**Payload exemple** (assignment.created)
```json
{
  "event": "assignment.created",
  "timestamp": "2026-12-20T10:30:00Z",
  "data": {
    "assignment_id": 102,
    "user_matricule": "E2884",
    "date": "2026-12-22",
    "shift_code": "MAT"
  }
}
```

---

*Dernière mise à jour : 2026-12-21*
