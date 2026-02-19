# Project Structure

This file is the quick context map for this repo.

## Current Scope

- Product: ServiceLoop (restaurants only)
- Backend: FastAPI + SQLAlchemy async + Neon Postgres
- Frontend: placeholder Next.js app (not wired to API yet)
- Auth: not implemented (intentional for MVP)

## Repository Layout

```text
review-to-ticket_sys/
├── README.md
├── PROJECT_STRUCTURE.md
├── backend/
│   ├── .env
│   ├── requirements.txt
│   ├── main.py
│   └── app/
│       ├── __init__.py
│       ├── config.py
│       ├── database.py
│       ├── main.py
│       ├── models.py
│       └── schemas.py
└── frontend/
```

## Backend Responsibilities

- `backend/app/config.py`
  - Loads `DATABASE_URL` from `.env`
  - Normalizes Postgres URL for `asyncpg`
- `backend/app/database.py`
  - Async SQLAlchemy engine and session dependency
- `backend/app/models.py`
  - ORM mappings for existing tables:
    - `restaurants`
    - `reviews`
    - `tickets`
- `backend/app/schemas.py`
  - Pydantic request/response models
- `backend/app/main.py`
  - API routes and business logic (review -> ticket creation)
- `backend/main.py`
  - Uvicorn entrypoint (`main:app`)

## Implemented API Endpoints

- `GET /health`
- `POST /restaurants`
- `POST /reviews`
  - Sets urgency (`1-2 critical`, `3 medium`, `4-5 low`)
  - Auto-creates a ticket with SLA deadline
- `GET /tickets`
- `PATCH /tickets/{ticket_id}/assign`
- `PATCH /tickets/{ticket_id}/status`

## Data Flow (MVP)

1. Restaurant is created via `POST /restaurants`.
2. Review is created via `POST /reviews`.
3. Backend computes urgency from rating.
4. Backend inserts a ticket linked to that review.
5. Tickets are listed/updated from ticket endpoints.

## Local Run

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload
```

Open Swagger UI: `http://127.0.0.1:8000/docs`

## Quick Manual Test Order

1. `POST /restaurants` with `{ "name": "Demo Diner" }`
2. `POST /reviews` with created `restaurant_id`, e.g. rating `1`
3. `GET /tickets` and verify auto-created ticket
4. `PATCH /tickets/{id}/status` (e.g. `"in_progress"`)
