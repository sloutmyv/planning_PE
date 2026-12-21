# UX Flows — Planning PE

## 1. Parcours utilisateur : User (consultation)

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
- Checkbox "Se souvenir de moi" (refresh token 30j au lieu de 7j)
- Lien "Mot de passe oublié ?" → page info (contacter admin, pas de reset self-service)
- Bouton "Connexion"

### 1.2 Consultation planning (accueil)

```
[Dashboard /planning]
  → Vue département par défaut : toutes les équipes du département, au jour J sur 1 mois
  → Barre de navigation EN HAUT (réductible)
  → Section Planning : planning général + planning des diverses équipes
  → Options filtres : département, équipe, poste, type d'horaire
  → Options affichage : 1 jour / 1 semaine / 1 mois (défaut) / 3 mois
  → Flèches navigation : précédent / suivant selon période
  → Click sur demi-journée → popup modification (manager/cadre uniquement)
```

**Structure de la grille planning (de gauche à droite)**
| Colonne | Contenu |
|---------|---------|
| Département | Nom du département |
| Équipe | Nom de l'équipe |
| Agent | Nom + prénom |
| N° chambre | Numéro de chambre (optionnel, Prony Energies) |
| Arrêt navette | Point de ramassage (optionnel, Prony Energies) |
| Planning | Succession de jours, chacun divisé en 2 demi-journées : 07:00-19:00 et 19:00-07:00 |

**Demi-journées**
- Chaque jour est divisé en 2 créneaux : 07:00→19:00 (jour) et 19:00→07:00 (nuit)
- Couleur par demi-journée selon le type d'horaire affecté
- Type d'horaire visible : Jour travaillé, Astreinte, RC, Congé, Formation, etc.
- Indicateur transport : icône sur les jours avec transport planifié pour l'agent

**Indicateurs de déviation**
- Petit indicateur rouge sur l'agent si écart aux règles métier
- Indicateur rouge sur la semaine ou la journée concernée
- Click sur indicateur → détail de la déviation

### 1.3 Onglet Transport (optionnel Prony Energies)

```
[Navbar] → [Transport]
  → Vue liste : transports planifiés sur le mois
  → Option : imprimer le listing
  → Vue planning : calendrier des transports avec visuel jours de transport par agent
```

### 1.4 Onglet Base Vie (optionnel Prony Energies)

```
[Navbar] → [Base Vie]
  → Vue liste : mises à blanc sur un mois (nettoyage chambres)
  → Vue planning : calendrier des mises à blanc
```

### 1.5 Demande d'échange

```
[Popup shift] → Click "Demander échange"
  → Modal : sélection user cible (liste équipe filtrée : dispo)
  → Message optionnel
  → Envoi
  → Notification User B + Manager
  → Statut "En attente" sur le shift
```

### 1.6 Demande de congé / absence

```
[Popup shift] → Click "Signaler absence"
  → Modal : type absence (congé, maladie, formation, autre)
  → Date fin (si période)
  → Commentaire
  → Envoi → statut shift "absent" (en attente validation manager)
```

## 2. Parcours utilisateur : Manager / Cadre

### 2.1 Vue département / équipe

```
[Dashboard /planning] → Vue "Mon département" ou "Mon équipe"
  → Même vue que user mais éditable
  → Indicateurs : couverture par shift (présents/cible)
  → Alertes : sous-effectif, conflits, demandes en attente
```

### 2.2 Affectation manuelle

```
[Vue planning] → Click sur demi-journée
  → Popup : sélection type d'horaire + shift
  → Vérification conflits (double affectation, repos min)
  → Si OK : affectation créée/modifiée, statut "planifie"
  → Si conflit : message explicite, possibilité override
```

### 2.3 Régénération planning

```
[Menu Équipe] → "Régénérer planning"
  → Modal : date de début de régénération
  → Aperçu : impact sur planning existant
  → Options : "Conserver modifications manuelles" / "Tout régénérer"
  → Application : nouvelle génération à partir de la date, passé conservé
```

### 2.4 Validation échanges

```
[Dashboard] → Badge "N demandes en attente"
  → Click → liste demandes
  → Détail : User A, shift A, User B, shift B, message
  → Vérification : pas de conflit créé par l'échange
  → Boutons : Valider / Refuser (avec commentaire)
```

### 2.5 Gestion absences

```
[Dashboard] → Section "Absences à valider"
  → Liste : user, type, dates, commentaire
  → Click "Valider" → shifts passent "absent", proposition remplaçants
  → Click "Refuser" → notification user avec motif
```

**Proposition remplaçants**
- Liste users équipe : dispo, pas en repos, même qualification
- Tri : moins d'heures planifiées en premier
- Click user → affectation automatique, notification

## 3. Parcours utilisateur : Admin

### 3.1 Configuration LDAP

```
[Admin] → [Paramètres] → [LDAP]
  → Formulaire : server, port, use_ssl, base_dn, bind_dn, bind_password
  → Bouton "Tester connexion"
  → Résultat : succès (nb users trouvés) ou erreur détaillée
  → Sauvegarde : chiffrée en base (bind_password)
```

### 3.2 Gestion utilisateurs

```
[Admin] → [Utilisateurs]
  → Table : matricule, nom, email, équipe, site, rôle, cadre (flag), n° chambre, arrêt navette, statut
  → Actions : éditer (équipe, rôle, site, cadre, chambre, navette), désactiver, réinitialiser mot de passe local
  → Import CSV : matricules → sync LDAP pour infos manquantes
  → Export JSON : dump complet base de données (users, équipes, rotations, shifts, arrêts, chambres, etc.)
  → Import JSON : restauration complète config
```

### 3.3 Gestion types d'horaire

```
[Admin] → [Types horaire]
  → CRUD : code, nom, couleur, utilisable_dans_roulement (bool)
  → Exemples : JT, JTC, AS, NUIT, REPOS, CONGE, FORMATION, RC, CP, MALADIE
```

### 3.4 Gestion plans de roulement journalier

```
[Admin] → [Plans roulement journalier]
  → CRUD : nom, description, type horaire, heure début, heure fin, période validité
  → Exemple : "Journée travaillée standard" type JT 07:00-19:00
```

### 3.5 Gestion plans de roulement

```
[Admin] → [Plans roulement]
  → CRUD : nom, description, durée semaines, séquence (plans journaliers par jour), période validité
  → Aperçu : calendrier type sur un cycle
```

### 3.6 Gestion sites, départements, équipes, postes

```
[Admin] → [Sites] / [Départements] / [Équipes] / [Postes]
  → CRUD standard
  → Équipe : nom, description, département, couleur, manager
  → Poste : nom, équipe, description
```

### 3.7 Affectations périodiques

```
[Admin] → [Affectations]
  → Agent → Poste : sélection agent, poste, date début, date fin
  → Plan roulement → Poste : sélection plan, poste, date début, date fin
  → Agent → Arrêt navette : sélection agent, arrêt, date début, date fin
  → Agent → Chambre : sélection agent, chambre, date début, date fin
```

### 3.8 Gestion jours fériés

```
[Admin] → [Jours fériés]
  → CRUD : date, nom, type (daté annuel / chômé spécifique), poste concerné
  → Import : liste jours fériés NC
```

### 3.9 Gestion transport (optionnel)

```
[Admin] → [Transport]
  → Arrêts de navette : CRUD (nom, adresse, site)
  → Trajets : CRUD (nom, type aller/retour, arrêts ordonnés avec heures estimées)
  → Email notifications : configuration email transporteur
```

### 3.10 Gestion base vie (optionnel)

```
[Admin] → [Base Vie]
  → Chambres : CRUD (numéro, bâtiment, étage, site)
```

### 3.11 Journal des actions

```
[Admin] → [Journal]
  → Liste : user, timestamp, action, entité, ancienne valeur, nouvelle valeur
  → Filtres : user, date, type action
```

## 4. Composants UI réutilisables

### 4.1 TopBar (nouveau)

- Barre de navigation horizontale en haut (réductible)
- Contient : logo, menu principal (Planning, Transport, Base Vie, Admin), filtres, options affichage, navigation période
- Responsive : collapse en hamburger sur mobile

### 4.2 CalendarGrid

- Grille CSS Grid : colonnes fixes (département, équipe, agent, chambre, navette) + colonnes jours
- Chaque jour = 2 cellules (07:00-19:00 et 19:00-07:00)
- Cellule : couleur type d'horaire, code shift
- Click cellule → popup modification (manager/cadre)
- Responsive : scroll horizontal, sticky colonnes gauche
- Indicateur transport : icône sur jours avec transport

### 4.3 ShiftBadge

- Pastille colorée avec code shift (couleur du type d'horaire)
- Variantes : planifie (bordure), confirme (plein), absent (hachuré)
- Taille : sm (vue condensée), md (vue standard), lg (popup)

### 4.4 DeviationIndicator

- Petit point rouge sur agent/journée/semaine si écart règles métier
- Click → tooltip détail déviation

### 4.5 TransportIndicator

- Icône navette sur jours avec transport planifié
- Click → détail transport (heure, arrêt, trajet)

### 4.6 UserAvatar

- Initiales si pas de photo
- Badge statut : en ligne (vert), absent (rouge), inconnu (gris)

### 4.7 NotificationBell (Phase 2+)

- Badge compteur non lus
- Dropdown : liste 10 dernières, click → action ou page dédiée

### 4.8 Modal

- Overlay semi-transparent, fermeture ESC ou click extérieur
- Tailles : sm (confirmation), md (formulaire), lg (aperçu rotation)

## 5. Navigation

### 5.1 Menu principal (topbar)

| Item | Rôle | URL |
|------|------|-----|
| Planning | Tous | /planning |
| Transport | Tous (optionnel) | /transport |
| Base Vie | Tous (optionnel) | /base-vie |
| Mon équipe | Manager+ | /team |
| Demandes | Manager+ | /requests (badge) |
| Utilisateurs | Admin | /admin/users |
| Types horaire | Admin | /admin/types-horaire |
| Plans roulement journalier | Admin | /admin/plans-journalier |
| Plans roulement | Admin | /admin/plans-roulement |
| Sites | Admin | /admin/sites |
| Départements | Admin | /admin/departements |
| Équipes | Admin | /admin/equipes |
| Postes | Admin | /admin/postes |
| Affectations | Admin | /admin/affectations |
| Jours fériés | Admin | /admin/jours-feries |
| Arrêts navette | Admin | /admin/arrets-navette |
| Trajets | Admin | /admin/trajets |
| Chambres | Admin | /admin/chambres |
| Paramètres | Admin | /admin/settings |
| Journal | Admin | /admin/journal |
| Profil | Tous | /profile |

### 5.2 Responsive

- Desktop : topbar complète, grille planning étendue
- Tablet : topbar réduite (icônes), grille scrollable
- Mobile : topbar hamburger, vue simplifiée (planning perso prioritaire)

## 6. États et feedback

### 6.1 Chargement

- Skeleton screens pour calendrier et listes
- Spinner pour actions (bouton loading)

### 6.2 Erreurs

| Erreur | Affichage |
|--------|-----------|
| Réseau | Toast : "Connexion perdue, réessayez" |
| 403 | Page : "Accès non autorisé" |
| 404 | Page : "Page non trouvée" |
| 500 | Toast : "Erreur serveur, contactez l'admin" |
| Conflit planning | Modal détaillé : cause + solutions |

### 6.3 Succès

- Toast vert : "Affectation enregistrée", "Échange validé"
- Disparition auto 3s

## 7. Accessibilité

- Contraste minimum 4.5:1 (texte), 3:1 (UI)
- Focus visible : outline 2px
- Navigation clavier : tab order logique, raccourcis (flèches pour calendrier)
- Labels ARIA sur tous les contrôles
- Lecteur d'écran : annonce modifications planning

---

*Dernière mise à jour : 2026-12-21*
