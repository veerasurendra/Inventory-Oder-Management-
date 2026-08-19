# Docker Setup

## Start the project

```bash
docker compose up --build
```

The API will be available at:

- `http://localhost:8000`
- Swagger docs: `http://localhost:8000/docs`
- Health check: `http://localhost:8000/health`

On startup, the API container waits for Postgres and runs:

```bash
alembic upgrade head
```

## Stop the project

```bash
docker compose down
```

To remove the Postgres volume as well:

```bash
docker compose down -v
```

## Create an admin user

After the containers are running, create an admin account interactively:

```bash
docker compose exec api python -m app.scripts.create_admin
```

Then use the Postman `Authentication / Login` request with that email and password.

## Useful commands

```bash
docker compose logs -f api
docker compose exec api alembic upgrade head
docker compose exec db psql -U postgres -d inventory_db
```

## Redis caching

Docker Compose starts Redis at `localhost:6379`. The API uses `REDIS_URL` for optional caching of category, product, and dashboard reads.

## Email notifications

Email sending is optional. Set these values in `docker-compose.yml` or your environment to enable SMTP:

```bash
SMTP_HOST=smtp.example.com
SMTP_PORT=587
SMTP_USERNAME=your-user
SMTP_PASSWORD=your-password
SMTP_FROM_EMAIL=no-reply@example.com
SMTP_USE_TLS=true
```

If SMTP is not configured, email attempts are skipped and logged.
