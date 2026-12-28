# Spécification fonctionnelle — Planning PE

## 1. Rôles et permissions

### 1.1 Hiérarchie

Un seul champ `role` détermine automatiquement le niveau d'accès au planning (`acces_planning`, exposé en propriété dérivée lecture seule).

| Rôle | Périmètre | `acces_planning` dérivé | Droits |
|------|-----------|-------------------------|--------|
| `admin` | Tous les services | `ecriture_tout` | Interface d'administration multi-services + modification de tous les plannings (libellé UI : **`Admin`**) |
| `cadre` | Son service | `ecriture_service` | Modification de tous les plannings de son service (libellé UI : **`Cadre`**) |
| `manager` | Son équipe | `ecriture_equipe` | Modification de tous les plannings de son équipe (libellé UI : **`Manager`**) |
| `agent` | Son service | `lecture_seul` | Consultation en lecture seule du planning de son service (libellé UI : **`Exécutant`**) |

### 1.2 Cloisonnement par Service

- L'interface d'administration (`/admin/*`, en-tête **`Planning - Admin`**) est **multi-services** (réservée à `admin`).
- Sur le planning, les autres profils (`cadre`, `manager`, `agent`) sont strictement cloisonnés : ils ne voient que le **Service** auquel ils sont rattachés.
- Les modifications sont auditées : qui, quand, ancienne valeur, nouvelle valeur.

## 2. Gestion des utilisateurs

### 2.1 Authentification

**LDAP/AD (obligatoire)**
- Bind avec matricule (sAMAccountName ou uid) + mot de passe Windows
- Recherche dans l'OU configurée
- Attributs synchronisés : `displayName`, `mail`, `department`, `memberOf`
- Fallback local uniquement pour admin de secours

**Session**
- JWT access token : 15 minutes
- Refresh token : 7 jours, stocké en **cookie httpOnly** (jamais dans le body JSON)
- Déconnexion : invalidation côté serveur (blacklist Redis)

### 2.2 Profil utilisateur

| Champ | Type | Description |
|-------|------|-------------|
| Matricule | string | Identifiant unique (LDAP) |
| Nom | string | Nom de famille |
| Prénom | string | Prénom |
| Email professionnel | string | Email |
| Statut | enum | `executant` / `maitrise` / `encadrant` — libellés affichés dans l'ordre **`Agent`** / **`Maîtrise`** / **`Cadre`** (valeurs techniques inchangées) |
| Type agent | enum | `enercal` / `externe` |
| Rôle | enum | `admin` / `cadre` / `manager` / `agent` — libellés affichés **`Admin`** / **`Cadre`** / **`Manager`** / **`Exécutant`** (valeurs techniques inchangées ; détermine automatiquement `acces_planning`) |
| Service | FK (`service_id`) | Service de rattachement (`ON DELETE RESTRICT`) |
| Département | FK (`departement_id`) | Département de rattachement (`ON DELETE RESTRICT`) |
| Équipe | FK (`equipe_id`) | Équipe de rattachement (`ON DELETE RESTRICT`) |
| Date départ | date | Masqué si renseigné. **Strictement réservée au départ de l'entreprise** (ne jamais utiliser pour une mutation / changement de service). |
| Photo | file | Photo profil |
| Téléphone | string | Téléphone |

**Note** : `acces_planning` n'est pas un champ saisi : il est exposé uniquement en **propriété dérivée lecture seule** (`ecriture_tout`, `ecriture_service`, `ecriture_equipe`, `lecture_seul`). Les champs `manager` (bool), `cadre` (bool), `eligible_derogation_60h`, `quotite`, `contrat_heures`, `is_cadre_astreinte`, `is_chef_centrale`, `is_delegataire_chef` et `is_top5` sont supprimés. Les chambres et arrêts navette ne sont PAS sur User. Voir §7.5 et §8.3 (affectations périodiques).

### 2.3 Mutation / changement de service d'un agent (Option A)

Une mutation interne (changement de service, département, équipe et/ou poste) est gérée par un flux dédié distinct du départ de l'entreprise (`date_depart`) :
- Consultation de l'historique et des affectations en cours d'un agent (`GET /api/v1/admin/agents/{id}/affectations`).
- Exécution d'une mutation à une `date_effet` (`POST /api/v1/admin/agents/{id}/transfer`) :
  - clôture automatiquement à `date_effet - 1 jour` les affectations actives débutant `< date_effet` ;
  - rejette en `409 CONFLICT_OVERLAP` si une affectation existante débute `>= date_effet` ou si le poste cible est déjà occupé ;
  - crée optionnellement la nouvelle affectation à `date_effet` si `poste_id` est renseigné ;
  - met à jour le rattachement courant (`effective_immediately = true` si `poste_id` est nul ou si `date_effet <= today`).
- `date_depart` reste **strictement réservée au départ de l'entreprise**.

## 3. Structure organisationnelle

### 3.1 Hiérarchie complète

```
Service
└── Département
    └── Équipe
        ↔ Poste (indépendant, réutilisable entre équipes via EquipePoste)
            ↔ Agent (affecté sur période via AffectationAgentPoste)
```

**Note** : Un poste n'appartient pas à une équipe par FK directe. Il est rattaché aux équipes via `EquipePoste` (`equipe_postes`) et lié aux agents via `AffectationAgentPoste` (`affectations_agent_poste`) et aux plans via `AffectationPlanPoste` (période + équipe).

**Ordre de création recommandé (et prérequis)** :
- **Chaîne Organisation** : `Service` → `Département` (exige ≥ 1 Service) → `Équipe` (exige ≥ 1 Département) → `Postes` (associés aux équipes) → `Agents` (affectés aux postes d'équipe).
- **Chaîne Roulements** : `Types d'horaire` → `Roulements journaliers` (exige ≥ 1 Service et ≥ 1 Type d'horaire ; route `/admin/plans-journalier`) → `Plans de roulement` (exige ≥ 1 Service et ≥ 1 Roulement journalier éligible roulement).

### 3.2 Services

Table `services` (`service_id`).

| Attribut | Type | Obligatoire |
|----------|------|-------------|
| Code | string(10) | Oui |
| Nom | string(100) | Oui |
| Fuseau horaire | IANA tz | Oui |
| Adresse | text | Non |

### 3.3 Départements

| Attribut | Type | Obligatoire |
|----------|------|-------------|
| Code | string(20) | Oui |
| Nom | string(100) | Oui |
| Service | FK (`service_id`) | Oui |
| Ordre | int >= 0 (saisie libre `step=1`, défaut `10`) | Oui |
| Date clôture | date | Non |

**Défaut** : Encadrement, Exploitation, Maintenance, Support. Tri d'affichage : `(service_nom ASC, ordre ASC, nom ASC, id ASC)`. Le champ `couleur` est retiré des départements (conservé uniquement sur **Équipes** et **Types d'horaire**).

### 3.4 Équipes

| Attribut | Type | Obligatoire |
|----------|------|-------------|
| Nom | string(100), unique par département `(departement_id, nom)` | Oui |
| Description | text | Non |
| Département | FK | Oui |
| Couleur | hex | Non |
| Ordre | int >= 0 (saisie libre `step=1`, défaut `10`) | Oui |
| Manager | FK User | Oui |
| Effectif cible | int | Non |

Les champs `code` et `date_cloture` sont retirés des équipes (unicité : `(departement_id, nom)` ; pas de filtre `include_closed` ; `can_close=false` en cas de `409 CONFLICT_IN_USE`, labels de liens utilisant `nom`). Tri d'affichage : `(ordre ASC, nom ASC, id ASC)`.

### 3.5 Postes et composition d'équipe (`EquipePoste`)

Un poste = une fonction. Indépendant, réutilisable entre équipes.

| Attribut | Type | Obligatoire |
|----------|------|-------------|
| Nom | string(100), unique | Oui |
| Description | text | Non |

Les champs `code`, `date_cloture` et `couleur` sont retirés des postes (unicité : `nom` unique ; pas de filtre `include_closed` ; `can_close=false` en cas de `409 CONFLICT_IN_USE`, labels de liens utilisant `nom` ; couleur conservée uniquement sur **Équipes** et **Types d'horaire**). L'ordre d'affichage d'un poste est porté par son association à une équipe (`EquipePoste.ordre`), car un même poste peut apparaître dans plusieurs équipes dans un ordre différent.

Table de composition **`equipe_postes` (`EquipePoste`)** :

| Champ | Type | Contrainte |
|-------|------|------------|
| id | int | PK |
| equipe_id | FK (`teams.id`) | Oui |
| poste_id | FK (`postes.id`) | Oui |
| ordre | int >= 0 | Saisie libre `step=1`, défaut `10`, tri `(ordre ASC, nom ASC, id ASC)` |
| appliquer_jours_feries | bool | Défaut `false` — intègre automatiquement tous les jours fériés globaux et du service |

Depuis la migration `0018_ep_multi_and_jf_flag`, la contrainte d'unicité `UNIQUE(equipe_id, poste_id)` est supprimée : **un même poste peut être associé plusieurs fois à une même équipe** (ex. deux instances de « Chimiste » avec des ordres distincts). Chaque instance `equipe_postes.id` (`equipe_poste_id`) porte indépendamment :
- des **agents** sur période (`affectations_agent_poste`, clé d'instance `equipe_poste_id`) avec séparation **actifs/à venir** et **historique** (`date_fin < today`) affiché en dessous ;
- des **plans de roulement** sur période (`affectations_plan_poste`, anti-chevauchement par `equipe_poste_id`, même `service_id`, actifs + historique) ;
- la case **`appliquer_jours_feries`** remplaçant l'association unitaire des jours fériés.

### 3.6 Affectation agent → poste + équipe (`AffectationAgentPoste`)

Table `affectations_agent_poste`. Un agent = un poste max sur période, une équipe max sur période (sans chevauchement pour un même agent) **et un seul agent à la fois par instance `equipe_poste_id` sur une période donnée** (violation → `409 CONFLICT_OVERLAP`). Cette règle est garantie en base PostgreSQL par l'extension `btree_gist` et deux contraintes `EXCLUDE USING gist` (migrations `0008_affectations_exclusions` & `0018_ep_multi_and_jf_flag`) : `ex_aff_agent_poste_user_period` (contrainte **partielle** excluant `allow_multi_poste = true` pour l'agent spécial **Poste Vacant**) et `ex_aff_agent_poste_slot_period` (portée par `equipe_poste_id`). Les affectations actives/à venir (`date_fin` null ou `>= today`) sont séparées de l'**historique** (`date_fin < today`) ; il est possible de modifier/clôturer une période sans supprimer l'historique, ou de **Supprimer** une affectation agent-poste.

| Champ | Type | Description |
|-------|------|-------------|
| id | int | Identifiant |
| user_id | FK | Agent |
| equipe_poste_id | FK (`equipe_postes.id`) | Instance exacte du poste dans l'équipe |
| poste_id | FK | Poste (dénormalisé) |
| equipe_id | FK | Équipe (dénormalisé) |
| date_debut | date | Début |
| date_fin | date | Fin (null = indéfini) |
| allow_multi_poste | bool | `true` uniquement pour l'agent spécial **Poste Vacant** (`POSTE_VACANT`) |

#### Agent spécial « Poste Vacant » (`POSTE_VACANT`)

- Compte système protégé (`is_vacant_placeholder = true`) pouvant être affecté simultanément à **plusieurs équipes et plusieurs postes** (`allow_multi_poste = true`).
- Lors de la génération / régénération du planning, tous les créneaux présents dans le plan de roulement appliqué par défaut du poste (quelle que soit leur catégorie : `travail`, `astreinte` ou `repos`) sont **automatiquement remplacés en `PV`** (Poste Vacant) ; seuls les jours sans roulement restent vides et les surcharges manuelles sont conservées selon `conserver_modifications`.
- Affiché dans la grille planning en **lignes distinctes par `(equipe_id, poste_id)`** (exclu de la liste des agents ordinaires `meta.agents`).
- Connexion (`401`), suppression et mutation sont strictement interdites.

### 3.7 Affectation plan roulement → poste + équipe (`affectations_plan_poste`)

Table `affectations_plan_poste`. Un seul plan valable sur une période pour un poste dans une équipe (anti-chevauchement garanti en base par la contrainte `EXCLUDE USING gist` `ex_aff_plan_poste_slot_period`, migration `0008_affectations_exclusions`). Le plan doit appartenir au même `service_id` que l'équipe. Séparation **actifs/à venir** et **historique** (`date_fin < today`).

| Champ | Type | Description |
|-------|------|-------------|
| id | int | Identifiant |
| plan_roulement_id | FK | Plan (même `service_id` que l'équipe) |
| poste_id | FK | Poste |
| equipe_id | FK | Équipe |
| date_debut | date | Début (décale cycle) |
| date_fin | date | Fin (null = indéfini) |

### 3.8 Types d'horaire (référentiel complet)

| Code | Nom | Couleur | Utilisable roulement |
|------|-----|---------|---------------------|
| `JT` | Jour travaillé | `#3B82F6` | Oui |
| `JTC` | Jour travaillé conduite | `#2563EB` | Oui |
| `JTT` | Jour travaillé télétravail | `#60A5FA` | Oui |
| `NUIT` | Nuit travail conduite | `#1E40AF` | Oui |
| `J43` | Travail 43 journée | `#1D4ED8` | Oui |
| `AS_SITE` | Astreinte sur site | `#F59E0B` | Oui |
| `AS_DOM` | Astreinte à domicile | `#FBBF24` | Oui |
| `REPOS` | Repos | `#6B7280` | Oui |
| `FERIE` | Jour férié | `#9CA3AF` | Non (remplace auto) |
| `CP` | Congés payés | `#10B981` | Non |
| `CP_PREV` | Congés payés prévisionnel | `#34D399` | Non |
| `RC` | Repos compensateur | `#059669` | Non |
| `JF` | Journée flottante | `#6EE7B7` | Non |
| `CS` | Congés spéciaux | `#A7F3D0` | Non |
| `NUIT_SUP` | Nuit supplémentaire | `#D1D5DB` | Non |
| `MALADIE` | Maladie | `#EF4444` | Non |
| `ABS_INJ` | Absence injustifiée | `#DC2626` | Non |
| `DELEG` | Délégation du personnel | `#F87171` | Non |
| `CE` | Comité d'entreprise | `#FCA5A5` | Non |
| `CHSCT` | Comité hygiène sécurité | `#FECACA` | Non |
| `FORM_SITE` | Formation sur site | `#8B5CF6` | Non |
| `FORM_EXT` | Formation à l'extérieur | `#A78BFA` | Non |
| `JIM` | Journée information mission | `#C4B5FD` | Non |
| `MISS_EXT` | Mission à l'extérieur | `#DDD6FE` | Non |
| `RQC` | Remplacement De Quart chimie | `#EDE9FE` | Non |
| `GREVE` | Grève | `#F3F4F6` | Non |
| `HS` | Heure supplémentaire | `#F97316` | Non |
| `VACANT` | Poste vacant | `#E5E7EB` | Non |

**Note** : `FERIE` n'est pas utilisable dans roulement car il remplace automatiquement le type généré (§4.4).

**Catégorie (`categorie`) et heures de repos (`est_heure_repos`)** : depuis la migration `0019_shift_type_categorie`, chaque type d'horaire appartient à l'une des trois catégories **`travail`**, **`repos`** ou **`astreinte`** (`est_heure_repos` reste exposé en rétrocompatibilité et vaut `categorie == "repos"`). Les astreintes (`AD`, `AS`, `AS_SITE`, `AS_DOM`) sont classées dans la catégorie **`astreinte`**, distincte des heures travaillées et des heures de repos dans le suivi des heures et l'export PDF. Les types `repos` (`CP`, `JF`, `RC`, `AI`, `M`, `NS`, `CPP`, `CS`, `G`, `PV`, `FERIE`) et `astreinte` sont exclus du temps de travail effectif (base du calcul des heures supplémentaires).

### 3.9 Roulements journaliers

> Route technique conservée : `/admin/plans-journalier` (`/api/v1/admin/plans-journalier`), intitulé affiché : **Roulements journaliers**.

| Attribut | Type | Description |
|----------|------|-------------|
| id | int | Identifiant |
| nom | string(100) | Nom |
| description | text | Description |
| type_horaire_id | FK | Type horaire (`utilisable_dans_roulement = true` obligatoire ; sinon `422 SHIFT_TYPE_NOT_ROTATION_ELIGIBLE`) |
| heure_debut | time | Début (défaut 07:00) |
| heure_fin | time | Fin (défaut 19:00) |
| pause_debut | time \| null | Début de pause (optionnel ; à renseigner avec `pause_fin`) |
| pause_fin | time \| null | Fin de pause (optionnel ; à renseigner avec `pause_debut`) |
| service_id | FK | Service (code `service_code` exposé en sortie) |

**Pause et durée totale de travail** : un roulement journalier peut définir une plage de pause (`pause_debut` → `pause_fin`) qui doit être incluse dans ses horaires (y compris sur un roulement de nuit `19:00 → 07:00`). Le système calcule automatiquement la durée de pause (`duree_pause_minutes`) et la durée totale de travail effective (`duree_travail_minutes`), qui doit rester strictement positive.

**Note sur les heures** : Les heures début/fin définissent la durée théorique du roulement journalier (pour calcul heures). L'affichage planning est toujours en demi-journées fixes **12h** (`07:00–19:00` et `19:00–07:00`). Un roulement journalier avec heures différentes (ex: 06:00-14:00) ou débordant sur la tranche suivante est découpé strictement selon ces bornes de 12h (voir §4.2) et sa durée réelle de travail est utilisée pour les calculs d'heures.

**Interventions d'astreinte fractionnées** : Voir §5.3. Les interventions réelles (ex: 2h→4h + 12h→18h15) sont stockées dans une table séparée `InterventionAstreinte` liée à l'Assignment, pas dans le roulement journalier.

### 3.10 Plans de roulement

Les champs `type` (`journee` / `quart`) et `temps_pause` sont supprimés : les pauses sont désormais portées par les **roulements journaliers**. Un plan de roulement est un cycle multi-semaines générique supportant **0, 1 ou plusieurs roulements journaliers sur une même journée** (exploitation 24h/24).

| Attribut | Type | Description |
|----------|------|-------------|
| id | int | Identifiant |
| nom | string(100) | Nom |
| description | text | Description |
| duree_semaines | int | Cycle en semaines (1–52, ex. 16 semaines) |
| sequence | JSON | Liste de semaines et jours contenant `plan_journalier_ids` (0, 1 ou plusieurs IDs sans doublon par jour) |
| service_id | FK | Service |

**Format de `sequence`** :
```json
[
  {
    "semaine": 1,
    "jours": [
      {"jour": 1, "plan_journalier_ids": [10, 12]},
      {"jour": 2, "plan_journalier_ids": [10]},
      {"jour": 3, "plan_journalier_ids": []}
    ]
  }
]
```
- Aucun doublon d'ID dans `plan_journalier_ids` sur un même jour.
- **Compatibilité legacy** : en entrée API, `plan_journalier_id` est automatiquement converti en `plan_journalier_ids` lors de la validation.

## 4. Génération et modification du planning

### 4.1 Génération initiale

1. Admin définit : types horaire, roulements journaliers, plans de roulement
2. Admin affecte : agent → poste + équipe et plan roulement → poste + équipe (période) via `/admin/affectations` (onglets `Agents → Postes` et `Plans → Postes`) ou la modale Composition d'équipe
3. Système génère les créneaux `Assignment` via `POST /api/v1/planning/generate` pour chaque agent selon son poste et son plan (onglet `Génération & Régénération` de `/admin/affectations`) :
   - Paramètres : `equipe_ids` (liste non vide, dédupliquée, exécution **atomique** sur l'ensemble des équipes du lot ; `equipe_id` conservé pour rétrocompatibilité), `date_debut`, `date_fin` (période max **730 jours**), `jours_feries_mode` ∈ `["poste", "tous", "aucun"]` (défaut `"poste"`), `dry_run` (simulation sans écriture en base).
   - Retourne le bilan global (`generated`, `holidays_applied`, `skipped_existing`, `conflicts`) ainsi que le détail par équipe (`per_team`).
   - Consultation paginée des créneaux via `GET /api/v1/planning/assignments` (cloisonnée par service selon les droits de lecture).
4. Décalage : date de début de période du plan roulement décale le cycle

### 4.2 Modification manuelle et fractionnement multi-créneaux

- Manager/Cadre modifie une demi-journée : remplace ou fractionne le type d'horaire généré et marque la ligne `is_manual = true`
- **Mode « Roulement journalier » vs mode « Sur mesure »** :
  - **Roulement journalier** (pré-rempli) : sélection d'un roulement journalier existant qui pré-remplit type d'horaire et horaires (`plan_journalier_id` renseigné). Affiché **sans rond jaune**.
  - **Sur mesure** : saisie libre du type d'horaire et de la plage horaire (`plan_journalier_id = null`). Signalé visuellement par un **rond jaune**.
- **Rectangle unique fusionné (sur mesure multi-jours)** : un créneau sur mesure saisi sur plusieurs jours partage un `custom_group_id` et s'affiche comme un **rectangle unique fusionné** sur la période (modifiable ou supprimable en groupe).
- **Découpage strict en demi-journées de 12h (`07:00–19:00` / `19:00–07:00`)** : tout créneau saisi ou modifié est strictement découpé selon les deux tranches fixes de 12h. En cas de débordement d'une tranche sur la suivante (ou sur plusieurs jours), le système crée automatiquement les sous-créneaux correspondants (ex. `07:00–21:00` → `07:00–19:00` en jour + `19:00–21:00` en nuit).
- **Fractionnement multi-créneaux & calcul additif `HS`** : une même demi-journée (`07-19` ou `19-07`) peut contenir plusieurs créneaux horaires distincts (ex. `JTC 07-12` + `RC 12-19`). Lors d'un ajout ou d'une modification entraînant un chevauchement partiel, le système applique un **auto-rognage** des créneaux existants autour du nouveau créneau (ex. `JTC 07-19` + `RC 12-19` → `JTC 07-12` + `RC 12-19`). **Règle additive `HS`** : les heures supplémentaires (`HS`) **ne rognent pas** les créneaux non-`HS` déjà présents sur la demi-journée et s'y ajoutent (ex. `JTC` 10h + `HS` 2h = 12h).
- **Vérification `REPOS_MIN`** : les blocs travaillés contigus d'une même demi-journée ou journée sont fusionnés avant l'évaluation du repos quotidien minimum (`REPOS_MIN`).
- Ne casse pas le cycle : modification locale uniquement
- Exemple : cycle = 4 JT/semaine, agent pose congé → 3 JT + 1 CP sur cette semaine

### 4.3 Régénération à partir d'une date

Endpoint `POST /api/v1/planning/regenerate` (contrôle d'écriture équipe/service identique à `generate`) et panneau « Régénération à partir d'une date » dans `/admin/affectations` (onglet `Génération & Régénération`) :
- **Multi-équipes atomique** : `equipe_ids` accepte une ou plusieurs équipes (liste dédupliquée ; `equipe_id` conservé pour rétrocompatibilité) traitées de façon **atomique** dans une même transaction.
- **Période** : `date_debut` obligatoire ; `date_fin` optionnelle (par défaut : `max(max_existing_assignment_date_for_teams_ge_start, dernier_jour_du_mois(date_debut))`, max **730 jours**).
- **Invariant du passé** : aucune ligne `Assignment.date < date_debut` n'est lue pour modification ni supprimée.
- **Modifications manuelles et fractions** : si `conserver_modifications = true` (défaut), les créneaux `is_manual = true` ainsi que les **fractions manuelles** d'une demi-journée sont préservés intacts (`preserved`).
- **Jours fériés** : `jours_feries_mode` (`"poste" | "tous" | "aucun"`, défaut `"poste"`).
- **Conflits inter-équipes et mutation dans le même lot** : un créneau déjà détenu par une autre équipe hors lot sur `(user_id, date, demi_journee)` est signalé par le code `OTHER_TEAM_ASSIGNMENT` dans `conflicts` (aucune erreur 500 `UniqueViolation`). En multi-équipes, la réconciliation en 2 passes (libération des créneaux obsolètes puis création/mise à jour) garantit un résultat **indépendant de l'ordre des équipes** en cas de mutation d'un agent entre deux équipes du lot (aucun faux conflit).
- **Aperçu avant application** : mode `dry_run = true` (« Aperçu de l'impact ») retournant le bilan global (`to_create`, `to_update`, `to_delete`, `preserved`, `holidays_applied`, `regenerated`), le détail par équipe (`per_team`) et d'éventuels `conflicts`, puis application effective avec `dry_run = false` (« Appliquer la régénération »).

### 4.4 Jours fériés

- Référentiel `jours_feries` (`JourFerie`), structuré en **2 catégories distinctes** :
  1. **`date_annuel`** (jour férié fixe annuel récurrent sans année) : `jour` (`1..31`), `mois` (`1..12`), `date: null`. Validation calendaire sur année bissextile `2024` : `29/02` autorisé ; `30/02`, `31/02`, `31/04` rejetés en `422`. Affiché au format `14 juillet`.
  2. **`chome_specifique`** (jour férié spécifique daté) : `date` (`YYYY-MM-DD`), `jour: null`, `mois: null`. Affiché au format `06/04/2026`.
- CRUD `/admin/jours-feries` + page `/admin/jours-feries` organisée en **2 sections visuelles distinctes**.
- Tri par défaut : `date_annuel` d'abord par `(mois ASC, jour ASC, nom ASC, id ASC)`, puis `chome_specifique` par `(date ASC, nom ASC, id ASC)`.
- **Activation par case à cocher (`appliquer_jours_feries`)** : sur chaque instance de poste d'équipe (`equipe_postes`), une case « Intégrer automatiquement les jours fériés au planning » remplace l'association unitaire des jours fériés (la table `equipe_poste_jours_feries` est conservée uniquement pour compatibilité des anciens exports JSON).
- **Synchronisation immédiate & génération** : tout jour férié créé, modifié ou supprimé dans `/admin/jours-feries` — ainsi que toute bascule de la case `appliquer_jours_feries` — met immédiatement à jour les créneaux **auto-générés** (`is_manual = false`, hors `Poste Vacant`, `REPOS` et `est_heure_repos = true`) en appliquant le type d'horaire **`FERIE`** (auto-créé si absent avec `est_heure_repos = true`, `utilisable_dans_roulement = false`) ou en restaurant le `plan_journalier.type_horaire_id` initial lorsqu'une date n'est plus fériée ou que la case est décochée. Les créneaux manuels ne sont jamais écrasés.
- Le cycle n'est pas décalé : le jour férié remplace le type d'horaire généré.
- Exemple : cycle = 4 JT/semaine, mercredi = férié → 3 JT + 1 FERIE.

**Référentiel légal Nouvelle-Calédonie (Code du travail NC art. Lp. 232-1) — 12 jours fériés** :
- **9 fixes annuels (`date_annuel`, globaux)** :
  - 1er janvier — Jour de l'An
  - 1er mai — Fête du Travail
  - 8 mai — Victoire 1945
  - 14 juillet — Fête nationale
  - 15 août — Assomption
  - 24 septembre — Fête de la Citoyenneté
  - 1er novembre — Toussaint
  - 11 novembre — Armistice 1918
  - 25 décembre — Noël
- **3 mobiles spécifiques (`chome_specifique`, globaux, calculés depuis Pâques)** :
  - Lundi de Pâques (+1j)
  - Jeudi de l'Ascension (+39j)
  - Lundi de Pentecôte (+50j)
- Chargement idempotent via `python -m app.cli seed-jours-feries [--start-year 2026 --end-year 2030]`.

## 5. Règles métier et déviations

### 5.1 Seuils globaux

Les règles ci-dessous définissent uniquement les **seuils globaux** utilisés pour signaler **visuellement** les dépassements sur le planning (aucun workflow de validateur métier ni dérogation 60h).

| Règle | Seuil global |
|-------|--------------|
| Durée max/jour | 12h |
| Repos journalier | 10h min dont 8h consécutives |
| Durée max/semaine | 48h |
| Jours consécutifs max | 6 jours |
| Repos hebdomadaire | 24h consécutives |

### 5.2 Exemple de calcul complexe (astreinte fractionnée)

```
Agent appelé à 2h du matin (astreinte).
Travail : 2h → 4h (2h)
Repos : 4h → 12h (8h, respecte les 8h consécutives)
Reprise : 12h → 18h15 (6h15)
Total journée : 8h15 (2h + 6h15)
Il manque des heures dans le PHI.
À poser en RC mais à recréditer auprès des RH.
```

**Stockage** : L'Assignment du jour a type_horaire = AS_SITE (ou AS_DOM). Les interventions réelles sont dans `InterventionAstreinte` :

| Champ | Type | Description |
|-------|------|-------------|
| id | int | Identifiant |
| assignment_id | FK | Assignment parent |
| heure_debut | datetime | Début intervention |
| heure_fin | datetime | Fin intervention |
| duree_minutes | int | Durée calculée |

### 5.3 Détection visuelle de déviations

Les 5 seuils globaux visuels évalués par le moteur de déviations (`GET /api/v1/planning/deviations` et grille `/planning`) sont :

| Code règle | Seuil global | Portée (`scope`) |
|------------|--------------|------------------|
| `DUREE_JOUR_MAX` | 12h max / jour | `jour` |
| `REPOS_MIN` | 10h min entre deux créneaux travaillés | `jour` |
| `DUREE_SEMAINE_MAX` | 48h max / semaine ISO | `semaine` |
| `JOURS_CONSECUTIFS_MAX` | 6 jours travaillés consécutifs max | `jour` |
| `REPOS_HEBDO_MIN` | 24h consécutives de repos / semaine ISO | `semaine` |

- **Fenêtre élargie** : le calcul déborde volontairement aux bords de la période affichée et couvre les **semaines ISO complètes** (lundi → dimanche) afin d'éviter les faux négatifs ou faux positifs en limite de mois/semaine.
- **Créneaux ignorés** : les types d'horaire non travaillés (`REPOS`, `FERIE`, `CP`, `CP_PREV`, `RC`, `JF`, `CS`, `MALADIE`, `ABS_INJ`, `GREVE`, `VACANT`) ainsi que les statuts `annule` et `absent` ne sont pas comptabilisés comme temps travaillé.
- **Restitution UI** :
  - Indicateur rouge sur l'agent, la journée ou la semaine concernée ;
  - Détail de la règle violée accessible au survol et au clic (fermeture par touche `Escape`) ;
  - Export rapport non-conformité.

> **Suspension temporaire** : les notifications, blocages et alertes visuelles de dépassement d'heures sont **temporairement suspendus** côté interface (`include_deviations=false` sur `/planning/departement` et `check_conflicts=false` lors des saisies/modifications). Le moteur backend de détection des déviations et des conflits est intégralement conservé afin de permettre sa réactivation ultérieure sans refonte.

## 6. Repos Compensateur (RC)

### 6.1 Concept

- Type d'horaire `RC`
- Comptabilisé en heures
- Quand compteur atteint équivalent jour travaillé : transformation en CP
- Un CP retiré du solde annuel

### 6.2 Demande de RC

- Agent demande RC pour finir plus tôt
- Validation manager
- RC déduit du temps planifié

### 6.3 Compteur RC

| Champ | Type | Description |
|-------|------|-------------|
| user_id | FK | Agent |
| heures_accumulees | int (minutes) | Total RC |
| jours_transformes | int | Jours transformés en CP |
| solde_cp_annuel | int | CP restants |

## 7. Transport (spécifique Prony Energies, optionnel)

### 7.1 Concept

- Navettes pour amener/ramener agents sur site
- Lié au roulement : règles automatiques
- Onglet dédié navbar

### 7.2 Règles de génération automatique

| Condition | Action |
|-----------|--------|
| Agent JT le lundi, dimanche = rien | Navette lundi matin |
| Agent termine JT jeudi, vendredi = rien | Navette jeudi fin journée |
| Agent sur site, rien lendemain | Départ chez lui → navette retour |

**Principe** : Agent pas sur site = chez lui. Agent sur site = départ si rien lendemain.

### 7.3 Modèle Transport

| Champ | Type | Description |
|-------|------|-------------|
| id | int | Identifiant |
| user_id | FK | Agent |
| date | date | Date |
| type | enum | `aller` / `retour` |
| arret_navette_id | FK | Arrêt |
| trajet_id | FK | Trajet |
| statut | enum | `planifie` / `confirme` / `annule` |
| heure_estimee | time | Horaire |

### 7.4 Arrêts de navette

| Champ | Type | Description |
|-------|------|-------------|
| id | int | Identifiant |
| nom | string | Nom |
| adresse | text | Adresse |
| service_id | FK | Service |
| actif | bool | Actif |

### 7.5 Affectation agent → arrêt (période)

**Source unique de vérité** pour l'arrêt d'un agent.

| Champ | Type | Description |
|-------|------|-------------|
| id | int | Identifiant |
| user_id | FK | Agent |
| arret_navette_id | FK | Arrêt |
| date_debut | date | Début |
| date_fin | date | Fin (null = indéfini) |

### 7.6 Trajets

| Champ | Type | Description |
|-------|------|-------------|
| id | int | Identifiant |
| nom | string | Nom (unique par service) |
| direction | enum | `vers_centrale` (libellé UI **« Vers service »**) / `vers_domicile` (libellé UI **« Vers domicile »**) |
| parent_trajet_id | FK (`trajets.id`, nullable, `RESTRICT`) | Trajet parent optionnel (hiérarchie limitée à **1 niveau** : parent → fille, même service et même direction) |
| temps_vers_service_minutes | int >= 0 | Temps de route entre le dernier arrêt et le service (en aller parent), entre le service et le 1er arrêt (en retour parent), ou entre les arrêts extrêmes et le point de relais parent (pour un trajet fille) |
| arrets | table `trajet_arrets` | Arrêts ordonnés (`ordre` 1..n, `temps_precedent_minutes >= 0`, le 1er arrêt est normalisé à `0 min`) ; `arrets_ordonnes` (JSON) conservé synchronisé pour rétrocompatibilité |
| horaires | table `trajet_horaires` | Heures sur site multiples (`heure_sur_site`, unique par trajet) avec surcharge optionnelle `heure_depart_theorique` (`NULL` = calcul automatique) ; `heure_depart` conservé pour rétrocompatibilité |
| service_id | FK | Service |
| actif | bool | Statut actif |

**Règles de calcul horaire & correspondance** :
- **Trajet parent** : en mode « Vers service », l'heure de départ théorique est calculée en soustrayant la durée totale du tronçon (inter-arrêts + `temps_vers_service_minutes`) à chaque `heure_sur_site` ; en mode « Vers domicile », le départ s'effectue à `heure_sur_site` et les temps sont additionnés. Les passages à minuit sont gérés modulo 24h.
- **Trajet fille** : s'ancre sur le point de correspondance du parent (départ du 1er arrêt parent en aller ; arrivée au dernier arrêt parent en retour). S'il ne définit aucun horaire propre, il hérite dynamiquement de tous les `heure_sur_site` du parent (`inherited_from_parent = true`).
- **Suppression verrouillée** : un trajet parent ayant des trajets fille rattachés ne peut pas être supprimé (`409 CONFLICT_IN_USE`, lien `trajets_filles`).
- **Génération automatique des transports** : **correspondance exacte uniquement** entre `heure_sur_site` du trajet et l'heure de début (aller) / fin (retour) du créneau de l'agent. Si un trajet définit des `horaires_effectifs`, seuls les créneaux correspondant à la minute exacte s'y rattachent avec l'`heure_estimee` calculée à l'arrêt de l'agent. Les trajets legacy sans `horaires` conservent leur comportement de repli.

### 7.7 Notifications transport

- Email transporteur : listing transports
- Email interne : copie plannings
- Configurable en admin

## 8. Base Vie (spécifique Prony Energies, optionnel)

### 8.1 Concept

- Chambres et mises à blanc (nettoyage)
- Chambre nettoyée veille arrivée sur site
- Onglet dédié navbar

### 8.2 Modèle Chambre

| Champ | Type | Description |
|-------|------|-------------|
| id | int | Identifiant |
| nom | string | Nom |
| service_id | FK | Service |
| actif | bool | Actif |

### 8.3 Affectation agent → chambre (période)

**Source unique de vérité** pour la chambre d'un agent.

| Champ | Type | Description |
|-------|------|-------------|
| id | int | Identifiant |
| user_id | FK | Agent |
| chambre_id | FK | Chambre |
| date_debut | date | Début |
| date_fin | date | Fin (null = indéfini) |

### 8.4 Modèle Mise à Blanc

| Champ | Type | Description |
|-------|------|-------------|
| id | int | Identifiant |
| chambre_id | FK | Chambre |
| date | date | Date |
| statut | enum | `planifie` / `realise` / `annule` |
| commentaire | text | Commentaire |

**Note** : Nettoyage par entreprise externe. Pas d'horaire précis.

### 8.5 Règles de génération

- Chambre nettoyée veille arrivée sur site
- Génération auto selon roulement

## 9. Affectations (Assignments)

### 9.1 Cycle de vie

```
[planifie] → [confirme] → [realise]
     ↓           ↓
  [annule]    [absent]
```

| Statut | Signification | Qui peut modifier |
|--------|-------------|-------------------|
| `planifie` | Généré ou saisi | Manager/Admin |
| `confirme` | Validé manager | Manager |
| `realise` | Pointage effectué | Système/Manager |
| `annule` | Annulé avant | Manager/Admin |
| `absent` | Absence déclarée | Manager |

### 9.2 Règles de gestion et structure (`Assignment`, migration `0009_assignments_table`)

**Champs principaux** : `user_id` (`ON DELETE RESTRICT`), `equipe_id` (`SET NULL`), `poste_id` (`SET NULL`), `date`, `demi_journee` (enum `DemiJournee` : `jour="07-19"`, `nuit="19-07"`), `type_horaire_id` (`ON DELETE RESTRICT`), `plan_journalier_id` (`SET NULL`), `heure_debut`, `heure_fin`, `statut` (enum `AssignmentStatut` : `planifie`, `confirme`, `realise`, `annule`, `absent`), `is_manual` (bool, défaut `false`), `override_reason`, `override_by`, `created_by`, `updated_by`.

**Garde-fous de suppression** : les clés étrangères `assignments.user_id` et `assignments.type_horaire_id` en `ON DELETE RESTRICT` empêchent la suppression d'un agent ou d'un type d'horaire utilisé dans le planning.

**Fractionnement multi-créneaux (migration `0010_assignments_multi_slot`)**
- Un user peut détenir plusieurs créneaux horaires distincts au sein d'une même demi-journée (`07-19` ou `19-07`), par exemple `JTC 07-12` + `RC 12-19`.
- La contrainte unique `uq_assignments_user_date_demi` est remplacée par l'index non unique `ix_assignments_user_date_demi` sur `(user_id, date, demi_journee)`.
- L'auto-rognage/fractionnement s'applique lors de la création ou modification d'un créneau en chevauchement partiel.

**Repos minimum**
- Fusion préalable des blocs travaillés contigus avant vérification `REPOS_MIN`
- Vérification automatique : fin shift précédent + repos min ≤ début suivant
- Si violation : **blocage avec possibilité d'override**
- Override : champ `override_reason` + `override_by` (audit)

**Modification**
- Manager peut modifier jusqu'à J-1 (configurable)
- Passé délai : demande d'échange obligatoire
- Notification user (Phase 2+)

## 10. Échanges de shifts

### 10.1 Workflow

```
User A demande → User B accepte → Manager valide → Effectif
```

### 10.2 Règles

- Même équipe, même qualification
- User B disponible
- Manager peut refuser avec commentaire
- Annulable tant que pas validé

### 10.3 Demandes d'absence / congés

- User déclare absence (congé, maladie, formation)
- Manager valide → statut `absent`
- Proposition remplaçants

## 11. Vues calendrier

### 11.1 Vue service / département (accueil)

- **Cloisonnement par Service** : les profils `cadre`, `manager` et `agent` ne voient que le **Service** auquel ils sont rattachés ; le **sélecteur de service est réservé à l'`admin`**.
- **Période & navigation** : planning du service/département (`Mois` calendaire par défaut), topbar / barre de filtres réductible, même sélecteur souple que le suivi des heures sur une ligne compacte en `h-8` : flèches `‹` / `›`, granularités **`Jour` / `Semaine` / `Mois` / `Trimestre` / `Année`** (`1j` / `1w` / `1m` / `3m` / `1y`) et champs manuels inline **`Du` / `Au`** (`custom`, badge `Personnalisée`, max 366 jours inclus). Le **centrage horizontal automatique sur le jour J** est conservé lorsqu'il appartient à la période affichée (sinon affichage depuis le début de la période).
- **Jours fériés sur la frise** : les jours fériés du référentiel sont affichés sur la frise **indépendamment du plan de roulement** (même si aucun plan ne remplace le férié).
- **Filtres & deep link URL** : filtres en cascade `Service` → `Département` → `Équipe`, ainsi que `Poste` et `Type horaire` (avec mise en valeur visuelle des créneaux correspondants) ; l'état des filtres et de la période est synchronisé dans les paramètres d'URL (deep link partageable).
- **Grille Phase 4** : colonnes sticky à gauche **`Département`**, **`Équipe`**, **`Poste`**, **`Agent`** + colonnes de jours découpées en demi-journées fixes de 12h **`07-19`** et **`19-07`**. *(Les colonnes `N° chambre` et `Arrêt navette` via jointure périodique sont différées en Phase 6.)*
- **Positionnement proportionnel & masquage du code** : à l'intérieur de chaque case de 12h, chaque barre de créneau est positionnée et dimensionnée **proportionnellement** à ses horaires réels. Lorsque la barre est trop étroite pour rester lisible, le code du type d'horaire est automatiquement masqué dans la case et reste consultable au survol.
- **Infobulle instantanée & cumul 24h** : au survol de n'importe quelle case (`J` ou `N`, pleine, vide ou fusionnée), une infobulle visuelle instantanée (sans le statut interne ex. « planifié ») affiche le détail des créneaux (durée de travail effective et pause éventuelle) ainsi que le **temps de travail effectif cumulé sur 24h (`J 07-19` + `N 19-07`)**.
- **Édition demi-journée avec override** : clic sur une demi-journée → modale créneau (lecture seule pour le rôle `agent`, éditable selon `can_edit` pour `admin` / `cadre` / `manager`), pré-vérification temps réel des conflits (`CONFLICT_MAX_DAILY_HOURS`, `CONFLICT_REST_MIN` — temporairement suspendue côté UI), découpage automatique par tranches de 12h, auto-rognage/fractionnement en cas de chevauchement partiel, possibilité d'override avec justification obligatoire (`is_manual = true`, `override_reason`, `override_by`).
- **Indicateurs** : mise à jour immédiate des indicateurs rouges de déviation après toute création, modification ou suppression de créneau *(temporairement suspendus côté UI)* ; indicateur transport *(Phase 6)*.

### 11.2 Autres vues

- Hebdomadaire, mensuelle, équipe (coverage)

## 12. Suivi d'activité

### 12.1 Compteurs

- Heures travaillées (par user, équipe, type horaire)
- HS au-delà du seuil hebdomadaire global
- Congés, formation, absence
- RC acquis/consommés
- Compteur RC → CP

### 12.2 Alertes

- Détection auto écarts
- Rapport exportable (PDF + JSON)

## 13. Notifications (Phase 2+)

| Événement | Canal | Destinataire |
|-----------|-------|--------------|
| Affectation modifiée | Email + in-app | User |
| Demande échange | In-app | User B + Manager |
| Échange validé/refusé | Email + in-app | User A et B |
| Absence déclarée | Email | Manager |
| Listing transport | Email | Transporteur + interne |

## 14. Exports

| Format | Contenu | Destinataire |
|--------|---------|--------------|
| PDF | Planning + listings | Manager |
| Excel | Données brutes + synthèse | Manager/Admin |
| ICS | Calendrier personnel | User |
| CSV | Export comptable | Admin |
| JSON | Dump complet DB | **Admin uniquement** |

**Sécurité dump JSON** :
- Admin uniquement
- Exclusion secrets LDAP chiffrés (bind_password)
- Log audit de chaque export/import

## 15. Règles métier spécifiques

### 15.1 Calcul des heures

- Heures travaillées effectives = somme de la durée effective des shifts **hors types marqués `est_heure_repos = true`** (base du calcul des heures supplémentaires)
- `HS` = additif sur une demi-journée (ex. `JTC` 10h + `HS` 2h = 12h) ; au-delà du seuil hebdomadaire global pour les compteurs
- Nuit = shift >50% entre 21h et 6h (configurable)
- Journée = minuit à minuit
- Semaine = lundi à dimanche
- Récap par type horaire

### 15.2 Jours fériés

- Voir §4.4. Référentiel `jours_feries` (`JourFerie`), associable optionnellement aux couples équipe/poste via `equipe_poste_jours_feries`.
- Majoration auto si shift férié (taux configurable)

### 15.3 Astreintes

- Types `AS_SITE` et `AS_DOM` (pas de type générique `ASTREINTE`)
- Périodes planifiées en avance
- Interventions réelles dans `InterventionAstreinte` (§5.2)
- Lien avec règles repos et HS

## 16. Audit et historique

- Log : `user_id`, `timestamp`, `old_value`, `new_value`, `reason`
- Override : `override_by`, `override_reason`
- Historique consultable manager (équipe) et admin (tout)
- Rétention : 2 ans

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
| Email interne copie | — | Admin |
| Langue | fr | User |

## 18. Import JSON initial & seed référentiel (CLI)

Commandes CLI idempotentes pour l'initialisation des données :
- `python -m app.cli import-postes <chemin|->` (déduplication par `nom` uniquement, sans `code` ni `date_cloture`)
- `python -m app.cli import-agents <chemin|-> [--service-code CODE]`
- `python -m app.cli seed-jours-feries [--start-year 2026 --end-year 2030]` (seed des 12 jours fériés légaux Nouvelle-Calédonie, art. Lp. 232-1 : 9 `date_annuel` fixes + 3 `chome_specifique` mobiles par année dans la plage)

---

*Dernière mise à jour : 2026-12-23*
