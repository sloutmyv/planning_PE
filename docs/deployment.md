# Deployment — Planning PE

## Environnements

| Env | Cible | Usage |
|-----|-------|-------|
| Dev | VM112 (10.0.60.188) | Développement, tests directs |
| Test | VM de test (Docker) | Validation avant prod |
| Prod | Serveur ENERCAL | Production, accessible web avec/sans VPN interne |

## Prérequis

- Docker 24+
- Docker Compose v2+
- PostgreSQL 16 (via Docker)
- Redis 7 (via Docker)
- Accès LDAP/AD Enercal

## Structure Docker Compose

```yaml
version: '3.8'

services:
  app:
    build: .
    ports:
      - "80:80"
    environment:
      - DATABASE_URL=postgresql://planning:planning@db:5432/planning_pe
      - REDIS_URL=redis://redis:6379/0
      - LDAP_SERVER=ldaps://ad.enercal.local:636
      - LDAP_BASE_DN=OU=Users,DC=enercal,DC=local
      - LDAP_BIND_DN=CN=svc-planning,OU=ServiceAccounts,DC=enercal,DC=local
      - LDAP_BIND_PASSWORD=${LDAP_BIND_PASSWORD}
      - SECRET_KEY=${SECRET_KEY}
      - ENV=production
    depends_on:
      db:
        condition: service_healthy
      redis:
        condition: service_started
    volumes:
      - app_static:/app/static
    restart: unless-stopped

  db:
    image: postgres:16-alpine
    environment:
      - POSTGRES_USER=planning
      - POSTGRES_PASSWORD=${DB_PASSWORD}
      - POSTGRES_DB=planning_pe
    volumes:
      - pgdata:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U planning"]
      interval: 10s
      timeout: 5s
      retries: 5
    restart: unless-stopped

  redis:
    image: redis:7-alpine
    volumes:
      - redisdata:/data
    restart: unless-stopped

volumes:
  pgdata:
  redisdata:
  app_static:
```

## Variables d'environnement

| Variable | Obligatoire | Description |
|----------|-------------|-------------|
| `DATABASE_URL` | Oui | URL PostgreSQL |
| `REDIS_URL` | Oui | URL Redis |
| `LDAP_SERVER` | Oui | Serveur LDAPS |
| `LDAP_BASE_DN` | Oui | Base DN recherche users |
| `LDAP_BIND_DN` | Oui | Compte service bind |
| `LDAP_BIND_PASSWORD` | Oui | Mot de passe bind |
| `SECRET_KEY` | Oui | Clé secrète JWT |
| `DB_PASSWORD` | Oui | Mot de passe PostgreSQL |
| `ENV` | Non | `dev` / `test` / `production` |
| `EMAIL_TRANSPORTEUR` | Non | Emails transporteur (séparés virgule) |
| `EMAIL_INTERNE` | Non | Emails copie interne |
| `DEBUG` | Non | `true` / `false` |

## Fichier .env

```bash
# Copier .env.example en .env et renseigner
cp .env.example .env
nano .env
```

## Commandes

### Build

```bash
docker compose build
```

### Démarrage

```bash
docker compose up -d
```

### Logs

```bash
docker compose logs -f app
```

### Migration DB

```bash
docker compose exec app alembic upgrade head
```

### Création admin initial

```bash
docker compose exec app python -m app.cli create-admin --matricule ADMIN --password <secure>
```

### Backup

```bash
# Dump DB
docker compose exec db pg_dump -U planning planning_pe > backup_$(date +%Y%m%d).sql

# Export JSON (via API)
curl -H "Authorization: Bearer <token>" https://<host>/api/v1/export/json > backup_$(date +%Y%m%d).json
```

### Restauration

```bash
# Restauration SQL
docker compose exec -T db psql -U planning planning_pe < backup_20261221.sql

# Import JSON (via API)
curl -X POST -H "Authorization: Bearer <token>" -H "Content-Type: application/json" -d @backup_20261221.json https://<host>/api/v1/export/json/import
```

### Mise à jour

```bash
git pull
docker compose build
docker compose up -d
docker compose exec app alembic upgrade head
```

## Reverse proxy Nginx (externe)

Si déploiement derrière un reverse proxy existant :

```nginx
server {
    listen 443 ssl;
    server_name planning.enercal.local;

    ssl_certificate /etc/ssl/certs/planning.crt;
    ssl_certificate_key /etc/ssl/private/planning.key;

    location / {
        proxy_pass http://localhost:80;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

## Monitoring

### Health check

```bash
curl https://<host>/api/v1/health
```

Response :
```json
{"status": "ok", "db": "connected", "redis": "connected"}
```

### Logs

- Application : `docker compose logs app`
- DB : `docker compose logs db`
- Nginx (si intégré) : `docker compose logs nginx`

## Sauvegarde recommandée

- **Fréquence** : quotidienne
- **Rétention** : 30 jours
- **Méthode** : dump SQL + export JSON
- **Stockage** : hors conteneur (volume ou partage réseau)

---

*Dernière mise à jour : 2026-12-21*
