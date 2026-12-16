# QTransit REST & WebSocket API Documentation

QTransit exposes a modular FastAPI REST API across **19 domain modules** (`backend/routers/`) plus real-time WebSocket telemetry (`/ws/simulation`).

- **Interactive Swagger UI:** `http://127.0.0.1:8000/docs`
- **ReDoc Reference:** `http://127.0.0.1:8000/redoc`
- **OpenAPI JSON Schema:** `http://127.0.0.1:8000/openapi.json`

## Authentication & RBAC

Protected endpoints require a Bearer JWT token issued by `/api/auth/login` or role-specific OTP endpoints:

```http
Authorization: Bearer <jwt_token>
```

| Role | Access Scope |
| :--- | :--- |
| `admin` | Full control: system settings, driver approvals, buses, routes, stops, optimization, rescheduling, quantum lab, analytics |
| `dispatcher` | Fleet operations, bus/route/stop CRUD, schedule publishing, rolling-horizon rescheduling, live simulation control, incident injection |
| `analyst` | Read analytics/fleet data, train/run XGBoost forecasting, run OR-Tools CP-SAT & Qiskit QAOA experiments |
| `driver` | Own profile, assigned bus/route, own timetable trips (`Start Trip`, `End Trip`), report delay/breakdown/emergency, driver notifications |
| `passenger` | Search buses/routes, view stops & upcoming buses, live map navigation, favourites, journeys, passenger notifications |
| `viewer` | Read-only operations visibility |

## Domain Modules (`backend/routers/`)

| Module | Prefix | Key Endpoints |
| :--- | :--- | :--- |
| `auth` | `/api/auth` | `POST /login`, `POST /register`, `GET /me`, `POST /otp/request`, `POST /otp/verify`, `/driver/otp/*`, `/passenger/otp/*` |
| `drivers` | `/api/drivers`, `/api/driver` | `POST /register`, `GET /`, `PATCH /{id}`, `GET /driver/dashboard`, `POST /driver/trips/{id}/start`, `POST /driver/report-breakdown` |
| `passengers` | `/api/passengers`, `/api/passenger` | `POST /register`, `GET /`, `GET /passenger/dashboard`, `GET /passenger/search`, `POST /passenger/favourites/{route_id}` |
| `admin` | `/api/admin` | `GET /overview`, `GET /drivers`, `POST /drivers/{id}/decision`, `GET /settings`, `GET /api/database/schema`, `GET /api/audit-logs` |
| `buses` | `/api/buses` | `GET /`, `POST /`, `PATCH /{id}`, `DELETE /{id}`, `POST /{id}/assign-driver`, `POST /{id}/assign-route`, `POST /{id}/maintenance` |
| `routes` | `/api/routes`, `/api/navigation` | `GET /`, `POST /`, `PATCH /{id}`, `POST /{id}/assign-buses`, `GET /{id}/performance`, `GET /api/navigation/routes` |
| `stops` | `/api/stops` | `GET /`, `POST /`, `PATCH /{id}`, `DELETE /{id}` |
| `schedules` | `/api/schedules` | `POST /generate`, `POST /runs/{run_id}/publish`, `GET /`, `PATCH /{trip_id}`, `GET /api/export/schedules.csv` |
| `trips` | `/api/trips` | `GET /`, `GET /{trip_id}`, `PATCH /{trip_id}` |
| `demand` | `/api/demand` | `GET /metrics`, `POST /train`, `POST /load`, `POST /predict` (also `/api/ml/*`) |
| `allocation` | `/api/allocation` | `POST /optimize`, `GET /runs` (also `/api/optimize/allocate-buses`) |
| `optimization` | `/api/optimization` | `POST /run`, `GET /runs`, `POST /{run_id}/apply` (also `/api/optimize/*`) |
| `rescheduling` | `/api/rescheduling` | `POST /trigger`, `GET /history` |
| `occupancy` | `/api/occupancy` | `POST /estimate`, `GET /analytics`, `GET /records` (also `/api/crowd/estimate`, `/api/admin/analytics/crowd`) |
| `fuel` | `/api/fuel` | `GET /logs`, `POST /logs`, `GET /analytics`, `POST /prices` (also `/api/fuel-logs`, `/api/admin/analytics/fuel-cost`) |
| `maintenance` | `/api/maintenance` | `GET /`, `POST /`, `PATCH /{record_id}` |
| `notifications` | `/api/notifications` | `GET /`, `POST /read-all`, `POST /{notif_id}/read` |
| `simulation` | `/api/simulation` | `GET /state`, `POST /control` (`play`, `pause`, `resume`, `step`, `reset`, `set_speed`, `set_environment`), `POST /incidents` |
| `quantum` | `/api/quantum` | `POST /lab`, `GET /experiments` |

## WebSocket Stream

- `WS /ws/simulation`: Broadcasts `{"type": "simulation_tick", "data": <snapshot>}` on simulation start, continuous ticks, incident injection, and driver trip updates.
