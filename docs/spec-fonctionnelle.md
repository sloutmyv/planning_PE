# Spécification fonctionnelle — Planning PE

## 1. Rôles et permissions

### 1.1 Hiérarchie

| Rôle | Périmètre | Droits |
|------|-----------|--------|
| `admin` | Tous sites | Tout : config, users, rotations, validation |
| `manager` | Son équipe / service | Planning équipe, validation échanges, exports |
| `cadre` | Variable (peut manager une équipe ou non) | Droits étendus selon affectation |
| `user` | Soi-même | Consultation planning, demande congé, demande échange |

### 1.2 Règles d'accès

- Un `user` voit le planning de son service (toutes équipes) en lecture seule
- Un `manager` peut modifier les affectations de son périmètre (équipe ou service)
- Un `cadre` peut avoir des droits en écriture sur le planning même sans manager une équipe (configurable par admin)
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
| Cadre | App | Admin (flag booléen) |
| Photo | App | User |
| Téléphone | App | User |
| N° chambre | App | Manager/Admin |
| Arrêt navette | App | Manager/Admin |

## 3. Structure organisationnelle

### 3.1 Sites

Un site = une entité géographique avec fuseau horaire.

| Attribut | Type | Obligatoire |
|----------|------|-------------|
| Code | string(10) | Oui |
| Nom | string(100) | Oui |
| Fuseau horaire | IANA tz | Oui |
| Adresse | text | Non |

### 3.2 Départements

Un département = regroupement organisationnel au-dessus des services.

| Attribut | Type | Obligatoire |
|----------|------|-------------|
| Code | string(20) | Oui |
| Nom | string(100) | Oui |
| Site | FK | Oui |

### 3.3 Services

Un service regroupe plusieurs équipes. Permet la vue planning multi-équipes.

| Attribut | Type | Obligatoire |
|----------|------|-------------|
| Code | string(20) | Oui |
| Nom | string(100) | Oui |
| Département | FK | Oui |
| Responsable | FK User | Oui |

### 3.4 Équipes

Une équipe appartient à un service, a un manager.

| Attribut | Type | Obligatoire |
|----------|------|-------------|
| Code | string(20) | Oui |
| Nom | string(100) | Oui |
| Service | FK | Oui |
| Manager | FK User | Oui |
| Rotation active | FK Rotation | Non |
| Effectif cible | int | Non |

### 3.5 Types d'horaire

Regroupement visuel des shifts. C'est le type d'horaire qui s'affiche sur le planning (couleur).

| Attribut | Type | Obligatoire |
|----------|------|-------------|
| Code | string(10) | Oui |
| Nom | string(50) | Oui |
| Couleur | hex | Oui |
| Site | FK | Oui |

Exemples : `JOUR`, `NUIT`, `ASTREINTE`, `REPOS`, `CONGE`, `FORMATION`, `RC` (Repos Compensateur)

### 3.6 Shifts (types de poste)

Un shift = un créneau horaire type, rattaché à un type d'horaire.

| Attribut | Type | Exemple |
|----------|------|---------|
| Code | string(10) | `MAT`, `SOI`, `NUI`, `AST`, `RC` |
| Nom | string(50) | `Matin`, `Soir`, `Nuit`, `Astreinte`, `Repos Compensateur` |
| Heure début | time | `06:00` |
| Heure fin | time | `14:00` |
| Durée effective | int (minutes) | `480` (pause déduite) |
| Type horaire | FK | `JOUR`, `NUIT`, `ASTREINTE`, `RC` |
| Site | FK | Peut varier par site |

## 4. Rotations (roulements)

### 4.1 Concept

Une rotation = une séquence cyclique de shifts et de repos sur N jours. Chaque équipe a un plan de roulement qui projette son planning complet sur plusieurs mois.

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
| Repos min entre shifts | int (heures) | `10h` entre fin shift et début suivant |
| Max shifts consécutifs | int | `6` jours max sans repos |
| Heures max/jour | int | `12h` (dérogation possible) |
| Heures max/semaine | int | `48h` (dérogation 60h possible) |
| Repos hebdo obligatoire | int (heures) | `24h` consécutives |

## 5. Règles métier et déviations

### 5.1 Règles légales / conventionnelles

| Règle | Valeur | Dérogation | Validateur |
|-------|--------|------------|------------|
| Durée max/jour | 12h | Oui, jusqu'à 12h+ | TOP 5 (validation écrite, messagerie OK) |
| Repos journalier | 10h min dont 8h consécutives | Non | — |
| Durée max/semaine | 48h | Oui, jusqu'à 60h | Chef de Centrale (ou délégataire) |
| Jours consécutifs max | 6 jours | Non | — |
| Repos hebdomadaire | 24h consécutives | Non | — |

### 5.2 Gestion des heures supplémentaires (HS)

- HS jusqu'à 12h/jour : sur décision du Cadre d'Astreinte
- Dépassement 48h/sem jusqu'à 60h/sem : validation Chef de Centrale, agents sur liste Inspection du Travail
- Dépassement 12h/jour : validation écrite TOP 5

### 5.3 Exemple de calcul complexe

```
Agent appelé à 2h du matin (astreinte).
Travail : 2h → 4h (2h)
Repos : 4h → 12h (8h, respecte les 8h consécutives)
Reprise : 12h → 18h15 (6h15)
Total journée : 8h15 (2h + 6h15)
Il manque des heures dans le PHI (Plan Horaire Individualisé).
À poser en RC (Repos Compensateur) mais à recréditer auprès des RH.
```

### 5.4 Détection de déviations

Le système détecte et affiche les écarts :
- Indicateur rouge sur l'agent si écart
- Indicateur rouge sur la semaine ou la journée concernée
- Détail de la règle violée au click
- Export du rapport de non-conformité

### 5.5 Dérogation 60h

- Case à cocher en cas de dépassement 48h/sem pour valider l'écart
- Validation par la hiérarchie (Chef de Centrale ou délégataire)
- Liste des agents éligibles gérée par admin (flag sur user)

## 6. Repos Compensateur (RC)

### 6.1 Concept

- Type d'horaire spécifique `RC`
- Comptabilisé en heures
- Quand le compteur atteint l'équivalent d'un jour travaillé : transformation en CP (Congé Payé)
- Un CP est retiré du solde annuel de congés

### 6.2 Demande de RC

- L'agent demande un RC pour finir plus tôt (ex : après astreinte)
- Validation par le manager
- Le RC est déduit du temps de travail planifié

### 6.3 Compteur RC

| Champ | Type | Description |
|-------|------|-------------|
| user_id | FK | Agent |
| heures_accumulees | int (minutes) | Total RC en heures |
| jours_transformes | int | Nombre de jours transformés en CP |
| solde_cp_annuel | int | CP restants (synchronisé ou saisi) |

## 7. Affectations (Assignments)

### 7.1 Cycle de vie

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

### 7.2 Règles de gestion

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

## 8. Échanges de shifts

### 8.1 Workflow

```
User A demande échange → User B accepte → Manager valide → Effectif
```

### 8.2 Règles

- Échange possible entre users de même équipe et même qualification (si définie)
- User B doit être disponible (pas déjà affecté, pas en repos imposé)
- Manager peut refuser sans justification (ou avec commentaire optionnel)
- Échange annulable tant que pas validé par manager

### 8.3 Demandes d'absence / congés

- User déclare absence (congé, maladie, formation)
- Manager valide → statut `absent` sur les shifts concernés
- Système propose remplaçants (users dispo, même équipe, pas en repos)

## 9. Vues calendrier

### 9.1 Vue service (accueil)

- **Page d'accueil** : planning du service avec toutes les équipes, au jour J sur 1 mois
- Barre de navigation EN HAUT (réductible)
- Filtres : département, équipe, poste, type d'horaire
- Options affichage : 1 jour / 1 semaine / 1 mois (défaut) / 3 mois
- Flèches navigation : précédent / suivant selon période
- Grille : colonnes fixes (département, équipe, agent, n° chambre, arrêt navette) + jours
- Chaque jour divisé en 2 demi-journées : 07:00-19:00 et 19:00-07:00
- Cellule = couleur type d'horaire + code shift
- Click demi-journée → modification (manager/cadre)
- Indicateur rouge sur agent/journée/semaine si déviation

### 9.2 Vue hebdomadaire

- Grille : jours en colonnes, users en lignes
- Cellule = shift affecté (couleur + code)
- Drag & drop pour réaffecter (manager uniquement)
- Filtres : équipe, shift, statut

### 9.3 Vue mensuelle

- Vue condensée : une ligne par user, pastilles colorées par jour
- Click sur jour → détail + édition
- Indicateurs : couverture (effectif présent / cible)

### 9.4 Vue équipe (coverage)

- Vue par shift : combien de users affectés par shift par jour
- Alertes visuelles : sous-effectif (rouge), sureffectif (orange)

## 10. Suivi d'activité

### 10.1 Compteurs

- Heures travaillées (par période, par user, par équipe)
- Heures supplémentaires (HS) avec distinction des paliers de dérogation
- Jours de congés (consommés / restants)
- Jours de formation
- Jours d'absence (maladie, autre)
- Repos compensateurs (RC) acquis et consommés
- Compteur RC → CP (transformation automatique quand seuil atteint)

### 10.2 Alertes et déviations

- Détection automatique des écarts aux règles métier
- Affichage des déviations sur le planning (icône warning)
- Rapport de non-conformité exportable (PDF + JSON)

## 11. Notifications (Phase 2+)

| Événement | Canal | Destinataire |
|-----------|-------|--------------|
| Affectation modifiée | Email + in-app | User concerné |
| Demande d'échange | In-app | User B + Manager |
| Échange validé/refusé | Email + in-app | User A et B |
| Absence déclarée | Email | Manager |
| Rappel shift J-1 | Email | User (optionnel) |

## 12. Exports

| Format | Contenu | Destinataire |
|--------|---------|--------------|
| PDF | Planning hebdo/mensuel par équipe + suivi heures | Manager |
| Excel | Données brutes + synthèse heures | Manager/Admin |
| ICS | Calendrier personnel | User |
| CSV | Export comptable (heures, primes) | Admin |
| JSON | Données planning + suivi heures (API) | Admin/Intégration |

## 13. Règles métier spécifiques

### 13.1 Calcul des heures

- Heures travaillées = somme durée effective des shifts `realise`
- Heures supplémentaires = au-delà du contrat (défini par user ou équipe)
- Nuit = shift dont >50% de la durée tombe entre 21h et 6h (configurable)
- Journée comptée de minuit à minuit (pour règle 12h/jour)
- Semaine comptée du lundi au dimanche (pour règle 48h/60h)

### 13.2 Jours fériés

- Calendrier par site (import manuel ou API publique)
- Majoration automatique si shift tombe un férié (taux configurable)

### 13.3 Temps partiel

- User avec quotité < 100% : affectation proportionnelle
- Vérification : heures planifiées ≤ quotité × heures max

### 13.4 Astreintes

- Type d'horaire spécifique `ASTREINTE`
- Gestion des périodes d'astreinte (début/fin)
- Calcul des heures d'intervention pendant astreinte
- Lien avec les règles de repos et HS
- Planifiées en avance dans le roulement

## 14. Audit et historique

- Toute modification d'affectation : log avec `user_id`, `timestamp`, `old_value`, `new_value`, `reason`
- Historique consultable par manager (son équipe) et admin (tout)
- Rétention : 2 ans (configurable)

## 15. Configuration système

| Paramètre | Défaut | Modifiable par |
|-----------|--------|----------------|
| Délai modification planning | J-1 | Admin |
| Repos minimum entre shifts | 10h | Admin |
| Heures max/jour | 12h | Admin |
| Heures max/semaine | 48h | Admin |
| Jours consécutifs max | 6 | Admin |
| Repos hebdo min | 24h | Admin |
| Seuil RC → CP (heures) | 8h | Admin |
| LDAP server | — | Admin |
| LDAP base DN | — | Admin |
| Email notifications | désactivé | Admin |
| Langue | fr | User |

---

*Dernière mise à jour : 2026-12-21*
