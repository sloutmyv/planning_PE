# UX Flows — Planning PE

## 1. Parcours utilisateur : User (consultation)

### 1.1 Login

```
[Page login]
  → Saisie matricule + mot de passe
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

### 1.2 Consultation planning

```
[Dashboard /planning]
  → Vue hebdo par défaut (semaine courante)
  → Sélecteur semaine : précédent / suivant / aujourd'hui
  → Filtre équipe (si multi-équipes)
  → Click sur shift → popup détail
```

**Popup détail shift**
- Date, shift (nom, horaires), équipe
- Coéquipiers affectés même shift
- Bouton "Demander échange" (si délai modification dépassé)
- Bouton "Signaler absence" (si J-1 ou avant)

### 1.3 Demande d'échange

```
[Popup shift] → Click "Demander échange"
  → Modal : sélection user cible (liste équipe filtrée : dispo)
  → Message optionnel
  → Envoi
  → Notification User B + Manager
  → Statut "En attente" sur le shift
```

**Réception demande (User B)**
- Notification in-app + email
- Click → modal détail échange proposé
- Boutons : Accepter / Refuser
- Si accepté → notification Manager pour validation

### 1.4 Signalement absence

```
[Popup shift] → Click "Signaler absence"
  → Modal : type absence (congé, maladie, formation, autre)
  → Date fin (si période)
  → Commentaire
  → Envoi → statut shift "absent" (en attente validation manager)
```

## 2. Parcours utilisateur : Manager

### 2.1 Vue équipe

```
[Dashboard /planning] → Vue "Mon équipe"
  → Même vue hebdo mais éditable
  → Indicateurs : couverture par shift (présents/cible)
  → Alertes : sous-effectif, conflits, demandes en attente
```

### 2.2 Affectation manuelle

```
[Vue hebdo] → Drag shift depuis palette vers cellule user/date
  → Vérification conflits (double affectation, repos min)
  → Si OK : affectation créée, statut "planifie"
  → Si conflit : message explicite, possibilité override
```

**Palette shifts**
- Liste shifts disponibles (codes + couleurs)
- Click pour sélectionner, puis click cellule pour affecter
- Ou drag & drop direct

### 2.3 Application rotation

```
[Menu Équipe] → "Appliquer rotation"
  → Modal : sélection rotation, date début, période (fin ou nb cycles)
  → Aperçu : grille avec shifts générés
  → Vérification contraintes : alertes rouges si violation
  → Options : "Forcer" (override contraintes), "Annuler", "Appliquer"
  → Application : création assignments, statut "planifie"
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
  → Table : matricule, nom, email, équipe, site, rôle, statut (actif/désactivé)
  → Actions : éditer (équipe, rôle, site), désactiver, réinitialiser mot de passe local
  → Import CSV : matricules → sync LDAP pour infos manquantes
```

### 3.3 Gestion rotations

```
[Admin] → [Rotations] → [Nouvelle]
  → Nom, cycle (jours), description
  → Éditeur séquence : jour par jour, sélection shift ou repos
  → Contraintes : sliders (repos min, max consécutifs, etc.)
  → Aperçu : calendrier type sur un cycle
  → Sauvegarde
```

### 3.4 Gestion sites et équipes

```
[Admin] → [Sites] / [Équipes]
  → CRUD standard
  → Équipe : assignation manager (liste users), rotation active
```

## 4. Composants UI réutilisables

### 4.1 CalendarGrid

- Grille CSS Grid : 7 colonnes (jours) × N lignes (users)
- Cellule : shift coloré, code, icône statut
- Drag & drop HTML5 natif
- Responsive : scroll horizontal mobile, sticky headers

### 4.2 ShiftBadge

- Pastille colorée avec code shift
- Variantes : planifie (bordure), confirme (plein), absent (hachuré)
- Taille : sm (vue mensuelle), md (vue hebdo), lg (popup)

### 4.3 UserAvatar

- Initiales si pas de photo
- Badge statut : en ligne (vert), absent (rouge), inconnu (gris)

### 4.4 NotificationBell

- Badge compteur non lus
- Dropdown : liste 10 dernières, click → action ou page dédiée

### 4.5 Modal

- Overlay semi-transparent, fermeture ESC ou click extérieur
- Tailles : sm (confirmation), md (formulaire), lg (aperçu rotation)

## 5. Navigation

### 5.1 Menu principal (sidebar ou topbar selon viewport)

| Item | Rôle | URL |
|------|------|-----|
| Planning | Tous | /planning |
| Mon équipe | Manager+ | /team |
| Demandes | Manager+ | /requests (badge) |
| Utilisateurs | Admin | /admin/users |
| Rotations | Admin | /admin/rotations |
| Sites | Admin | /admin/sites |
| Paramètres | Admin | /admin/settings |
| Profil | Tous | /profile |

### 5.2 Responsive

- Desktop : sidebar fixe 240px, contenu fluide
- Tablet : sidebar rétractable (icônes)
- Mobile : bottom nav 4 items, menu burger pour admin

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

*Dernière mise à jour : 2026-12-20*
