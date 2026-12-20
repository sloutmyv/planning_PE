# Déploiement — Planning PE

## 1. Prérequis

| Composant | Version | Notes |
|-----------|---------|-------|
| Docker | 24+ | |
| Docker Compose | v2 | |
| RAM | 2 GB min | 4 GB recommandé |
| CPU | 2 cores | |
| Disque | 10 GB | + données |

## 2. Variables d'environnement

### Fichier `.env` (à créer à la racine)

```bash
# Application
APP_NAME=PlanningPE
APP_ENV=production          # production | development
APP_SECRET_KEY=...          # openssl rand -hex 32
APP_URL=https://planning.entreprise.com
APP_TIMEZONE=Pacific/Noumea
APP_LOCALE=fr

# Base de données
POSTGRES_USER=planning
POSTGRES_PASSWORD=...       # openssl rand -hex 16
POSTGRES_DB=planning_pe
DATABASE_URL=postgresql+asyncpg://planning:${POSTGRES_PASSWORD}@db:5432/planning_pe

# Redis
REDIS_URL=redis://redis:6379/0

# LDAP / Active Directory
LDAP_ENABLED=true
LDAP_SERVER=ldaps://ad.entreprise.local
LDAP_PORT=636
LDAP_USE_SSL=true
LDAP_BIND_DN=CN=svc-planning,OU=ServiceAccounts,DC=entreprise,DC=local
LDAP_BIND_PASSWORD=...
LDAP_BASE_DN=OU=Users,DC=entreprise,DC=local
LDAP_USER_FILTER=(sAMAccountName={matricule})
LDAP_ATTR_MATRICULE=sAMAccountName
LDAP_ATTR_NOM=sn
LDAP_ATTR_PRENOM=givenName
LDAP_ATTR_EMAIL=mail
LDAP_ATTR_DEPARTEMENT=department

# Email (SMTP)
SMTP_HOST=smtp.entreprise.com
SMTP_PORT=587
SMTP_USE_TLS=true
SMTP_USER=planning@entreprise.com
SMTP_PASSWORD=...
SMTP_FROM=Planning PE <planning@entreprise.com>

# Sécurité
JWT_ACCESS_EXPIRE_MINUTES=15
JWT_REFRESH_EXPIRE_DAYS=7
CORS_ORIGINS=["https://planning.entreprise.com"]
RATE_LIMIT_PER_MINUTE=100

# Règles métier (défaut, surchargeable en admin)
PLANNING_MODIFY_DEADLINE_HOURS=24
REST_MIN_HOURS=11
MAX_HOURS_PER_WEEK=48
NIGHT_START=21:00
NIGHT_END=06:00
```

## 3. Docker Compose

### `docker-compose.yml`

```yaml
version: "3.9"

services:
  app:
    build:
      context: .
      dockerfile: Dockerfile
    image: planning-pe:latest
    restart: unless-stopped
    ports:
      - "80:80"
      - "443:443"
    environment:
      - DATABASE_URL=${DATABASE_URL}
      - REDIS_URL=${REDIS_URL}
      - APP_SECRET_KEY=${APP_SECRET_KEY}
      - LDAP_ENABLED=${LDAP_ENABLED}
      - LDAP_SERVER=${LDAP_SERVER}
      # ... toutes les variables
    env_file:
      - .env
    volumes:
      - app-static:/app/static
      - app-logs:/app/logs
      - ./certs:/etc/nginx/certs:ro    # certificats TLS
    depends_on:
      db:
        condition: service_healthy
      redis:
        condition: service_healthy
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost/health"]
      interval: 30s
      timeout: 5s
      retries: 3

  db:
    image: postgres:16-alpine
    restart: unless-stopped
    environment:
      - POSTGRES_USER=${POSTGRES_USER}
      - POSTGRES_PASSWORD=${POSTGRES_PASSWORD}
      - POSTGRES_DB=${POSTGRES_DB}
    volumes:
      - pgdata:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER}"]
      interval: 10s
      timeout: 5s
      retries: 5
    # Pas de port exposé : interne uniquement

  redis:
    image: redis:7-alpine
    restart: unless-stopped
    command: redis-server --appendonly yes --maxmemory 256mb --maxmemory-policy allkeys-lru
    volumes:
      - redisdata:/data
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 10s
      timeout: 3s
      retries: 5

  # Optionnel : worker pour tâches async (emails, exports lourds)
  worker:
    build: .
    command: celery -A app.worker worker --loglevel=info
    restart: unless-stopped
    env_file: .env
    depends_on:
      - db
      - redis

volumes:
  pgdata:
  redisdata:
  app-static:
  app-logs:

networks:
  default:
    name: planning-pe
```

## 4. Dockerfile (multi-stage)

```dockerfile
# Stage 1 : build frontend
FROM node:20-alpine AS frontend
WORKDIR /frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Stage 2 : backend dependencies
FROM python:3.12-slim AS backend-deps
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends gcc libpq-dev && rm -rf /var/lib/apt/lists/*
COPY backend/pyproject.toml ./
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir .

# Stage 3 : runtime
FROM python:3.12-slim
WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    nginx supervisor curl libpq5 && \
    rm -rf /var/lib/apt/lists/*

COPY --from=backend-deps /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
COPY --from=backend-deps /usr/local/bin /usr/local/bin
COPY backend/ /app/
COPY --from=frontend /frontend/dist /usr/share/nginx/html

COPY deploy/nginx.conf /etc/nginx/nginx.conf
COPY deploy/supervisord.conf /etc/supervisor/conf.d/supervisord.conf
COPY deploy/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

EXPOSE 80 443

ENTRYPOINT ["/entrypoint.sh"]
```

### `deploy/entrypoint.sh`

```bash
#!/bin/bash
set -e

echo "Running database migrations..."
alembic upgrade head

echo "Starting services..."
exec supervisord -c /etc/supervisor/conf.d/supervisord.conf
```

## 5. Installation pas à pas

```bash
# 1. Cloner le repo
git clone <repo> planning_pe && cd planning_pe

# 2. Configurer
cp .env.example .env
nano .env    # éditer toutes les variables

# 3. Certificats TLS (production)
mkdir -p certs
cp fullchain.pem certs/
cp privkey.pem certs/

# 4. Build et démarrage
docker compose build
docker compose up -d

# 5. Vérifier
docker compose ps
docker compose logs -f app

# 6. Créer le premier admin
docker compose exec app python -m app.cli create-admin \
  --matricule ADMIN --nom Admin --prenom Super
```

## 6. HTTPS / TLS

### Option A : certificats dans le container (ci-dessus)

Nginx écoute sur 443 avec les certs montés.

### Option B : reverse proxy externe (recommandé)

Traefik, Caddy, ou Nginx externe gère TLS. Le container expose uniquement le port 80 interne.

```yaml
# docker-compose.yml (extrait)
services:
  app:
    expose:
      - "80"
    networks:
      - planning-pe
      - traefik-network
    labels:
      - "traefik.enable=true"
      - "traefik.http.routers.planning.rule=Host(`planning.entreprise.com`)"
      - "traefik.http.routers.planning.tls.certresolver=letsencrypt"
```

## 7. Backup

### Base de données

```bash
# Backup quotidien (cron)
0 2 * * * docker compose -f /path/docker-compose.yml exec -T db \
  pg_dump -U planning planning_pe | gzip > /backups/planning-$(date +\%Y\%m\%d).sql.gz

# Rétention : 30 jours
find /backups -name "planning-*.sql.gz" -mtime +30 -delete
```

### Restore

```bash
gunzip -c /backups/planning-20261220.sql.gz | \
  docker compose exec -T db psql -U planning planning_pe
```

### Volumes Docker

```bash
docker run --rm -v planning-pe_pgdata:/data -v /backups:/backup \
  alpine tar czf /backup/pgdata-$(date +%Y%m%d).tar.gz -C /data .
```

## 8. Monitoring

### Healthcheck

`GET /health` → `{"status": "ok", "db": "ok", "redis": "ok", "ldap": "ok"}`

### Logs

```bash
# Temps réel
docker compose logs -f app

# Logs applicatifs (JSON structuré)
tail -f /var/lib/docker/volumes/planning-pe_app-logs/_data/app.log
```

### Métriques (optionnel)

- Endpoint `/metrics` Prometheus
- Dashboard Grafana : requêtes/sec, latence p95, connexions DB actives

## 9. Mise à jour

```bash
cd planning_pe
git pull
docker compose build
docker compose up -d --remove-orphans
# Les migrations Alembic tournent automatiquement au démarrage
```

### Rollback

```bash
git checkout <previous-tag>
docker compose build && docker compose up -d
# Si migration destructive : restore backup DB d'abord
```

## 10. Sécurité en production

- [ ] `.env` jamais commité, permissions 600
- [ ] Secrets générés aléatoirement (pas de valeurs par défaut)
- [ ] LDAPS obligatoire (pas de LDAP en clair)
- [ ] HTTPS obligatoire (HSTS activé dans Nginx)
- [ ] Ports DB/Redis non exposés publiquement
- [ ] Firewall : seuls 80/443 ouverts
- [ ] Mises à jour images de base régulières (postgres, redis)
- [ ] Scan vulnérabilités : `docker scout cves planning-pe:latest`

---

*Dernière mise à jour : 2026-12-20*
