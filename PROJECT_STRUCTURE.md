# Project Structure

Quick context map for future sessions.

## Scope (Current)

- Product: ServiceLoop (restaurants only)
- Backend: FastAPI + SQLAlchemy async + Neon Postgres
- Frontend: Next.js single-page ticket dashboard
- Auth: email/password + JWT (register first, then attach 1 restaurant)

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
│       ├── config.py
│       ├── database.py
│       ├── main.py
│       ├── models.py
│       └── schemas.py
└── frontend/
    ├── package.json
    └── app/
        ├── layout.js
        ├── page.js
        └── globals.css
```

## Backend Notes

- `backend/app/config.py`: loads `DATABASE_URL`, converts for asyncpg, strips unsupported query params.
- Also loads auth/apify env keys (`JWT_*`, `APIFY_*`).
- `backend/app/main.py`: API routes + CORS for `http://localhost:3000` and `http://127.0.0.1:3000`.
- Password hashing: PBKDF2-SHA256 for new users, with legacy bcrypt verify fallback.
- In-memory per-IP rate limiting middleware enabled (`429` when exceeded).
- `backend/sql/001_schema_bootstrap.sql`: full schema bootstrap for `restaurants`, `reviews`, `tickets`, and `users` (idempotent with `IF NOT EXISTS`).
- `backend/sql/002_users_restaurant_nullable.sql`: migration for existing DBs so users can register before attaching a restaurant.
- Urgency logic: `1-2 => critical`, `3 => medium`, `4-5 => low`.
- SLA defaults: critical `+24h`, medium `+48h`, low `+72h`.
- Rate limit defaults: `120 requests / 60 seconds` per IP (configurable via env).
- `POST /reviews/sync` also has a dedicated cooldown limit: once per `20 seconds` per IP (configurable via env).

## API Contract (In Use by UI)

- `GET /health`
- `POST /auth/register` body: `{ "email", "password" }`
- `POST /auth/login` body: `{ "email", "password" }`
- `GET /auth/me` (Bearer token)
- `POST /me/restaurant` body: `{ "name", "google_place_id?" }` (only one for now; second attempt returns 409)
- `POST /reviews` (Bearer token, auto-creates ticket for current user's restaurant)
- `POST /reviews/sync` (Bearer token) body: `{ "google_maps_url?" , "max_reviews": 5 }`
  - Uses Apify Google Maps Reviews actor
  - Pulls newest reviews, inserts new ones, auto-creates tickets
- `GET /tickets` returns:
  - `id`, `review_id`, `rating`, `review_text`, `urgency`, `status`, `assigned_to`
- `PATCH /tickets/{ticket_id}/assign` (Bearer token)
- `PATCH /tickets/{ticket_id}/status` (Bearer token)

## Frontend Notes

- Dashboard in `frontend/app/page.js`.
- Includes login/register flow and token persistence in `localStorage`.
- Reads API base URL from `NEXT_PUBLIC_API_BASE_URL` (defaults to `http://127.0.0.1:8000`).
- Table actions:
  - Sync Reviews -> `/reviews/sync`
  - Assign -> `/tickets/{id}/assign`
  - Mark Resolved -> `/tickets/{id}/status`

## Run

Backend:

```bash
cd backend
source .venv/bin/activate
uvicorn main:app --reload
```

Frontend:

```bash
cd frontend
cp .env.local.example .env.local
npm install
npm run dev
```
