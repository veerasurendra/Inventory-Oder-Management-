# Inventory & Order Management API

FastAPI backend for product, inventory, order, payment, review, notification, coupon, upload, and dashboard management.

## Features

- JWT access token authentication
- Refresh token authentication with logout/revocation
- Role-based access control for `admin`, `staff`, and `customer`
- Category and product management
- Inventory stock tracking
- Low-stock in-app notifications and optional email alerts
- Customer order placement and order status workflow
- Coupon and discount system
- Payment creation, refunding, and soft deletion
- Product reviews after delivered orders
- File uploads for product and profile images
- Dashboard APIs for admin, staff, and customers
- CSV export for orders
- Redis caching for read-heavy category, product, and dashboard endpoints
- PostgreSQL database with Alembic migrations
- Docker setup with API, PostgreSQL, and Redis
- Postman collection and environment

## Tech Stack

- Python 3.13
- FastAPI
- Uvicorn
- SQLAlchemy 2
- PostgreSQL
- Alembic
- Redis
- Pydantic v2
- Docker Compose

## Project Structure

```text
.
+-- alembic/                         # Database migrations
+-- app/
|   +-- core/                        # Config, database, security helpers
|   +-- dependencies/                # Auth dependencies
|   +-- models/                      # SQLAlchemy models
|   +-- router/                      # FastAPI route modules
|   +-- schemas/                     # Pydantic request/response schemas
|   +-- scripts/                     # Utility scripts
|   +-- service/                     # Email, cache, notification services
|   +-- main.py                      # FastAPI app entry point
+-- uploads/                         # Uploaded files, ignored by git
+-- Dockerfile
+-- docker-compose.yml
+-- .env.example
+-- DOCKER_README.md
+-- DATABASE_SCHEMA.md
+-- PROJECT_SCOPE.md
+-- Product_Order_Management_API.postman_collection.json
+-- Product_Order_Management_API.postman_environment.json
```

## Quick Start With Docker

Build and start the API, PostgreSQL, and Redis:

```bash
docker compose up --build
```

The API will be available at:

```text
http://localhost:8000
```

Swagger documentation:

```text
http://localhost:8000/docs
```

Health check:

```text
http://localhost:8000/health
```

Docker startup automatically runs:

```bash
alembic upgrade head
```

For more Docker commands, see [DOCKER_README.md](./DOCKER_README.md).

## Local Setup Without Docker

Create and activate a virtual environment:

```bash
python -m venv .venv
.\.venv\Scripts\activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Create a local environment file:

```bash
copy .env.example .env
```

Update `.env` with your PostgreSQL and optional Redis/SMTP settings.

Apply migrations:

```bash
alembic upgrade head
```

Start the API:

```bash
uvicorn app.main:app --reload
```

## Environment Variables

```env
APP_NAME=Inventory & Order Management API
DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/inventory_db
SECRET_KEY=change-this-secret-key-before-production
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
REFRESH_TOKEN_EXPIRE_DAYS=7
UPLOAD_DIR=uploads
MAX_UPLOAD_SIZE=5242880
REDIS_URL=redis://localhost:6379/0
CACHE_TTL_SECONDS=300
SMTP_HOST=
SMTP_PORT=587
SMTP_USERNAME=
SMTP_PASSWORD=
SMTP_FROM_EMAIL=
SMTP_USE_TLS=true
```

SMTP is optional. If SMTP is not configured, email notifications are skipped and logged.

## Create Admin User

After migrations are applied, create an admin user:

```bash
python -m app.scripts.create_admin
```

With Docker:

```bash
docker compose exec api python -m app.scripts.create_admin
```

## API Modules

| Module | Base Path | Description |
|---|---|---|
| Health | `/`, `/health` | API status |
| Authentication | `/auth` | Register, login, refresh token, logout, profile |
| Categories | `/categories` | Category CRUD |
| Coupons | `/coupons` | Coupon and discount CRUD |
| Products | `/products` | Product CRUD and listing |
| Inventory | `/inventory` | Stock listing, stock updates, add/remove stock |
| Orders | `/orders` | Order creation, listing, status workflow, CSV export |
| Payments | `/payments` | Payment creation, refund, soft delete |
| Reviews | `/reviews` | Product reviews |
| Notifications | `/notifications` | User notifications |
| Dashboard | `/dashboard` | Admin, staff, customer dashboard summaries |
| Uploads | `/uploads` | Product and profile image uploads |

## Authentication Flow

Login returns both tokens:

```json
{
  "access_token": "...",
  "refresh_token": "...",
  "token_type": "bearer"
}
```

Use the access token as a Bearer token for protected endpoints.

Refresh an access token:

```http
POST /auth/refresh
```

Logout or revoke refresh tokens:

```http
POST /auth/logout
```

## Order CSV Export

Export orders:

```http
GET /orders/export.csv
```

Optional filters:

```text
status=pending
date_from=2026-08-01
date_to=2026-08-19
```

Customers export only their own orders. Admin and staff users can export all matching orders.

## Coupons

Create a coupon as admin or staff:

```json
{
  "code": "SAVE10",
  "description": "Ten percent off",
  "discount_type": "percentage",
  "discount_value": 10,
  "minimum_order_amount": 100,
  "usage_limit": 100,
  "is_active": true
}
```

Apply a coupon while creating an order:

```json
{
  "items": [
    {
      "product_id": 1,
      "quantity": 2
    }
  ],
  "coupon_code": "SAVE10"
}
```

Orders store `coupon_id`, `discount_amount`, and final `total_amount`.

## Redis Caching

Redis is used for optional caching of:

- Category list/detail reads
- Product list/detail reads
- Dashboard summary reads

If `REDIS_URL` is empty or Redis is unavailable, the app continues without caching.

## Email Notifications

Email service supports:

- Welcome email after registration
- Order status emails
- Payment completion emails
- Low-stock alerts for admin/staff users

Configure SMTP variables in `.env` or `docker-compose.yml` to enable email delivery.

## Database Migrations

Create a new migration:

```bash
alembic revision --autogenerate -m "describe change"
```

Apply migrations:

```bash
alembic upgrade head
```

Check current migration:

```bash
alembic current
```

Current latest migration:

```text
b8a4e12c7d91
```

## Database Schema

See the Mermaid ER diagram:

[DATABASE_SCHEMA.md](./DATABASE_SCHEMA.md)

## Postman

Import both files into Postman:

- [Product_Order_Management_API.postman_collection.json](./Product_Order_Management_API.postman_collection.json)
- [Product_Order_Management_API.postman_environment.json](./Product_Order_Management_API.postman_environment.json)

Select the environment named `Product Order Management Local`.

Run `Authentication / Login`. The collection automatically saves:

- `access_token`
- `refresh_token`

Protected requests use `{{access_token}}`.

## Validation Commands

Compile Python files:

```bash
python -m compileall app alembic
```

Import the app:

```bash
python -c "import app.main; print('import ok')"
```

Validate Docker Compose:

```bash
docker compose config
```

## Notes

- Uploaded files are stored in `uploads/`.
- `.env`, `.venv/`, `uploads/`, cache files, and Python bytecode are ignored by git.
- Soft delete is represented by `is_deleted` where supported.
- Some actions are role restricted and require admin/staff/customer tokens.
