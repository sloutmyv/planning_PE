# UX Flows — Planning PE

## 1. Parcours utilisateur : Agent (consultation)

### 1.1 Login

```
[Page login]
  → Saisie matricule + mot de passe Windows
  → Click "Connexion"
  → Validation LDAP
  → Succès : redirection /planning
  → Échec : message "Matricule ou mot de passe incorrect"
```

**Écran login**
- Champ matricule (texte, auto-focus)
- Champ mot de passe (masqué)
- Checkbox "Se souvenir de moi" (refresh token 30j)
- Lien "Mot de passe oublié ?" → page info (contacter admin)
- Bouton "Connexion"

### 1.2 Consultation planning (accueil)

```
[Dashboard /planning]
  → Vue service/département compacte par défaut : toutes les équipes, mois calendaire complet (centrage horizontal automatique sur le jour J s'il est dans la période affichée)
  → En-tête (`<header>`) : sélecteur de service réservé à l'admin (`‹` / `›` + dropdown) affiché à côté de « Planning »
  → Barre d'outils compacte (`h-8` sur une seule ligne) : indicateur de service en lecture seule à gauche du sélecteur de période identique au suivi des heures (`‹` | `Jour` / `Semaine` / `Mois` / `Trimestre` / `Année` | `›` + champs manuels `Du` / `Au` inline et badge `Personnalisée`)
  → Filtres masqués par défaut, affichés sur UNE SEULE ligne avec en tête le sélecteur de vue (`Planning` / `Planning transport` / `Planning mise à blanc`)
  → Période : Jour / Semaine / Mois (calendaire complet) / Trimestre / Année / Personnalisée (max 366 jours inclus)
  → Navigation : Précédent / Suivant (décale la fenêtre exacte en mode `Personnalisée`) ; bouton `Ajouter un créneau` (remplace `Aujourd'hui`, ouvre `AddSlotModal` avec saisie d'intervalle continu ou répété par période et option `Écraser les créneaux planifiés sur la période`)
  → Filtres en cascade : Service → Département → Équipe, plus Poste et Type horaire
      • Le filtre Type horaire met visuellement en valeur les créneaux correspondants
  → Deep link URL : période et filtres synchronisés dans l'URL
  → Click demi-journée → modale créneau (`AssignmentEditModal`, lecture seule pour agent, éditable selon droits)
  → Click `+` à côté d'un créneau dans une demi-journée → modale `Créer un créneau` (retrait du champ `Statut`)
```

**Structure grille compacte (de gauche à droite, Phase 4)**
- Largeur totale des colonnes sticky réduite à **`362px`** et hauteur de ligne minimaliste.
- Format des dates en en-tête : **`Sam 02/12/26`**.
- **Jours fériés** : colonnes teintées dans la frise (indépendamment du plan de roulement).

| Colonne | Contenu | Source |
|---------|---------|--------|
| Département *(sticky)* | Texte vertical discret (`rowSpan`) | `Departement.nom` |
| Équipe *(sticky)* | Nom | `Team.nom` |
| Poste *(sticky)* | Nom | `Poste.nom` |
| Agent *(sticky)* | Nom + prénom (ou badge **`Poste Vacant`** sur les lignes `is_vacant_placeholder`) | `User.nom` + `User.prenom` |
| Planning | Demi-journées `07-19` / `19-07` (multi-créneaux + bouton `+`, rectangle unique fusionné pour les créneaux sur mesure multi-jours) | `Assignment` |

*(Les colonnes `N° chambre` et `Arrêt navette` issues de `AffectationAgentChambre` / `AffectationAgentArret` sont différées en Phase 6.)*

**Demi-journées**
- 07:00→19:00 (jour) et 19:00→07:00 (nuit)
- Couleur par type d'horaire
- Distinction visuelle : créneau issu d'un **Roulement journalier** affiché **sans rond jaune** ; créneau **Sur mesure** affiché **avec rond jaune**
- Créneau sur mesure multi-jours (`custom_group_id`) : affiché en **rectangle unique fusionné** sur toute la période
- Heures supplémentaires (`HS`) : affichage additif sur la demi-journée sans rogner les créneaux non-`HS` (ex. `JTC` 10h + `HS` 2h = 12h)
- Positionnement et largeur proportionnels aux horaires réels dans chaque case de 12h ; masquage automatique du code si la barre est trop étroite (code lisible au survol)
- Infobulle instantanée (sans le statut interne type « planifié ») au survol de toute case (`J` ou `N`, pleine, vide ou fusionnée), affichant le détail des créneaux (hors `est_heure_repos`, avec pause éventuelle) et le **temps de travail effectif sur 24h (`J 07-19` + `N 19-07`)**
- Indicateur transport *(Phase 6)* : icône si transport planifié

**Indicateurs déviation (`DeviationIndicator`)**
- Point rouge sur agent / journée / semaine
- Survol + clic → panneau/tooltip de détail des règles violées (fermeture par touche `Escape`)

### 1.3 Onglet Transport

```
[Navbar] → [Transport]
  → Liste transports planifiés sur le mois
  → Option imprimer listing (PDF)
  → Vue planning : calendrier transports
```

### 1.4 Onglet Base Vie

```
[Navbar] → [Base Vie]
  → Liste mises à blanc sur un mois
  → Option imprimer listing (PDF)
  → Vue planning : calendrier mises à blanc
```

### 1.5 Demande d'échange

```
[Popup shift] → "Demander échange"
  → Modal : sélection user cible
  → Message optionnel
  → Envoi → notification
```

### 1.6 Demande de congé / absence

```
[Popup shift] → "Signaler absence"
  → Modal : type, dates, commentaire
  → Envoi → statut "absent" (en attente validation)
```

## 2. Parcours utilisateur : Manager / Cadre

### 2.1 Vue département / équipe

```
[Dashboard /planning] → "Mon département" / "Mon équipe"
  → Même vue que user mais éditable
  → Indicateurs : couverture, alertes, demandes
```

### 2.2 Affectation manuelle et ajout par période

```
[Vue planning] → Click demi-journée
  → Modale créneau (`AssignmentEditModal` — Créer / Modifier un créneau) :
      • Mode lecture seule pour `agent` (ou ligne non éditable : consultation des détails uniquement)
      • Mode édition (`admin` / `cadre` / `manager` sur son périmètre) :
          - Bascule **`Roulement journalier`** (pré-rempli depuis `meta.plans_journalier`, sans rond jaune) / **`Sur mesure`** (saisie libre type horaire + plage horaire, avec rond jaune)
          - Saisie d'intervalle **`Date début + Heure début → Date fin + Heure fin`** (pouvant couvrir plusieurs jours, découpé automatiquement par tranches de 12h `07:00–19:00` et `19:00–07:00`) ; champ `Statut` retiré dans la modale `Créer un créneau`
          - Pour un créneau sur mesure multi-jours (`custom_group_id`) : édition/suppression possible de l'ensemble du groupe (`apply_to_group` / `delete_group`)
  → Vérification temps réel (`POST /assignments/check` : temporairement désactivée côté UI tant que les règles de dépassement d'heures sont suspendues)
  → Si OK : affectation créée (`201`) ou mise à jour (`200`), marquée `is_manual = true` (découpage auto 12h + auto-rognage/fractionnement en cas de chevauchement partiel ; règle additive `HS`)
  → Si conflit (`409`) : message détaillé + possibilité d'override (avec justification obligatoire)
  → Après enregistrement ou suppression : mise à jour immédiate de la grille (et des indicateurs de déviation lorsque réactivés)

[Vue planning] → Click `+` à côté d'un créneau dans une demi-journée
  → Modale `Créer un créneau` (sans champ `Statut`)
  → Bascule **`Roulement journalier`** / **`Sur mesure`** + saisie d'intervalle `Date début + Heure début → Date fin + Heure fin` (ajout d'un second créneau, `HS` additif, ou fractionnement / débordement auto par tranches de 12h)

[Vue planning] → Bouton `Ajouter un créneau` (barre de navigation, remplace `Aujourd'hui`)
  → Modale `AddSlotModal` (`POST /assignments/bulk`) : agent, bascule **`Roulement journalier`** / **`Sur mesure`** (type horaire pré-rempli ou libre), saisie d'intervalle **`Date début + Heure début → Date fin + Heure fin`** (mode `"continuous"` découpé automatiquement par tranches de 12h sur plusieurs jours, ou mode `"per_day"` répété par demi-journée sur la période, max 366j)
  → Option `Écraser les créneaux planifiés sur la période`
```

**Override**
- Checkbox "Forcer" + champ "Justification" obligatoire (`422 OVERRIDE_REASON_REQUIRED` si vide)
- Audit : `override_by`, `override_reason`, `updated_by`

### 2.3 Régénération planning

```
[Menu Équipe] → "Régénérer planning"
  → Modal : date début régénération
  → Option : "Conserver modifications manuelles"
  → Aperçu impact
  → Application : nouvelle génération à partir date, passé conservé
```

### 2.4 Validation échanges

```
[Dashboard] → Badge "N demandes"
  → Liste demandes
  → Détail : User A, shift A, User B, shift B
  → Boutons : Valider / Refuser (commentaire)
```

### 2.5 Gestion absences

```
[Dashboard] → "Absences à valider"
  → Liste : user, type, dates
  → Valider → shifts "absent", proposition remplaçants
  → Refuser → notification user
```

## 3. Parcours utilisateur : Admin

L'en-tête de l'interface d'administration affiche **`Planning - Admin`** (application multi-services).

### 3.0 Parcours démarrage (`/admin/parcours`)

```
[Admin] → [Parcours démarrage] (/admin/parcours)
  → Alimenté par GET /api/v1/admin/setup-status
  → Chaîne Organisation : Service → Département → Équipe → Postes (associés aux équipes) → Agents (affectés aux postes d'équipe)
  → Chaîne Roulements : Types d'horaire → Roulements journaliers (/admin/plans-journalier) → Plans de roulement
  → Indicateurs de complétion + accès direct à chaque étape
```

**Prérequis bloquants / guidés** :
- **Département** : exige ≥ 1 Service
- **Équipe** : exige ≥ 1 Département
- **Roulement journalier** (`/admin/plans-journalier`) : exige ≥ 1 Service et ≥ 1 Type d'horaire
- **Plan de roulement** : exige ≥ 1 Service et ≥ 1 Roulement journalier éligible roulement

### 3.1 Configuration LDAP

```
[Admin] → [Paramètres] → [LDAP]
  → Formulaire : server, port, ssl, base_dn, bind_dn, bind_password
  → Bouton "Tester connexion"
  → Sauvegarde chiffrée
```

### 3.2 Gestion agents

```
[Admin] → [Agents] (/admin/agents)
  → Table : matricule, nom, prénom, email, statut, type_agent, role, acces_planning (lecture seule), Rattachement, date_depart
  → Colonne Rattachement sur 2 lignes (sans troncature) :
      • Ligne 1 : Service
      • Ligne 2 : Département · Équipe
  → Actions : créer, modifier, **Mutation / Changer de service**, supprimer, masquer
  → Export/Import JSON (admin uniquement)
```

- Fiche Agent simplifiée (sans les sections 3 & 4 dédiées aux anciens droits/temps partiel/validateurs) :
  - **Statut** (valeurs techniques inchangées `executant`/`maitrise`/`encadrant`) : affiché dans l'ordre **`Agent`** / **`Maîtrise`** / **`Cadre`**.
  - **Rôle** (valeurs techniques inchangées `admin`/`cadre`/`manager`/`agent`) : affiché **`Admin`** / **`Cadre`** / **`Manager`** / **`Exécutant`** (`agent` affiché en `Exécutant`), calculant automatiquement **`acces_planning`** en lecture seule.
  - **`date_depart`** : strictement réservée au départ de l'entreprise (ne pas utiliser pour une mutation).
- Modale **« Mutation / Changer de service »** :
  - Affiche l'historique et les affectations en cours de l'agent (`GET /api/v1/admin/agents/{id}/affectations` : service, département, équipe, poste, `date_debut`, `date_fin`, `active`).
  - Formulaire de mutation (`POST /api/v1/admin/agents/{id}/transfer`) : `service_id`, `departement_id` (opt.), `equipe_id` (opt.), `poste_id` (opt.), `date_effet`.
  - Clôture automatiquement à `date_effet - 1 jour` les affectations actives débutant `< date_effet` ; affiche une erreur si `409 CONFLICT_OVERLAP` (affectation débutant `>= date_effet` ou poste cible déjà occupé).
  - Crée optionnellement la nouvelle affectation à `date_effet` et met à jour le rattachement courant (`effective_immediately = true` si `poste_id` est nul ou `date_effet <= today`).

- **`Poste Vacant` (`POSTE_VACANT`)** :
  - Affiché **en tête des sélecteurs d'affectation** (multi-équipes / multi-postes autorisé) avec un badge distinctif.
  - Protégé côté administration : **suppression et mutation désactivées / refusées**.

### 3.3 Gestion types horaire

```
[Admin] → [Types horaire]
  → Table : code, nom, couleur, utilisable_dans_roulement, Heures de repos
  → CRUD complet : inclut la case à cocher « Heures de repos » (`est_heure_repos`)
```

### 3.4 Gestion roulements journaliers

```
[Admin] → [Roulements journaliers] (/admin/plans-journalier)
  → Route technique conservée : /admin/plans-journalier (intitulé affiché : "Roulements journaliers")
  → Prérequis : ≥ 1 Service et ≥ 1 Type d'horaire
  → Table : nom, type horaire, heure début, heure fin, **`Travail / Pause`** (en heures, remplace la colonne `Description`), service (colonne `Service` : code du service uniquement via `service_code`)
  → CRUD : nom, description, type (dropdown restreint aux types `utilisable_dans_roulement = true`, sans case « Uniquement utilisables en roulement »), heures (défaut 07:00-19:00), section **Pause** (`pause_debut` / `pause_fin`, les 2 bornes ou aucune, incluses dans les horaires y compris nuit `19:00 → 07:00`) avec affichage de la durée totale de travail, service
  → Validation backend : `422 SHIFT_TYPE_NOT_ROTATION_ELIGIBLE` si le type d'horaire n'est pas éligible roulement
```

### 3.5 Gestion plans roulement

```
[Admin] → [Plans roulement] (/admin/plans-roulement)
  → Prérequis : ≥ 1 Service et ≥ 1 Roulement journalier éligible roulement
  → Table : nom, durée semaines, service (sans colonne Pause ni colonne/filtre type)
  → CRUD : nom, description, duree_semaines (1–52, ex. 16 semaines), service, séquence (éditeur multi-semaines, multi-créneaux 24h/24) — champ « Temps de pause » supprimé (pauses portées par les roulements journaliers)
```

**Éditeur multi-semaines** :
- Badge `Cycle de N semaine(s)`
- Boutons explicites **`+ Ajouter une semaine`**, **`Dupliquer`** et **`Supprimer`** par semaine (en plus du champ numérique `1–52`)
- **Multi-créneaux 24h/24** : chaque jour permet d'associer **0, 1 ou plusieurs roulements journaliers** (`plan_journalier_ids`, sans doublon sur un même jour). Compatibilité legacy en entrée : `plan_journalier_id` est converti en `plan_journalier_ids`.

### 3.6 Gestion services et départements

```
[Admin] → [Services] (/admin/services)
  → Table : code, nom, fuseau_horaire, adresse
  → CRUD : tous champs

[Admin] → [Départements]
  → Sous-titre : « Gestion des départements rattachés aux services »
  → Prérequis : ≥ 1 Service
  → Table : code, nom, service, ordre, date_cloture (sans couleur)
  → CRUD : code, nom, service (dropdown), ordre (saisie libre, tout entier >= 0, `step=1`, défaut 10), date_cloture
  → Tri par défaut : (service_nom ASC, ordre ASC, nom ASC, id ASC)
  → Défaut : Encadrement, Exploitation, Maintenance, Support
```

### 3.7 Gestion équipes et composition

```
[Admin] → [Équipes] (/admin/equipes)
  → Prérequis : ≥ 1 Département
  → Table : nom, description, département, couleur, ordre, manager, effectif_cible (colonnes `code`, `date_cloture` et filtre `include_closed` retirés ; colonne "Postes / Agents" retirée)
  → Ligne dépliable (chevron) sur chaque équipe :
      • Affiche les postes dans l'ordre (ordre ASC)
      • Leurs agents en cours (active = true)
      • Leur plan de roulement en cours (active = true)
  → CRUD : tous champs (unicité `(departement_id, nom)` ; ordre saisie libre, tout entier >= 0, `step=1`, défaut 10 ; tri (ordre ASC, nom ASC, id ASC))
  → Modale **Composition** allégée :
      • Section « Agents rattachés à l'équipe sans poste affecté » supprimée
      • Compteurs `(N)` retirés au profit de libellés `(s)` : `Poste(s) de l'équipe`, `Agent(s)`, `Plan(s) de roulement`, `Jour(s) férié(s)`, `Historique`
      • Accordéons dépliables par poste (repliés par défaut avec résumé ordre + nom + agent actif + plan actif + bouton `Tout déplier` / `Tout replier`)
      • Pour chaque instance de poste rattachée (`EquipePoste`, doublons du même poste autorisés dans une équipe, désambiguïsés `#1`, `#2`, ordre configurable en saisie libre `step=1`, défaut `10`) :
          - Agents sur période (`affectations_agent_poste`) : un seul agent à la fois par `equipe_poste_id` et un seul poste à la fois par agent (`409 CONFLICT_OVERLAP`) ; section **actifs/à venir** + section **historique** (`date_fin < today`) en dessous
          - Action **`Supprimer`** (remplace `Détacher`) sur les affectations agent-poste
          - Plans de roulement sur période (`affectations_plan_poste`) : actifs/à venir + historique, même `service_id`, anti-chevauchement par `equipe_poste_id` (sans champ `type`)
          - Affichage compact sur **1 seule ligne** : chaque ligne d'agent et de plan de roulement affiche toutes les informations (matricule, prénom nom, période `début → fin`, badge d'état, icônes `Modifier`/`Supprimer`) sur **une seule ligne** et ne précise plus `(agent)` / le rôle à côté de la ressource
          - Bouton **Modifier** (en remplacement de **Clôturer**) sur les affectations actives ET historiques d'agents et de plans : édition inline de `date_debut` / `date_fin` (vider `date_fin` permet de rouvrir une affectation clôturée)
          - Badges d'état : `En cours`, `Se termine aujourd'hui`, `Jusqu'au YYYY-MM-DD`, `À venir`
          - Case à cocher **`Intégrer automatiquement les jours fériés au planning`** (`appliquer_jours_feries`) : applique automatiquement tous les jours fériés globaux et du service en type `FERIE` (badge `Jours fériés` sur l'en-tête replié, mise à jour immédiate du planning auto-généré)
```

### 3.8 Gestion postes

```
[Admin] → [Postes]
  → Table : nom, description (`code`, `date_cloture`, filtre `include_closed` et `couleur` retirés)
  → CRUD : nom (unique), description
  → Note : poste indépendant, réutilisable entre équipes via `EquipePoste` ; l'ordre d'affichage est défini par équipe dans la vue Composition
```

### 3.9 Suppression avec avertissement et gestion des liaisons

Lorsqu'une suppression est bloquée par `409 CONFLICT_IN_USE` (`context.links`), une boîte d'avertissement affiche :
- la liste des liaisons actives (type, libellé, nombre, éléments liés) ;
- les actions proposées selon le contexte :
  - **Clôturer aujourd'hui** (si `can_close` est vrai) ;
  - **Réaffecter vers [cible] et supprimer** ;
  - **Détacher toutes les liaisons et supprimer** (appelle `POST /admin/{entity}/{id}/detach-links` avant suppression).

### 3.9 Affectations périodiques, génération & régénération (`/admin/affectations`)

La page d'administration `/admin/affectations` regroupe **3 onglets** :
1. **`Agents → Postes`** *(libellé sans compteur numérique)* : CRUD complet des affectations périodiques agent→poste d'équipe (`/api/v1/admin/affectations/agent-poste`), filtres par service/département/équipe/poste/statut/recherche, séparation des périodes actives, à venir et passées.
   - Modale de création : champ **`Service`** obligatoire en tête de formulaire pilotant le filtrage en cascade **`Service` → `Équipe` → `Poste`** ; **`Poste Vacant`** est proposé **en tête du sélecteur d'agent**, suivi des **agents du service sélectionné** puis des **autres services**.
   - Modale d'édition : rappel explicite du **`Service`** concerné.
2. **`Plans → Postes`** *(libellé sans compteur numérique)* : CRUD complet des affectations périodiques plan de roulement→poste d'équipe (`/api/v1/admin/affectations/plan-poste`), anti-chevauchement garanti (`409 CONFLICT_OVERLAP`).
   - Modale de création : champ **`Service`** obligatoire en tête de formulaire pilotant le filtrage en cascade **`Service` → `Équipe` → `Poste`** et filtrant la liste des **plans de roulement** sur le service sélectionné.
   - Modale d'édition : rappel explicite du **`Service`** concerné.
3. **`Génération & Régénération`** :
   - **Sélection multi-équipes** (partagée entre génération et régénération) avec **filtre rapide par service** et boutons **« Tout sélectionner » / « Tout désélectionner »**.
   - **Génération initiale** (`POST /api/v1/planning/generate`) : période `date_debut` → `date_fin` (max 730 jours), mode jours fériés (`poste` / `tous` / `aucun`), simulation (`dry_run`) puis application ; affiche le **récapitulatif global** et le **détail par équipe (`per_team`)**.
   - **Panneau « Régénération à partir d'une date »** (`POST /api/v1/planning/regenerate`) en **2 étapes** :
     1. **« Aperçu de l'impact »** (`dry_run: true`) : période `date_debut`, `date_fin` (optionnelle), option « Conserver les modifications manuelles » (`conserver_modifications`, cochée par défaut) et mode jours fériés ; affiche le **récapitulatif global** (`to_create`, `to_update`, `to_delete`, `preserved`, `holidays_applied`, `regenerated`), le **détail par équipe (`per_team`)** et d'éventuels conflits (ex. `OTHER_TEAM_ASSIGNMENT`).
     2. **« Appliquer la régénération »** (`dry_run: false`) : régénère atomiquement les équipes sélectionnées à partir de `date_debut` sans toucher au passé (`< date_debut`) tout en préservant les créneaux manuels si l'option est active.
   - **Invalidation complète de l'aperçu d'impact** : tout changement de paramètre (équipes sélectionnées, dates, option de préservation, mode jours fériés) réinitialise l'aperçu d'impact et désactive l'application jusqu'à une nouvelle simulation.
   - **Visualisation des créneaux différée à la Phase 4** : le tableau « Aperçu des créneaux générés » et le bouton « Voir les créneaux » sont retirés de `/admin/affectations` (la consultation des créneaux est reportée à la vue planning Phase 4).

```
[Admin] → [Affectations] (/admin/affectations)
  ├── Onglet « Agents → Postes » (sans compteur) : Service obligatoire → Équipe → Poste ; agents regroupés par service
  ├── Onglet « Plans → Postes » (sans compteur) : Service obligatoire → Équipe → Poste ; plans filtrés par service
  └── Onglet « Génération & Régénération » :
        ├── Sélection multi-équipes (filtre service, Tout sélectionner / Tout désélectionner)
        ├── Génération initiale (POST /api/v1/planning/generate) → récap global + per_team
        └── Panneau « Régénération à partir d'une date » :
              1. « Aperçu de l'impact » (dry_run: true) → invalidé à tout changement de paramètre
              2. « Appliquer la régénération » (dry_run: false) → récap global + per_team
```

### 3.10 Gestion jours fériés

```
[Admin] → [Jours fériés] (/admin/jours-feries)
  → 2 sections visuelles distinctes :
      1. Jours fériés fixes annuels (`date_annuel`) : récurrents sans année (`jour: 1..31`, `mois: 1..12`, `date: null`), validation bissextile 2024 (`29/02` autorisé ; `30/02`, `31/02`, `31/04` rejetés en 422), affichés `14 juillet`
      2. Jours fériés spécifiques datés (`chome_specifique`) : `date: YYYY-MM-DD`, `jour: null`, `mois: null`, affichés `06/04/2026`
  → Tri API : `date_annuel` par (mois ASC, jour ASC, nom ASC, id ASC), puis `chome_specifique` par (date ASC, nom ASC, id ASC)
  → CRUD : nom, type, jour/mois ou date selon la catégorie
  → Application automatique aux postes dont la case `appliquer_jours_feries` est cochée dans la modale Composition (`/admin/equipes`) — synchronisation immédiate des créneaux auto-générés (`FERIE`, auto-créé si absent) avec bandeau d'information (`synced_assignments`)
  → Suppression directe (`204`) restaurant automatiquement les créneaux `FERIE` auto-générés vers leur `plan_journalier.type_horaire_id`
```

### 3.11 Gestion transport (`/admin/transport`)

```
[Admin] → [Transport] (/admin/transport)
  → Chargement paginé de tous les référentiels (`page_size = 200` via `fetchAllPages`, `Promise.allSettled` + alerte `refError` explicite si un référentiel échoue)
  → Arrêts : CRUD (nom, adresse, service) ; suppression protégée (`409 CONFLICT_IN_USE`)
  → Trajets : CRUD avec libellé « Vers service » / « Vers domicile » :
      • Hiérarchie optionnelle parent / fille (1 niveau, même service et direction, badge `Parent · N fille(s)` ou `↳ Fille de <nom>`)
      • Arrêts ordonnés (↑/↓) avec `temps_precedent_minutes` (1er arrêt = `Départ 0 min`) + encart `Temps de trajet : dernier arrêt → Service (min)` en aller (ou `Relais parent` pour un trajet fille ; supprimé en retour parent) + heures de passage sur chaque arrêt
      • Horaires du trajet : libellé contextuel (`Heure d'arrivée sur site` en aller / `Heure de départ du site` en retour, utilisé pour la planification automatique) + `Heure de départ navette (opt.)` ; liste unifiée avec édition inline (Modifier / Supprimer, sans badges `Manuel`/`Auto` ni terme `Surcharge départ`) ou héritage auto du parent (bouton « Copier les horaires du parent »)
      • Tableau : colonne `Horaires` compacte (heure de départ de la navette uniquement, + badge `Hérité` si applicable), colonne `Arrêts & durée` élargie (segments insécables avec temps de trajet ET heure d'arrivée à chaque arrêt), colonne `Service` compacte (code service avec nom complet au survol)
      • Suppression d'un parent bloquée (`409 CONFLICT_IN_USE`, liste des trajets fille)
  → Affectations Agents → Arrêts : CRUD périodique (hors `POSTE_VACANT`)
  → Emails : transporteur + interne
```

### 3.12 Gestion base vie

```
[Admin] → [Base Vie]
  → Chambres : CRUD (nom, service)
```

### 3.13 Exports & Sauvegarde (`/admin/sauvegarde`)

```
[Admin] → [Exports & Sauvegarde] (/admin/sauvegarde)
  → Carte « Export JSON » : téléchargement du dump complet (14 tables, sans secrets LDAP / password_hash / clés techniques)
  → Carte « Import JSON » :
      • Sélection d'un fichier .json + aperçu (format_version, exported_at, nombre de tables)
      • Mode : « Fusionner (recommandé) » (`merge`) ou « Remplacer toute la base » (`replace`, bannière d'avertissement)
      • Workflow strict en 2 étapes :
          1. « Valider l'import (dry-run) » (`dry_run=true`) → affiche les compteurs créés / mis à jour / ignorés par table
          2. « Appliquer l'import » (`dry_run=false`, actif uniquement pour le couple fichier + mode validé)
```

### 3.14 Journal des actions

```
[Admin] → [Journal]
  → Liste : user, timestamp, action, entité, old_value, new_value, override_reason
  → Filtres : user, date, type
```

## 4. Composants UI

### 4.1 TopBar

- Navigation horizontale en haut (réductible)
- Menu : Planning, Transport, Base Vie, Admin
- Filtres, options affichage, navigation période
- Responsive : hamburger mobile

### 4.2 CalendarGrid

- Colonnes fixes : département, équipe, agent, chambre, navette
- Colonnes jours : 2 demi-journées chacun
- Click cellule → popup modification
- Sticky colonnes gauche, scroll horizontal
- Indicateurs : déviation (rouge), transport (icône)

### 4.3 ShiftBadge

- Pastille couleur type horaire
- Variantes : planifie (bordure), confirme (plein), absent (hachuré)

### 4.4 DeviationIndicator

- Point rouge sur agent/journée/semaine
- Click → tooltip détail

### 4.5 TransportIndicator

- Icône navette sur jours avec transport
- Click → détail transport

### 4.6 Modal

- Overlay, fermeture ESC ou clic extérieur (un cliqué-glissé démarrant à l'intérieur de la modale et se terminant sur le fond ne ferme pas la modale)
- Tailles : sm, md, lg

## 5. Navigation

### 5.1 Menu principal (topbar)

| Item | Rôle | URL |
|------|------|-----|
| Planning | Tous | /planning |
| Suivi heures | Manager+ (Manager / Cadre / Admin ; lien masqué et `403` pour Exécutant) — période `Jour / Semaine / Mois / Trimestre / Année` avec `Précédent / Suivant` + saisie manuelle (`Du / Au`, mode `Personnalisée`), histogramme **Heures / Créneaux** groupé par agent + onglets de détail sans seuil HS ni bandeau KPI | /suivi |
| Transport | Tous (génération/statut Manager+, vue `Planning transport` active dans `/planning` + indicateur `Bus` dans la grille) | /transport |
| Base Vie | Tous (génération/statut Manager+, vue `Planning mise à blanc` active dans `/planning`, bascule **Liste / Planning** chambres × jours) | /base-vie |
| Mon équipe | Manager+ | /team |
| Demandes | Manager+ | /requests |
| Parcours démarrage | Admin | /admin/parcours |
| Agents | Admin | /admin/agents |
| Types horaire | Admin | /admin/types-horaire |
| Roulements journaliers | Admin | /admin/plans-journalier |
| Plans roulement | Admin | /admin/plans-roulement |
| Services | Admin | /admin/services |
| Départements | Admin | /admin/departements |
| Équipes | Admin | /admin/equipes |
| Postes | Admin | /admin/postes |
| Affectations | Admin | /admin/affectations |
| Jours fériés | Admin | /admin/jours-feries |
| Exports & Sauvegarde | Admin | /admin/sauvegarde |
| Arrêts navette / Transport | Admin | /admin/transport |
| Chambres / Base Vie | Admin | /admin/base-vie |
| Paramètres | Admin | /admin/settings |
| Journal | Admin | /admin/journal |
| Profil | Tous | /profile |

### 5.2 Responsive

- Desktop : topbar complète
- Tablet : topbar réduite
- Mobile : hamburger, vue simplifiée

## 6. États et feedback

### 6.1 Chargement

- Skeleton screens
- Spinner actions

### 6.2 Erreurs

| Erreur | Affichage |
|--------|-----------|
| Réseau | Toast "Connexion perdue" |
| 403 | Page "Accès non autorisé" |
| 404 | Page "Page non trouvée" |
| 500 | Toast "Erreur serveur" |
| Conflit | Modal détaillé + override |

### 6.3 Succès

- Toast vert, disparition 3s

## 7. Accessibilité & cohérence des formulaires

- Contraste 4.5:1 (texte), 3:1 (UI)
- Focus visible
- Navigation clavier
- Labels ARIA
- Hauteur harmonisée des champs `<input>` et `<select>` : `40px` (`h-10`) en base dans `index.css`, `h-8` sur les barres inline compactes.
- Boutons **`Modifier`** et **`Supprimer`** discrets en icônes uniquement (`h-7 w-7`, attributs `title` et `aria-label`) dans les tableaux et listes d'administration.

---

*Dernière mise à jour : 2026-12-23*
