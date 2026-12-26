# Feuille de route — Planning PE

Développement par blocs vérifiables et testés, avancement incrémental. Chaque bloc = une fonctionnalité testable, avec critères d'acceptation clairs.

## Principes

- Un bloc à la fois
- Spec écrite avant implémentation
- Tests obligatoires (unit + intégration)
- Preuve de commande (résultat réel, pas de simulation)
- Commit après chaque bloc validé
- Revue avant merge

---

## Phase 0 — Hello World (Semaine 0)

### Bloc 0.1 — Setup minimal + page Hello World

**Objectif** : Repo initialisé, page "Hello World" accessible sur VM112, preuve de concept immédiate.

**Livrables** :
- [ ] Structure repo minimale (backend/, frontend/, docs/)
- [ ] Backend FastAPI minimal avec route `/` retournant "Hello World"
- [ ] Frontend React minimal avec page "Hello World"
- [ ] Dockerfile multi-stage (Python + Node)
- [ ] docker-compose.yml (app + db + redis)
- [ ] .env.example
- [ ] Port exposé sur VM112 (ex: 8080)

**Critères d'acceptation** :
- `docker compose up` démarre sans erreur
- `curl http://localhost:8080` retourne "Hello World" (backend)
- `curl http://localhost:8080/api/v1/health` retourne `{"status":"ok"}`
- Page React "Hello World" visible sur http://VM112:8080

**Tests** :
- `docker compose ps` : 3 services running
- `curl localhost:8080/api/v1/health` : OK
- Navigateur : http://10.0.60.188:8080 affiche "Hello World"

---

## Phase 1 — Fondations (Semaines 1-2)

### Bloc 1.1 — Modèles DB de base

**Objectif** : Modèles SQLAlchemy pour entités principales.

**Livrables** :
- [x] Modèle `Service` (initialement `Site`)
- [x] Modèle `Departement`
- [x] Modèle `Team` (équipe)
- [x] Modèle `Poste`
- [x] Modèle `User` (agent)
- [x] Modèle `ShiftType` (type horaire)
- [x] Migration Alembic initiale

**Critères d'acceptation** :
- `alembic upgrade head` sans erreur
- Tables créées avec bonnes contraintes (FK, unique)
- `alembic downgrade -1` fonctionne

**Tests** :
- `pytest backend/tests/test_models.py` : création/lecture chaque entité

---

### Bloc 1.2 — Auth LDAP + JWT

**Objectif** : Login LDAP, génération JWT, middleware auth.

**Livrables** :
- [x] Service LDAP (bind, recherche user)
- [x] Endpoint POST /auth/login
- [x] Génération access_token + refresh_token (cookie httpOnly)
- [x] Middleware JWT (vérification, expiration)
- [x] Endpoint POST /auth/refresh
- [x] Endpoint POST /auth/logout

**Critères d'acceptation** :
- Login avec matricule/mdp valide retourne tokens
- Login avec mdp invalide retourne 401
- Token expiré retourne 401
- Refresh génère nouveau access_token
- Refresh token dans cookie httpOnly, pas body JSON

**Tests** :
- `pytest backend/tests/test_auth.py` : login succès/échec, refresh, logout
- Mock LDAP pour tests

---

### Bloc 1.3 — Interface administration (base)

**Objectif** : Interface admin accessible par user avec droits admin.

**Livrables** :
- [x] Middleware vérification rôle admin
- [x] Layout admin (sidebar/topbar distinct)
- [x] Page dashboard admin (placeholder)
- [x] Protection routes /admin/* (403 si non admin)
- [x] Compte admin initial créable via CLI

**Critères d'acceptation** :
- User non admin ne peut pas accéder /admin (403)
- User admin voit interface admin
- CLI `create-admin` fonctionne

**Tests** :
- `pytest backend/tests/test_admin.py` : accès autorisé/refusé
- E2E : login admin → dashboard visible

---

## Phase 2 — Référentiels (Semaines 3-4)

### Bloc 2.1 — CRUD Services et Départements

**Objectif** : Endpoints CRUD + UI admin.

**Livrables** :
- [x] Endpoints CRUD /admin/services (initialement /admin/sites)
- [x] Endpoints CRUD /admin/departements
- [x] Page admin liste + formulaire (dans interface admin)

**Critères d'acceptation** :
- Création/lecture/modification/suppression fonctionne
- Validation champs obligatoires
- Pagination liste

---

### Bloc 2.2 — CRUD Équipes et Postes

**Objectif** : Endpoints CRUD + UI admin.

**Livrables** :
- [x] Endpoints CRUD /admin/equipes
- [x] Endpoints CRUD /admin/postes
- [x] Page admin liste + formulaire

**Critères d'acceptation** :
- Équipe liée à département (dropdown)
- Poste indépendant (réutilisable entre équipes)
- Couleur sélectionnable (color picker)

---

### Bloc 2.3 — CRUD Agents

**Objectif** : Gestion agents simplifiée.

**Livrables** :
- [x] Endpoints CRUD /admin/agents
- [x] Champs : matricule, nom, prénom, email, statut, type_agent, `role` (`admin` / `cadre` / `manager` / `agent`), `service_id`, `departement_id`, `equipe_id`, `date_depart` (`acces_planning` dérivé en lecture seule)
- [x] Masquage agents partis (date_depart)
- [x] Page admin avec filtres

**Critères d'acceptation** :
- Tous les champs éditables
- Agent avec date_depart masqué par défaut
- Option "afficher masqués"

---

### Bloc 2.4 — CRUD Types horaire et Plans journalier

**Objectif** : Référentiels pour roulements.

**Livrables** :
- [x] Endpoints CRUD /admin/types-horaire
- [x] Endpoints CRUD /admin/plans-journalier
- [x] UI avec sélection type horaire (dropdown filtré)

**Critères d'acceptation** :
- Type horaire a flag `utilisable_dans_roulement`
- Plan journalier lié à type horaire
- Heures début/fin par défaut 07:00-19:00

---

### Bloc 2.5 — CRUD Plans roulement

**Objectif** : Composition cycles.

**Livrables** :
- [x] Endpoints CRUD /admin/plans-roulement
- [x] Éditeur séquence (semaines × jours)
- [x] Aperçu calendrier type

**Critères d'acceptation** :
- Séquence définie par semaine et jour
- Plans journalier sélectionnables (filtrés utilisable_dans_roulement)
- Durée cycle configurable (1-52 semaines)

---

### Bloc 2.6 — Raffinements référentiels (Service, rôles, composition équipe, parcours admin, verrouillage suppressions, multi-semaines)

**Objectif** : Aligner les référentiels sur les décisions métier validées.

**Livrables** :
- [x] Renommage complet `Site` → `Service` (tables `services`, `service_id`, `service_nom`, routes `/admin/services`, URLs `/admin/services`)
- [x] Simplification des rôles (`admin` / `cadre` / `manager` / `agent`, `acces_planning` dérivé lecture seule, cloisonnement planning par service) et retrait des champs supprimés (`manager`, `cadre`, `eligible_derogation_60h`, `quotite`, `contrat_heures`, validateurs métier, temps partiel)
- [x] Table `EquipePoste` (`equipe_postes`) + `AffectationAgentPoste` (`affectations_agent_poste`) et vue **Composition** dans `/admin/equipes`
- [x] Page **Parcours démarrage** (`/admin/parcours`, `GET /api/v1/admin/setup-status`) + prérequis bloquants/guidés
- [x] Verrouillage strict des suppressions (`RESTRICT`, `409 CONFLICT_IN_USE` enrichi avec `context.links`, endpoints `POST /admin/{services,departements,equipes,postes,agents}/{id}/detach-links` et boîte d'avertissement UX)
- [x] Éditeur plans de roulement multi-semaines (`+ Ajouter une semaine`, `Dupliquer`, `Supprimer`, badge `Cycle de N semaine(s)`)

**Critères d'acceptation** :
- Aucune occurrence métier résiduelle `Site`/`/admin/sites` (hors `AS_SITE`, `FORM_SITE`, « sur site »)
- `acces_planning` est strictement dérivé du `role`
- Suppression d'une entité liée retourne `409 CONFLICT_IN_USE` avec `context.links`
- Un plan de roulement de 16 semaines est éditable facilement dans l'UI

---

### Bloc 2.7 — Titre multi-services, couleurs épurées, ordre d'affichage, composition poste complète & import JSON

**Objectif** : Finaliser la cohérence multi-services, l'ordonnancement du planning, l'enrichissement de la composition d'équipe et l'import JSON initial.

**Livrables** :
- [x] En-tête admin multi-services : remplacer « Planning PE — Admin » par **`Planning - Admin`**
- [x] Couleurs épurées : conserver `couleur` uniquement sur **Équipes** (`teams`) et **Types d'horaire** (`shift_types`) ; la retirer de **Départements** et **Postes**
- [x] Système d'ordre d'affichage du planning (`ordre` `int >= 0`, défaut `10`, pas `10, 20, 30…`) sur `Departement`, `Team` et `EquipePoste` ; tri `(ordre ASC, nom ASC, id ASC)`
- [x] Composition d'équipe enrichie (`EquipePoste`) :
  - agents sur période (`affectations_agent_poste`) avec séparation **actifs/à venir** et **historique** (`date_fin < today`), modification/clôture sans suppression
  - plans de roulement sur période (`affectations_plan_poste`, anti-chevauchement par `(equipe_id, poste_id)`, même `service_id`, actifs + historique)
  - jours fériés optionnels (`equipe_poste_jours_feries` → référentiel `jours_feries`, CRUD `/admin/jours-feries` + page `/admin/jours-feries`)
  - endpoints de détachement `POST /admin/plans-roulement/{id}/detach-links` et `POST /admin/jours-feries/{id}/detach-links`
- [x] Commandes CLI idempotentes d'import JSON initial : `python -m app.cli import-postes <chemin|->` et `python -m app.cli import-agents <chemin|-> [--service-code CODE]`

**Critères d'acceptation** :
- L'en-tête admin affiche `Planning - Admin`
- `couleur` n'est plus présente ni sur `Departement` ni sur `Poste`
- `Departement`, `Team` et `EquipePoste` sont triés par `(ordre ASC, nom ASC, id ASC)`
- La vue Composition d'équipe gère agents (actifs + historique), plans de roulement (actifs + historique) et jours fériés optionnels par poste
- Les deux commandes CLI d'import JSON sont idempotentes

---

### Bloc 2.8 — Roulements multi-créneaux 24h/24, jours fériés 2 catégories & ergonomie admin

**Objectif** : Renommer les « Roulements journaliers », simplifier `PlanRoulement` pour l'exploitation 24h/24, séparer les jours fériés en 2 catégories strictes et harmoniser l'UX d'administration.

**Livrables** :
- [x] Renommage fonctionnel « Plans journalier(s) » → **« Roulements journaliers » / « Roulement journalier »** dans les libellés UI, guides et docs (routes techniques `/admin/plans-journalier` et `/api/v1/admin/plans-journalier` conservées)
- [x] `PlanRoulement` sans champ `type` (`journee`/`quart`) ni filtre `type` ; `sequence` multi-créneaux 24h/24 (`plan_journalier_ids`, 0..N sans doublon par jour) + compatibilité legacy en entrée (`plan_journalier_id` converti en `plan_journalier_ids`)
- [x] `JourFerie` en 2 catégories distinctes :
  - `date_annuel` (`jour: 1..31`, `mois: 1..12`, `date: null`, validation calendaire sur année bissextile 2024 : `29/02` autorisé, `30/02`, `31/02`, `31/04` rejetés en `422`)
  - `chome_specifique` (`date: YYYY-MM-DD`, `jour: null`, `mois: null`)
  - 2 sections visuelles distinctes sur `/admin/jours-feries`, affichage formaté (`14 juillet` vs `06/04/2026`) dans la composition d'équipe, tri API dédié
- [x] `/admin/equipes` : retrait de la colonne `Postes / Agents` ; ligne dépliable (chevron) affichant les postes (`ordre ASC`), leurs agents en cours (`active = true`) et leur plan de roulement en cours (`active = true`)
- [x] Modale `Composition` d'équipe : bouton **`Modifier`** (édition inline de `date_debut`/`date_fin`, vider `date_fin` rouvre une affectation clôturée) à la place de `Clôturer` sur les affectations actives ET historiques ; badges d'état (`En cours`, `Se termine aujourd'hui`, `Jusqu'au YYYY-MM-DD`, `À venir`)
- [x] `/admin/agents` : colonne `Rattachement` sur 2 lignes (ligne 1 : Service ; ligne 2 : `Département · Équipe`, sans troncature)
- [x] Harmonisation hauteur `<input>` et `<select>` (`40px` / `h-10` en base dans `index.css`, `h-8` sur les barres inline compactes)

**Validation (2026-12-21)** :
- Build Docker `planning-pe:dev` : OK
- Vitest (`frontend-test`) : 7 fichiers / 18 tests passés
- Alembic `0006_plans_multi_jf_categories` : roundtrip `0001→…→0006→0005→0006` OK sur `planning_pe_test`, migration appliquée sur `planning_pe`
- Pytest (`planning_pe_test`, Redis `/1`) : 63/63 passés (5 warnings préexistants)
- Smoke checks live (`:8080`) : health OK, 33 postes / 62 agents / 28 shift types intacts, `plans_roulement` sans clé `type`
- Correction `.gitignore` (`lib/` → `/lib/`, `lib64/` → `/lib64/`) afin de versionner `frontend/src/lib/{api.ts,adminApi.ts,holidays.ts}`

**Critères d'acceptation** :
- Tous les libellés utilisateurs affichent « Roulements journaliers » / « Roulement journalier » tout en conservant les routes `/admin/plans-journalier` et `/api/v1/admin/plans-journalier`
- Le champ et le filtre `type` n'existent plus sur `PlanRoulement` (y compris dans `plans_roulement` / `plans_roulement_historique` de la composition d'équipe)
- `sequence` accepte 0, 1 ou plusieurs `plan_journalier_ids` par jour sans doublon, et `plan_journalier_id` legacy est converti en entrée
- `JourFerie` distingue strictement `date_annuel` (29/02 accepté, 30/02/31/02/31/04 rejetés en 422) et `chome_specifique`, avec tri `(mois, jour, nom, id)` puis `(date, nom, id)`
- `/admin/equipes` affiche une ligne dépliable avec postes, agents en cours et plan en cours ; la modale `Composition` permet l'édition inline et la réouverture via `Modifier`
- `/admin/agents` affiche `Rattachement` sur 2 lignes sans troncature
- Les champs `<input>` et `<select>` ont une hauteur cohérente (`40px`/`h-10` en base, `h-8` en barre inline compacte)

---

### Bloc 2.9 — Simplification Équipes/Postes, Composition allégée & anti-chevauchement poste, Roulements éligibles & UX admin

**Objectif** : Retirer `code` et `date_cloture` des équipes et postes, renforcer les règles d'unicité et d'anti-chevauchement sur la composition d'équipe, restreindre les roulements journaliers aux types d'horaire éligibles et polir l'ergonomie globale des modales et tableaux admin.

**Livrables** :
- [x] **Équipes (`Team`) et Postes (`Poste`) sans `code` ni `date_cloture`** :
  - Retrait de `code`, `date_cloture` et des filtres `include_closed` sur modèles, schémas, endpoints et UI `Team`/`Poste`
  - Unicité : `(departement_id, nom)` sur `teams`, `nom` unique sur `postes`
  - `can_close=False` lors d'un `409 CONFLICT_IN_USE` sur équipe et poste (libellés de liens utilisant `nom` au lieu de `code`)
  - Mise à jour CLI `import-postes` : déduplication par `nom` uniquement (sans `code` ni `date_cloture`)
- [x] **Départements & saisie d'ordre libre** :
  - Sous-titre : « Gestion des départements rattachés aux services »
  - Tri par défaut : `(service_nom ASC, ordre ASC, nom ASC, id ASC)`
  - Saisie d'ordre libre (tout entier `>= 0`, `step=1`, défaut `10`) sur Départements, Équipes et Postes d'équipe
- [x] **Composition d'équipe & anti-chevauchement poste** :
  - Règle métier renforcée sur `AffectationAgentPoste` : un seul agent à la fois par `(equipe_id, poste_id)` sur une période donnée (en plus d'un seul poste à la fois par agent) → `409 CONFLICT_OVERLAP`
  - Modale `Composition` allégée : suppression de la section « Agents rattachés à l'équipe sans poste affecté », suppression des compteurs `(N)` au profit de `(s)` (`Poste(s) de l'équipe`, `Agent(s)`, `Plan(s) de roulement`, `Jour(s) férié(s)`, `Historique`), accordéons dépliables par poste (repliés par défaut avec résumé ordre + nom + agent actif + plan actif + bouton `Tout déplier` / `Tout replier`), action `Supprimer` à la place de `Détacher` sur les affectations agent-poste
- [x] **Roulements journaliers** :
  - `PlanJournalierOut` expose `service_code` ; la colonne `Service` affiche uniquement le code du service
  - Utilisation exclusive des types d'horaire avec `utilisable_dans_roulement = true` (retrait de la case « Uniquement utilisables en roulement » + validation backend `422 SHIFT_TYPE_NOT_ROTATION_ELIGIBLE`)
- [x] **UX globale** :
  - Modales : un cliqué-glissé démarrant à l'intérieur et se terminant sur le fond ne ferme plus la modale
  - Boutons `Modifier` et `Supprimer` discrets en icônes uniquement (`h-7 w-7`, `title` + `aria-label`) dans les tableaux et listes d'administration

**Validation (2026-12-22)** :
- Build Docker `planning-pe:dev` : OK
- Vitest (`frontend-test`) : 7 fichiers / 19 tests passés
- Alembic `0007_simplify_teams_postes` : roundtrip `0001→…→0007→0006→0007` OK sur `planning_pe_test`, migration appliquée sur `planning_pe`
- Pytest (`planning_pe_test`, Redis `/1`) : 64/64 passés (5 warnings préexistants)
- Smoke checks live (`:8080`) : health OK, données live intactes (2 services, 3 départements, 1 équipe, 30 postes, 62 agents, 28 shift types, 1 roulement journalier), `equipes`/`postes` sans `code` ni `date_cloture`, `plans-journalier` expose `service_code`

**Critères d'acceptation** :
- `Team` et `Poste` n'exposent plus `code`, `date_cloture` ni `include_closed`, avec unicité `(departement_id, nom)` / `nom` et `can_close=false` sur `409 CONFLICT_IN_USE`
- `import-postes` déduplique uniquement par `nom`
- Départements affiche le sous-titre attendu et est trié par `(service_nom ASC, ordre ASC, nom ASC, id ASC)` ; `ordre` accepte tout entier `>= 0` (`step=1`, défaut `10`)
- Affecter deux agents qui se chevauchent sur le même `(equipe_id, poste_id)` renvoie `409 CONFLICT_OVERLAP`
- La modale `Composition` applique les accordéons repliés par défaut (`Tout déplier` / `Tout replier`), les libellés `(s)` sans compteurs `(N)`, le retrait de la section sans poste et l'action `Supprimer`
- Les roulements journaliers affichent `service_code` et rejettent en `422 SHIFT_TYPE_NOT_ROTATION_ELIGIBLE` tout type non éligible roulement
- Un cliqué-glissé intérieur → fond ne ferme pas les modales ; les actions `Modifier`/`Supprimer` des tableaux et listes admin sont en icônes discrètes `h-7 w-7` avec `title` et `aria-label`

---

### Bloc 2.10 — Mutation d'agent (Option A), composition sur 1 ligne, référentiel JF Nouvelle-Calédonie & libellés Agents

**Objectif** : Gérer la mutation / changement de service d'un agent sans utiliser `date_depart`, compacter les lignes de la modale `Composition`, pré-charger les 12 jours fériés légaux de Nouvelle-Calédonie et clarifier les libellés Statut / Rôle des agents.

**Livrables** :
- [x] **Mutation / changement de service d'un agent (Option A)** :
  - `GET /api/v1/admin/agents/{id}/affectations` : historique et affectations en cours d'un agent (service, département, équipe, poste, `date_debut`, `date_fin`, `active`)
  - `POST /api/v1/admin/agents/{id}/transfer` (`service_id`, `departement_id?`, `equipe_id?`, `poste_id?`, `date_effet`) : clôture automatique à `date_effet - 1 jour` des affectations actives débutant `< date_effet` (`409 CONFLICT_OVERLAP` si une affectation débute `>= date_effet` ou si le poste cible est déjà occupé), création optionnelle de la nouvelle affectation à `date_effet`, mise à jour du rattachement courant (`effective_immediately = true` si `poste_id` est nul ou `date_effet <= today`) ; `date_depart` reste strictement réservée au départ de l'entreprise
  - Modale **« Mutation / Changer de service »** dans `/admin/agents`
- [x] **Composition d'équipe sur 1 ligne sans `({role})`** :
  - Dans la modale `Composition`, chaque ligne d'agent et de plan de roulement affiche toutes les informations (matricule, prénom nom, période `début → fin`, badge d'état, icônes `Modifier`/`Supprimer`) sur **une seule ligne** et ne précise plus `(agent)` / le rôle à côté de la ressource
- [x] **Référentiel des jours fériés Nouvelle-Calédonie (Code du travail NC art. Lp. 232-1)** :
  - 12 jours fériés légaux NC : 9 fixes annuels (`date_annuel`, globaux : 1er janv., 1er mai, 8 mai, 14 juil., 15 août, 24 sept., 1er nov., 11 nov., 25 déc.) + 3 mobiles spécifiques (`chome_specifique`, globaux, calculés depuis Pâques : Lundi de Pâques +1j, Jeudi de l'Ascension +39j, Lundi de Pentecôte +50j)
  - Commande CLI idempotente `python -m app.cli seed-jours-feries [--start-year 2026 --end-year 2030]`
- [x] **Libellés Statut et Rôle dans Agents** :
  - Statut (valeurs techniques inchangées `executant`/`maitrise`/`encadrant`) : libellés affichés dans l'ordre **`Agent`** / **`Maîtrise`** / **`Cadre`**
  - Rôle (valeurs techniques inchangées `admin`/`cadre`/`manager`/`agent`) : `agent` affiché en **`Exécutant`** (`Admin` / `Cadre` / `Manager` / `Exécutant`)

**Validation (2026-12-22)** :
- Build Docker `planning-pe:dev` : OK (aucune migration DB requise)
- Vitest (`frontend-test`) : 7 fichiers / 21 tests passés
- Seed live `python -m app.cli seed-jours-feries` : 9 fixes + 15 spécifiques (2026–2030) = 24 créés au 1er passage, 0 au 2e (idempotent)
- Pytest (`planning_pe_test`, Redis `/1`) : 70/70 passés (`63` sur les autres fichiers + `7/7` sur `test_agents.py` après correction de la date de reprise de `poste_a` dans le test de mutation future)
- Smoke checks live (`:8080`) : health OK, 9 jours fixes NC (dont `24/09 Fête de la Citoyenneté`), 15 jours mobiles 2026–2030 (dont `2026-04-06 Lundi de Pâques`), 62 agents intacts, `GET /api/v1/admin/agents/{id}/affectations` OK

**Critères d'acceptation** :
- `GET /api/v1/admin/agents/{id}/affectations` retourne l'historique et les affectations en cours enrichies (service, département, équipe, poste, dates, `active`)
- `POST /api/v1/admin/agents/{id}/transfer` clôture les affectations `< date_effet` à `date_effet - 1j`, rejette en `409 CONFLICT_OVERLAP` les conflits de dates ou poste cible occupé, et met à jour le rattachement courant (`effective_immediately`) sans toucher `date_depart`
- La modale `« Mutation / Changer de service »` est accessible depuis `/admin/agents`
- Chaque ligne agent/plan dans la modale `Composition` tient sur une seule ligne sans mention `(agent)` / rôle
- `seed-jours-feries` charge de manière idempotente les 9 `date_annuel` fixes et les 3 `chome_specifique` mobiles par année
- Les libellés `Statut` et `Rôle` dans Agents respectent l'ordre `Agent` / `Maîtrise` / `Cadre` et `Admin` / `Cadre` / `Manager` / `Exécutant` sans changer les valeurs techniques

---

## Phase 3 — Affectations et génération (Semaines 5-6)

### Bloc 3.1 — Affectations périodiques

**Objectif** : Affectation agents et plans roulement à postes/équipes.

**Livrables** :
- [x] Modèle affectation agent→poste+équipe (période) — migration `0008_affectations_exclusions` (`btree_gist` + `ex_aff_agent_poste_user_period`, `ex_aff_agent_poste_slot_period`)
- [x] Modèle affectation plan→poste+équipe (période) — contrainte `ex_aff_plan_poste_slot_period`
- [x] Endpoints CRUD `/api/v1/admin/affectations` (agents→postes et plans→postes)
- [x] UI gestion affectations `/admin/affectations` (onglets `Agents → Postes`, `Plans → Postes`)

**Validation (2026-12-22)** :
- Build Docker `planning-pe:dev` : OK
- Vitest (`frontend-test`) : 8 fichiers / 25 tests passés
- Alembic `0008_affectations_exclusions` (`btree_gist` + 3 contraintes `EXCLUDE USING gist`) : roundtrip `0001→…→0008→0007→0008` OK sur `planning_pe_test`, appliquée sur `planning_pe` (4 affectations agents et 4 affectations plans intactes)
- Pytest (`planning_pe_test`, Redis `/1`) : 74/74 passés (5 warnings préexistants)

**Critères d'acceptation** :
- Un agent = un poste max sur période
- Un poste = un plan max sur période (par équipe)
- Contraintes DB (exclusion période)

---

### Bloc 3.2 — Génération planning

**Objectif** : Application plans roulement sur période.

**Livrables** :
- [x] Modèle `Assignment` & migration `0009_assignments_table` (`DemiJournee`, `AssignmentStatut`, `uq_assignments_user_date_demi`, garde-fous `ON DELETE RESTRICT` sur agents et types d'horaire)
- [x] Service génération assignments + décalage cycle par date début période + gestion jours fériés (`poste` / `tous` / `aucun`)
- [x] Endpoint `POST /api/v1/planning/generate` (max 730 jours, `dry_run`, bilan `generated`, `holidays_applied`, `skipped_existing`, `conflicts`)
- [x] Endpoint `GET /api/v1/planning/assignments` (liste paginée filtrée selon droits de lecture)

**Validation (2026-12-22)** :
- Build Docker `planning-pe:dev` : OK
- Vitest (`frontend-test`) : 8 fichiers / 26 tests passés
- Alembic `0009_assignments_table` : roundtrip `0001→…→0009→0008→0009` OK sur `planning_pe_test`, appliquée sur `planning_pe`
- Pytest (`planning_pe_test`, Redis `/1`) : 82/82 passés (`74` autres tests + `8/8` sur `test_planning_generation.py` après bascule de la date test du `24/09` au vendredi `2027-09-24`)

**Critères d'acceptation** :
- Assignments générés pour chaque agent selon son plan
- Demi-journées 07-19 et 19-07
- Jour férié remplace type horaire du cycle

---

### Bloc 3.3 — Régénération planning

**Objectif** : Régénérer à partir d'une date sans toucher passé.

**Livrables** :
- [x] Endpoint `POST /api/v1/planning/regenerate` (invariant du passé `< date_debut`, `date_fin` optionnelle max 730 jours, conflit inter-équipes `OTHER_TEAM_ASSIGNMENT`)
- [x] Option `conserver_modifications` (préservation des créneaux `is_manual = true`)
- [x] Aperçu d'impact avant application (`dry_run: true` puis `false`) dans `/admin/affectations`, onglet `Génération & Régénération`

**Validation (2026-12-22)** :
- Build Docker `planning-pe:dev` : OK
- Vitest (`frontend-test`) : 8 fichiers / 27 tests passés (3.86s)
- Revue de code Bloc 3.3 (`Gemini Helium Low`) : 0 bloquant, 1 remarque mineure UX (anciens compteurs conservés après édition, bouton `Appliquer` désactivé)
- Pytest (`planning_pe_test`, Redis `/1`) : 88/88 passés en 39.26s (5 warnings préexistants)
- Smoke checks live non destructifs (`:8080`, `planning_pe` à `0009_assignments_table`) : health OK, `GET /api/v1/admin/affectations` 200, `POST /api/v1/planning/generate` `dry_run: true` (`generated: 12`), `POST /api/v1/planning/regenerate` `dry_run: true` (`date_fin: null` étendue à `2026-12-31`, `to_create: 60`), `assignments` restée à `0`, données live intactes (2 services, 7 départements, 1 équipe, 22 postes, 62 agents, 28 shift types, 24 jours fériés, 4 affectations agents, 4 affectations plans, 2 roulements journaliers, 1 plan roulement, 4 equipe_postes)

**Critères d'acceptation** :
- Passé inchangé
- Modifications manuelles préservées si option cochée
- Nouveau planning généré à partir date

---

### Bloc 3.4 — Raffinements Affectations, Service dans modales & multi-équipes génération/régénération

**Objectif** : Simplifier et fiabiliser les écrans d'affectations (`/admin/affectations`) en imposant le filtre `Service` en tête des modales et en supportant la génération/régénération multi-équipes atomique avec réconciliation indépendante de l'ordre.

**Livrables** :
- [x] Onglets « Agents → Postes » et « Plans → Postes » sans compteurs numériques
- [x] Champ `Service` obligatoire en tête des modales de création agent→poste et plan→poste (filtrage en cascade `Service → Équipe → Poste`, regroupement agents du service / autres services dans la modale agent, plans filtrés par service dans la modale plan, rappel explicite `Service` dans les modales d'édition)
- [x] API `POST /api/v1/planning/generate` et `POST /api/v1/planning/regenerate` multi-équipes : `equipe_ids` (liste non vide, dédupliquée, atomique ; `equipe_id` conservé pour rétrocompatibilité), `equipe_id` nullable en réponse, `per_team` (`TeamGenerateSummaryOut` / `TeamRegenerateSummaryOut`), `equipe_id` optionnel sur `PlanningConflictOut`
- [x] Réconciliation en 2 passes sur `POST /api/v1/planning/regenerate` multi-équipes (mutation inter-équipes dans le même lot sans faux conflit `OTHER_TEAM_ASSIGNMENT`)
- [x] Onglet « Génération & Régénération » : sélection multi-équipes (filtre rapide par service, boutons « Tout sélectionner » / « Tout désélectionner »), récapitulatif global et détail par équipe (`per_team`), invalidation complète de l'aperçu d'impact à tout changement de paramètre
- [x] Retrait du tableau « Aperçu des créneaux générés » et du bouton « Voir les créneaux » (visualisation différée à la vue planning Phase 4)

**Validation (2026-12-23)** :
- Build Docker `planning-pe:dev` : OK (`tsc` / `npm run build` OK)
- Vitest (`frontend-test`) : 8 fichiers / 27 tests passés (`3.96s`)
- Revue de code Bloc 3.4 (`Gemini Helium Low`) : 0 bloquant, 0 mineur
- Pytest (`planning_pe_test`, Redis `/1`) : 92/92 passés en `43.75s` (5 warnings préexistants)
- Contrôles live non destructifs (`:8080`, `planning_pe`) : health OK (`db: connected`, `redis: connected`), `POST /api/v1/planning/generate` (`equipe_ids: [1]`, `dry_run: true`, `2026-12-01` → `2026-12-07`) 200 avec `per_team` (`QUART A`, `skipped_existing: 12`), `POST /api/v1/planning/regenerate` (`equipe_ids: [1]`, `dry_run: true`, `date_fin: null` étendue à `2027-02-26`) 200 avec `per_team` (`QUART A`, `to_update: 176`, `conflicts: []`), toutes les données live préservées (2 services, 7 départements, 1 équipe, 22 postes, 62 agents, 28 shift types, 24 jours fériés, 4 affectations agents, 4 affectations plans, 2 roulements journaliers, 1 plan roulement, 4 `equipe_postes`, 176 `assignments`)

**Critères d'acceptation** :
- Les onglets « Agents → Postes » et « Plans → Postes » n'affichent aucun compteur numérique
- Les modales de création imposent `Service` en tête et filtrent correctement équipes, postes, agents (regroupés) et plans ; les modales d'édition rappellent le `Service`
- `generate` et `regenerate` traitent `equipe_ids` de façon atomique et retournent `equipe_id: null` si > 1 équipe ainsi que `per_team`
- Une régénération multi-équipes incluant deux équipes concernées par une mutation d'agent ne génère aucun faux conflit `OTHER_TEAM_ASSIGNMENT` quel que soit l'ordre des IDs
- Toute modification de paramètre dans l'onglet « Génération & Régénération » invalide complètement l'aperçu d'impact précédent

---

## Phase 4 — Vue planning (Semaines 7-8)

### Bloc 4.1 — Grille planning basique

**Objectif** : Affichage planning département.

**Livrables** :
- [x] Composant CalendarGrid (React)
- [x] Colonnes fixes : département, équipe, poste, agent (sticky opaques)
- [x] Colonnes jours (2 demi-journées `07-19` / `19-07`)
- [x] Couleurs par type horaire (`ShiftBadge`)

**Validation (2026-12-23)** :
- Build Docker `planning-pe:dev` : OK (`tsc` / `npm run build` OK)
- Vitest (`frontend-test`) : 9 fichiers / 30 tests passés (`3.94s`)
- Revue de code Bloc 4.1 (`Gemini Helium Low`) : 0 bloquant, 2 mineurs corrigés (clé composite `${equipe_id}|${user_id}` dans `CalendarGrid.tsx` et formatage `HH:MM` dans `ShiftBadge.tsx`)
- Pytest (`planning_pe_test`, Redis `/1`) : 97/97 passés (`92` autres tests + `5/5` sur `test_planning_view.py` après correction du poste non chevauchant et de l'ordre collation PostgreSQL)

**Critères d'acceptation** :
- Affichage 1 mois par défaut
- Scroll horizontal
- Sticky colonnes gauche

---

### Bloc 4.2 — Modification demi-journée

**Objectif** : Click cellule → modification type horaire.

**Livrables** :
- [x] Popup modification (`AssignmentEditModal`, sélection type horaire, statut, horaires, lecture seule pour `agent`)
- [x] Vérification conflits en temps réel (`POST /api/v1/assignments/check` : repos min 10h, durée max 12h/jour, forçage avec justification obligatoire)
- [x] Endpoints `POST`/`PUT`/`DELETE` `/api/v1/assignments` (upsert 201/200, `is_manual = true`, audit override, RBAC complet)

**Validation (2026-12-23)** :
- Build Docker `planning-pe:dev` : OK (`tsc` / `npm run build` OK)
- Vitest (`frontend-test`) : 9 fichiers / 33 tests passés (`4.02s`)
- Revue de code Bloc 4.2 (`Gemini Helium Low`) : 0 bloquant (remarques mineures cosmétiques)
- Pytest (`planning_pe_test`, Redis `/1`) : 103/103 passés en `47.09s` (5 warnings préexistants)

**Critères d'acceptation** :
- Click ouvre popup avec types horaire
- Sauvegarde met à jour cellule immédiatement
- Conflit affiche message + override possible

---

### Bloc 4.3 — Filtres et navigation

**Objectif** : Filtres période/équipe/poste/type + navigation.

**Livrables** :
- [x] Sélecteur période (`1j` / `1 sem.` / `1 mois` / `3 mois`)
- [x] Filtres en cascade `Service` (admin ; badge lecture seule non-admin), `Département`, `Équipe`, `Poste`, `Type horaire` (`highlightTypeHoraireId`) dans une topbar réductible
- [x] Flèches navigation période (`Précédent` / `Suivant` UTC-safe) et conservation des filtres
- [x] Bouton `Aujourd'hui` et synchronisation URL complète (`useSearchParams`)

**Validation (2026-12-23)** :
- Build Docker `planning-pe:dev` : OK (`tsc && vite build` OK)
- Vitest (`frontend-test`) : 10 fichiers / 40 tests passés (`4.39s`) après scoping `within(dialog)` dans `PlanningGrid.test.tsx`
- Revue de code Bloc 4.3 (`Gemini Helium Low`) : 0 bloquant, 2 remarques mineures
- Backend : inchangé (103/103 pytest validés en Bloc 4.2)

**Critères d'acceptation** :
- Filtres mettent à jour grille
- Navigation conserve filtres
- URL avec paramètres (deep link)

---

### Bloc 4.4 — Indicateurs déviation

**Objectif** : Affichage écarts règles métier.

**Livrables** :
- [x] Service détection déviations : 5 seuils globaux (`DUREE_JOUR_MAX` > 12h, `REPOS_MIN` < 10h, `DUREE_SEMAINE_MAX` > 48h, `JOURS_CONSECUTIFS_MAX` > 6j, `REPOS_HEBDO_MIN` < 24h) avec fenêtre élargie aux bords de période et semaines ISO + endpoint `GET /api/v1/planning/deviations`
- [x] Indicateur rouge sur agent et journée/semaine impactées (`DeviationIndicator`)
- [x] Tooltip détail déviation (survol + clic + fermeture `Escape`) et rafraîchissement temps réel après sauvegarde/suppression

**Validation (2026-12-23)** :
- Build Docker `planning-pe:dev` : OK (`tsc && vite build` OK)
- Vitest (`frontend-test`) : 10 fichiers / 43 tests passés (`4.59s`)
- Revue de code Bloc 4.4 (`Gemini Helium Low`) : 0 bloquant, 3 remarques mineures
- Pytest (`planning_pe_test`, Redis `/1`) : 111/111 passés en `45.82s` (5 warnings préexistants)
- Contrôles live non destructifs (`:8080`, `planning_pe`) : health OK (`db: connected`, `redis: connected`), `GET /api/v1/planning/meta` 200 (2 services, 7 départements, 1 équipe, 22 postes, 28 shift types), `GET /api/v1/planning/departement?date=2026-12-23&period=1m` 200 (4 lignes `QUART A`, 60 créneaux décembre, 0 déviation), toutes les données live intactes (dont les 176 `assignments`)

**Critères d'acceptation** :
- Détection automatique après modification
- Indicateur visible sans rechargement
- Détail règle violée au survol

---

### Bloc 4.5 — Raffinements Vue planning

**Objectif** : Compacter la grille `/planning`, ajouter le fractionnement multi-créneaux dans une même demi-journée, l'ajout bulk par période, les périodes centrées sur le jour J et l'affichage des jours fériés sur la frise.

**Livrables** :
- [x] `GET /planning/meta` : ajout de `agents: list[PlanningMetaAgentOut]` (agents actifs non partis, cloisonnés par service, avec `can_edit`)
- [x] `GET /planning/departement` : bornes centrées sur `reference_date` (`1m` = `J ± 15j`, `3m` = `J ± 45j`) et ajout de `holidays: list[PlanningHolidayOut]` (`date`, `nom`) développés indépendamment du plan de roulement
- [x] Migration `0010_assignments_multi_slot` : remplacement de `uq_assignments_user_date_demi` par l'index non unique `ix_assignments_user_date_demi`
- [x] `POST /assignments` et `PUT /assignments/{id}` : auto-rognage/fractionnement en cas de chevauchement partiel (ex. `JTC 07-19` + `RC 12-19` → `JTC 07-12` + `RC 12-19`), retour `cell_assignments` contenant tous les créneaux résultants de la demi-journée
- [x] Fusion des blocs travaillés contigus avant vérification `REPOS_MIN` et préservation des fractions manuelles lors de la régénération
- [x] Nouvel endpoint `POST /assignments/bulk` (`user_id`, `date_debut`, `date_fin` max 366j, `demi_journees`, `type_horaire_id`, `heure_debut`, `heure_fin`, `ecraser_existants`) → `{created, updated, skipped, assignments}`
- [x] Grille `/planning` compacte : département en texte vertical discret (`rowSpan`), colonnes sticky réduites (`362px`), hauteur de ligne minimaliste, format date `Sam 02/12/26`, jours fériés teintés dans la frise
- [x] Sélecteur de service admin (`‹` / `›` + dropdown) toujours visible ; filtres masqués par défaut, affichés sur une seule ligne avec en tête le sélecteur de vue (`Planning` / `Planning transport` / `Planning mise à blanc`)
- [x] Remplacement du bouton `Aujourd'hui` par `Ajouter un créneau` (modale bulk par période avec option `Écraser les créneaux planifiés sur la période`) et clic `+` dans une demi-journée → modale `Créer un créneau` (retrait du champ `Statut`)

**Validation (2026-12-23)** :
- Revue de code Bloc 4.5 (`Gemini Helium Low`) : 1 bloquant critique détecté et corrigé (`replace_existing: false` dans `AssignmentEditModal.tsx` et `replace_mode: "auto"` dans `planningApi.ts`, couvert par test Vitest)
- Build Docker `planning-pe:dev` : OK (`tsc && vite build` OK)
- Vitest (`frontend-test`) : 10 fichiers / 47 tests passés (`4.61s`)
- Alembic `0010_assignments_multi_slot` : roundtrip `0001→…→0010→0009→0010` OK sur `planning_pe_test`, appliquée sur `planning_pe` (`0010_assignments_multi_slot (head)`)
- Pytest (`planning_pe_test`, Redis `/1`) : 116/116 passés en `53.68s` (5 warnings préexistants)
- Contrôles live non destructifs (`:8080`, `planning_pe`) : health OK (`db: connected`, `redis: connected`), `GET /api/v1/planning/meta` 200 (2 services, 7 départements, 1 équipe, 22 postes, 28 shift types, 62 agents), `GET /api/v1/planning/departement?date=2026-12-23&period=1m` 200 (`2026-12-08` → `2027-01-07`, 4 lignes, `holidays`: Noël `2026-12-25` + Jour de l'An `2027-01-01`), toutes les données live intactes (dont les 176 `assignments`)

**Critères d'acceptation** :
- Une même demi-journée peut contenir plusieurs créneaux horaires distincts sans erreur d'unicité DB
- Un chevauchement partiel rogne/fractionne automatiquement le créneau existant et retourne `cell_assignments` à jour
- `POST /assignments/bulk` crée/met à jour/ignore correctement les créneaux sur une période ≤ 366j
- Les périodes `1m` et `3m` sont centrées sur `reference_date` et les jours fériés apparaissent sur la frise même sans remplacement de plan
- L'interface `/planning` respecte la mise en page compacte (`362px`, `rowSpan`, `Sam 02/12/26`, sélecteur admin toujours visible, filtres masqués par défaut sur une ligne)

---

### Bloc 4.6 — Découpage 12h, positionnement proportionnel, pauses roulements & ergonomie planning

**Objectif** : Finaliser la précision horaire et l'ergonomie de la vue `/planning` ainsi que des Roulements journaliers selon les 8 retours utilisateur.

**Livrables** :
- [x] Découpage strict par demi-journée de 12h (`07:00–19:00` et `19:00–07:00`) via `slice_interval_to_half_days` sur `POST /assignments`, `PUT /assignments/{id}` et `POST /assignments/bulk` (`mode: "continuous"`)
- [x] Positionnement et largeur proportionnels des créneaux dans les cases 12h avec masquage automatique du code si la barre est trop étroite (code lisible au survol)
- [x] Infobulle nettoyée (sans le statut interne type « planifié ») avec affichage de la durée totale de travail (et pause éventuelle)
- [x] Saisie d'intervalle `Date début + Heure début → Date fin + Heure fin` dans `AssignmentEditModal` et `AddSlotModal` (couvrant plusieurs jours avec découpage automatique par tranches de 12h)
- [x] Inversion de l'affichage du service : sélecteur de service réservé à l'admin dans l'en-tête (`<header>`) à côté de « Planning », et indicateur de service en lecture seule dans la barre d'outils à gauche du sélecteur de période
- [x] Section Pause (`pause_debut` / `pause_fin`) et champs calculés (`duree_pause_minutes`, `duree_travail_minutes`) sur les Roulements journaliers (`/api/v1/admin/plans-journalier`), remplacement de la colonne `Description` par `Travail / Pause` (en heures)
- [x] Suspension temporaire des notifications/alertes de dépassement d'heures côté UI (`include_deviations=false`, `check_conflicts=false`) tout en conservant le moteur backend pour réactivation ultérieure

**Validation (2026-12-23)** :
- Revue de code Bloc 4.6 (`Gemini Helium Low`) : 0 bloquant (3 remarques mineures)
- Build Docker `planning-pe:dev` (`tsc && vite build`) : OK
- Vitest (`frontend-test`) : 10 fichiers / 45 tests passés (`4.80s`)
- Alembic `0011_plan_journalier_pause` : roundtrip `0001→…→0011→0010→0011` OK sur `planning_pe_test`, appliquée sur `planning_pe` (`0011_plan_journalier_pause (head)`)
- Pytest (`planning_pe_test`, Redis `/1`) : 121/121 passés en `59.26s` (5 warnings préexistants ; correction savepoint `begin_nested()` sur `POST`/`PUT /assignments`)
- Contrôles live non destructifs (`:8080`, `planning_pe`) : health OK (`db: connected`, `redis: connected`), `/planning` 200, données live intactes (`178` `assignments`, `2` `plans_roulement_journalier`, `62` agents, `2` services), `GET /api/v1/admin/plans-journalier` (`PE01`/`PE02`, `pause: None None`, `work_min: 720`, `pause_min: 0`), `GET /api/v1/planning/departement?period=1m&include_deviations=false` (4 lignes, `deviations: []`, échantillon `JTC` `work_min: 720`, `pause_min: 0`)

**Critères d'acceptation** :
- Un créneau débordant d'une demi-journée (ex. `07:00–21:00`) ou s'étalant sur plusieurs jours est automatiquement découpé en tranches strictes de 12h (`07:00–19:00` et `19:00–07:00`) et retourne `affected_assignments`
- Dans `POST /assignments/bulk`, `mode: "continuous"` découpe l'intervalle continu par demi-journée de 12h tandis que `mode: "per_day"` conserve la répétition journalière
- Les barres de créneaux sont positionnées proportionnellement dans chaque case 12h ; le code est masqué quand la barre est trop étroite et reste lisible au survol
- L'infobulle n'affiche plus le statut interne (ex. « planifié ») et affiche la durée totale de travail effective (et la pause éventuelle)
- L'en-tête (`<header>`) affiche le sélecteur de service réservé à l'admin à côté de « Planning » ; la barre d'outils affiche le service en lecture seule à gauche du sélecteur de période (`1j / 1 sem. / 1 mois / 3 mois`)
- `AssignmentEditModal` et `AddSlotModal` permettent la saisie d'intervalle `Date début + Heure début → Date fin + Heure fin`
- Les Roulements journaliers valident la pause (les 2 bornes ou aucune, incluse dans les horaires y compris nuit `19:00 → 07:00`, travail > 0), exposent `duree_pause_minutes` / `duree_travail_minutes`, et remplacent la colonne `Description` par `Travail / Pause` (en heures)
- Les alertes et blocages de dépassement d'heures sont suspendus côté UI (`include_deviations=false`, `check_conflicts=false`) sans supprimer le moteur backend

---

### Bloc 4.7 — Heures de repos, roulements pré-remplis, HS additif, créneaux fusionnés & Poste Vacant

**Objectif** : Intégrer les 7 remarques utilisateur sur le temps de travail effectif, la saisie des créneaux, le rendu multi-jours et la gestion des postes vacants.

**Livrables** :
- [x] Indicateur « Heures de repos » (`ShiftType.est_heure_repos`, case à cocher + colonne dans Types horaire) appliqué par migration aux 12 codes (`CP`, `JF`, `RC`, `AI`, `M`, `AS`, `AD`, `NS`, `CPP`, `CS`, `G`, `PV`) et alias seed par défaut
- [x] Exclusion des créneaux `est_heure_repos` du temps de travail effectif (base du calcul des heures supplémentaires) et affichage du temps de travail effectif au survol dans la grille
- [x] Suppression du champ `temps_pause` sur `PlanRoulement` (et de la colonne `Pause` dans l'UI Admin Plans roulement), les pauses étant portées par les roulements journaliers
- [x] `GET /api/v1/planning/meta` enrichi : `plans_journalier` (`PlanningMetaPlanJournalierOut`), `est_heure_repos` sur `shift_types`, exclusion de `POSTE_VACANT` de `meta.agents`
- [x] Bascule **Roulement journalier** (pré-rempli, `plan_journalier_id`, sans rond jaune) / **Sur mesure** (rond jaune) dans les modales `Créer/Modifier un créneau` et `Ajouter un créneau`
- [x] Règle additive `HS` sur une demi-journée (ne rogne pas les créneaux non-`HS`, ex. `JTC` 10h + `HS` 2h = 12h)
- [x] Créneaux sur mesure multi-jours groupés (`custom_group_id`, `apply_to_group`, `delete_group`) affichés en rectangle unique fusionné sur la période
- [x] Agent spécial **`POSTE_VACANT`** (`User.is_vacant_placeholder`, `AffectationAgentPoste.allow_multi_poste`, contrainte GiST partielle, remplacement automatique des roulements générés en `PV`, lignes séparées par `(equipe_id, poste_id)` avec `is_vacant_placeholder`, login refusé en `401`, suppression/mutation refusées, affiché en tête des sélecteurs avec badge)

**Validation (2026-12-23)** :
- Revue de code Bloc 4.7 (`Gemini Helium Low`) : 0 bloquant
- Build Docker `planning-pe:dev` (`tsc && vite build`) : OK (`7.3s`)
- Vitest (`frontend-test`) : 10 fichiers / 49 tests passés (`4.56s`)
- Alembic `0012_bloc47_repos_vacant_groups` : roundtrip `0001→…→0012→0011→0012` OK sur `planning_pe_test`, appliquée sur `planning_pe` (`0012_bloc47_repos_vacant_groups (head)`)
- Pytest (`planning_pe_test`, Redis `/1`) : 128/128 passés en `60.04s` (5 warnings préexistants)
- Contrôles live non destructifs (`:8080`, `planning_pe`) : health OK (`db: connected`, `redis: connected`), `/planning` 200, données live intactes (`183` `assignments`, `2` `plans_roulement_journalier`, `1` `plans_roulement` sans `temps_pause`, `2` `services`, `63` `users` dont `POSTE_VACANT` id=63 bloqué `401`), 12 codes `est_heure_repos=true` (`AD, AI, AS, CP, CPP, CS, G, JF, M, NS, PV, RC`), `meta.plans_journalier` (`PE01`/`PE02`, `600 min` travail / `120 min` pause), `vacant_in_meta_agents: false`, `departement?period=1m&include_deviations=false` (4 lignes, `deviations: []`)

**Critères d'acceptation** :
- Les 12 codes de repos sont cochés « Heures de repos » après migration et exclus du temps de travail effectif affiché au survol et servant de base aux HS
- Le champ `temps_pause` et la colonne `Pause` ne sont plus présents sur les Plans de roulement
- Un créneau saisi en mode « Roulement journalier » conserve `plan_journalier_id` et s'affiche sans rond jaune ; un créneau « Sur mesure » s'affiche avec un rond jaune
- Ajouter `HS` 2h sur une demi-journée contenant déjà `JTC` 10h conserve les deux créneaux (12h au total) sans rogner `JTC`
- Un créneau sur mesure multi-jours s'affiche en rectangle unique fusionné sur la période et peut être modifié ou supprimé en groupe (`apply_to_group` / `delete_group`)
- `POSTE_VACANT` peut être affecté simultanément à plusieurs équipes/postes, génère des créneaux `PV` en lignes séparées par `(equipe_id, poste_id)`, refuse le login (`401`) ainsi que la suppression/mutation, et apparaît en tête des sélecteurs d'affectation

---

## Phase 5 — Suivi et exports (Semaines 9-10)

### Bloc 5.1 — Compteurs heures

**Objectif** : Calcul heures par type horaire.

**Livrables** :
- [x] Service calcul compteurs (`backend/app/services/suivi_heures.py`, seuil hebdo `SEUIL_HEBDO_HS_HEURES = 39.0`, exclusion `POSTE_VACANT` / `annule` / `absent`, séparation `est_heure_repos`, HS par semaine ISO sans double-comptage)
- [x] Endpoint `GET /api/v1/suivi/heures` (`backend/app/routers/suivi.py`, RBAC strict `admin` / `cadre` / `manager` / `agent`)
- [x] Page suivi avec filtres (`/suivi`, `SuiviHeuresPage.tsx`, 4 KPI, 3 onglets `Par agent` dépliable / `Par équipe` / `Par type horaire`)

**Validation (2026-12-23)** :
- Revue de code Bloc 5.1 (`Gemini Helium Low`) : 0 bloquant (3 remarques mineures non bloquantes)
- Build Docker `planning-pe:dev` (`tsc && vite build`) : OK (`7.3s`)
- Vitest (`frontend-test`) : 11 fichiers / 54 tests passés (`5.03s`)
- Pytest (`planning_pe_test`, Redis `/1`) : 136/136 passés en `64.28s` (5 warnings préexistants ; 6 nouveaux tests `test_suivi_heures.py`)

**Critères d'acceptation** :
- Heures par user, équipe, type horaire
- Période configurable
- Total heures + HS

---

### Bloc 5.2 — Export PDF

**Objectif** : Export planning et listings.

**Livrables** :
- [x] Service génération PDF (`backend/app/services/pdf_export.py` : ReportLab `>=4.2,<5.0`, polices Unicode `Vera`/`VeraBd` avec repli `Helvetica`, contraste auto, planning A4 paysage paginé 14j max, transport/base-vie A4 portrait, suivi heures A4 paysage avec totaux)
- [x] Endpoint `GET /api/v1/export/pdf` (`backend/app/routers/export.py`, `type`: `planning` / `transport` / `base-vie` / `suivi`, RBAC strict `admin` / `cadre` / `manager` / `agent`, validation max 93j/366j)
- [x] Templates PDF et intégration frontend (`frontend/src/lib/exportApi.ts`, menu `Export PDF` dans `/planning`, bouton `Exporter PDF` dans `/suivi`)

**Validation (2026-12-23)** :
- Revue de code Bloc 5.2 (`Gemini Helium Low`) : OK, 0 bloquant (4 remarques mineures non bloquantes)
- Build Docker `planning-pe:dev` (`reportlab>=4.2,<5.0`, `tsc && vite build`) : OK
- Vitest (`frontend-test`) : 11 fichiers / 56 tests passés (`5.20s`)
- Pytest (`planning_pe_test`, Redis `/1`) : 144/144 passés en `74.02s` (5 warnings préexistants ; 8 nouveaux tests `test_export_pdf.py`)

**Critères d'acceptation** :
- Planning PDF : tableau agents × jours
- Listing transport : date, agent, arrêt, heure
- Listing base-vie : date, chambre, statut

---

### Bloc 5.3 — Export/Import JSON

**Objectif** : Dump et restauration DB.

**Livrables** :
- [x] Endpoint `GET /api/v1/export/json` (`backend/app/services/json_export.py`, `backend/app/schemas/json_export.py` : format v1.0 strict `extra="forbid"`, 14 tables en ordre topologique, whitelist sans secret, `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`, audit `EXPORT_JSON`)
- [x] Endpoint `POST /api/v1/export/json/import` (`mode=merge|replace`, `dry_run=true|false`, validation FKs/`plans_roulement.sequence` `422 INVALID_IMPORT_REFERENCES`, savepoint atomique, `replace` exige ≥1 admin actif `422 IMPORT_NO_ADMIN`, préservation `password_hash`, `POSTE_VACANT`, reset séquences PostgreSQL, audit `IMPORT_JSON`)
- [x] Validation format et interface d'administration `/admin/sauvegarde` (`SauvegardePage.tsx`, workflow strict en 2 étapes `dry-run` → `Appliquer`, tableau des compteurs par table)

**Validation (2026-12-23)** :
- Revue de code et sécurité Bloc 5.3 (`Gemini Helium Low`) : OK, 0 bloquant (2 remarques mineures de tests non bloquantes)
- Build Docker `planning-pe:dev` (`tsc && vite build`) : OK
- Vitest (`frontend-test`) : 12 fichiers / 60 tests passés (`5.26s`, incluant 4 nouveaux tests `Sauvegarde.test.tsx`)
- Pytest (`planning_pe_test`, Redis `/1`) : 150/150 passés en `72.37s` (5 warnings préexistants ; 6 nouveaux tests `test_export_json.py`)

**Critères d'acceptation** :
- Export contient toutes entités (admin uniquement)
- Import restaure config complète
- Gestion erreurs format
- Exclusion secrets LDAP

---

### Bloc 5.4 — Raffinements Suivi des heures

**Objectif** : Restreindre le suivi des heures aux profils Manager+, supprimer le seuil HS et le bandeau KPI, remplacer la synthèse par un histogramme groupé Heures/Créneaux et calculer exactement les repos/congés sur mesure multi-jours à partir du plan de roulement.

**Livrables** :
- [x] RBAC strict `require_suivi_access` (`backend/app/core/deps.py`, `backend/app/routers/suivi.py`, `backend/app/services/suivi_heures.py`) : `agent` bloqué en `403 SUIVI_ACCESS_DENIED` sur `GET /api/v1/suivi/heures` et `GET /api/v1/export/pdf?type=suivi` ; garde frontend `RequireSuiviAccess` (`App.tsx`) et lien `Suivi heures` masqué pour `agent` (`PlanningPage.tsx`)
- [x] Suppression du seuil HS et du dépassement hebdo côté suivi/PDF/UI (`HS` affiché directement comme type d'horaire dans `compteurs`, `par_type_horaire` et l'histogramme ; `config.py` et `json_export.py` conservés intacts pour compatibilité v1.0)
- [x] Calcul exact des congés/repos sur mesure multi-jours (`st.est_heure_repos` et `plan_journalier_id IS NULL`) par intersection batch avec le plan de roulement attendu (`[start_date - 1j, end_date + 1j]`, hors pauses, jours OFF et jours fériés `EquipePosteJourFerie`, déduplication `creneaux` sur les quarts traversant `07:00`, fallback brut sans plan actif)
- [x] PDF suivi simplifié (`backend/app/services/pdf_export.py`, 7 colonnes dont `Détail types` `CODE: X.XXh (N cr.)`)
- [x] Histogramme SVG natif (`frontend/src/components/SuiviHistogram.tsx`) avec bascule **Heures / Créneaux**, barres groupées multi-agents + légende interactive, et retrait du bandeau des 4 KPI dans `SuiviHeuresPage.tsx`
- [x] Sélecteur de période enrichi sur `/suivi` (`Jour` / `Semaine` / `Mois` / `Trimestre` / `Année` + flèches `Précédent` / `Suivant` + saisie manuelle `Du` / `Au` en mode `Personnalisée`, arithmétique locale sans bug UTC/DST ; **12 fichiers / 70 tests Vitest** passés en `5.50s`)

**Validation (2026-12-23)** :
- Revue de code Bloc 5.4 (`Gemini Helium Low`) : OK, 0 bloquant (2 remarques mineures non bloquantes)
- Build Docker `planning-pe:dev` (`tsc && vite build`) : OK (`8.4s`)
- Vitest (`frontend-test`) : 12 fichiers / 67 tests passés (`5.60s`, +7 nouveaux tests dans `SuiviHeures.test.tsx`)
- Pytest (`planning_pe_test`, Redis `/1`) : 153/153 passés en `71.81s` (5 warnings préexistants ; +3 nouveaux tests d'intersection repos sur mesure dans `test_suivi_heures.py`)

**Critères d'acceptation** :
- Le rôle `agent` est refusé (`403`) sur `/suivi`, `GET /api/v1/suivi/heures` et `GET /api/v1/export/pdf?type=suivi` et ne voit pas le lien `Suivi heures` sur `/planning`
- Aucun champ `Seuil HS (h)`, aucun dépassement hebdo calculé et aucun bandeau KPI sur `/suivi` (`HS` apparaît directement comme type d'horaire)
- L'histogramme propose la bascule **Heures / Créneaux** et affiche plusieurs barres groupées par catégorie en mode multi-agents
- Un congé sur mesure couvrant plusieurs jours ne comptabilise que les heures et créneaux prévus au plan de roulement (hors jours OFF, pauses et jours fériés du poste)

---

## Phase 6 — Modules Prony (Semaines 11-12)

### Bloc 6.1 — Transport : référentiels

**Objectif** : Arrêts, trajets, affectations.

**Livrables** :
- [x] CRUD arrêts navette (`ArretNavette`, table `arrets_navette`, `/api/v1/admin/arrets-navette`, `409 CONFLICT_IN_USE`)
- [x] CRUD trajets (`Trajet`, table `trajets`, `direction`, `arrets_ordonnes` même service sans doublon, `heure_depart`, `/api/v1/admin/trajets`)
- [x] Affectation agent→arrêt période (`AffectationAgentArret`, contrainte GiST `ex_aff_agent_arret_user_period`, rejet `POSTE_VACANT`, `/api/v1/admin/affectations/agent-arret`)
- [x] Config emails transporteur/interne (`TransportConfig`, `/api/v1/admin/transport/config`, `PUT /api/v1/admin/transport/config/{service_id}`)
- [x] Migration Alembic `0014_transport_referentiels`, garde-fous suppression (`admin_services.py`, `admin_agents.py`), nettoyage `_run_replace_import` (`json_export.py`), page admin `/admin/transport` à 4 onglets
- [x] Raffinements navettes (migration `0017_trajet_hierarchy_horaires`) : correctif `page_size<=200` (`fetchAllPages` + `Promise.allSettled` + alerte `refError`) sur `/admin/transport` & `/admin/base-vie`, libellé « Vers service », hiérarchie trajet parent / trajet fille (1 niveau, verrouillage `409 CONFLICT_IN_USE`), `trajet_arrets` avec temps de route + `temps_vers_service_minutes`, `trajet_horaires` multiples avec calcul auto + surcharge manuelle + héritage parent, génération auto par correspondance exacte (A4)

**Validation (2026-12-23)** :
- Revue de code Bloc 6.1 (`Gemini Helium Low`) : 2 écarts de contrat API détectés et corrigés (`arret_navette_nom`, `TrajetArretDetail`, + 3 alignements mineurs)
- Build Docker `planning-pe:dev` (`tsc && vite build`) : OK
- Vitest (`frontend-test`) : 13 fichiers / 75 tests passés (`6.52s`, +5 nouveaux tests `TransportAdmin.test.tsx`)
- Alembic `0014_transport_referentiels` : roundtrip `0001→…→0014→0013→0014` OK sur `planning_pe_test`
- Pytest (`planning_pe_test`, Redis `/1`) : 160/160 passés en `110.25s` (5 warnings préexistants ; +7 nouveaux tests `test_transport_referentiels.py`)

---

### Bloc 6.2 — Transport : génération auto

**Objectif** : Génération selon roulement.

**Livrables** :
- [x] Modèle `Transport` (`transports`, `uq_transports_user_date_type`, migration Alembic `0015_transports_table`) et service règles génération (`backend/app/services/transport_generator.py` : bords `D-1`/`D+1`, séjour continu, repos/CP, `dry_run`, préservation `is_manual=True`, `skipped_no_arret`)
- [x] Endpoints `/api/v1/transport` (`GET`, `POST /generate`, `POST`, `PUT /{id}`, `DELETE /{id}`, RBAC strict `admin`/`cadre`/`manager`/`agent`) + export PDF enrichi (fallback `"Non renseigné (Phase 6)"` conservé)
- [x] Vue liste transports (`PlanningTransportView.tsx`, `/transport` et mode `Planning transport` dans `/planning`, génération 2 étapes `Aperçu` → `Appliquer`, statut rapide) + indicateur `Bus` dans `CalendarGrid.tsx`

**Validation (2026-12-23)** :
- Revue de code Bloc 6.2 (`Gemini Helium Low`) : OK, 0 bloquant (2 remarques mineures non bloquantes)
- Build Docker `planning-pe:dev` (`tsc && vite build`) : OK
- Vitest (`frontend-test`) : 14 fichiers / 79 tests passés (`6.29s`, +4 nouveaux tests `TransportPlanning.test.tsx`)
- Alembic `0015_transports_table` : roundtrip `0001→…→0015→0014→0015` OK sur `planning_pe_test`
- Pytest (`planning_pe_test`, Redis `/1`) : 166/166 passés (`165` autres tests + `6/6` `test_transport_generation.py` en `3.72s` après snapshot des IDs avant rollback `409` ; 5 warnings préexistants)

---

### Bloc 6.3 — Base Vie : référentiels + génération

**Objectif** : Chambres, affectations, mises à blanc auto.

**Livrables** :
- [x] CRUD chambres (`Chambre`, table `chambres`, `uq_chambres_service_nom`, `/api/v1/admin/chambres`, `409 CONFLICT_IN_USE`)
- [x] Affectation agent→chambre période (`AffectationAgentChambre`, 2 contraintes GiST `ex_aff_agent_chambre_user_period` & `ex_aff_agent_chambre_room_period`, rejet `POSTE_VACANT`, `/api/v1/admin/affectations/agent-chambre`)
- [x] Service génération mises à blanc (`backend/app/services/base_vie_generator.py` : veille d'arrivée `M` quand `A = M + 1j` travaillé et `M` non travaillé, `dry_run`, préservation `is_manual=True`, `skipped_no_chambre`) + API `/api/v1/base-vie/*` + migration Alembic `0016_base_vie_tables` + export PDF enrichi (fallback `"Non renseignée (Phase 6)"` conservé)
- [x] Admin `/admin/base-vie` (2 onglets), vue `PlanningBaseVieView.tsx` (bascule **Liste / Planning**, génération 2 étapes, statut rapide), page `/base-vie` et mode `Planning mise à blanc` actif dans `/planning`

**Validation (2026-12-23)** :
- Revue de code Bloc 6.3 (`Gemini Helium Low`) : OK, 0 bloquant (1 remarque mineure non bloquante)
- Build Docker `planning-pe:dev` (`tsc && vite build`) : OK
- Vitest (`frontend-test`) : 15 fichiers / 82 tests passés (`6.81s`, +3 nouveaux tests `BaseVie.test.tsx`)
- Alembic `0016_base_vie_tables` : roundtrip `0001→…→0016→0015→0016` OK sur `planning_pe_test`
- Pytest (`planning_pe_test`, Redis `/1`) : 173/173 passés (`172` autres tests + `7/7` `test_base_vie.py` en `5.55s` après clôture de `aff_u2_id` avant `past_aff` ; 5 warnings préexistants)

---

## Phase 7 — Fonctionnalités avancées (Semaines 13-16)

### Bloc 7.1 — Échanges shifts

**Objectif** : Workflow demande/validation échange.

**Livrables** :
- [ ] Modèle demande échange
- [ ] Workflow : demande → acceptation → validation
- [ ] Notifications (Phase 2+)

---

### Bloc 7.2 — Demandes congés/absences

**Objectif** : Workflow validation absences.

**Livrables** :
- [ ] Modèle absence
- [ ] Validation manager
- [ ] Proposition remplaçants

---

### Bloc 7.3 — RC et compteur CP

**Objectif** : Gestion RC → CP automatique.

**Livrables** :
- [ ] Compteur RC par agent
- [ ] Transformation auto CP quand seuil
- [ ] Suivi solde CP

---

### Bloc 7.4 — Multi-services

**Objectif** : Gestion multi-services, multi-fuseaux.

**Livrables** :
- [ ] Config services multiples
- [ ] Scope données par service
- [ ] Fuseaux horaires

---

## Phase 8 — Production (Semaines 17-18)

### Bloc 8.1 — Tests E2E

**Objectif** : Tests bout en bout parcours critiques.

**Livrables** :
- [ ] Playwright : login → planning → modification → export
- [ ] Tests charge (Locust) : 500 users

---

### Bloc 8.2 — Déploiement prod

**Objectif** : Mise en production.

**Livrables** :
- [ ] VM test validée
- [ ] Backup automatique
- [ ] Monitoring health check
- [ ] Documentation ops

---

## Suivi d'avancement

| Phase | Bloc | Statut | Date début | Date fin | Commit |
|-------|------|--------|------------|----------|--------|
| 0 | 0.1 Hello World | Validé | 2026-12-21 | 2026-12-21 | c8770e6 |
| 1 | 1.1 Modèles DB | Validé | 2026-12-21 | 2026-12-21 | 1c6cc88 |
| 1 | 1.2 Auth | Validé | 2026-12-21 | 2026-12-21 | 5945493 |
| 1 | 1.3 Interface admin | Validé | 2026-12-21 | 2026-12-21 | a3d782e |
| 2 | 2.1 Services/Dept | Validé | 2026-12-21 | 2026-12-21 | cbcfb0d |
| 2 | 2.2 Équipes/Postes | Validé | 2026-12-21 | 2026-12-21 | 4036a9c |
| 2 | 2.3 Agents | Validé | 2026-12-21 | 2026-12-21 | 6b2fb71 |
| 2 | 2.4 Types/Plans J | Validé | 2026-12-21 | 2026-12-21 | 67ab104 |
| 2 | 2.5 Plans R | Validé | 2026-12-21 | 2026-12-21 | 30b143c |
| 2 | 2.6 Raffinements ref | Validé | 2026-12-21 | 2026-12-21 | 99c5830 |
| 2 | 2.7 Multi-services, ordre & composition | Validé | 2026-12-21 | 2026-12-21 | 97df345 |
| 2 | 2.8 Roulements 24h/24, JF 2 cat & UX admin | Validé | 2026-12-21 | 2026-12-21 | 14fea15 |
| 2 | 2.9 Simplification Équipes/Postes, anti-chevauchement & UX | Validé | 2026-12-22 | 2026-12-22 | aaaa1e4 |
| 2 | 2.10 Mutation agent, composition 1 ligne, JF NC & libellés | Validé | 2026-12-22 | 2026-12-22 | 05385b7 |
| 3 | 3.1 Affectations | Validé | 2026-12-22 | 2026-12-22 | da30e8f |
| 3 | 3.2 Génération | Validé | 2026-12-22 | 2026-12-22 | 73c7b65 |
| 3 | 3.3 Régénération | Validé | 2026-12-22 | 2026-12-22 | 8b3fb15 |
| 3 | 3.4 Raffinements affect. | Validé | 2026-12-23 | 2026-12-23 | ce2b9c9 |
| 4 | 4.1 Grille | Validé | 2026-12-23 | 2026-12-23 | fee9cf6 |
| 4 | 4.2 Modif demi-j | Validé | 2026-12-23 | 2026-12-23 | f33bdc1 |
| 4 | 4.3 Filtres | Validé | 2026-12-23 | 2026-12-23 | 4e37e0f |
| 4 | 4.4 Indicateurs | Validé | 2026-12-23 | 2026-12-23 | 64ca17b |
| 4 | 4.5 Raffinements planning | Validé | 2026-12-23 | 2026-12-23 | da9c41e |
| 4 | 4.6 Découpage 12h, pauses & UX | Validé | 2026-12-23 | 2026-12-23 | 6aac1c1 |
| 4 | 4.7 Heures repos, mode journalier, HS & Poste Vacant | Validé | 2026-12-23 | 2026-12-23 | 5656a02 |
| 5 | 5.1 Compteurs | Validé | 2026-12-23 | 2026-12-23 | a67bc81 |
| 5 | 5.2 Export PDF | Validé | 2026-12-23 | 2026-12-23 | 9851592 |
| 5 | 5.3 Export JSON | Validé | 2026-12-23 | 2026-12-23 | 58e6030 |
| 5 | 5.4 Raffinements suivi | Validé | 2026-12-23 | 2026-12-23 | a7a5894 |
| 6 | 6.1 Transport ref | Validé | 2026-12-23 | 2026-12-23 | 478acf9 |
| 6 | 6.2 Transport gen | Validé | 2026-12-23 | 2026-12-23 | e1449e9 |
| 6 | 6.3 Base Vie | Validé | 2026-12-23 | 2026-12-23 | e92dd90 |
| 7 | 7.1 Échanges | À faire | — | — | — |
| 7 | 7.2 Absences | À faire | — | — | — |
| 7 | 7.3 RC/CP | À faire | — | — | — |
| 7 | 7.4 Multi-services | À faire | — | — | — |
| 8 | 8.1 Tests E2E | À faire | — | — | — |
| 8 | 8.2 Prod | À faire | — | — | — |

**Légende statuts** : À faire / En cours / Review / Validé / Bloqué

---

*Dernière mise à jour : 2026-12-26*
