# Spécification fonctionnelle — Planning PE

## 1. Rôles et permissions

### 1.1 Hiérarchie

| Rôle | Périmètre | Droits |
|------|-----------|--------|
| `admin` | Tous sites | Tout : config, users, rotations, validation |
| `manager` | Son équipe / service | Planning équipe, validation échanges, exports |
| `user` | Soi-même | Consultation planning, demande congé, demande échange |

### 1.2 Règles d'accès

- Un `user` voit le planning de son service (toutes équipes) en lecture seule
- Un `manager` peut modifier les affectations de son périmètre (équipe ou service)
- Un `admin` peut tout modifier, y compris les rotations et la config LDAP
- Les modifications sont auditées : qui, quand, ancienne valeur, nouvelle valeur

## 2. Gestion des utilisateurs

### 2.1 Authentification

**LDAP/AD (obligatoire)**
- Bind avec matricule (sAMAccountName ou uid) + mot de passe Windows
- Recherche dans l'OU configurée (ex: `OU=Users,DC=entreprise,DC=local`)
- Attributs synchronisés : `displayName`, `mail`, `department`, `memberOf`
- Fallback local uniquement pour admin de secours

**Session**
- JWT access token : 15 minutes
- Refresh token : 7 jours, stocké en httpOnly cookie
- Déconnexion : invalidation côté serveur (blacklist Redis)

### 2.2 Profil utilisateur

| Champ | Source | Modifiable |
|-------|--------|------------|
| Matricule | LDAP | Non |
| Nom, prénom | LDAP | Non |
| Email | LDAP | Non |
| Équipe | App | Manager/Admin |
| Site | App | Admin |
| Rôle | App | Admin |
| Photo | App | User |
| Téléphone | App | User |

## 3. Structure organisationnelle

### 3.1 Sites

Un site = une entité géographique avec fuseau horaire.

| Attribut | Type | Obligatoire |
|----------|------|-------------|
| Code | string(10) | Oui |
| Nom | string(100) | Oui |
| Fuseau horaire | IANA tz | Oui |
| Adresse | text | Non |

### 3.2 Équipes

Une équipe appartient à un site, a un manager. Une équipe peut être rattachée à un service (groupe d'équipes).

| Attribut | Type | Obligatoire |
|----------|------|-------------|
| Code | string(20) | Oui |
| Nom | string(100) | Oui |
| Site | FK | Oui |
| Manager | FK User | Oui |
| Rotation active | FK Rotation | Non |
| Effectif cible | int | Non |

### 3.3 Services (nouveau)

Un service regroupe plusieurs équipes. Permet la vue planning multi-équipes.

| Attribut | Type | Obligatoire |
|----------|------|-------------|
| Code | string(20) | Oui |
| Nom | string(100) | Oui |
| Site | FK | Oui |
| Responsable | FK User | Oui |

### 3.4 Types d'horaire (nouveau)

Regroupement visuel des shifts. C'est le type d'horaire qui s'affiche sur le planning (couleur).

| Attribut | Type | Obligatoire |
|----------|------|-------------|
| Code | string(10) | Oui |
| Nom | string(50) | Oui |
| Couleur | hex | Oui |
| Site | FK | Oui |

### 3.5 Shifts (types de poste)

Un shift = un créneau horaire type, rattaché à un type d'horaire.

| Attribut | Type | Exemple |
|----------|------|---------|
| Code | string(10) | `MAT`, `SOI`, `NUI` |
| Nom | string(50) | `Matin`, `Soir`, `Nuit` |
| Heure début | time | `06:00` |
| Heure fin | time | `14:00` |
| Durée effective | int (minutes) | `480` (pause déduite) |
| Type horaire | FK | `JOUR`, `NUIT` |
| Site | FK | Peut varier par site |

## 4. Rotations (roulements)

### 4.1 Concept

Une rotation = une séquence cyclique de shifts et de repos sur N jours.

Exemple 3x8 classique :
```
Jour 1-2 : MAT
Jour 3-4 : SOI
Jour 5-6 : NUI
Jour 7-8 : REPOS
Jour 9-10 : MAT (cycle recommence)
```

### 4.2 Modèle

| Attribut | Type | Description |
|----------|------|-------------|
| Nom | string | `3x8 continu`, `2x12 week-end` |
| Cycle (jours) | int | Longueur du cycle (ex: 8) |
| Séquence | JSON | `[{shift_id, jour_debut, jour_fin}, ...]` |
| Repos inclus | bool | Le cycle contient-il des repos ? |
| Contraintes | JSON | Voir §4.3 |

### 4.3 Contraintes de rotation

| Contrainte | Type | Exemple |
|------------|------|---------|
| Repos min entre shifts | int (heures) | `11h` entre fin NUI et début MAT |
| Max shifts consécutifs | int | `6` jours max sans repos |
| Week-ends travaillés max/mois | int | `2` week-ends max |
| Nuits consécutives max | int | `4` nuits max |
| Heures max/semaine | int | `48h` |

### 4.4 Application d'une rotation

1. Admin/Manager sélectionne : équipe, rotation, date de début, période (ex: 3 mois)
2. Système génère les affectations pour chaque membre selon son **décalage individuel**
3. Décalage = position dans le cycle (user A commence jour 1, user B jour 3, etc.)
4. Génération = création d'`Assignment` avec statut `planifie`
5. Vérification des contraintes : si violation, alerte et blocage (ou override admin)

## 5. Affectations (Assignments)

### 5.1 Cycle de vie

```
[planifie] → [confirme] → [realise]
     ↓           ↓
  [annule]    [absent]
```

| Statut | Signification | Qui peut modifier |
|--------|-------------|-------------------|
| `planifie` | Généré par rotation ou saisi manuellement | Manager/Admin |
| `confirme` | Validé par le manager | Manager |
| `realise` | Pointage effectué (optionnel) | Système/Manager |
| `annule` | Annulé avant réalisation | Manager/Admin |
| `absent` | Absence déclarée | Manager |

### 5.2 Règles de gestion

**Conflit double affectation**
- Un user ne peut avoir qu'un shift par date
- Exception : shifts fractionnés (matin + après-midi) si autorisé par config site

**Repos minimum**
- Vérification automatique : fin shift précédent + repos min ≤ début shift suivant
- Si violation : blocage + message explicite

**Modification**
- Manager peut modifier jusqu'à J-1 (configurable)
- Passé ce délai : demande d'échange obligatoire
- Toute modification notifie le user concerné (email + in-app)

## 6. Échanges de shifts

### 6.1 Workflow

```
User A demande échange → User B accepte → Manager valide → Effectif
```

### 6.2 Règles

- Échange possible entre users de même équipe et même qualification (si définie)
- User B doit être disponible (pas déjà affecté, pas en repos imposé)
- Manager peut refuser sans justification (ou avec commentaire optionnel)
- Échange annulable tant que pas validé par manager

### 6.3 Demandes d'absence / congés

- User déclare absence (congé, maladie, formation)
- Manager valide → statut `absent` sur les shifts concernés
- Système propose remplaçants (users dispo, même équipe, pas en repos)

## 7. Vues calendrier

### 7.1 Vue service (accueil — nouveau)

- **Page d'accueil** : planning du service avec toutes les équipes, au jour J sur 1 mois
- Grille : jours en colonnes, users en lignes, regroupés par équipe
- Cellule = shift affecté (couleur du type d'horaire + code)
- Filtres : équipe, shift, statut, type d'horaire
- Options : période affichée (1 semaine, 2 semaines, 1 mois, 3 mois, 1 an)

### 7.2 Vue hebdomadaire

- Grille : jours en colonnes, users en lignes
- Cellule = shift affecté (couleur + code)
- Drag & drop pour réaffecter (manager uniquement)
- Filtres : équipe, shift, statut

### 7.3 Vue mensuelle

- Vue condensée : une ligne par user, pastilles colorées par jour
- Click sur jour → détail + édition
- Indicateurs : couverture (effectif présent / cible)

### 7.4 Vue équipe (coverage)

- Vue par shift : combien de users affectés par shift par jour
- Alertes visuelles : sous-effectif (rouge), sureffectif (orange)

## 8. Suivi d'activité (nouveau)

### 8.1 Compteurs

- Heures travaillées (par période, par user, par équipe)
- Jours de congés (consommés / restants)
- Jours de formation
- Jours d'absence (maladie, autre)

### 8.2 Alertes et déviations

- Détection automatique des écarts aux règles métier (repos min, heures max, etc.)
- Affichage des déviations sur le planning (icône warning)
- Rapport de non-conformité exportable

## 9. Notifications

| Événement | Canal | Destinataire |
|-----------|-------|--------------|
| Affectation modifiée | Email + in-app | User concerné |
| Demande d'échange | In-app | User B + Manager |
| Échange validé/refusé | Email + in-app | User A et B |
| Absence déclarée | Email | Manager |
| Rappel shift J-1 | Email | User (optionnel) |

## 10. Exports

| Format | Contenu | Destinataire |
|--------|---------|--------------|
| PDF | Planning hebdo/mensuel par équipe | Manager |
| Excel | Données brutes + synthèse heures | Manager/Admin |
| ICS | Calendrier personnel | User |
| CSV | Export comptable (heures, primes) | Admin |

## 11. Règles métier spécifiques

### 11.1 Calcul des heures

- Heures travaillées = somme durée effective des shifts `realise`
- Heures supplémentaires = au-delà du contrat (défini par user ou équipe)
- Nuit = shift dont >50% de la durée tombe entre 21h et 6h (configurable)

### 11.2 Jours fériés

- Calendrier par site (import manuel ou API publique)
- Majoration automatique si shift tombe un férié (taux configurable)

### 11.3 Temps partiel

- User avec quotité < 100% : affectation proportionnelle
- Vérification : heures planifiées ≤ quotité × heures max

## 12. Audit et historique

- Toute modification d'affectation : log avec `user_id`, `timestamp`, `old_value`, `new_value`, `reason`
- Historique consultable par manager (son équipe) et admin (tout)
- Rétention : 2 ans (configurable)

## 13. Configuration système

| Paramètre | Défaut | Modifiable par |
|-----------|--------|----------------|
| Délai modification planning | J-1 | Admin |
| Repos minimum entre shifts | 11h | Admin |
| Heures max/semaine | 48h | Admin |
| LDAP server | — | Admin |
| LDAP base DN | — | Admin |
| Email notifications | activé | Admin |
| Langue | fr | User |

---

*Dernière mise à jour : 2026-12-21*
