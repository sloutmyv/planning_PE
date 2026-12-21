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
- Checkbox "Se souvenir de moi" (refresh token 30j)
- Lien "Mot de passe oublié ?" → page info (contacter admin)
- Bouton "Connexion"

### 1.2 Consultation planning (accueil)

```
[Dashboard /planning]
  → Vue département par défaut : toutes les équipes, 1 mois
  → Topbar réductible
  → Filtres : département, équipe, poste, type horaire
  → Affichage : 1j / 1w / 1m / 3m
  → Navigation : précédent / suivant / aujourd'hui
  → Click demi-journée → popup modification (selon droits)
```

**Structure grille (de gauche à droite)**
| Colonne | Contenu | Source |
|---------|---------|--------|
| Département | Nom | `Departement.nom` |
| Équipe | Nom | `Team.nom` |
| Agent | Nom + prénom | `User.nom` + `User.prenom` |
| N° chambre | Numéro | `AffectationAgentChambre` (période courante) |
| Arrêt navette | Point ramassage | `AffectationAgentArret` (période courante) |
| Planning | Demi-journées | `Assignment` |

**Demi-journées**
- 07:00→19:00 (jour) et 19:00→07:00 (nuit)
- Couleur par type d'horaire
- Indicateur transport : icône si transport planifié

**Indicateurs déviation**
- Point rouge sur agent/journée/semaine
- Click → détail règle violée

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

### 2.2 Affectation manuelle

```
[Vue planning] → Click demi-journée
  → Popup : sélection type horaire
  → Vérification conflits (double affectation, repos min)
  → Si OK : affectation créée/modifiée
  → Si conflit : message + possibilité override (avec justification)
```

**Override**
- Checkbox "Forcer" + champ "Justification"
- Audit : `override_by`, `override_reason`, `override_at`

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

### 3.1 Configuration LDAP

```
[Admin] → [Paramètres] → [LDAP]
  → Formulaire : server, port, ssl, base_dn, bind_dn, bind_password
  → Bouton "Tester connexion"
  → Sauvegarde chiffrée
```

### 3.2 Gestion agents

```
[Admin] → [Agents]
  → Table : matricule, nom, prénom, email, statut, type_agent, manager, cadre, acces_planning, eligible_60h, quotite, contrat_heures, flags validateurs, date_depart
  → Actions : créer, modifier, supprimer, masquer
  → Export/Import JSON (admin uniquement)
```

**Champs validateurs**
- `is_cadre_astreinte` : validation HS ≤12h
- `is_chef_centrale` : validation dérogation 60h
- `is_delegataire_chef` : suppléance
- `is_top5` : validation dépassement 12h

### 3.3 Gestion types horaire

```
[Admin] → [Types horaire]
  → Table : code, nom, couleur, utilisable_dans_roulement
  → CRUD complet (25 types par défaut)
```

### 3.4 Gestion plans roulement journalier

```
[Admin] → [Plans roulement journalier]
  → Table : nom, description, type horaire, heure début, heure fin
  → CRUD : nom, description, type (dropdown), heures (défaut 07:00-19:00)
```

### 3.5 Gestion plans roulement

```
[Admin] → [Plans roulement]
  → Table : nom, type (journee/quart), temps pause, durée semaines
  → CRUD : nom, description, type, temps_pause, duree_semaines, séquence (éditeur)
```

### 3.6 Gestion départements

```
[Admin] → [Départements]
  → Table : code, nom, site, couleur, date_cloture
  → CRUD : code, nom, site (dropdown), couleur, date_cloture
  → Défaut : Encadrement, Exploitation, Maintenance, Support
```

### 3.7 Gestion équipes

```
[Admin] → [Équipes]
  → Table : code, nom, description, département, couleur, date_cloture, manager, effectif_cible
  → CRUD : tous champs
```

### 3.8 Gestion postes

```
[Admin] → [Postes]
  → Table : code, nom, description, couleur, date_cloture
  → CRUD : tous champs
  → Note : poste indépendant, réutilisable entre équipes
```

### 3.9 Affectations périodiques

```
[Admin] → [Affectations]
  → Agent → Poste + Équipe : sélection agent, poste, équipe, dates
  → Plan roulement → Poste + Équipe : sélection plan, poste, équipe, dates
  → Agent → Arrêt navette : sélection agent, arrêt, dates
  → Agent → Chambre : sélection agent, chambre, dates
```

### 3.10 Gestion jours fériés

```
[Admin] → [Jours fériés]
  → Table : nom, date, type (date_annuel / chome_specifique), poste (nullable)
  → CRUD : nom, date, type, poste (dropdown, optionnel)
  → Global si poste = null, spécifique sinon
```

### 3.11 Gestion transport

```
[Admin] → [Transport]
  → Arrêts : CRUD (nom, adresse, site)
  → Trajets : CRUD (nom, direction, arrêts ordonnés)
  → Emails : transporteur + interne
```

### 3.12 Gestion base vie

```
[Admin] → [Base Vie]
  → Chambres : CRUD (nom, site)
```

### 3.13 Journal des actions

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

- Overlay, fermeture ESC/click extérieur
- Tailles : sm, md, lg

## 5. Navigation

### 5.1 Menu principal (topbar)

| Item | Rôle | URL |
|------|------|-----|
| Planning | Tous | /planning |
| Transport | Tous (optionnel) | /transport |
| Base Vie | Tous (optionnel) | /base-vie |
| Mon équipe | Manager+ | /team |
| Demandes | Manager+ | /requests |
| Agents | Admin | /admin/agents |
| Types horaire | Admin | /admin/types-horaire |
| Plans journalier | Admin | /admin/plans-journalier |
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

## 7. Accessibilité

- Contraste 4.5:1 (texte), 3:1 (UI)
- Focus visible
- Navigation clavier
- Labels ARIA

---

*Dernière mise à jour : 2026-12-21*
