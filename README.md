# QTransit v2.0 — AI & Quantum-Assisted Public Transport Network & Bus Scheduling

**Domain:** Smart-City Mobility & Public Transport Operations  
**Stack:** React + TypeScript + Vite + Tailwind CSS + Leaflet + Recharts | FastAPI + SQLAlchemy + Alembic + PostgreSQL | XGBoost + Google OR-Tools CP-SAT + Qiskit QAOA

QTransit is a role-isolated smart-city transit management platform supporting **Transport Admins**, **Bus Drivers**, and **Passengers** with AI ridership demand forecasting, constraint-based bus allocation & scheduling, rolling-horizon dynamic rescheduling, experimental Qiskit QAOA vs CP-SAT optimization, live WebSocket GPS simulation across Hyderabad sample corridors, and interactive A* / route navigation.

> **DEMO / SIMULATED DATA NOTICE:** All seeded Hyderabad routes (`R1`–`R6`), stops (`S01`–`S14`), GPS telemetry streams, demand datasets, fuel prices, and simulated Aadhaar/driving-licence checks operate in clearly labelled **Development / Demonstration Mode** (`DEMO/SIMULATED DATA`) and do not connect to live official TSRTC/APSRTC or government eKYC feeds.

---

## Project Structure

```text
Qtransit/
├── backend/
│   ├── routers/              # 19 modular FastAPI APIRouter modules (/api/auth .. /api/quantum)
│   ├── auth.py               # JWT auth, bcrypt hashing, HMAC OTP & RBAC dependencies
│   ├── config.py             # Environment-driven configuration (.env)
│   ├── database.py           # SQLAlchemy engine/session (PostgreSQL + SQLite dev fallback)
│   ├── main.py               # FastAPI app, lifespan seeding, WebSocket manager & SPA serving
│   ├── ml_engine.py          # XGBoost + Scikit-learn passenger demand prediction & artifacts
│   ├── models.py             # Normalized 22-entity ORM models, FKs, constraints & indexes
│   ├── notifications_service.py # Event-driven role-scoped notifications & unread counters
│   ├── optimizer.py          # OR-Tools CP-SAT allocation/scheduling & Qiskit QUBO/QAOA lab
│   ├── routing_engine.py     # Hyderabad sample stop-graph navigation & optional A* search
│   ├── schemas.py            # Pydantic v2 request/response validation schemas
│   ├── seed.py               # Idempotent Hyderabad sample data seeder
│   ├── simulation.py         # Real-time WebSocket bus movement, boarding/alighting & fuel ticks
│   └── verification.py       # Pluggable mock Aadhaar/RTO/Dev SMS OTP providers
├── frontend/
│   ├── src/
│   │   ├── api/              # Axios client with JWT bearer & error normalization
│   │   ├── components/       # Layout, TransitMap (Leaflet), RouteNavigationPanel, NotificationCenter
│   │   ├── context/          # AuthContext & Light/Dark ThemeContext
│   │   ├── pages/            # LandingPage, RoleLoginPages, Driver/Passenger dashboards & admin views
│   │   ├── types/            # Shared TypeScript interfaces
│   │   └── __tests__/        # Vitest + React Testing Library UI/integration tests
│   ├── package.json
│   └── vitest.config.ts
├── alembic/                  # Alembic database migrations (0001_initial .. 0008_normalized_pg_schema)
├── database/
│   └── postgres_schema.sql   # PostgreSQL normalized schema reference & canonical SQL views
├── docs/
│   └── API_DOCUMENTATION.md  # Full 19-module REST & WebSocket API guide
├── scripts/
│   └── seed_db.py            # Standalone idempotent DB initialization & seed CLI
├── tests/
│   └── test_qtransit.py      # 31-test Pytest backend, ML, CP-SAT, Qiskit, RBAC & WebSocket suite
├── .env.example
├── alembic.ini
├── docker-compose.yml
└── requirements.txt
```

---

## Setup Instructions

### 1. Configure Environment Variables

```powershell
copy .env.example .env
```

Set `QTRANSIT_DATABASE_URL` in `.env` for PostgreSQL (e.g. `postgresql+psycopg2://qtransit:qtransit_pass@localhost:5432/qtransit`) or leave the SQLite fallback for local development. In production, set `QTRANSIT_ENV=production`, `QTRANSIT_DEMO_MODE=false`, and provide strong `QTRANSIT_JWT_SECRET` / `QTRANSIT_OTP_SECRET`.

### 2. Install Backend Dependencies, Migrate & Seed Database

```powershell
pip install -r requirements.txt

# Apply all Alembic database migrations (0001 -> 0008)
python -m alembic upgrade head

# Populate sample Hyderabad network, fleet, drivers, demand & initial schedules
python scripts/seed_db.py
```

### 3. Build Frontend & Start Platform

```powershell
cd frontend
npm install
npm run build
cd ..

# Start FastAPI + Uvicorn (serves REST API, Swagger UI, WebSockets & built React SPA)
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

For hot-reload frontend development, run `cd frontend; npm run dev` (`http://localhost:5173`, proxied to FastAPI on `127.0.0.1:8000`).

Or run the entire stack with PostgreSQL via Docker Compose:

```powershell
docker compose up --build
```

---

## API Documentation

Once the backend is running, interactive API documentation is available at:

- **Swagger UI:** `http://127.0.0.1:8000/docs`
- **ReDoc:** `http://127.0.0.1:8000/redoc`
- **OpenAPI Schema:** `http://127.0.0.1:8000/openapi.json`
- **Module Reference:** See [docs/API_DOCUMENTATION.md](docs/API_DOCUMENTATION.md).

---

## Development / Demo Mode Sample Accounts

Only enabled when `QTRANSIT_ENV=development` (passwords configurable via `QTRANSIT_DEMO_*_PASSWORD` env vars; test OTP previews are suppressed automatically in production):

| Portal Role | Identifier / Username | Auth Mode |
| :--- | :--- | :--- |
| **Sample Bus Driver** | Mobile `+919876543210` (Carlos Rivera) | Mobile + Dev OTP |
| **Sample Passenger** | Mobile `+919876500105` (Aisha Khan) | Mobile + Dev OTP |
| **Sample Transport Admin** | `admin` / `dispatcher` / `analyst` | Dev Password / Dev OTP |

---

## Automated Testing

```powershell
# Backend, ML, OR-Tools CP-SAT, Qiskit QAOA, Alembic & WebSocket suite (31 tests)
python -m pytest -v

# Frontend Vitest suite & TypeScript production build
cd frontend
npm test
npm run build
```
