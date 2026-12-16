"""Comprehensive automated test suite for QTransit v2 (XGBoost, OR-Tools CP-SAT, Qiskit QAOA, OTP, RBAC, WebSockets)."""

import os
from pathlib import Path
import tempfile

import pytest
from fastapi.testclient import TestClient

_TMP_DIR = tempfile.mkdtemp(prefix="qtransit_v2_test_")
os.environ["QTRANSIT_DATABASE_URL"] = f"sqlite:///{Path(_TMP_DIR) / 'test_qtransit.db'}"

from backend.config import settings  # noqa: E402
settings.MODEL_ARTIFACT_PATH = str(Path(_TMP_DIR) / "test_xgb_state.json")

from backend.main import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _login(client: TestClient, username: str, password: str) -> str:
    resp = client.post("/api/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def test_health_and_seeded_entities(client: TestClient):
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["stops"] == 14
    assert data["routes"] == 6
    assert data["buses"] == 18
    assert data["drivers"] == 21
    assert data["optimization_runs"] >= 1


def test_otp_flow_and_rate_limiting(client: TestClient):
    # Request OTP and verify login
    r1 = client.post("/api/auth/otp/request", json={"identifier": "dispatcher", "purpose": "login"})
    assert r1.status_code == 200
    otp_code = r1.json()["demo_otp_preview"]
    assert len(otp_code) == 6

    # Wrong OTP fails
    bad = client.post("/api/auth/otp/verify", json={"identifier": "dispatcher", "otp_code": "000000", "purpose": "login"})
    assert bad.status_code == 401

    # Valid OTP issues JWT
    ok = client.post("/api/auth/otp/verify", json={"identifier": "dispatcher", "otp_code": otp_code, "purpose": "login"})
    assert ok.status_code == 200
    assert ok.json()["user"]["role"] == "dispatcher"

    # Rate limit check (5/minute on /api/auth/otp/request): trigger remaining requests until 429
    statuses = []
    for _ in range(6):
        r = client.post("/api/auth/otp/request", json={"identifier": "viewer", "purpose": "login"})
        statuses.append(r.status_code)
    assert 429 in statuses, f"Expected 429 rate limit, got {statuses}"


def test_rbac_across_roles(client: TestClient):
    admin_tok = _login(client, "admin", "Admin@123")
    disp_tok = _login(client, "dispatcher", "Dispatch@123")
    analyst_tok = _login(client, "analyst", "Analyst@123")
    driver_tok = _login(client, "driver1", "Driver@123")
    viewer_tok = _login(client, "viewer", "Viewer@123")

    assert client.get("/api/buses", headers=_auth(viewer_tok)).status_code == 200
    assert client.post("/api/ml/train", headers=_auth(viewer_tok)).status_code == 403
    assert client.post("/api/optimize/run", json={"algorithm": "classical_cpsat_ortools"}, headers=_auth(viewer_tok)).status_code == 403
    assert client.get("/api/users", headers=_auth(viewer_tok)).status_code == 403

    assert client.post("/api/ml/train", headers=_auth(analyst_tok)).status_code == 200
    assert client.post("/api/optimize/1/apply", headers=_auth(analyst_tok)).status_code == 403

    assert client.post("/api/optimize/1/apply", headers=_auth(disp_tok)).status_code == 200
    assert client.get("/api/users", headers=_auth(disp_tok)).status_code == 403

    assert client.get("/api/driver/dashboard", headers=_auth(driver_tok)).status_code == 200
    assert client.get("/api/drivers", headers=_auth(driver_tok)).status_code == 403
    assert client.get("/api/users", headers=_auth(admin_tok)).status_code == 200

    # Self-register prevents admin role escalation
    reg = client.post(
        "/api/auth/register",
        json={
            "username": "commuter_new",
            "email": "commuter_new@qtransit.city",
            "full_name": "Commuter New",
            "password": "Password@123",
            "role": "admin",
        },
    )
    assert reg.status_code == 201
    assert reg.json()["user"]["role"] == "viewer"


def test_xgboost_demand_forecasting(client: TestClient):
    tok = _login(client, "analyst", "Analyst@123")
    train_resp = client.post("/api/ml/train", headers=_auth(tok))
    assert train_resp.status_code == 200
    metrics = train_resp.json()
    assert "XGBoost" in metrics["model_type"]
    assert metrics["r2_score"] > 0.80
    assert len(metrics["feature_importances"]) > 0

    base_fc = client.post(
        "/api/ml/predict",
        json={"day_of_week": 1, "weather_factor": 1.0, "event_factor": 1.0},
        headers=_auth(tok),
    )
    assert base_fc.status_code == 200
    surge_fc = client.post(
        "/api/ml/predict",
        json={"day_of_week": 1, "weather_factor": 1.6, "event_factor": 1.9},
        headers=_auth(tok),
    )
    assert surge_fc.status_code == 200
    assert surge_fc.json()["total_predicted_daily_passengers"] > base_fc.json()["total_predicted_daily_passengers"]


@pytest.mark.parametrize(
    "algorithm",
    [
        "classical_cpsat_ortools",
        "quantum_qaoa_qiskit",
        "hybrid_quantum_classical",
    ],
)
def test_ortools_cpsat_and_qiskit_qaoa(client: TestClient, algorithm: str):
    tok = _login(client, "dispatcher", "Dispatch@123")
    resp = client.post(
        "/api/optimize/run",
        json={
            "algorithm": algorithm,
            "max_active_buses": 15,
            "qaoa_reps": 1,
            "qaoa_maxiter": 20,
            "apply_immediately": True,
        },
        headers=_auth(tok),
    )
    assert resp.status_code == 200, resp.text
    run = resp.json()
    assert run["algorithm"] == algorithm
    assert run["total_cost"] > 0
    assert run["qubo_variables_count"] > 0
    assert len(run["route_allocations"]) == 6
    if algorithm in ("quantum_qaoa_qiskit", "hybrid_quantum_classical"):
        qexp = run["quantum_experiment"]
        assert qexp is not None
        assert "Qiskit" in qexp["framework"]
        assert qexp["num_qubits"] >= 5
        assert "classical_exact_energy" in qexp

    sched = client.get(f"/api/schedules?run_id={run['id']}", headers=_auth(tok))
    assert sched.status_code == 200
    assert len(sched.json()["trips"]) > 20


def test_drivers_fuel_maintenance_and_passengers(client: TestClient):
    disp_tok = _login(client, "dispatcher", "Dispatch@123")

    # Drivers
    d_resp = client.get("/api/drivers", headers=_auth(disp_tok))
    assert d_resp.status_code == 200
    assert len(d_resp.json()) == 21

    # Fuel logs
    f_resp = client.get("/api/fuel-logs", headers=_auth(disp_tok))
    assert f_resp.status_code == 200
    assert len(f_resp.json()) >= 10

    # Passengers
    p_resp = client.get("/api/passengers", headers=_auth(disp_tok))
    assert p_resp.status_code == 200
    assert len(p_resp.json()) >= 4

    # Maintenance create + resolve
    buses = client.get("/api/buses", headers=_auth(disp_tok)).json()
    m_create = client.post(
        "/api/maintenance",
        json={
            "bus_id": buses[0]["id"],
            "issue_type": "brake_pad_check",
            "severity": "medium",
            "description": "Routine brake caliper check",
            "cost": 140.0,
        },
        headers=_auth(disp_tok),
    )
    assert m_create.status_code == 201
    mid = m_create.json()["id"]
    m_res = client.patch(f"/api/maintenance/{mid}", json={"status": "resolved"}, headers=_auth(disp_tok))
    assert m_res.status_code == 200
    assert m_res.json()["status"] == "resolved"


def test_live_simulation_incidents_and_websocket(client: TestClient):
    disp_tok = _login(client, "dispatcher", "Dispatch@123")
    r0 = client.post("/api/simulation/control", json={"action": "reset"}, headers=_auth(disp_tok))
    assert r0.status_code == 200

    for _ in range(6):
        step = client.post("/api/simulation/control", json={"action": "step", "step_minutes": 5}, headers=_auth(disp_tok))
        assert step.status_code == 200

    snap = step.json()
    assert snap["clock"]["tick_count"] == 6
    assert snap["kpis"]["total_operating_cost"] > 0

    with client.websocket_connect("/ws/simulation") as ws:
        msg = ws.receive_json()
        assert msg["type"] == "simulation_tick"
        assert len(msg["data"]["stops"]) == 14
        assert len(msg["data"]["buses"]) == 18


def test_role_isolation_driver_and_passenger_dashboards(client: TestClient):
    pass_tok = _login(client, "passenger1", "Passenger@123")
    drv_tok = _login(client, "driver1", "Driver@123")

    # Passenger can access passenger dashboard, blocked from driver & admin routes
    assert client.get("/api/passenger/dashboard", headers=_auth(pass_tok)).status_code == 200
    assert client.get("/api/driver/dashboard", headers=_auth(pass_tok)).status_code == 403
    assert client.get("/api/drivers", headers=_auth(pass_tok)).status_code == 403
    assert client.get("/api/admin/drivers", headers=_auth(pass_tok)).status_code == 403
    assert client.get("/api/buses", headers=_auth(pass_tok)).status_code == 403
    assert client.get("/api/fuel-logs", headers=_auth(pass_tok)).status_code == 403
    assert client.get("/api/simulation/state", headers=_auth(pass_tok)).status_code == 403
    assert client.get("/api/users", headers=_auth(pass_tok)).status_code == 403

    # Driver can access driver dashboard & report maintenance, blocked from admin & passenger endpoints
    drv_dash = client.get("/api/driver/dashboard", headers=_auth(drv_tok))
    assert drv_dash.status_code == 200
    assert drv_dash.json()["driver"]["employee_code"] == "DRV-101"
    assert client.get("/api/admin/drivers", headers=_auth(drv_tok)).status_code == 403
    assert client.get("/api/users", headers=_auth(drv_tok)).status_code == 403
    assert client.get("/api/drivers", headers=_auth(drv_tok)).status_code == 403
    assert client.get("/api/simulation/state", headers=_auth(drv_tok)).status_code == 403
    assert client.get("/api/passenger/dashboard", headers=_auth(drv_tok)).status_code == 403


def test_driver_registration_approval_and_mobile_otp_login(client: TestClient):
    mobile = "+919876598765"

    # 1. Request & verify mobile OTP for registration
    otp_req = client.post(
        "/api/auth/driver/register/otp-request",
        json={"mobile_number": mobile, "purpose": "driver_register"},
    )
    assert otp_req.status_code == 200, otp_req.text
    otp_code = otp_req.json()["dev_otp_preview"]

    otp_ver = client.post(
        "/api/auth/driver/register/otp-verify",
        json={"mobile_number": mobile, "otp_code": otp_code, "purpose": "driver_register"},
    )
    assert otp_ver.status_code == 200, otp_ver.text
    ver_token = otp_ver.json()["mobile_verification_token"]

    reg_payload = {
        "full_name": "Vikram Singh",
        "date_of_birth": "1990-04-12",
        "gender": "Male",
        "mobile_number": mobile,
        "email": "vikram.singh@qtransit.city",
        "residential_address": "18 Depot Road, MetroCity",
        "aadhaar_number": "123456789012",
        "license_number": "DL-01-202600999",
        "license_issuing_authority": "MetroCity RTO",
        "license_expiry_date": "2032-05-01",
        "commercial_transport_authorized": True,
        "employee_code": "DRV-555",
        "assigned_bus_number": "QT-115",
        "bus_registration_number": "DL-01-QT-1115",
        "bus_type": "CNG",
        "assigned_route_code": "R2",
        "depot_division": "Southside Depot",
        "employment_status": "full_time",
        "emergency_contact": "+919811223344",
        "mobile_verification_token": ver_token,
    }

    # 2. Submit registration -> pending_approval + masked Aadhaar + simulated disclosure
    reg_res = client.post("/api/drivers/register", json=reg_payload)
    assert reg_res.status_code == 201, reg_res.text
    reg_data = reg_res.json()
    assert reg_data["approval_status"] == "pending_approval"
    assert reg_data["aadhaar_masked"] == "XXXX-XXXX-9012"
    assert "123456789012" not in reg_res.text
    assert reg_data["identity_verification"]["is_official"] is False
    assert reg_data["licence_verification"]["is_official"] is False
    new_driver_id = reg_data["driver_id"]

    # 3. Duplicate prevention (409)
    dup_res = client.post("/api/drivers/register", json=reg_payload)
    assert dup_res.status_code == 409

    # 4. Pending driver cannot log in yet
    pending_login = client.post(
        "/api/auth/driver/otp/request",
        json={"mobile_number": mobile, "purpose": "driver_login"},
    )
    assert pending_login.status_code == 403

    # 5. Admin approves registration
    admin_tok = _login(client, "admin", "Admin@123")
    pending_list = client.get("/api/admin/drivers?approval_status=pending_approval", headers=_auth(admin_tok))
    assert pending_list.status_code == 200
    assert any(d["id"] == new_driver_id for d in pending_list.json())

    approve_res = client.post(
        f"/api/admin/drivers/{new_driver_id}/decision",
        json={"decision": "approve"},
        headers=_auth(admin_tok),
    )
    assert approve_res.status_code == 200
    assert approve_res.json()["approval_status"] == "approved"

    # 6. Approved existing driver logs in with mobile + OTP ONLY and reaches driver dashboard
    drv_otp_req = client.post(
        "/api/auth/driver/otp/request",
        json={"mobile_number": mobile, "purpose": "driver_login"},
    )
    assert drv_otp_req.status_code == 200, drv_otp_req.text
    login_otp = drv_otp_req.json()["dev_otp_preview"]

    drv_login = client.post(
        "/api/auth/driver/otp/verify",
        json={"mobile_number": mobile, "otp_code": login_otp, "purpose": "driver_login"},
    )
    assert drv_login.status_code == 200, drv_login.text
    drv_jwt = drv_login.json()["access_token"]
    assert drv_login.json()["user"]["role"] == "driver"

    dash = client.get("/api/driver/dashboard", headers=_auth(drv_jwt))
    assert dash.status_code == 200
    assert dash.json()["driver"]["employee_code"] == "DRV-555"
    assert dash.json()["driver"]["aadhaar_masked"] == "XXXX-XXXX-9012"


def test_driver_trip_controls_passenger_visibility_and_breakdown_reschedule(client: TestClient):
    drv_tok = _login(client, "driver1", "Driver@123")
    pass_tok = _login(client, "passenger1", "Passenger@123")
    admin_tok = _login(client, "admin", "Admin@123")

    dash = client.get("/api/driver/dashboard", headers=_auth(drv_tok)).json()
    assert len(dash["trips"]) >= 1
    assert len(dash["route_stops"]) >= 2
    assert "estimated_arrival_time" in dash["route_stops"][0]
    first_trip = dash["trips"][0]

    # 1. Start Trip -> visible immediately in Passenger Dashboard
    start_res = client.post(f"/api/driver/trips/{first_trip['id']}/start", headers=_auth(drv_tok))
    assert start_res.status_code == 200
    assert start_res.json()["status"] == "in_progress"

    pass_dash = client.get("/api/passenger/dashboard", headers=_auth(pass_tok)).json()
    assert any(t["id"] == first_trip["id"] for t in pass_dash["active_trips"])

    # 2. Cross-driver authorization: DRV-555 cannot start/end DRV-101's trip
    other_otp_req = client.post(
        "/api/auth/driver/otp/request",
        json={"mobile_number": "+919876598765", "purpose": "driver_login"},
    ).json()
    other_tok = client.post(
        "/api/auth/driver/otp/verify",
        json={"mobile_number": "+919876598765", "otp_code": other_otp_req["dev_otp_preview"], "purpose": "driver_login"},
    ).json()["access_token"]
    assert client.post(f"/api/driver/trips/{first_trip['id']}/end", headers=_auth(other_tok)).status_code == 403

    # 3. End Trip
    end_res = client.post(f"/api/driver/trips/{first_trip['id']}/end", headers=_auth(drv_tok))
    assert end_res.status_code == 200
    assert end_res.json()["status"] == "completed"

    # 4. Report Delay
    delay_res = client.post(
        "/api/driver/report-delay",
        json={"delay_minutes": 15, "reason": "Signal outage at Central", "report_type": "traffic_delay"},
        headers=_auth(drv_tok),
    )
    assert delay_res.status_code == 200

    # 5. Report Emergency
    emerg_res = client.post(
        "/api/driver/report-emergency",
        json={"emergency_type": "medical_or_safety", "description": "Medical aid requested at next stop"},
        headers=_auth(drv_tok),
    )
    assert emerg_res.status_code == 200

    # 6. Report Breakdown -> triggers dynamic rescheduling + admin alert
    brk_res = client.post(
        "/api/driver/report-breakdown",
        json={"issue_type": "inverter_fault", "description": "Main traction inverter fault"},
        headers=_auth(drv_tok),
    )
    assert brk_res.status_code == 200, brk_res.text
    assert brk_res.json()["dynamic_reschedule_run_id"] >= 2

    alerts = client.get("/api/admin/notifications", headers=_auth(admin_tok)).json()
    assert any("Breakdown" in a["title"] for a in alerts)
    assert any("EMERGENCY" in a["title"] for a in alerts)


def test_passenger_registration_without_aadhaar_and_mobile_otp_login(client: TestClient):
    mobile = "+919876540001"

    # 1. Request & verify mobile OTP for new passenger registration
    otp_req = client.post(
        "/api/auth/passenger/register/otp-request",
        json={"mobile_number": mobile, "purpose": "passenger_register"},
    )
    assert otp_req.status_code == 200, otp_req.text
    otp_code = otp_req.json()["dev_otp_preview"]

    otp_ver = client.post(
        "/api/auth/passenger/register/otp-verify",
        json={"mobile_number": mobile, "otp_code": otp_code, "purpose": "passenger_register"},
    )
    assert otp_ver.status_code == 200, otp_ver.text
    ver_token = otp_ver.json()["mobile_verification_token"]

    # 2. Register passenger WITHOUT Aadhaar (optional_id_type="none")
    reg_payload = {
        "full_name": "Maya Verma",
        "date_of_birth": "1997-05-10",
        "mobile_number": mobile,
        "optional_id_type": "none",
        "pass_type": "commuter",
        "mobile_verification_token": ver_token,
    }
    reg_res = client.post("/api/passengers/register", json=reg_payload)
    assert reg_res.status_code == 201, reg_res.text
    assert reg_res.json()["user"]["role"] == "passenger"
    pax_tok = reg_res.json()["access_token"]

    # Immediately access passenger dashboard
    pax_dash = client.get("/api/passenger/dashboard", headers=_auth(pax_tok))
    assert pax_dash.status_code == 200
    assert pax_dash.json()["profile"]["full_name"] == "Maya Verma"

    # Duplicate mobile registration rejected (409)
    assert client.post("/api/passengers/register", json=reg_payload).status_code == 409

    # 3. Existing passenger login using ONLY registered mobile number + OTP
    login_req = client.post(
        "/api/auth/passenger/otp/request",
        json={"mobile_number": mobile, "purpose": "passenger_login"},
    )
    assert login_req.status_code == 200, login_req.text
    login_otp = login_req.json()["dev_otp_preview"]

    login_ver = client.post(
        "/api/auth/passenger/otp/verify",
        json={"mobile_number": mobile, "otp_code": login_otp, "purpose": "passenger_login"},
    )
    assert login_ver.status_code == 200, login_ver.text
    assert login_ver.json()["user"]["role"] == "passenger"
    assert client.get("/api/passenger/dashboard", headers=_auth(login_ver.json()["access_token"])).status_code == 200


def test_passenger_dashboard_search_favourites_upcoming_and_readonly_rbac(client: TestClient):
    pass_tok = _login(client, "passenger1", "Passenger@123")
    dash = client.get("/api/passenger/dashboard", headers=_auth(pass_tok))
    assert dash.status_code == 200
    d = dash.json()
    assert len(d["stops"]) == 14
    assert len(d["routes"]) == 6
    assert len(d["previous_journeys"]) >= 2
    assert len(d["favourite_routes"]) >= 1
    assert len(d["service_alerts"]) >= 1

    # 1. Search by an active bus number
    target_bus = d["active_buses"][0]["bus_number"]
    s_bus = client.get("/api/passenger/search", params={"bus_number": target_bus}, headers=_auth(pass_tok))
    assert s_bus.status_code == 200
    matches = s_bus.json()["matches"]
    assert len(matches) >= 1
    assert matches[0]["bus_number"] == target_bus
    for field in (
        "route_name", "departure_time", "arrival_estimate", "available_capacity",
        "current_occupancy", "number_of_stops", "estimated_journey_duration_min", "service_status",
    ):
        assert field in matches[0]

    # 2. Search by source -> destination
    s01 = next(s for s in d["stops"] if s["code"] == "S01")
    s02 = next(s for s in d["stops"] if s["code"] == "S02")
    s_od = client.get(
        "/api/passenger/search",
        params={"from_stop_id": s01["id"], "to_stop_id": s02["id"], "travel_date": "2026-12-08", "preferred_time": "08:00"},
        headers=_auth(pass_tok),
    )
    assert s_od.status_code == 200
    assert len(s_od.json()["matches"]) >= 1
    assert "alternative_buses" in s_od.json()

    # Recent searches persisted
    dash_after = client.get("/api/passenger/dashboard", headers=_auth(pass_tok)).json()
    assert any(rs["bus_number"] == target_bus for rs in dash_after["recent_searches"])

    # 3. Upcoming buses at selected stop
    up_res = client.get(f"/api/passenger/stops/{s01['id']}/upcoming", headers=_auth(pass_tok))
    assert up_res.status_code == 200
    assert len(up_res.json()["upcoming_buses"]) >= 1

    # 4. Save and remove favourite route
    r2 = next(r for r in d["routes"] if r["code"] == "R2")
    assert client.post(f"/api/passenger/favourites/{r2['id']}", headers=_auth(pass_tok)).status_code == 201
    assert client.delete(f"/api/passenger/favourites/{r2['id']}", headers=_auth(pass_tok)).status_code == 200

    # 5. Passengers cannot modify schedules, buses, routes, or drivers
    assert client.patch("/api/schedules/1", json={"status": "cancelled"}, headers=_auth(pass_tok)).status_code == 403
    assert client.patch("/api/routes/1", json={"is_active": False}, headers=_auth(pass_tok)).status_code == 403
    assert client.patch("/api/drivers/1", json={"status": "off_duty"}, headers=_auth(pass_tok)).status_code == 403
    assert client.post("/api/buses", json={"fleet_number": "QT-HACK", "model": "X"}, headers=_auth(pass_tok)).status_code == 403


def test_admin_overview_analytics_reports_and_settings(client: TestClient):
    admin_tok = _login(client, "admin", "Admin@123")
    pass_tok = _login(client, "passenger1", "Passenger@123")

    # Overview exposes all 15 live KPIs from DB + ML + simulation
    ov = client.get("/api/admin/overview", headers=_auth(admin_tok))
    assert ov.status_code == 200
    kpis = ov.json()["kpis"]
    for key in (
        "total_buses", "active_buses", "inactive_buses", "buses_under_maintenance",
        "total_routes", "active_routes", "total_bus_stops", "registered_drivers",
        "pending_driver_registrations", "estimated_daily_passengers",
        "average_passenger_occupancy_pct", "total_trips_completed", "delayed_buses",
        "total_fuel_kwh", "total_fuel_liters", "estimated_operating_cost",
    ):
        assert key in kpis

    # Fuel & Cost Analytics
    fc = client.get("/api/admin/analytics/fuel-cost", headers=_auth(admin_tok))
    assert fc.status_code == 200
    assert len(fc.json()["by_fuel_type"]) >= 1

    # Crowd Estimation
    cr = client.get("/api/admin/analytics/crowd", headers=_auth(admin_tok))
    assert cr.status_code == 200
    assert len(cr.json()["routes"]) == 6
    assert len(cr.json()["stops"]) == 14

    # Performance Report JSON export & System Settings
    rep = client.get("/api/export/performance-report.json", headers=_auth(admin_tok))
    assert rep.status_code == 200
    assert "recent_optimization_runs" in rep.json()

    sett = client.get("/api/admin/settings", headers=_auth(admin_tok))
    assert sett.status_code == 200
    assert sett.json()["database_dialect"] in ("sqlite", "postgresql")

    # Passengers cannot access admin overview or settings
    assert client.get("/api/admin/overview", headers=_auth(pass_tok)).status_code == 403
    assert client.get("/api/admin/settings", headers=_auth(pass_tok)).status_code == 403


def test_bus_management_all_actions_and_statuses(client: TestClient):
    admin_tok = _login(client, "admin", "Admin@123")
    routes = client.get("/api/routes", headers=_auth(admin_tok)).json()
    drivers = client.get("/api/drivers", headers=_auth(admin_tok)).json()
    route_id = routes[0]["id"]
    driver_id = drivers[-1]["id"]

    # 1. Add bus
    add_res = client.post(
        "/api/buses",
        json={
            "fleet_number": "QT-990",
            "model": "BYD K9M Test EV",
            "fuel_type": "Electric",
            "capacity": 72,
            "energy_pct": 96.0,
            "cost_per_km": 0.78,
            "fixed_daily_cost": 130.0,
            "co2_g_per_km": 0.0,
            "status": "available",
        },
        headers=_auth(admin_tok),
    )
    assert add_res.status_code == 201, add_res.text
    bus = add_res.json()
    bus_id = bus["id"]
    assert bus["status"] == "available"

    # 2. Edit bus
    edit_res = client.patch(
        f"/api/buses/{bus_id}",
        json={"model": "BYD K9M Test EV Pro", "capacity": 80, "energy_pct": 91.0},
        headers=_auth(admin_tok),
    )
    assert edit_res.status_code == 200
    assert edit_res.json()["model"] == "BYD K9M Test EV Pro"
    assert edit_res.json()["capacity"] == 80

    # 3. Assign route & 4. Assign driver
    ar_res = client.post(f"/api/buses/{bus_id}/assign-route", json={"route_id": route_id}, headers=_auth(admin_tok))
    assert ar_res.status_code == 200
    assert ar_res.json()["assigned_route_id"] == route_id

    ad_res = client.post(f"/api/buses/{bus_id}/assign-driver", json={"driver_id": driver_id}, headers=_auth(admin_tok))
    assert ad_res.status_code == 200
    assert ad_res.json()["assigned_driver_id"] == driver_id

    # 5. Verify all 6 bus statuses can be transitioned via update availability
    for st in ("active", "on_trip", "available", "inactive", "breakdown", "under_maintenance"):
        st_res = client.patch(f"/api/buses/{bus_id}", json={"status": st}, headers=_auth(admin_tok))
        assert st_res.status_code == 200, st_res.text
        assert st_res.json()["status"] == st

    # 6. Mark bus under maintenance explicitly (creates MaintenanceRecord + sets under_maintenance)
    maint_res = client.post(
        f"/api/buses/{bus_id}/maintenance",
        json={
            "issue_type": "hv_inverter_check",
            "severity": "medium",
            "description": "Routine HV inverter thermal inspection",
            "cost": 180.0,
        },
        headers=_auth(admin_tok),
    )
    assert maint_res.status_code == 200, maint_res.text
    assert maint_res.json()["status"] == "under_maintenance"

    # 7. View bus performance & 8. View bus history
    perf_res = client.get(f"/api/buses/{bus_id}/performance", headers=_auth(admin_tok))
    assert perf_res.status_code == 200
    assert perf_res.json()["fleet_number"] == "QT-990"
    assert perf_res.json()["maintenance_open_count"] >= 1

    hist_res = client.get(f"/api/buses/{bus_id}/history", headers=_auth(admin_tok))
    assert hist_res.status_code == 200
    assert len(hist_res.json()["maintenance_records"]) >= 1
    assert len(hist_res.json()["audit_logs"]) >= 1

    # 9. Delete bus safeguards: blocked when active or on_trip (409 Conflict), allowed when inactive
    client.patch(f"/api/buses/{bus_id}", json={"status": "on_trip"}, headers=_auth(admin_tok))
    blocked_del = client.delete(f"/api/buses/{bus_id}", headers=_auth(admin_tok))
    assert blocked_del.status_code == 409

    client.patch(f"/api/buses/{bus_id}", json={"status": "inactive"}, headers=_auth(admin_tok))
    ok_del = client.delete(f"/api/buses/{bus_id}", headers=_auth(admin_tok))
    assert ok_del.status_code == 200
    assert ok_del.json()["deleted"] is True


def test_route_and_stop_management(client: TestClient):
    admin_tok = _login(client, "admin", "Admin@123")

    # 1. Enriched routes & stops schemas
    routes = client.get("/api/routes", headers=_auth(admin_tok)).json()
    assert len(routes) >= 6
    r0 = routes[0]
    for field in (
        "id", "code", "name", "source", "destination", "intermediate_stops",
        "distance_km", "estimated_travel_time_min", "buses_assigned_count", "route_status",
    ):
        assert field in r0

    stops = client.get("/api/stops", headers=_auth(admin_tok)).json()
    assert len(stops) >= 14
    s0 = stops[0]
    for field in (
        "id", "code", "name", "lat", "lon", "passenger_demand",
        "estimated_waiting_time_min", "nearby_routes",
    ):
        assert field in s0

    # 2. Add stops & edit stop
    st1 = client.post(
        "/api/stops",
        json={"code": "S91", "name": "North Terminal", "lat": 28.6901, "lon": 77.2110, "zone": "North", "hub_type": "hub"},
        headers=_auth(admin_tok),
    )
    st2 = client.post(
        "/api/stops",
        json={"code": "S92", "name": "Midway Plaza", "lat": 28.6650, "lon": 77.2180, "zone": "Central", "hub_type": "major"},
        headers=_auth(admin_tok),
    )
    st3 = client.post(
        "/api/stops",
        json={"code": "S93", "name": "South Gate", "lat": 28.6400, "lon": 77.2240, "zone": "South", "hub_type": "standard"},
        headers=_auth(admin_tok),
    )
    assert st1.status_code == 201 and st2.status_code == 201 and st3.status_code == 201
    s1_id, s2_id, s3_id = st1.json()["id"], st2.json()["id"], st3.json()["id"]

    ed_stop = client.patch(
        f"/api/stops/{s2_id}",
        json={"name": "Midway Tech Plaza", "lat": 28.6660, "lon": 77.2190},
        headers=_auth(admin_tok),
    )
    assert ed_stop.status_code == 200
    assert ed_stop.json()["name"] == "Midway Tech Plaza"

    # 3. Create route with auto distance + Edit route
    rt_create = client.post(
        "/api/routes",
        json={
            "code": "R99",
            "name": "North-South Express",
            "color": "#a855f7",
            "base_cycle_min": 44,
            "stop_sequence_json": [s1_id, s2_id, s3_id],
        },
        headers=_auth(admin_tok),
    )
    assert rt_create.status_code == 201, rt_create.text
    rc = rt_create.json()
    rid = rc["id"]
    assert rc["source"]["code"] == "S91"
    assert rc["destination"]["code"] == "S93"
    assert [x["code"] for x in rc["intermediate_stops"]] == ["S92"]
    assert rc["distance_km"] > 1.0
    assert rc["estimated_travel_time_min"] == 22

    rt_edit = client.patch(
        f"/api/routes/{rid}",
        json={"name": "North-South Super Express", "peak_headway_min": 8},
        headers=_auth(admin_tok),
    )
    assert rt_edit.status_code == 200
    assert rt_edit.json()["name"] == "North-South Super Express"

    # 4. Assign bus to route + View route performance
    all_buses = client.get("/api/buses", headers=_auth(admin_tok)).json()
    avail_bus = next(b for b in all_buses if b["status"] in ("available", "active"))
    assign_res = client.post(
        f"/api/routes/{rid}/assign-buses",
        json={"bus_ids": [avail_bus["id"]]},
        headers=_auth(admin_tok),
    )
    assert assign_res.status_code == 200
    assert assign_res.json()["buses_assigned_count"] == 1

    perf_res = client.get(f"/api/routes/{rid}/performance", headers=_auth(admin_tok))
    assert perf_res.status_code == 200, perf_res.text
    perf = perf_res.json()
    assert len(perf["segments"]) == 2
    assert len(perf["assigned_buses"]) == 1
    assert "on_time_rate_pct" in perf
    assert "estimated_daily_demand" in perf

    # 5. Remove intermediate stop succeeds, removing last-2 stop returns 409 Conflict
    del_mid = client.delete(f"/api/stops/{s2_id}", headers=_auth(admin_tok))
    assert del_mid.status_code == 200
    del_req = client.delete(f"/api/stops/{s1_id}", headers=_auth(admin_tok))
    assert del_req.status_code == 409


def test_xgboost_stops_slots_save_load_and_synthetic_notice(client: TestClient):
    tok = _login(client, "analyst", "Analyst@123")

    # 1. Train & verify metrics (MAE, RMSE, peak vs non-peak, synthetic disclosure)
    tr = client.post("/api/ml/train", headers=_auth(tok))
    assert tr.status_code == 200, tr.text
    m = tr.json()
    assert m["is_synthetic_data"] is True
    assert "not trained on actual apsr" in m["data_disclaimer"].lower()
    assert m["mae"] >= 0.0 and m["rmse"] >= 0.0
    assert "peak_mae" in m and "non_peak_mae" in m

    # 2. Load saved joblib artifact from disk
    ld = client.post("/api/ml/load", headers=_auth(tok))
    assert ld.status_code == 200, ld.text
    assert ld.json()["loaded_from_artifact"] is True
    assert ld.json()["metrics"]["loaded_from_artifact"] is True

    # 3. Predict across individual stops, time slots, peak vs non-peak, time of year & special event
    stops = client.get("/api/stops", headers=_auth(tok)).json()
    target_stop_id = stops[0]["id"]
    pred = client.post(
        "/api/ml/predict",
        json={
            "stop_id": target_stop_id,
            "day_of_week": 2,
            "month_of_year": 7,
            "special_event": True,
            "weather_factor": 1.0,
            "event_factor": 1.2,
            "temperature_c": 26.0,
            "is_holiday": False,
        },
        headers=_auth(tok),
    )
    assert pred.status_code == 200, pred.text
    data = pred.json()
    assert len(data["stop_predictions"]) >= 5
    assert all(sp["stop_id"] == target_stop_id for sp in data["stop_predictions"])
    assert len(data["time_slot_summary"]) == 5
    pvn = data["peak_vs_nonpeak"]
    assert pvn["peak_hourly_avg"] > pvn["non_peak_hourly_avg"]
    assert data["scenario"]["special_event"] is True
    assert data["scenario"]["month_of_year"] == 7


def test_cpsat_bus_allocation_and_before_after_comparison(client: TestClient):
    admin_tok = _login(client, "admin", "Admin@123")
    all_buses = client.get("/api/buses", headers=_auth(admin_tok)).json()
    excluded_nums = {
        b["fleet_number"]
        for b in all_buses
        if b["status"] in ("under_maintenance", "maintenance", "breakdown", "inactive", "charging")
    }

    res = client.post(
        "/api/optimize/allocate-buses",
        json={"algorithm": "classical_cpsat_ortools", "apply_immediately": True},
        headers=_auth(admin_tok),
    )
    assert res.status_code == 200, res.text
    run = res.json()
    assert run["algorithm"] == "classical_cpsat_ortools"
    assert run["is_applied"] is True
    assert run["pipeline_summary"]["solver"] == "Google OR-Tools CP-SAT"
    assert run["pipeline_summary"]["saved_to_database"] is True

    meta = run["comparison_baseline"]["cpsat_meta"]
    assert meta["min_frequency_enforced"] is True
    assert meta["route_coverage_enforced"] is True
    assert meta["maintenance_and_breakdown_excluded"] is True
    assert meta["driver_hours_available"] > 0

    bva = run["comparison_baseline"]["before_vs_after"]
    for key in (
        "before_buses_deployed", "after_buses_deployed",
        "before_total_cost", "after_total_cost",
        "before_avg_wait_min", "after_avg_wait_min",
        "before_coverage_pct", "after_coverage_pct",
        "before_utilization_pct", "after_utilization_pct",
    ):
        assert key in bva

    assigned_bus_ids = []
    for ra in run["route_allocations"]:
        assert len(ra["assigned_buses"]) >= 1
        for ab in ra["assigned_buses"]:
            assert ab["fleet_number"] not in excluded_nums
            assigned_bus_ids.append(ab["bus_id"])
    # Ensure each physical bus is assigned to at most one route
    assert len(assigned_bus_ids) == len(set(assigned_bus_ids))

    # Confirm persisted in DB runs list
    runs_list = client.get("/api/optimize/runs", headers=_auth(admin_tok)).json()
    assert any(r["id"] == run["id"] for r in runs_list)


def test_intelligent_bus_scheduling_cpsat_save_publish_and_visibility(client: TestClient):
    admin_tok = _login(client, "admin", "Admin@123")
    driver_tok = _login(client, "driver1", "Driver@123")
    pass_tok = _login(client, "passenger1", "Passenger@123")

    routes = client.get("/api/routes", headers=_auth(admin_tok)).json()
    buses = client.get("/api/buses", headers=_auth(admin_tok)).json()
    target_route = routes[0]
    healthy_bus_ids = [b["id"] for b in buses if b["status"] in ("active", "available")][:4]

    # 1. Generate schedule preview (not saved yet)
    prev_res = client.post(
        "/api/schedules/generate",
        json={
            "route_id": target_route["id"],
            "schedule_date": "2026-12-11",
            "start_hour": 7,
            "end_hour": 11,
            "available_bus_ids": healthy_bus_ids,
            "min_turnaround_min": 10,
            "save_schedule": False,
            "publish_schedule": False,
        },
        headers=_auth(admin_tok),
    )
    assert prev_res.status_code == 200, prev_res.text
    prev = prev_res.json()
    assert prev["status"] == "preview"
    assert prev["run_id"] is None
    assert "OR-Tools CP-SAT" in prev["solver"]
    assert len(prev["trips"]) >= 4
    sample = prev["trips"][0]
    for field in (
        "bus_number", "driver_name", "route_code", "departure_time",
        "arrival_time", "trip_duration_min", "predicted_demand", "assigned_capacity",
    ):
        assert field in sample

    # Verify turnaround buffer constraint: no overlapping trips < dep + dur + 10m for the same bus
    by_bus = {}
    for tr in prev["trips"]:
        dh, dm = map(int, tr["departure_time"].split(":"))
        ah, am = map(int, tr["arrival_time"].split(":"))
        dep_m = dh * 60 + dm
        arr_m = ah * 60 + am
        if arr_m < dep_m:
            arr_m += 1440
        by_bus.setdefault(tr["bus_id"], []).append((dep_m, arr_m))
    for intervals in by_bus.values():
        intervals.sort()
        for a, b in zip(intervals, intervals[1:]):
            assert b[0] >= a[1] + 10

    # 2. Save schedule as Draft — unpublished drafts must NOT be accessible to drivers or passengers
    save_res = client.post(
        "/api/schedules/generate",
        json={
            "schedule_date": "2026-12-11",
            "start_hour": 7,
            "end_hour": 12,
            "min_turnaround_min": 8,
            "save_schedule": True,
            "publish_schedule": False,
        },
        headers=_auth(admin_tok),
    )
    assert save_res.status_code == 200, save_res.text
    draft = save_res.json()
    assert draft["status"] == "draft"
    draft_run_id = draft["run_id"]
    assert draft_run_id is not None

    assert client.get(f"/api/schedules?run_id={draft_run_id}", headers=_auth(driver_tok)).status_code == 403
    assert client.get(f"/api/schedules?run_id={draft_run_id}", headers=_auth(pass_tok)).status_code == 403

    # 3. Publish saved draft -> visible to drivers (their trips) and passengers (corridor schedule)
    pub_res = client.post(f"/api/schedules/runs/{draft_run_id}/publish", headers=_auth(admin_tok))
    assert pub_res.status_code == 200
    assert pub_res.json()["is_applied"] is True

    drv_sched = client.get(f"/api/schedules?run_id={draft_run_id}", headers=_auth(driver_tok))
    assert drv_sched.status_code == 200
    pax_sched = client.get(f"/api/schedules?run_id={draft_run_id}", headers=_auth(pass_tok))
    assert pax_sched.status_code == 200
    assert len(pax_sched.json()["trips"]) >= 5


def test_rolling_horizon_dynamic_rescheduling(client: TestClient):
    admin_tok = _login(client, "admin", "Admin@123")
    pass_tok = _login(client, "passenger1", "Passenger@123")
    driver_tok = _login(client, "driver1", "Driver@123")

    # Ensure a full-day baseline schedule is active and mark an early trip completed
    gen = client.post(
        "/api/schedules/generate",
        json={
            "schedule_date": "2026-12-12",
            "start_hour": 6,
            "end_hour": 16,
            "min_turnaround_min": 8,
            "save_schedule": True,
            "publish_schedule": True,
        },
        headers=_auth(admin_tok),
    )
    assert gen.status_code == 200, gen.text
    old_run_id = gen.json()["run_id"]
    early_trip = next(t for t in gen.json()["trips"] if t["time_slot_hour"] == 6)

    upd = client.patch(
        f"/api/schedules/{early_trip['id']}",
        json={"status": "completed"},
        headers=_auth(admin_tok),
    )
    assert upd.status_code == 200

    routes = client.get("/api/routes", headers=_auth(admin_tok)).json()
    buses = client.get("/api/buses", headers=_auth(admin_tok)).json()
    target_bus = next(b for b in buses if b["status"] in ("active", "available"))

    # Trigger rolling-horizon reschedule from 09:00 due to demand increase + route disruption
    res = client.post(
        "/api/rescheduling/trigger",
        json={
            "trigger_type": "demand_increase",
            "reason": "Concert exit surge on Corridor R1",
            "horizon_start_hour": 9,
            "affected_route_id": routes[0]["id"],
            "affected_bus_id": target_bus["id"],
            "demand_surge_factor": 1.45,
        },
        headers=_auth(admin_tok),
    )
    assert res.status_code == 200, res.text
    ev = res.json()
    assert ev["trigger_type"] == "demand_increase"
    assert ev["horizon_start_hour"] == 9
    assert ev["preserved_completed_count"] >= 1
    assert ev["reoptimized_trips_count"] >= 4
    assert len(ev["old_timetable"]) >= 1
    assert len(ev["new_timetable"]) >= 1
    assert len(ev["affected_routes"]) >= 1
    assert len(ev["affected_buses"]) >= 1
    assert "avg_wait_after_min" in ev["passenger_impact"]
    assert "cost_delta" in ev and "cost_change_pct" in ev
    assert ev["notifications_sent_count"] >= 2

    # Confirm completed trip was preserved untouched in BOTH old and new runs
    old_trips = client.get(f"/api/schedules?run_id={old_run_id}", headers=_auth(admin_tok)).json()["trips"]
    assert any(t["id"] == early_trip["id"] and t["status"] == "completed" for t in old_trips)
    new_trips = client.get(f"/api/schedules?run_id={ev['new_run_id']}", headers=_auth(admin_tok)).json()["trips"]
    assert any(t["time_slot_hour"] == 6 and t["status"] == "completed" for t in new_trips)

    # Confirm rescheduling history saved & passenger/driver notifications delivered
    hist = client.get("/api/rescheduling/history", headers=_auth(admin_tok))
    assert hist.status_code == 200
    assert any(item["id"] == ev["id"] for item in hist.json())

    pax_notifs = client.get("/api/passenger/dashboard", headers=_auth(pass_tok)).json()["service_alerts"]
    assert any("Service Schedule Adjusted" in a["title"] for a in pax_notifs)
    drv_dash = client.get("/api/driver/dashboard", headers=_auth(driver_tok))
    assert drv_dash.status_code == 200


def test_crowd_and_occupancy_estimation_model(client: TestClient):
    admin_tok = _login(client, "admin", "Admin@123")

    # 1. Verify all 4 crowd categories & exact formula via POST /api/crowd/estimate
    cases = [
        (20, 100, 10, 15, "Low"),       # (20 - 15 + 10) = 15%
        (40, 100, 20, 10, "Moderate"),  # (40 - 10 + 20) = 50%
        (60, 100, 30, 10, "High"),      # (60 - 10 + 30) = 80%
        (80, 100, 25, 10, "Full"),      # (80 - 10 + 25) = 95%
    ]
    for prev_occ, cap, board, alight, expected_label in cases:
        res = client.post(
            "/api/crowd/estimate",
            json={
                "previous_occupancy": prev_occ,
                "bus_capacity": cap,
                "predicted_demand": 50.0,
                "boarding_estimate": board,
                "alighting_estimate": alight,
            },
            headers=_auth(admin_tok),
        )
        assert res.status_code == 200, res.text
        d = res.json()
        expected_pax = prev_occ - alight + board
        assert d["estimated_current_passengers"] == expected_pax
        assert d["occupancy_pct"] == round((expected_pax / cap) * 100.0, 1)
        assert d["crowd_status"] == expected_label
        assert d["is_sensor_verified"] is False
        assert "not live hardware apc sensor" in d["source_note"].lower()

    # 2. Verify GET /api/admin/analytics/crowd returns full model metadata & per-bus breakdown
    cr = client.get("/api/admin/analytics/crowd", headers=_auth(admin_tok))
    assert cr.status_code == 200
    body = cr.json()
    assert body["model_metadata"]["is_sensor_verified"] is False
    assert len(body["buses"]) >= 1
    b0 = body["buses"][0]
    for field in (
        "previous_occupancy", "predicted_demand", "alighting_estimate",
        "boarding_estimate", "estimated_current_passengers", "total_bus_capacity",
        "occupancy_pct", "crowd_status",
    ):
        assert field in b0
    assert b0["crowd_status"] in ("Low", "Moderate", "High", "Full")


def test_fuel_consumption_and_cost_analytics(client: TestClient):
    admin_tok = _login(client, "admin", "Admin@123")

    # 1. Fetch full analytics & verify formulas, breakdowns, daily & monthly series
    r1 = client.get("/api/admin/analytics/fuel-cost", headers=_auth(admin_tok))
    assert r1.status_code == 200, r1.text
    d = r1.json()
    assert "not official" in d["price_disclaimer"].lower()
    assert len(d["by_bus"]) >= 10
    assert len(d["by_route"]) >= 3
    assert len(d["daily_expenditure"]) >= 4
    assert len(d["monthly_expenditure"]) >= 2
    assert d["total_operating_expenditure"] >= d["total_energy_cost"]
    assert d["avg_fleet_efficiency"] > 0
    assert d["avg_cost_per_km"] > 0

    b0 = d["by_bus"][0]
    assert b0["avg_efficiency"] == round(b0["distance_km"] / max(0.01, b0["energy_consumed"]), 2)
    assert b0["cost_per_km"] == round(b0["fuel_cost"] / max(0.01, b0["distance_km"]), 3)

    # 2. Configurable sample fuel prices recalculate expenditure accurately
    old_total = d["total_energy_cost"]
    upd_prices = client.post(
        "/api/admin/analytics/fuel-prices",
        json={"Electric": 0.28, "Hybrid": 2.50, "CNG": 1.90, "Diesel": 2.70},
        headers=_auth(admin_tok),
    )
    assert upd_prices.status_code == 200
    r2 = client.get("/api/admin/analytics/fuel-cost", headers=_auth(admin_tok)).json()
    assert abs(r2["total_energy_cost"] - old_total * 2.0) < 1.5

    # Reset sample prices and log a new entry verifying exact Fuel Efficiency = Distance / Consumed
    client.post(
        "/api/admin/analytics/fuel-prices",
        json={"Electric": 0.14, "Hybrid": 1.25, "CNG": 0.95, "Diesel": 1.35},
        headers=_auth(admin_tok),
    )
    buses = client.get("/api/buses", headers=_auth(admin_tok)).json()
    ev_bus = next(b for b in buses if b["fuel_type"] == "Electric")
    log_res = client.post(
        "/api/fuel-logs",
        json={"bus_id": ev_bus["id"], "distance_km": 180.0, "energy_consumed": 60.0},
        headers=_auth(admin_tok),
    )
    assert log_res.status_code == 201
    assert log_res.json()["fuel_efficiency"] == 3.0
    assert log_res.json()["energy_cost"] == round(60.0 * 0.14, 2)


def test_quantum_qubo_qaoa_lab_and_honest_failure(client: TestClient):
    analyst_tok = _login(client, "analyst", "Analyst@123")

    # 1. Real Qiskit QUBO x(i,j) + QAOA StatevectorSampler execution vs OR-Tools CP-SAT
    ok_res = client.post(
        "/api/quantum/lab",
        json={
            "num_buses": 3,
            "num_routes": 2,
            "qaoa_reps": 1,
            "classical_optimizer": "COBYLA",
            "maxiter": 20,
            "simulate_failure": False,
        },
        headers=_auth(analyst_tok),
    )
    assert ok_res.status_code == 200, ok_res.text
    d = ok_res.json()
    assert d["quantum_status"] == "completed"
    assert d["qubo_formulation"]["num_binary_vars"] == 6
    assert len(d["problem"]["decision_variables"]) == 6
    assert d["circuit_info"]["num_qubits"] == 6
    assert d["circuit_info"]["transpiled_depth"] > 0
    assert "StatevectorSampler" in d["circuit_info"]["simulator_backend"]
    assert d["classical"]["constraint_violations"] == 0
    assert len(d["classical"]["assignments"]) == 3
    assert d["quantum"]["objective_value"] is not None
    assert len(d["quantum"]["bitstring"]) == 6
    assert len(d["quantum"]["top_samples"]) >= 1
    assert [row["metric"] for row in d["comparison_table"]] == [
        "Objective value", "Execution time", "Constraint violations", "Solution quality",
    ]

    # 2. Honest failure reporting: no invented quantum results, classical CP-SAT stays functional
    fail_res = client.post(
        "/api/quantum/lab",
        json={
            "num_buses": 3,
            "num_routes": 2,
            "qaoa_reps": 1,
            "simulate_failure": True,
        },
        headers=_auth(analyst_tok),
    )
    assert fail_res.status_code == 200, fail_res.text
    fd = fail_res.json()
    assert fd["quantum_status"] == "failed"
    assert fd["quantum_error"] is not None
    assert fd["quantum"]["objective_value"] is None
    assert fd["quantum"]["bitstring"] is None
    assert "FAILED" in fd["comparison_table"][0]["quantum_qaoa"]
    assert fd["classical"]["constraint_violations"] == 0
    assert len(fd["classical"]["assignments"]) == 3


def test_live_hyderabad_simulation_speed_etas_resume_and_websocket(client: TestClient):
    admin_tok = _login(client, "admin", "Admin@123")
    headers = _auth(admin_tok)

    # 1. Verify Hyderabad sample geography & simulated GPS mode disclosure
    init_res = client.get("/api/simulation/state", headers=headers)
    assert init_res.status_code == 200, init_res.text
    snap0 = init_res.json()
    assert snap0["clock"]["simulation_mode"] == "simulated_gps_fallback"
    assert snap0["clock"]["hardware_gps_connected"] is False
    stop_names = {s["code"]: s for s in snap0["stops"]}
    assert "MGBS" in stop_names["S01"]["name"]
    assert "HITEC" in stop_names["S04"]["name"]
    for i in range(1, 15):
        s = stop_names[f"S{i:02d}"]
        assert 17.20 <= s["lat"] <= 17.55
        assert 78.30 <= s["lon"] <= 78.60

    moving_before = {
        b["id"]: (b["lat"], b["lon"], b["odometer_km"])
        for b in snap0["buses"]
        if b["status"] in ("active", "on_trip")
    }
    assert len(moving_before) >= 5
    fuel_before = client.get("/api/admin/analytics/fuel-cost", headers=headers).json()["total_distance_km"]

    # 2. Play, Pause, Resume, Speed controls & step movement
    play_res = client.post("/api/simulation/control", json={"action": "play"}, headers=headers)
    assert play_res.status_code == 200
    assert play_res.json()["clock"]["is_running"] is True

    pause_res = client.post("/api/simulation/control", json={"action": "pause"}, headers=headers)
    assert pause_res.status_code == 200
    assert pause_res.json()["clock"]["is_running"] is False

    resume_res = client.post("/api/simulation/control", json={"action": "resume"}, headers=headers)
    assert resume_res.status_code == 200
    assert resume_res.json()["clock"]["is_running"] is True

    speed_res = client.post(
        "/api/simulation/control",
        json={"action": "set_speed", "speed_multiplier": 5.0},
        headers=headers,
    )
    assert speed_res.status_code == 200
    assert speed_res.json()["clock"]["speed_multiplier"] == 5.0

    # Pause cleanly before manual stepping
    client.post("/api/simulation/control", json={"action": "pause"}, headers=headers)

    for _ in range(3):
        step_res = client.post(
            "/api/simulation/control",
            json={"action": "step", "step_minutes": 5},
            headers=headers,
        )
        assert step_res.status_code == 200
    snap1 = step_res.json()
    assert snap1["clock"]["tick_count"] >= 3

    moved_count = 0
    for b in snap1["buses"]:
        if b["id"] in moving_before:
            old_lat, old_lon, old_odo = moving_before[b["id"]]
            if (b["lat"], b["lon"]) != (old_lat, old_lon):
                moved_count += 1
            assert b["odometer_km"] > old_odo
            assert b["speed_kmh"] > 0
            assert b["is_simulated_gps"] is True
            assert b["gps_source"] == "simulated_engine"
            assert len(b["upcoming_stops"]) >= 1
            assert b["upcoming_stops"][0]["eta_min"] >= 1
            assert ":" in b["upcoming_stops"][0]["estimated_arrival_time"]
    assert moved_count >= 5

    fuel_after = client.get("/api/admin/analytics/fuel-cost", headers=headers).json()["total_distance_km"]
    assert fuel_after > fuel_before

    # 3. Verify WebSocket live stream sends simulation_tick with Hyderabad telemetry
    with client.websocket_connect("/ws/simulation") as ws:
        msg = ws.receive_json()
        assert msg["type"] == "simulation_tick"
        assert msg["data"]["clock"]["simulation_mode"] == "simulated_gps_fallback"
        assert len(msg["data"]["buses"]) == len(snap1["buses"])

    # 4. Reset simulation restores tick_count and stops running
    reset_res = client.post("/api/simulation/control", json={"action": "reset"}, headers=headers)
    assert reset_res.status_code == 200
    assert reset_res.json()["clock"]["tick_count"] == 0
    assert reset_res.json()["clock"]["is_running"] is False


def test_maps_navigation_alternatives_and_experimental_astar(client: TestClient):
    pax_tok = _login(client, "passenger1", "Passenger@123")
    headers = _auth(pax_tok)
    stops = {s["code"]: s for s in client.get("/api/stops", headers=headers).json()}

    # 1. Direct corridor + transfer alternatives + Experimental A* (S01 MGBS -> S04 HITEC City)
    nav_res = client.get(
        "/api/navigation/routes",
        params={
            "source_stop_id": stops["S01"]["id"],
            "dest_stop_id": stops["S04"]["id"],
            "include_astar": True,
            "astar_metric": "distance",
        },
        headers=headers,
    )
    assert nav_res.status_code == 200, nav_res.text
    nav = nav_res.json()
    assert nav["routing_source"] == "hyderabad_sample_route_graph"
    assert "Sample Route Graph" in nav["routing_source_label"]
    assert "NOT guaranteed to be the fastest real-world route" in nav["shortest_path_disclaimer"]
    assert nav["graph_stats"]["total_nodes"] >= 14
    assert nav["primary_route"] is not None
    assert nav["primary_route"]["distance_km"] > 0
    assert nav["primary_route"]["estimated_duration_min"] > 0
    assert len(nav["primary_route"]["coordinates"]) >= 2
    assert len(nav["alternative_routes"]) >= 1

    astar = nav["astar_result"]
    assert astar is not None
    assert astar["found"] is True
    assert astar["is_experimental"] is True
    assert astar["nodes_explored"] >= 2
    assert astar["total_distance_km"] > 0
    assert astar["estimated_duration_min"] > 0
    assert astar["steps"][0]["stop_code"] == "S01"
    assert astar["steps"][-1]["stop_code"] == "S04"
    assert len(astar["path_coordinates"]) == len(astar["steps"])

    # 2. Cross-corridor multi-hop route (S08 Miyapur -> S05 RGIA Airport) with A* estimated_time & optional off toggle
    cross_res = client.get(
        "/api/navigation/routes",
        params={
            "source_stop_id": stops["S08"]["id"],
            "dest_stop_id": stops["S05"]["id"],
            "include_astar": True,
            "astar_metric": "estimated_time",
        },
        headers=headers,
    )
    assert cross_res.status_code == 200
    cross = cross_res.json()
    assert cross["primary_route"] is not None
    assert cross["astar_result"]["found"] is True
    assert cross["astar_result"]["transfer_count"] >= 1

    no_astar = client.get(
        "/api/navigation/routes",
        params={
            "source_stop_id": stops["S01"]["id"],
            "dest_stop_id": stops["S04"]["id"],
            "include_astar": False,
        },
        headers=headers,
    )
    assert no_astar.status_code == 200
    assert no_astar.json()["astar_result"] is None


def test_event_driven_notifications_and_unread_centre(client: TestClient):
    admin_tok = _login(client, "admin", "Admin@123")
    drv_tok = _login(client, "driver1", "Driver@123")
    pax_tok = _login(client, "passenger1", "Passenger@123")

    buses = client.get("/api/buses", headers=_auth(admin_tok)).json()
    routes = client.get("/api/routes", headers=_auth(admin_tok)).json()
    drivers = client.get("/api/drivers", headers=_auth(admin_tok)).json()
    target_bus = next(b for b in buses if b["assigned_driver_id"])
    drv_id = target_bus["assigned_driver_id"]
    other_bus = next(b for b in buses if b["id"] != target_bus["id"] and b["status"] in ("active", "available"))
    other_route = next(r for r in routes if r["id"] != target_bus["assigned_route_id"])

    # 1. Trigger driver events: assigned_bus, changed_route, maintenance_alert (+ admin maintenance_required & driver_unavailable)
    assert client.post(
        f"/api/buses/{other_bus['id']}/assign-driver",
        json={"driver_id": drv_id},
        headers=_auth(admin_tok),
    ).status_code == 200
    assert client.post(
        f"/api/buses/{other_bus['id']}/assign-route",
        json={"route_id": other_route["id"]},
        headers=_auth(admin_tok),
    ).status_code == 200
    # Restore driver1's bus assignment for remaining tests and report low-severity maintenance alert
    assert client.post(
        f"/api/buses/{target_bus['id']}/assign-driver",
        json={"driver_id": drv_id},
        headers=_auth(admin_tok),
    ).status_code == 200
    assert client.post(
        "/api/maintenance",
        json={
            "bus_id": target_bus["id"],
            "issue_type": "brake_pad_wear",
            "severity": "medium",
            "description": "Scheduled brake check notification test",
            "cost": 150.0,
            "scheduled_date": "2026-12-16",
        },
        headers=_auth(admin_tok),
    ).status_code == 201

    spare_driver = next(d for d in drivers if d["id"] != drv_id)
    assert client.patch(
        f"/api/drivers/{spare_driver['id']}",
        json={"status": "unavailable"},
        headers=_auth(admin_tok),
    ).status_code == 200

    # 2. Trigger overcrowded bus alert during simulation step + breakdown/disruption/schedule conflict
    assert client.patch(
        f"/api/buses/{other_bus['id']}",
        json={"status": "active", "current_load": other_bus["capacity"], "energy_pct": 14.0},
        headers=_auth(admin_tok),
    ).status_code == 200
    assert client.post(
        "/api/simulation/control",
        json={"action": "step", "step_minutes": 5},
        headers=_auth(admin_tok),
    ).status_code == 200

    # Schedule conflict + changed_departure + bus_delay + bus_cancellation
    sched = client.get("/api/schedules", headers=_auth(admin_tok)).json()
    trips = sched["trips"]
    assert len(trips) >= 2
    t0, t1 = trips[0], trips[1]
    assert client.patch(
        f"/api/schedules/{t1['id']}",
        json={
            "bus_id": t0["bus_id"],
            "departure_time": t0["departure_time"],
            "arrival_time": t0["arrival_time"],
            "status": "delayed",
        },
        headers=_auth(admin_tok),
    ).status_code == 200

    # Inject traffic disruption & driver breakdown/delay
    assert client.post(
        "/api/simulation/incidents",
        json={
            "incident_type": "traffic_jam",
            "severity": "medium",
            "route_id": other_route["id"],
            "description": "Live arterial bottleneck notification test",
            "impact_factor": 1.6,
        },
        headers=_auth(admin_tok),
    ).status_code == 201

    # Restore mutated driver/bus statuses cleanly before verifying role notification feeds
    client.patch(f"/api/drivers/{spare_driver['id']}", json={"status": "available"}, headers=_auth(admin_tok))
    client.patch(
        f"/api/buses/{other_bus['id']}",
        json={"status": "available", "energy_pct": 85.0},
        headers=_auth(admin_tok),
    )

    # 3. Verify role-scoped notification feeds & categories + unread counts + Mark Read / Mark All Read
    adm_feed = client.get("/api/notifications", headers=_auth(admin_tok)).json()
    adm_cats = {n["category"] for n in adm_feed["items"]}
    assert adm_feed["unread_count"] >= 3
    for expected in ("driver_unavailable", "maintenance_required", "schedule_conflict", "route_disruption", "overcrowded_bus"):
        assert expected in adm_cats

    drv_feed = client.get("/api/notifications", headers=_auth(drv_tok)).json()
    drv_cats = {n["category"] for n in drv_feed["items"]}
    assert drv_feed["unread_count"] >= 3
    for expected in ("assigned_bus", "changed_route", "maintenance_alert", "new_schedule"):
        assert expected in drv_cats

    pax_feed = client.get("/api/notifications", headers=_auth(pax_tok)).json()
    pax_cats = {n["category"] for n in pax_feed["items"]}
    assert pax_feed["unread_count"] >= 2
    for expected in ("bus_delay", "changed_departure"):
        assert expected in pax_cats

    # Mark one passenger notification read, verify unread decrements, then mark all read
    first_unread = next(n for n in pax_feed["items"] if not n["is_read"])
    mr = client.post(f"/api/notifications/{first_unread['id']}/read", headers=_auth(pax_tok))
    assert mr.status_code == 200
    assert mr.json()["unread_count"] == pax_feed["unread_count"] - 1

    mra = client.post("/api/notifications/read-all", headers=_auth(pax_tok))
    assert mra.status_code == 200
    assert mra.json()["unread_count"] == 0


def test_normalized_postgresql_schema_and_migrations(client: TestClient, tmp_path):
    admin_tok = _login(client, "admin", "Admin@123")
    headers = _auth(admin_tok)

    # Ensure quantum_experiments & rescheduling_history also have >=1 row when test runs in isolation
    assert client.post(
        "/api/quantum/lab",
        json={"num_buses": 3, "num_routes": 2, "qaoa_reps": 1, "maxiter": 10},
        headers=headers,
    ).status_code == 200
    assert client.post(
        "/api/rescheduling/trigger",
        json={"trigger_type": "demand_increase", "reason": "Schema verification reschedule", "horizon_start_hour": 14},
        headers=headers,
    ).status_code == 200

    # 1. Verify all 22 normalized entities exist with proper FKs, indexes & seeded/runtime rows
    res = client.get("/api/database/schema", headers=headers)
    assert res.status_code == 200, res.text
    schema = res.json()
    assert schema["total_canonical_entities"] == 22

    expected_entities = {
        "users", "drivers", "passengers", "admins", "identity_verifications",
        "buses", "routes", "bus_stops", "route_stops", "driver_assignments",
        "schedules", "trips", "passenger_demand", "occupancy_records",
        "fuel_records", "maintenance_records", "notifications",
        "rescheduling_history", "optimization_results", "quantum_experiments",
        "favourite_routes", "passenger_journeys",
    }
    by_name = {t["entity_name"]: t for t in schema["tables"]}
    assert set(by_name.keys()) == expected_entities

    for name in (
        "users", "drivers", "passengers", "admins", "identity_verifications",
        "buses", "routes", "bus_stops", "route_stops", "driver_assignments",
        "schedules", "trips", "passenger_demand", "occupancy_records",
        "fuel_records", "maintenance_records", "notifications",
        "rescheduling_history", "optimization_results", "quantum_experiments",
        "favourite_routes", "passenger_journeys",
    ):
        assert by_name[name]["columns_count"] >= 4
        assert by_name[name]["row_count"] >= 1, f"Expected populated rows in {name}"

    assert by_name["route_stops"]["foreign_keys_count"] >= 2
    assert by_name["driver_assignments"]["foreign_keys_count"] >= 3
    assert by_name["schedules"]["foreign_keys_count"] >= 3
    assert by_name["occupancy_records"]["foreign_keys_count"] >= 4
    assert by_name["identity_verifications"]["foreign_keys_count"] >= 3

    # 2. Verify full Alembic migration chain 0001 -> 0008 upgrades cleanly from scratch
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, inspect

    mig_db = tmp_path / "alembic_verify.db"
    cfg = Config("alembic.ini")
    cfg.attributes["sqlalchemy.url"] = f"sqlite:///{mig_db}"
    command.upgrade(cfg, "head")

    mig_engine = create_engine(f"sqlite:///{mig_db}")
    insp = inspect(mig_engine)
    tables = set(insp.get_table_names())
    views = set(insp.get_view_names())
    for core_tbl in ("admins", "identity_verifications", "route_stops", "driver_assignments", "schedules", "occupancy_records", "quantum_experiments"):
        assert core_tbl in tables
    for view_name in ("passengers", "buses", "routes", "bus_stops", "trips", "fuel_records", "rescheduling_history", "optimization_results", "favourite_routes"):
        assert view_name in views
    mig_engine.dispose()


def test_modular_rest_apis_rbac_and_swagger_docs(client: TestClient):
    from fastapi.routing import APIRoute
    from backend.main import app
    from backend.routers import API_ROUTER_MODULES

    # 1. Verify all 19 router modules are organized under backend/routers
    assert len(API_ROUTER_MODULES) == 19

    # 2. Verify Swagger UI (/docs), ReDoc (/redoc) & OpenAPI (/openapi.json)
    docs_res = client.get("/docs")
    assert docs_res.status_code == 200
    assert "Swagger UI" in docs_res.text

    redoc_res = client.get("/redoc")
    assert redoc_res.status_code == 200

    spec_res = client.get("/openapi.json")
    assert spec_res.status_code == 200
    spec = spec_res.json()
    tag_names = {t["name"] for t in spec.get("tags", [])}
    expected_tags = {
        "Auth", "Drivers", "Passengers", "Admin", "Buses", "Routes", "Stops",
        "Schedules", "Trips", "Demand", "Allocation", "Optimization", "Rescheduling",
        "Occupancy", "Fuel", "Maintenance", "Notifications", "Simulation", "Quantum",
    }
    assert expected_tags.issubset(tag_names)

    paths = list(spec["paths"].keys())
    required_prefixes = [
        "/api/auth", "/api/drivers", "/api/passengers", "/api/admin", "/api/buses",
        "/api/routes", "/api/stops", "/api/schedules", "/api/trips", "/api/demand",
        "/api/allocation", "/api/optimization", "/api/rescheduling", "/api/occupancy",
        "/api/fuel", "/api/maintenance", "/api/notifications", "/api/simulation", "/api/quantum",
    ]
    for pfx in required_prefixes:
        assert any(p.startswith(pfx) for p in paths), f"Missing REST prefix in OpenAPI: {pfx}"

    # 3. Audit every non-public /api/* route enforces get_current_user or require_roles
    public_allow = {
        "/api/health",
        "/api/demo/info",
        "/api/auth/register",
        "/api/auth/login",
        "/api/auth/otp/request",
        "/api/auth/otp/verify",
        "/api/auth/driver/register/otp-request",
        "/api/auth/driver/register/otp-verify",
        "/api/drivers/register",
        "/api/auth/driver/otp/request",
        "/api/auth/driver/otp/verify",
        "/api/auth/passenger/register/otp-request",
        "/api/auth/passenger/register/otp-verify",
        "/api/passengers/register",
        "/api/auth/passenger/otp/request",
        "/api/auth/passenger/otp/verify",
    }
    for r in app.routes:
        if isinstance(r, APIRoute) and r.path.startswith("/api/") and r.path not in public_allow:
            deps_str = " ".join(str(d.call) for d in r.dependant.dependencies)
            assert ("get_current_user" in deps_str) or ("require_roles" in deps_str), f"Unprotected API route: {r.path}"

    # 4. Verify auth & RBAC across new modular endpoints
    for ep in ("/api/trips", "/api/demand/metrics", "/api/allocation/runs", "/api/optimization/runs", "/api/occupancy/records", "/api/fuel/analytics", "/api/quantum/experiments"):
        assert client.get(ep).status_code == 401

    pax_tok = _login(client, "passenger1", "Passenger@123")
    assert client.post("/api/allocation/optimize", json={}, headers=_auth(pax_tok)).status_code == 403
    assert client.post("/api/optimization/run", json={"algorithm": "classical_cpsat_ortools"}, headers=_auth(pax_tok)).status_code == 403
    assert client.get("/api/fuel/analytics", headers=_auth(pax_tok)).status_code == 403

    admin_tok = _login(client, "admin", "Admin@123")
    headers = _auth(admin_tok)
    assert client.get("/api/trips", headers=headers).status_code == 200
    assert client.get("/api/demand/metrics", headers=headers).status_code == 200
    assert client.get("/api/allocation/runs", headers=headers).status_code == 200
    assert client.get("/api/optimization/runs", headers=headers).status_code == 200
    assert client.get("/api/occupancy/records", headers=headers).status_code == 200
    assert client.get("/api/fuel/analytics", headers=headers).status_code == 200
    assert client.get("/api/quantum/experiments", headers=headers).status_code == 200


def test_expired_otp_and_error_handling(client: TestClient):
    from datetime import datetime, timedelta, timezone
    from backend.auth import generate_and_store_otp
    from backend.database import SessionLocal
    from backend.models import OTPCode

    # 1. Expired OTP must be rejected cleanly with 401 across login & role OTP verify endpoints
    db = SessionLocal()
    try:
        code = generate_and_store_otp(db, "+919876543210", purpose="driver_login")
        otp_row = (
            db.query(OTPCode)
            .filter(OTPCode.identifier == "+919876543210", OTPCode.purpose == "driver_login")
            .order_by(OTPCode.id.desc())
            .first()
        )
        otp_row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=10)
        db.commit()
    finally:
        db.close()

    exp_drv = client.post(
        "/api/auth/driver/otp/verify",
        json={"mobile_number": "+919876543210", "otp_code": code, "purpose": "driver_login"},
    )
    assert exp_drv.status_code == 401
    assert "expired" in exp_drv.json()["detail"].lower()

    db = SessionLocal()
    try:
        pax_code = generate_and_store_otp(db, "+919876500105", purpose="passenger_login")
        otp_row2 = (
            db.query(OTPCode)
            .filter(OTPCode.identifier == "+919876500105", OTPCode.purpose == "passenger_login")
            .order_by(OTPCode.id.desc())
            .first()
        )
        otp_row2.expires_at = datetime.now(timezone.utc) - timedelta(minutes=10)
        db.commit()
    finally:
        db.close()

    exp_pax = client.post(
        "/api/auth/passenger/otp/verify",
        json={"mobile_number": "+919876500105", "otp_code": pax_code, "purpose": "passenger_login"},
    )
    assert exp_pax.status_code == 401
    assert "expired" in exp_pax.json()["detail"].lower()

    # 2. Clean structured error responses (404, 400, 422) without unhandled 500s
    admin_tok = _login(client, "admin", "Admin@123")
    headers = _auth(admin_tok)
    assert client.get("/api/trips/999999", headers=headers).status_code == 404
    assert client.patch("/api/buses/999999", json={"status": "active"}, headers=headers).status_code == 404
    assert client.patch("/api/routes/999999", json={"name": "Nope"}, headers=headers).status_code == 404
    assert client.post(
        "/api/buses",
        json={"fleet_number": "QT-101", "model": "Test", "fuel_type": "Electric", "capacity": 50},
        headers=headers,
    ).status_code == 400
    assert client.post(
        "/api/stops",
        json={"code": "BAD", "name": "Bad Stop", "lat": 999.0, "lon": 78.4},
        headers=headers,
    ).status_code == 422


def test_demo_mode_info_and_hyderabad_sample_labels(client: TestClient):
    h = client.get("/api/health").json()
    assert h["data_label"] == "DEMO/SIMULATED DATA"
    assert h["demo_mode"] is True

    demo = client.get("/api/demo/info")
    assert demo.status_code == 200
    d = demo.json()
    assert d["data_label"] == "DEMO/SIMULATED DATA"
    assert d["dev_otp_mode"] is True
    assert "Hyderabad" in d["sample_geography"]
    assert "DEMO/SIMULATED DATA" in d["disclaimer"]
    roles_present = {acc["role"] for acc in d["sample_accounts"]}
    assert roles_present == {"driver", "passenger", "admin"}
    # Never expose raw seeded passwords in public demo metadata
    for secret_sample in ("Admin@123", "Driver@123", "Passenger@123"):
        assert secret_sample not in str(d)





















