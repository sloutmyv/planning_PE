# Spécification fonctionnelle — Planning PE

## 1. Rôles et permissions

### 1.1 Hiérarchie

| Rôle | Périmètre | Droits |
|------|-----------|--------|
| `admin` | Tous sites | Tout : config, users, rotations, validation |
| `manager` | Son département | Planning département, validation échanges, exports |
| `cadre` | Variable (peut manager une équipe ou non) | Droits étendus selon affectation |
| `user` | Soi-même | Consultation planning, demande congé, demande échange |

### 1.2 Règles d'accès

- Un `user` voit le planning de son département (toutes équipes) en lecture seule
- Un `manager` peut modifier les affectations de son département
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
| N° chambre | App | Manager/Admin (optionnel, spécifique Prony Energies) |
| Arrêt navette | App | Manager/Admin (optionnel, spécifique Prony Energies) |

## 3. Structure organisationnelle

### 3.1 Hiérarchie complète

```
Site
└── Département
    └── Équipe
        └── Poste
            └── Agent (affecté sur période)
```

### 3.2 Sites

Un site = une entité géographique avec fuseau horaire.

| Attribut | Type | Obligatoire |
|----------|------|-------------|
| Code | string(10) | Oui |
| Nom | string(100) | Oui |
| Fuseau horaire | IANA tz | Oui |
| Adresse | text | Non |

### 3.3 Départements

Un département = regroupement organisationnel au-dessus des équipes.

| Attribut | Type | Obligatoire |
|----------|------|-------------|
| Code | string(20) | Oui |
| Nom | string(100) | Oui |
| Site | FK | Oui |
| Responsable | FK User | Oui |

### 3.4 Équipes

Une équipe appartient à un département, a un manager.

| Attribut | Type | Obligatoire |
|----------|------|-------------|
| Code | string(20) | Oui |
| Nom | string(100) | Oui |
| Description | text | Non |
| Département | FK | Oui |
| Couleur | hex | Non |
| Manager | FK User | Oui |
| Effectif cible | int | Non |

### 3.5 Postes

Un poste = une fonction au sein d'une équipe. Chaque poste a :
- Un agent affecté sur une période
- Un plan de roulement affecté sur une période
- Des jours fériés spécifiques

| Attribut | Type | Obligatoire |
|----------|------|-------------|
| Code | string(20) | Oui |
| Nom | string(100) | Oui |
| Équipe | FK | Oui |
| Description | text | Non |

### 3.6 Affectation agent → poste (période)

| Champ | Type | Description |
|-------|------|-------------|
| id | int | Identifiant |
| user_id | FK | Agent |
| poste_id | FK | Poste |
| date_debut | date | Début affectation |
| date_fin | date | Fin affectation (null = indéfini) |

### 3.7 Affectation plan roulement → poste (période)

| Champ | Type | Description |
|-------|------|-------------|
| id | int | Identifiant |
| plan_roulement_id | FK | Plan de roulement |
| poste_id | FK | Poste |
| date_debut | date | Début affectation |
| date_fin | date | Fin affectation (null = indéfini) |

### 3.8 Types d'horaire

Regroupement visuel des plans de roulement journalier. C'est le type d'horaire qui s'affiche sur le planning (couleur).

| Attribut | Type | Obligatoire |
|----------|------|-------------|
| Code | string(10) | Oui |
| Nom | string(50) | Oui |
| Couleur | hex | Oui |
| Site | FK | Oui |
| Utilisable_dans_roulement | bool | Oui (ex: false pour CP, RC, maladie) |

Exemples : `JT` (Jour Travaillé), `JTC` (Jour Travaillé Continu), `AS` (Astreinte), `NUIT`, `REPOS`, `CONGE`, `FORMATION`, `RC`, `CP` (Congé Payé), `MALADIE`

**Note** : Certains types (CP, RC, maladie) ne sont pas utilisables dans les plans de roulement (génération auto), uniquement pour modification manuelle du planning.

### 3.9 Plans de roulement journalier

Définit un type d'horaire particulier sur une journée. Utilisé pour générer les plans de roulement.

| Attribut | Type | Description |
|----------|------|-------------|
| id | int | Identifiant |
| nom | string(100) | Nom du plan journalier |
| description | text | Description |
| type_horaire_id | FK | Type d'horaire |
| heure_debut | time | Heure de début |
| heure_fin | time | Heure de fin |
| date_debut_validite | date | Début validité |
| date_fin_validite | date | Fin validité |
| site_id | FK | Site |

**Exemple** : "Journée travaillée standard" type JT, 07:00→19:00, valide 2026-01-01 → 2027-12-31

### 3.10 Plans de roulement

Composition de plans journaliers sur une semaine ou groupe de semaines qui se répète.

| Attribut | Type | Description |
|----------|------|-------------|
| id | int | Identifiant |
| nom | string(100) | Nom du plan |
| description | text | Description |
| duree_semaines | int | Durée du cycle en semaines |
| sequence | JSON | `[{semaine: 1, jours: [{jour: 1, plan_journalier_id: 5}, ...]}, ...]` |
| date_debut_validite | date | Début validité |
| date_fin_validite | date | Fin validité |
| site_id | FK | Site |

**Exemple** : "3x8 continu" sur 2 semaines :
- Semaine 1 : JT×2, SOI×2, NUI×2, REPOS×1
- Semaine 2 : JT×2, SOI×2, NUI×2, REPOS×1

## 4. Génération et modification du planning

### 4.1 Génération initiale

1. Admin définit : types horaire, plans journaliers, plans roulement
2. Admin affecte : plan roulement → poste (période)
3. Système génère les affectations pour chaque agent selon son poste et son plan roulement
4. Décalage individuel : chaque agent commence à un jour différent du cycle (défini par affectation)

### 4.2 Modification manuelle

- Manager/Cadre modifie une demi-journée : remplace le type d'horaire généré
- Ne casse pas le cycle : modification locale sur la période concernée uniquement
- Exemple : cycle = 4 JT/semaine, agent pose congé → 3 JT + 1 CP sur cette semaine, autres semaines inchangées

### 4.3 Régénération à partir d'une date

- Possibilité de régénérer le planning à partir d'une date donnée
- Sans modifier le passé : tout ce qui est avant la date de régénération est conservé
- Utile pour appliquer un nouveau plan de roulement ou corriger une erreur

### 4.4 Jours fériés

- Table à part, affectés aux postes
- Types :
  - **Datés** : se répètent chaque année (ex : 1er janvier, 25 décembre)
  - **Chômés spécifiques** : ajoutés pour une année précise
- Le cycle n'est pas décalé : le jour férié remplace le type d'horaire généré
- Exemple : cycle = 4 JT/semaine, mercredi = férié → 3 JT + 1 FERIE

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

## 7. Transport (spécifique Prony Energies, optionnel)

### 7.1 Concept

- Gestion des navettes pour amener/ramener les agents sur site
- Lié au roulement : règles automatiques de génération
- Onglet dédié dans la navbar

### 7.2 Règles de génération automatique

| Condition | Action |
|-----------|--------|
| Agent affecté JT le lundi, dimanche = rien (repos) | Navette générée lundi matin pour amener sur site |
| Agent termine JT le jeudi, vendredi = rien | Navette générée jeudi fin de journée pour ramener chez lui |
| Agent sur site, rien le lendemain | Considéré comme départ chez lui → navette retour |

**Principe général**
- Agent pas sur site = considéré chez lui
- Agent sur site = départ chez lui si rien le lendemain

### 7.3 Modèle Transport

| Champ | Type | Description |
|-------|------|-------------|
| id | int | Identifiant |
| user_id | FK | Agent |
| date | date | Date du transport |
| type | enum | `aller` (domicile→site) / `retour` (site→domicile) |
| arret_navette_id | FK | Point de ramassage |
| trajet_id | FK | Trajet (ordre arrêts défini par centrale) |
| statut | enum | `planifie` / `confirme` / `annule` |
| heure_estimee | time | Horaire précis (généré par règle) |

### 7.4 Arrêts de navette

| Champ | Type | Description |
|-------|------|-------------|
| id | int | Identifiant |
| nom | string | Nom de l'arrêt |
| adresse | text | Adresse complète |
| site_id | FK | Site |
| actif | bool | Actif ou non |

### 7.5 Affectation agent → arrêt (période)

| Champ | Type | Description |
|-------|------|-------------|
| id | int | Identifiant |
| user_id | FK | Agent |
| arret_navette_id | FK | Arrêt |
| date_debut | date | Début affectation |
| date_fin | date | Fin affectation (null = indéfini) |

### 7.6 Trajets

| Champ | Type | Description |
|-------|------|-------------|
| id | int | Identifiant |
| nom | string | Nom du trajet |
| type | enum | `aller` (vers centrale) / `retour` (depuis centrale) |
| arrets_ordonnes | JSON | Liste ordonnée des arrêts avec heures estimées |
| site_id | FK | Site |

**Note** : Horaires de prise aux arrêts gérés par transporteur, pas par la centrale. La centrale définit juste l'ordre des arrêts.

### 7.7 Notifications transport

- Email au transporteur avec listing des transports du jour/semaine
- Configurable en admin (email transporteur)

## 8. Base Vie (spécifique Prony Energies, optionnel)

### 8.1 Concept

- Gestion des chambres et des mises à blanc (nettoyage)
- Lié au roulement : chambre nettoyée la veille d'une arrivée sur site
- Onglet dédié dans la navbar

### 8.2 Modèle Chambre

| Champ | Type | Description |
|-------|------|-------------|
| id | int | Identifiant |
| numero | string | Numéro de chambre |
| site_id | FK | Site |
| batiment | string | Bâtiment (optionnel) |
| etage | int | Étage (optionnel) |
| actif | bool | Active ou non |

### 8.3 Affectation agent → chambre (période)

| Champ | Type | Description |
|-------|------|-------------|
| id | int | Identifiant |
| user_id | FK | Agent |
| chambre_id | FK | Chambre |
| date_debut | date | Début affectation |
| date_fin | date | Fin affectation (null = indéfini) |

### 8.4 Modèle Mise à Blanc

| Champ | Type | Description |
|-------|------|-------------|
| id | int | Identifiant |
| chambre_id | FK | Chambre |
| date | date | Date de la mise à blanc |
| statut | enum | `planifie` / `realise` / `annule` |
| commentaire | text | Commentaire |

**Note** : Nettoyage fait par entreprise externe. Pas d'horaire précis, juste planification jour.

### 8.5 Règles de génération

- Chambre nettoyée la veille d'une arrivée sur site d'un agent
- Génération automatique des mises à blanc selon roulement

## 9. Affectations (Assignments)

### 9.1 Cycle de vie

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

### 9.2 Règles de gestion

**Conflit double affectation**
- Un user ne peut avoir qu'un shift par demi-journée
- Exception : shifts fractionnés si autorisé par config site

**Repos minimum**
- Vérification automatique : fin shift précédent + repos min ≤ début shift suivant
- Si violation : blocage + message explicite

**Modification**
- Manager peut modifier jusqu'à J-1 (configurable)
- Passé ce délai : demande d'échange obligatoire
- Toute modification notifie le user concerné (email + in-app)

## 10. Échanges de shifts

### 10.1 Workflow

```
User A demande échange → User B accepte → Manager valide → Effectif
```

### 10.2 Règles

- Échange possible entre users de même équipe et même qualification (si définie)
- User B doit être disponible (pas déjà affecté, pas en repos imposé)
- Manager peut refuser sans justification (ou avec commentaire optionnel)
- Échange annulable tant que pas validé par manager

### 10.3 Demandes d'absence / congés

- User déclare absence (congé, maladie, formation)
- Manager valide → statut `absent` sur les shifts concernés
- Système propose remplaçants (users dispo, même équipe, pas en repos)

## 11. Vues calendrier

### 11.1 Vue département (accueil)

- **Page d'accueil** : planning du département avec toutes les équipes, au jour J sur 1 mois
- Barre de navigation EN HAUT (réductible)
- Filtres : département, équipe, poste, type d'horaire
- Options affichage : 1 jour / 1 semaine / 1 mois (défaut) / 3 mois
- Flèches navigation : précédent / suivant selon période
- Grille : colonnes fixes (département, équipe, agent, n° chambre, arrêt navette) + jours
- Chaque jour divisé en 2 demi-journées : 07:00-19:00 et 19:00-07:00
- Cellule = couleur type d'horaire + code shift
- Click demi-journée → modification (manager/cadre)
- Indicateur rouge sur agent/journée/semaine si déviation
- Visuel transport : indicateur sur les jours avec transport pour un agent

### 11.2 Vue hebdomadaire

- Grille : jours en colonnes, users en lignes
- Cellule = shift affecté (couleur + code)
- Drag & drop pour réaffecter (manager uniquement)
- Filtres : équipe, shift, statut

### 11.3 Vue mensuelle

- Vue condensée : une ligne par user, pastilles colorées par jour
- Click sur jour → détail + édition
- Indicateurs : couverture (effectif présent / cible)

### 11.4 Vue équipe (coverage)

- Vue par shift : combien de users affectés par shift par jour
- Alertes visuelles : sous-effectif (rouge), sureffectif (orange)

## 12. Suivi d'activité

### 12.1 Compteurs

- Heures travaillées (par période, par user, par équipe)
- Heures supplémentaires (HS) avec distinction des paliers de dérogation
- Jours de congés (consommés / restants)
- Jours de formation
- Jours d'absence (maladie, autre)
- Repos compensateurs (RC) acquis et consommés
- Compteur RC → CP (transformation automatique quand seuil atteint)

### 12.2 Alertes et déviations

- Détection automatique des écarts aux règles métier
- Affichage des déviations sur le planning (icône warning)
- Rapport de non-conformité exportable (PDF + JSON)

## 13. Notifications (Phase 2+)

| Événement | Canal | Destinataire |
|-----------|-------|--------------|
| Affectation modifiée | Email + in-app | User concerné |
| Demande d'échange | In-app | User B + Manager |
| Échange validé/refusé | Email + in-app | User A et B |
| Absence déclarée | Email | Manager |
| Rappel shift J-1 | Email | User (optionnel) |
| Listing transport | Email | Transporteur (configurable) |

## 14. Exports

| Format | Contenu | Destinataire |
|--------|---------|--------------|
| PDF | Planning hebdo/mensuel par équipe + suivi heures + listing transport | Manager |
| Excel | Données brutes + synthèse heures | Manager/Admin |
| ICS | Calendrier personnel | User |
| CSV | Export comptable (heures, primes) | Admin |
| JSON | Dump complet base de données (import/export pour migration/sauvegarde) | Admin |

## 15. Règles métier spécifiques

### 15.1 Calcul des heures

- Heures travaillées = somme durée effective des shifts `realise`
- Heures supplémentaires = au-delà du contrat (défini par user ou équipe)
- Nuit = shift dont >50% de la durée tombe entre 21h et 6h (configurable)
- Journée comptée de minuit à minuit (pour règle 12h/jour)
- Semaine comptée du lundi au dimanche (pour règle 48h/60h)

### 15.2 Jours fériés

- Calendrier par site (import manuel ou API publique)
- Majoration automatique si shift tombe un férié (taux configurable)

### 15.3 Temps partiel

- User avec quotité < 100% : affectation proportionnelle
- Vérification : heures planifiées ≤ quotité × heures max

### 15.4 Astreintes

- Type d'horaire spécifique `ASTREINTE`
- Gestion des périodes d'astreinte (début/fin)
- Calcul des heures d'intervention pendant astreinte
- Lien avec les règles de repos et HS
- Planifiées en avance dans le roulement

## 16. Audit et historique

- Toute modification d'affectation : log avec `user_id`, `timestamp`, `old_value`, `new_value`, `reason`
- Historique consultable par manager (son équipe) et admin (tout)
- Rétention : 2 ans (configurable)

## 17. Configuration système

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
| Email transporteur | — | Admin |
| Langue | fr | User |

---

*Dernière mise à jour : 2026-12-21*
