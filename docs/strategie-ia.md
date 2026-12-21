# Stratégie IA — Planning PE

Choix des modèles et efforts pour développer et vérifier, en restant léger et rapide sans rogner sur la qualité.

## Principe général

- **Dev** : Antigravity AI Pro avec Orchestrator (Planner + Executor)
- **Vérifs** : Antigravity Helium (revue standard) ou modèle renforcé (sécurité, debug complexe)
- **Secours** : OpenCode Go si quota Antigravity bas

## Dev — modèle par bloc

| Phase | Bloc | Planner | Executor | Effort | Justification |
|-------|------|---------|----------|--------|---------------|
| 1 | 1.1 Setup | Neon Medium | Helium Medium | medium | Docker, structure repo — standard |
| 1 | 1.2 Modèles DB | Neon Medium | Helium Medium | medium | SQLAlchemy classique |
| 1 | 1.3 Auth LDAP | Neon High | Helium High | high | Sécurité, multi-fichiers |
| 2 | 2.x CRUD | Neon Medium | Helium Medium | medium | Pattern répétitif |
| 3 | 3.x Affectations/Génération | Neon High | Helium High | high | Logique métier complexe |
| 4 | 4.x Vue planning | Neon Medium | Helium Medium | medium | React grid, interaction temps réel |
| 5 | 5.x Suivi/Exports | Neon Medium | Helium Medium | medium | Calculs + templates PDF |
| 6 | 6.x Modules Prony | Neon High | Helium High | high | Règles génération spécifiques |
| 7 | 7.x Avancé | Neon Medium | Helium Medium | medium | Workflows standards |
| 8 | 8.x Production | Neon High | Helium High | high | Déploiement, tests charge |

## Vérifs — modèle par type

| Type | Modèle | Effort | Justification |
|------|--------|--------|---------------|
| Revue code standard | Helium | low | Conventions, patterns |
| Revue sécurité (auth, LDAP) | Neon High ou Opus 5.5 High | high | Critique |
| Debug simple (stacktrace clair) | Helium Medium | medium | Cause évidente |
| Debug complexe (roulement, concurrence) | Neon High/xhigh ou Carbon High | high/xhigh | Raisonnement lourd |
| Tests E2E | Helium Low | low | Scénarios scriptés |
| Revue architecture | Neon High | high | Cohérence globale |

## OpenCode Go (secours)

Modèles disponibles sur le compte, par usage :

| Usage | Modèle | Effort |
|-------|--------|--------|
| Volume | `deepseek-v4.1-flash` | medium |
| Volume alternatif | `glm-5.3` | medium |
| Review/debug blocage | `glm-5.4` | high |
| Debug difficile | `gemini-4-argon` | high |
| Debug difficile alt | `grok-4.7` | high |
| Review sécurité | `claude-haiku-5-5` | high |
| Review sécurité alt | `gpt-6-luna` | high |
| UI/frontend | `qwen3.8-flash` | low |
| UI/frontend alt | `qwen3.7-plus` | low |
| Tests/docs/commits | `deepseek-v4.1-flash` | low |
| Question jetable | `iceman-contributor-free` | low |
| Multimodal | `gemini-4-argon` | medium |
| Multimodal alt | `qwen3.8-flash` | low |
| Architecture complexe | `kimi-k3.1-pro` | high |
| Architecture alt | `qwen4-max` | high |
| Tâche longue/gros repo | `deepseek-v4.1-flash` | high |
| Tâche longue alt | `kimi-k3.1-pro` | high |
| Mécanique/rename | `glm-5.3-flash` | low |
| Mécanique alt | `mimo-v2.6-flash` | low |
| Raisonnement quotidien | `kimi-k3` | medium |
| Raisonnement alt | `minimax-m3` | medium |
| Haute performance | `hy4` | high |
| Haute performance alt | `qwen3.8-max` | high |
| Flash rapide | `minimax-m3.1-flash` | low |
| Long contexte | `longcat-2.5` | medium |
| Pro polyvalent | `mimo-v2.6-pro` | medium |
| GPT récent | `gpt-5.6-luna` | medium |
| DeepSeek pro | `deepseek-v4-pro` | high |

## Règles pour rester léger et rapide

1. **Un bloc = une session** : pas de changement de modèle au milieu. Le cache de prompt économise les tokens.

2. **Prompt précis** : objectif + fichiers exacts + critère de fin.

3. **Spec avant code** : l'agent lit `docs/roadmap.md` + `docs/spec-fonctionnelle.md`. Pas de re-coller le contexte.

4. **Exclure** : `node_modules/`, `dist/`, `.venv/`, `__pycache__/`, `*.pyc`.

5. **Tests une fois** : `pytest` et `npm test` à la fin du bloc.

6. **Après 2 échecs** : reformuler avec l'erreur exacte, monter d'un cran, pas relancer 5 fois.

7. **Ne pas sur-spécifier** : laisser l'agent lire les fichiers existants.

## Workflow type par bloc

```
1. Spec écrite (roadmap.md) — fait
2. Session Antigravity Orchestrator (Neon Medium + Helium Medium)
   → Implémentation complète du bloc
3. Tests locaux (pytest + npm test)
4. Revue Helium Low (conventions, patterns)
5. Si bug : Helium Medium debug
6. Si bug persistant : Neon High/xhigh ou Carbon High
7. Commit + mise à jour roadmap.md (statut)
```

## Configuration Orchestrator recommandée

- **Planner** : `Neon Medium` (ou `Carbon High` si archi complexe)
- **Executor** : `Helium Medium/High` (pas Hydrogen — plus cher)
- **Enable AI credit overages** : OFF

## Réflexes anti-gaspi

- Commencer en `low`/`medium`, monter seulement si nécessaire
- Garder le même modèle pendant toute une tâche (cache)
- Ne pas utiliser `xhigh`/`max` par défaut — réserver aux vrais blocages
- Basculer sur OpenCode Go quand quota Antigravity < 20%

---

*Dernière mise à jour : 2026-12-21*
