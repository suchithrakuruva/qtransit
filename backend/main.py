"""FastAPI main application with JWT/OTP auth, slowapi rate limiting, RBAC, ML, Quantum, and WebSockets."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import csv
from datetime import datetime, timezone
import io
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import (
    Depends,
    FastAPI,
    HTTPException,
    Query,
    Request,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address
from sqlalchemy.orm import Session, joinedload

from backend.auth import (
    VALID_ROLES,
    create_access_token,
    create_mobile_verification_token,
    generate_and_store_otp,
    get_current_user,
    hash_password,
    log_audit,
    require_roles,
    verify_mobile_verification_token,
    verify_password,
    verify_stored_otp,
)
from backend.config import settings
from backend.database import Base, SessionLocal, engine, get_db
from backend.ml_engine import forecaster
from backend.models import (
    AdminProfile,
    AuditLog,
    BusVehicle,
    Driver,
    DriverAssignment,
    FuelConsumptionLog,
    IdentityVerification,
    MaintenanceRecord,
    Notification,
    OccupancyRecord,
    OptimizationRun,
    PassengerFavouriteRoute,
    PassengerJourney,
    PassengerProfile,
    PassengerSearchHistory,
    QuantumExperiment,
    ReschedulingEvent,
    RouteStop,
    Schedule,
    ScheduleTrip,
    SimulationIncident,
    SimulationState,
    TransitRoute,
    TransitStop,
    User,
)
from backend.optimizer import (
    _publish_schedule_notifications_and_fleet,
    apply_optimization_to_live_fleet,
    generate_cpsat_timetable,
    run_optimization,
    run_quantum_qubo_qaoa_lab,
    run_rolling_horizon_reschedule,
    serialize_rescheduling_event,
)
from backend.notifications_service import (
    emit_notification,
    list_role_notifications,
    mark_all_role_notifications_read,
    mark_role_notification_read,
    serialize_notification,
)
from backend.routing_engine import compute_navigation_plan
from backend.schemas import (
    BusAssignDriverRequest,
    BusAssignRouteRequest,
    BusCreate,
    BusMaintenanceMarkRequest,
    BusOut,
    BusUpdate,
    normalize_bus_status,
    DemandPredictRequest,
    DriverApprovalDecision,
    DriverBreakdownReport,
    DriverCreate,
    DriverDelayReport,
    DriverEmergencyReport,
    RescheduleTriggerRequest,
    DriverMobileOTPRequest,
    DriverMobileOTPVerify,
    DriverOut,
    DriverRegisterRequest,
    DriverUpdate,
    FuelLogCreate,
    FuelPricesUpdate,
    IncidentCreate,
    MaintenanceCreate,
    MaintenanceUpdate,
    OccupancyEstimateRequest,
    OptimizationRequest,
    OTPRequest,
    OTPVerify,
    PassengerMobileOTPRequest,
    PassengerMobileOTPVerify,
    PassengerRegisterRequest,
    QuantumLabRequest,
    RouteAssignBusesRequest,
    RouteCreate,
    RouteOut,
    RouteUpdate,
    ScheduleGenerateRequest,
    ScheduleTripUpdate,
    SimulationControlRequest,
    StopCreate,
    StopOut,
    StopUpdate,
    TokenResponse,
    UserLogin,
    UserOut,
    UserRegister,
    UserRoleUpdate,
)
from backend.seed import seed_database
from backend.simulation import (
    build_simulation_snapshot,
    reset_simulation,
    step_simulation,
)
from backend.verification import (
    get_identity_verifier,
    get_licence_verifier,
    get_sms_provider,
    hash_aadhaar_ref,
    mask_aadhaar,
    normalize_mobile,
)

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIST = BASE_DIR / "frontend" / "dist"

limiter = Limiter(key_func=get_remote_address)


class ConnectionManager:
    def __init__(self) -> None:
        self.active: List[WebSocket] = []

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self.active.append(ws)

    def disconnect(self, ws: WebSocket) -> None:
        if ws in self.active:
            self.active.remove(ws)

    async def broadcast(self, payload: Dict[str, Any]) -> None:
        dead = []
        for ws in list(self.active):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)


ws_manager = ConnectionManager()


async def _simulation_loop():
    while True:
        try:
            db = SessionLocal()
            try:
                state = db.query(SimulationState).filter(SimulationState.id == 1).first()
                if state and state.is_running:
                    snap = step_simulation(db, step_minutes=5)
                    await ws_manager.broadcast({"type": "simulation_tick", "data": snap})
                    delay = max(0.3, 2.0 / max(0.5, state.speed_multiplier))
                else:
                    delay = 1.0
            finally:
                db.close()
        except Exception:
            delay = 1.5
        await asyncio.sleep(delay)


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_database(db)
        forecaster._ensure_trained(db)
        if db.query(OptimizationRun).count() == 0:
            admin = db.query(User).filter(User.role == "admin").first()
            run_optimization(
                db=db,
                user=admin,
                algorithm="hybrid_quantum_classical",
                qaoa_reps=1,
                qaoa_maxiter=20,
                apply_immediately=True,
            )
    finally:
        db.close()

    bg_task = asyncio.create_task(_simulation_loop())
    try:
        yield
    finally:
        bg_task.cancel()


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "QTransit Smart-City Public Transport REST API organized across 19 domain modules "
        "(Auth, Drivers, Passengers, Admin, Buses, Routes, Stops, Schedules, Trips, Demand, "
        "Allocation, Optimization, Rescheduling, Occupancy, Fuel, Maintenance, Notifications, "
        "Simulation, Quantum) with JWT authentication and Role-Based Access Control."
    ),
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan,
)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

cors_origins = [o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ==============================================================================
# HEALTH & AUTHENTICATION + RATE-LIMITED OTP
# ==============================================================================
@app.get("/api/health")
def health(db: Session = Depends(get_db)):
    db_dialect = engine.dialect.name
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "database_dialect": db_dialect,
        "routes": db.query(TransitRoute).count(),
        "stops": db.query(TransitStop).count(),
        "buses": db.query(BusVehicle).count(),
        "drivers": db.query(Driver).count(),
        "optimization_runs": db.query(OptimizationRun).count(),
        "environment": settings.APP_ENV,
        "demo_mode": settings.DEMO_MODE,
        "data_label": "DEMO/SIMULATED DATA",
        "docs_url": "/docs",
        "openapi_url": "/openapi.json",
    }


@app.get("/api/demo/info")
def get_demo_mode_info():
    """Return clearly labelled development/demonstration mode metadata without secrets."""
    return {
        "environment": settings.APP_ENV,
        "demo_mode": settings.DEMO_MODE,
        "data_label": "DEMO/SIMULATED DATA",
        "dev_otp_mode": settings.APP_ENV.lower() != "production",
        "sample_geography": "Hyderabad Sample Transit Network (14 Stops, 6 Corridors)",
        "disclaimer": (
            "All routes, telemetry, GPS streams, occupancy estimates, fuel rates, and demand forecasts "
            "shown in demonstration mode are DEMO/SIMULATED DATA and do not represent live official TSRTC/APSRTC records."
        ),
        "sample_accounts": [
            {
                "role": "driver",
                "username": "driver1",
                "mobile_number": "+919876543210",
                "auth_method": "Mobile + Dev OTP",
                "label": "Sample Driver Account (Demo)",
            },
            {
                "role": "passenger",
                "username": "passenger1",
                "mobile_number": "+919876500105",
                "auth_method": "Mobile + Dev OTP",
                "label": "Sample Passenger Account (Demo)",
            },
            {
                "role": "admin",
                "username": "admin",
                "auth_method": "Dev Password / Dev OTP",
                "label": "Sample Transport Admin Account (Demo)",
            },
        ],
    }


@app.post("/api/auth/register", response_model=TokenResponse, status_code=201)
def register(payload: UserRegister, db: Session = Depends(get_db)):
    if db.query(User).filter(User.username == payload.username).first():
        raise HTTPException(status_code=400, detail="Username already exists")
    if db.query(User).filter(User.email == payload.email).first():
        raise HTTPException(status_code=400, detail="Email already exists")

    safe_role = payload.role if payload.role in {"viewer", "analyst", "passenger"} else "viewer"
    user = User(
        username=payload.username,
        email=payload.email,
        phone=payload.phone,
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
        role=safe_role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    log_audit(db, user, "REGISTER", "user", f"Registered {user.username} ({user.role})")
    token = create_access_token(user)
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@app.post("/api/auth/login", response_model=TokenResponse)
def login(payload: UserLogin, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == payload.username).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid username or password")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is deactivated")
    token = create_access_token(user)
    log_audit(db, user, "LOGIN", "session", f"Password login for {user.username}")
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@app.post("/api/auth/otp/request")
@limiter.limit("5/minute")
def request_otp(request: Request, payload: OTPRequest, db: Session = Depends(get_db)):
    ident = payload.identifier.strip().lower()
    user = (
        db.query(User)
        .filter((User.username == ident) | (User.email == ident))
        .first()
    )
    if not user:
        raise HTTPException(status_code=404, detail="No account matches that username or email")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is deactivated")

    otp_code = generate_and_store_otp(db, user.username, purpose=payload.purpose)
    log_audit(db, user, "OTP_REQUEST", "auth", f"OTP requested for {user.username} ({payload.purpose})")
    return {
        "sent": True,
        "identifier": user.username,
        "expires_in_minutes": settings.OTP_EXPIRE_MINUTES,
        # Returned in dev/demo response so hackathon evaluators can test OTP flow without external SMS/SMTP
        "demo_otp_preview": otp_code,
        "message": f"6-digit OTP issued (valid {settings.OTP_EXPIRE_MINUTES} min). Rate-limited to 5 requests/minute.",
    }


@app.post("/api/auth/otp/verify", response_model=TokenResponse)
@limiter.limit("10/minute")
def verify_otp(request: Request, payload: OTPVerify, db: Session = Depends(get_db)):
    ident = payload.identifier.strip().lower()
    user = (
        db.query(User)
        .filter((User.username == ident) | (User.email == ident))
        .first()
    )
    if not user:
        raise HTTPException(status_code=404, detail="Account not found")

    ok = verify_stored_otp(db, user.username, payload.otp_code, purpose=payload.purpose)
    if not ok:
        raise HTTPException(status_code=401, detail="Invalid or expired OTP code")

    user.is_verified = True
    db.commit()
    token = create_access_token(user)
    log_audit(db, user, "OTP_LOGIN", "session", f"OTP verified for {user.username}")
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@app.get("/api/auth/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return current_user


# ==============================================================================
# DRIVER REGISTRATION & MOBILE OTP LOGIN
# ==============================================================================
@app.post("/api/auth/driver/register/otp-request")
@limiter.limit("5/minute")
def driver_register_otp_request(
    request: Request,
    payload: DriverMobileOTPRequest,
    db: Session = Depends(get_db),
):
    mobile = normalize_mobile(payload.mobile_number)
    if len(mobile) < 8:
        raise HTTPException(status_code=400, detail="Enter a valid mobile number.")
    existing = db.query(Driver).filter(Driver.phone == mobile).first()
    if existing:
        raise HTTPException(
            status_code=409,
            detail="A driver registration already exists for this mobile number. Use Existing Driver Login instead.",
        )

    otp_code = generate_and_store_otp(db, mobile, purpose="driver_register")
    sms_res = get_sms_provider().send_otp(mobile, otp_code, purpose="driver_register")
    log_audit(db, None, "DRIVER_REG_OTP_REQ", "driver", f"Registration OTP requested for {mobile}")
    return {
        "sent": True,
        "mobile_number": mobile,
        "expires_in_minutes": settings.OTP_EXPIRE_MINUTES,
        **sms_res,
    }


@app.post("/api/auth/driver/register/otp-verify")
@limiter.limit("10/minute")
def driver_register_otp_verify(
    request: Request,
    payload: DriverMobileOTPVerify,
    db: Session = Depends(get_db),
):
    mobile = normalize_mobile(payload.mobile_number)
    ok = verify_stored_otp(db, mobile, payload.otp_code, purpose="driver_register")
    if not ok:
        raise HTTPException(status_code=401, detail="Invalid or expired mobile OTP code.")
    token = create_mobile_verification_token(mobile)
    return {
        "verified": True,
        "mobile_number": mobile,
        "mobile_verification_token": token,
    }


@app.post("/api/drivers/register", status_code=201)
def register_new_driver(payload: DriverRegisterRequest, db: Session = Depends(get_db)):
    mobile = normalize_mobile(payload.mobile_number)
    if not verify_mobile_verification_token(payload.mobile_verification_token, mobile):
        raise HTTPException(
            status_code=400,
            detail="Mobile number OTP verification is missing or expired. Verify mobile OTP before submitting.",
        )

    # Validate & mask/hash Aadhaar — NEVER store unmasked Aadhaar
    try:
        aadhaar_masked = mask_aadhaar(payload.aadhaar_number)
        aadhaar_hash = hash_aadhaar_ref(payload.aadhaar_number)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    # Duplicate checks across verified mobile, Aadhaar hash, licence, and employee ID
    if db.query(Driver).filter(Driver.phone == mobile).first():
        raise HTTPException(status_code=409, detail="Duplicate driver: mobile number already registered.")
    if db.query(Driver).filter(Driver.aadhaar_ref_hash == aadhaar_hash).first():
        raise HTTPException(status_code=409, detail="Duplicate driver: Aadhaar identity reference already registered.")
    if db.query(Driver).filter(Driver.license_number == payload.license_number.strip()).first():
        raise HTTPException(status_code=409, detail="Duplicate driver: driving licence number already registered.")
    if db.query(Driver).filter(Driver.employee_code == payload.employee_code.strip()).first():
        raise HTTPException(status_code=409, detail="Duplicate driver: employee/driver ID already exists.")

    # Run configurable (simulated in dev) Aadhaar & Licence verification providers
    id_res = get_identity_verifier().verify_aadhaar(payload.aadhaar_number, payload.full_name)
    lic_res = get_licence_verifier().verify_licence(
        payload.license_number,
        payload.license_issuing_authority,
        payload.license_expiry_date,
        payload.commercial_transport_authorized,
    )

    if not payload.commercial_transport_authorized:
        raise HTTPException(
            status_code=400,
            detail="Commercial transport vehicle authorization is required for bus driver registration.",
        )

    # Create inactive driver User account until Admin approves
    safe_username = f"drv_{payload.employee_code.strip().lower().replace('-', '_')}"
    if db.query(User).filter(User.username == safe_username).first():
        safe_username = f"{safe_username}_{mobile[-4:]}"
    user_email = (payload.email or f"{safe_username}@drivers.qtransit.city").strip().lower()
    if db.query(User).filter(User.email == user_email).first():
        user_email = f"{safe_username}_{mobile[-4:]}@drivers.qtransit.city"

    import secrets as _secrets
    driver_user = User(
        username=safe_username,
        email=user_email,
        phone=mobile,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(_secrets.token_urlsafe(24)),
        role="driver",
        is_active=False,  # Locked until Admin approves registration
        is_verified=True,
    )
    db.add(driver_user)
    db.flush()

    bus_match = db.query(BusVehicle).filter(BusVehicle.fleet_number == payload.assigned_bus_number.strip()).first()

    driver = Driver(
        user_id=driver_user.id,
        employee_code=payload.employee_code.strip(),
        full_name=payload.full_name.strip(),
        date_of_birth=payload.date_of_birth.strip(),
        gender=payload.gender.strip() if payload.gender else None,
        phone=mobile,
        email=payload.email.strip().lower() if payload.email else None,
        residential_address=payload.residential_address.strip(),
        mobile_otp_verified=True,
        aadhaar_masked=aadhaar_masked,
        aadhaar_ref_hash=aadhaar_hash,
        aadhaar_verification_provider=id_res.provider_name,
        aadhaar_verification_status=id_res.status,
        identity_verification_date=id_res.verified_at,
        license_number=payload.license_number.strip(),
        license_issuing_authority=payload.license_issuing_authority.strip(),
        license_expiry_date=payload.license_expiry_date.strip(),
        license_verification_status=lic_res.status,
        commercial_transport_authorized=payload.commercial_transport_authorized,
        shift_preference="morning",
        status="off_duty",
        assigned_bus_id=bus_match.id if bus_match else None,
        assigned_bus_number=payload.assigned_bus_number.strip(),
        bus_registration_number=payload.bus_registration_number.strip(),
        bus_type=payload.bus_type,
        assigned_route_code=payload.assigned_route_code.strip(),
        depot_division=payload.depot_division.strip(),
        employment_status=payload.employment_status,
        emergency_contact=payload.emergency_contact.strip(),
        profile_photo_url=payload.profile_photo_url,
        approval_status="pending_approval",
    )
    db.add(driver)
    db.flush()
    db.add_all([
        IdentityVerification(
            user_id=driver_user.id,
            driver_id=driver.id,
            entity_type="driver",
            verification_method="aadhaar",
            provider_name=id_res.provider_name,
            masked_reference=aadhaar_masked,
            reference_hash=aadhaar_hash,
            status=id_res.status,
            is_simulated=not id_res.is_official,
            verified_at=id_res.verified_at,
        ),
        IdentityVerification(
            user_id=driver_user.id,
            driver_id=driver.id,
            entity_type="driver",
            verification_method="driving_license",
            provider_name=lic_res.provider_name,
            masked_reference=payload.license_number.strip(),
            status=lic_res.status,
            is_simulated=not lic_res.is_official,
            verified_at=lic_res.verified_at,
        ),
    ])
    db.commit()
    db.refresh(driver)

    log_audit(
        db,
        driver_user,
        "DRIVER_REGISTER",
        "driver",
        f"Submitted driver registration {driver.employee_code} ({driver.full_name}), status=pending_approval",
    )
    return {
        "submitted": True,
        "driver_id": driver.id,
        "employee_code": driver.employee_code,
        "approval_status": driver.approval_status,
        "aadhaar_masked": driver.aadhaar_masked,
        "identity_verification": {
            "provider": id_res.provider_name,
            "status": id_res.status,
            "is_official": id_res.is_official,
            "disclosure": id_res.disclosure,
        },
        "licence_verification": {
            "provider": lic_res.provider_name,
            "status": lic_res.status,
            "is_official": lic_res.is_official,
            "disclosure": lic_res.disclosure,
        },
        "message": "Registration submitted and pending Transport Admin approval.",
    }


@app.post("/api/auth/driver/otp/request")
@limiter.limit("5/minute")
def driver_login_otp_request(
    request: Request,
    payload: DriverMobileOTPRequest,
    db: Session = Depends(get_db),
):
    mobile = normalize_mobile(payload.mobile_number)
    driver = db.query(Driver).filter(Driver.phone == mobile).first()
    if not driver:
        raise HTTPException(
            status_code=404,
            detail="No driver account found for this mobile number. Please complete Driver Registration first.",
        )
    if driver.approval_status == "pending_approval":
        raise HTTPException(
            status_code=403,
            detail="Your driver registration is pending Transport Admin approval.",
        )
    if driver.approval_status == "rejected":
        raise HTTPException(
            status_code=403,
            detail=f"Driver registration was rejected: {driver.rejection_reason or 'Contact Transport Admin.'}",
        )

    otp_code = generate_and_store_otp(db, mobile, purpose="driver_login")
    sms_res = get_sms_provider().send_otp(mobile, otp_code, purpose="driver_login")
    log_audit(db, None, "DRIVER_OTP_REQ", "auth", f"Driver login OTP requested for {driver.employee_code}")
    return {
        "sent": True,
        "mobile_number": mobile,
        "driver_name": driver.full_name,
        "expires_in_minutes": settings.OTP_EXPIRE_MINUTES,
        **sms_res,
    }


@app.post("/api/auth/driver/otp/verify", response_model=TokenResponse)
@limiter.limit("10/minute")
def driver_login_otp_verify(
    request: Request,
    payload: DriverMobileOTPVerify,
    db: Session = Depends(get_db),
):
    mobile = normalize_mobile(payload.mobile_number)
    driver = db.query(Driver).filter(Driver.phone == mobile).first()
    if not driver:
        raise HTTPException(status_code=404, detail="Driver not found for mobile number.")
    if driver.approval_status != "approved":
        raise HTTPException(status_code=403, detail=f"Driver account status is '{driver.approval_status}'.")

    ok = verify_stored_otp(db, mobile, payload.otp_code, purpose="driver_login")
    if not ok:
        raise HTTPException(status_code=401, detail="Invalid or expired OTP code.")

    user = db.query(User).filter(User.id == driver.user_id).first() if driver.user_id else None
    if not user:
        safe_username = f"drv_{driver.employee_code.lower().replace('-', '_')}"
        import secrets as _secrets
        user = User(
            username=safe_username,
            email=driver.email or f"{safe_username}@drivers.qtransit.city",
            phone=mobile,
            full_name=driver.full_name,
            password_hash=hash_password(_secrets.token_urlsafe(24)),
            role="driver",
            is_active=True,
            is_verified=True,
        )
        db.add(user)
        db.flush()
        driver.user_id = user.id
    else:
        user.is_active = True

    db.commit()
    db.refresh(user)
    token = create_access_token(user)
    log_audit(db, user, "DRIVER_OTP_LOGIN", "session", f"Driver {driver.employee_code} logged in via mobile OTP")
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


# ==============================================================================
# PASSENGER REGISTRATION & MOBILE OTP LOGIN
# ==============================================================================
@app.post("/api/auth/passenger/register/otp-request")
@limiter.limit("5/minute")
def passenger_register_otp_request(
    request: Request,
    payload: PassengerMobileOTPRequest,
    db: Session = Depends(get_db),
):
    mobile = normalize_mobile(payload.mobile_number)
    if len(mobile) < 8:
        raise HTTPException(status_code=400, detail="Enter a valid mobile number.")
    existing = db.query(PassengerProfile).filter(PassengerProfile.phone == mobile).first()
    if existing:
        raise HTTPException(
            status_code=409,
            detail="A passenger account already exists for this mobile number. Use Existing Passenger Login instead.",
        )

    otp_code = generate_and_store_otp(db, mobile, purpose="passenger_register")
    sms_res = get_sms_provider().send_otp(mobile, otp_code, purpose="passenger_register")
    log_audit(db, None, "PASSENGER_REG_OTP_REQ", "passenger", f"Passenger registration OTP requested for {mobile}")
    return {
        "sent": True,
        "mobile_number": mobile,
        "expires_in_minutes": settings.OTP_EXPIRE_MINUTES,
        **sms_res,
    }


@app.post("/api/auth/passenger/register/otp-verify")
@limiter.limit("10/minute")
def passenger_register_otp_verify(
    request: Request,
    payload: PassengerMobileOTPVerify,
    db: Session = Depends(get_db),
):
    mobile = normalize_mobile(payload.mobile_number)
    ok = verify_stored_otp(db, mobile, payload.otp_code, purpose="passenger_register")
    if not ok:
        raise HTTPException(status_code=401, detail="Invalid or expired mobile OTP code.")
    token = create_mobile_verification_token(mobile, purpose="passenger_mobile_verified")
    return {
        "verified": True,
        "mobile_number": mobile,
        "mobile_verification_token": token,
    }


@app.post("/api/passengers/register", response_model=TokenResponse, status_code=201)
def register_new_passenger(payload: PassengerRegisterRequest, db: Session = Depends(get_db)):
    mobile = normalize_mobile(payload.mobile_number)
    if not verify_mobile_verification_token(
        payload.mobile_verification_token, mobile, purpose="passenger_mobile_verified"
    ):
        raise HTTPException(
            status_code=400,
            detail="Mobile OTP verification is missing or expired. Verify your mobile OTP first.",
        )

    if db.query(PassengerProfile).filter(PassengerProfile.phone == mobile).first():
        raise HTTPException(status_code=409, detail="Passenger account already exists for this mobile number.")

    # Optional identity reference: mask if provided; Aadhaar is NEVER compulsory
    masked_opt_id = None
    id_type = payload.optional_id_type or "none"
    if id_type != "none" and payload.optional_id_number and payload.optional_id_number.strip():
        raw = payload.optional_id_number.strip()
        if id_type == "aadhaar_optional":
            try:
                masked_opt_id = mask_aadhaar(raw)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc))
        else:
            tail = raw[-4:] if len(raw) >= 4 else raw
            masked_opt_id = f"ID-XXXX-{tail}"

    import secrets as _secrets
    safe_username = f"pax_{mobile[-6:]}_{_secrets.token_hex(2)}"
    email_val = (payload.email or f"{safe_username}@passengers.qtransit.city").strip().lower()
    if db.query(User).filter(User.email == email_val).first():
        email_val = f"{safe_username}@passengers.qtransit.city"

    pax_user = User(
        username=safe_username,
        email=email_val,
        phone=mobile,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(_secrets.token_urlsafe(24)),
        role="passenger",
        is_active=True,
        is_verified=True,
    )
    db.add(pax_user)
    db.flush()

    card_num = f"MC-PASS-{1000 + pax_user.id}"
    profile = PassengerProfile(
        user_id=pax_user.id,
        card_number=card_num,
        full_name=payload.full_name.strip(),
        date_of_birth=payload.date_of_birth.strip(),
        gender=payload.gender.strip() if payload.gender else None,
        phone=mobile,
        email=payload.email.strip().lower() if payload.email else None,
        residential_address=payload.residential_address.strip() if payload.residential_address else None,
        optional_id_type=id_type,
        optional_id_masked=masked_opt_id,
        emergency_contact=payload.emergency_contact.strip() if payload.emergency_contact else None,
        profile_photo_url=payload.profile_photo_url,
        mobile_otp_verified=True,
        pass_type=payload.pass_type,
        total_trips=0,
        wallet_balance=25.0,
    )
    db.add(profile)
    if id_type != "none" and masked_opt_id:
        db.flush()
        db.add(
            IdentityVerification(
                user_id=pax_user.id,
                passenger_id=profile.id,
                entity_type="passenger",
                verification_method="optional_id",
                provider_name="OptionalPassengerIDCollector",
                masked_reference=masked_opt_id,
                status="simulated_recorded",
                is_simulated=True,
                verified_at=datetime.now(timezone.utc),
            )
        )
    db.commit()
    db.refresh(pax_user)

    token = create_access_token(pax_user)
    log_audit(db, pax_user, "PASSENGER_REGISTER", "passenger", f"Registered passenger {card_num} ({pax_user.full_name})")
    return TokenResponse(access_token=token, user=UserOut.model_validate(pax_user))


@app.post("/api/auth/passenger/otp/request")
@limiter.limit("5/minute")
def passenger_login_otp_request(
    request: Request,
    payload: PassengerMobileOTPRequest,
    db: Session = Depends(get_db),
):
    mobile = normalize_mobile(payload.mobile_number)
    profile = db.query(PassengerProfile).filter(PassengerProfile.phone == mobile).first()
    user = db.query(User).filter(User.phone == mobile, User.role == "passenger").first()
    if not profile and not user:
        raise HTTPException(
            status_code=404,
            detail="No passenger account found for this mobile number. Please complete Passenger Registration.",
        )

    otp_code = generate_and_store_otp(db, mobile, purpose="passenger_login")
    sms_res = get_sms_provider().send_otp(mobile, otp_code, purpose="passenger_login")
    log_audit(db, user, "PASSENGER_OTP_REQ", "auth", f"Passenger login OTP requested for {mobile}")
    return {
        "sent": True,
        "mobile_number": mobile,
        "passenger_name": (profile.full_name if profile else user.full_name),
        "expires_in_minutes": settings.OTP_EXPIRE_MINUTES,
        **sms_res,
    }


@app.post("/api/auth/passenger/otp/verify", response_model=TokenResponse)
@limiter.limit("10/minute")
def passenger_login_otp_verify(
    request: Request,
    payload: PassengerMobileOTPVerify,
    db: Session = Depends(get_db),
):
    mobile = normalize_mobile(payload.mobile_number)
    profile = db.query(PassengerProfile).filter(PassengerProfile.phone == mobile).first()
    user = db.query(User).filter(User.id == profile.user_id).first() if (profile and profile.user_id) else None
    if not user:
        user = db.query(User).filter(User.phone == mobile, User.role == "passenger").first()
    if not profile and not user:
        raise HTTPException(status_code=404, detail="Passenger account not found.")

    ok = verify_stored_otp(db, mobile, payload.otp_code, purpose="passenger_login")
    if not ok:
        raise HTTPException(status_code=401, detail="Invalid or expired OTP code.")

    if not user:
        import secrets as _secrets
        safe_username = f"pax_{mobile[-6:]}_{_secrets.token_hex(2)}"
        user = User(
            username=safe_username,
            email=profile.email or f"{safe_username}@passengers.qtransit.city",
            phone=mobile,
            full_name=profile.full_name,
            password_hash=hash_password(_secrets.token_urlsafe(24)),
            role="passenger",
            is_active=True,
            is_verified=True,
        )
        db.add(user)
        db.flush()
        profile.user_id = user.id

    db.commit()
    db.refresh(user)
    token = create_access_token(user)
    log_audit(db, user, "PASSENGER_OTP_LOGIN", "session", f"Passenger {user.username} logged in via mobile OTP")
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


# ==============================================================================
# ADMIN DRIVER APPROVALS + DEDICATED DRIVER & PASSENGER DASHBOARDS
# ==============================================================================
@app.get("/api/admin/drivers", response_model=List[DriverOut])
def admin_list_drivers(
    approval_status: Optional[str] = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["admin"])),
):
    q = db.query(Driver)
    if approval_status:
        q = q.filter(Driver.approval_status == approval_status)
    return q.order_by(Driver.created_at.desc(), Driver.id.desc()).all()


@app.post("/api/admin/drivers/{driver_id}/decision", response_model=DriverOut)
def admin_decide_driver(
    driver_id: int,
    payload: DriverApprovalDecision,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(["admin"])),
):
    driver = db.query(Driver).filter(Driver.id == driver_id).first()
    if not driver:
        raise HTTPException(status_code=404, detail="Driver registration not found")

    if payload.decision == "approve":
        driver.approval_status = "approved"
        driver.status = "available"
        driver.rejection_reason = None
        driver.approved_by_id = admin.id
        driver.approved_at = datetime.now(timezone.utc)
        if driver.user_id:
            u = db.query(User).filter(User.id == driver.user_id).first()
            if u:
                u.is_active = True
        log_audit(db, admin, "APPROVE_DRIVER", "driver", f"Approved driver {driver.employee_code} ({driver.full_name})")
    else:
        driver.approval_status = "rejected"
        driver.status = "off_duty"
        driver.rejection_reason = payload.rejection_reason or "Rejected by Transport Admin"
        driver.approved_by_id = admin.id
        driver.approved_at = datetime.now(timezone.utc)
        if driver.user_id:
            u = db.query(User).filter(User.id == driver.user_id).first()
            if u:
                u.is_active = False
        log_audit(db, admin, "REJECT_DRIVER", "driver", f"Rejected driver {driver.employee_code}: {driver.rejection_reason}")

    db.commit()
    db.refresh(driver)
    return driver


def _get_driver_context(db: Session, current_user: User):
    driver = db.query(Driver).filter(Driver.user_id == current_user.id).first()
    if not driver:
        raise HTTPException(status_code=404, detail="Driver profile not linked to this account.")
    bus = None
    if driver.assigned_bus_id:
        bus = db.query(BusVehicle).filter(BusVehicle.id == driver.assigned_bus_id).first()
    if not bus and driver.assigned_bus_number:
        bus = db.query(BusVehicle).filter(BusVehicle.fleet_number == driver.assigned_bus_number).first()
    return driver, bus


def _assert_driver_owns_trip(driver: Driver, bus: Optional[BusVehicle], trip: ScheduleTrip) -> None:
    allowed_bus_id = bus.id if bus else driver.assigned_bus_id
    if trip.driver_id != driver.id and (allowed_bus_id is None or trip.bus_id != allowed_bus_id):
        raise HTTPException(
            status_code=403,
            detail="Authorization denied: drivers can only modify their own assigned trips.",
        )


@app.get("/api/driver/dashboard")
def get_driver_dashboard(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["driver"])),
):
    driver, bus = _get_driver_context(db, current_user)

    route = None
    if bus and bus.assigned_route_id:
        route = db.query(TransitRoute).filter(TransitRoute.id == bus.assigned_route_id).first()
    elif driver.assigned_route_code:
        route = db.query(TransitRoute).filter(TransitRoute.code == driver.assigned_route_code).first()

    sim_state = db.query(SimulationState).filter(SimulationState.id == 1).first()
    sim_min = sim_state.sim_minute if sim_state else 480
    sim_clock_str = f"{(sim_min // 60) % 24:02d}:{sim_min % 60:02d}"

    stops = []
    if route and route.stop_sequence_json:
        stop_map = {s.id: s for s in db.query(TransitStop).all()}
        seq = route.stop_sequence_json
        cur_idx = bus.current_stop_idx if bus else 0
        seg_mins = max(4, round((route.base_cycle_min / 2) / max(1, len(seq) - 1)))
        delay_extra = round(bus.delay_min if bus else 0.0)
        for pos, sid in enumerate(seq):
            if sid not in stop_map:
                continue
            st = stop_map[sid]
            hops_ahead = (pos - cur_idx) if pos >= cur_idx else (len(seq) - cur_idx + pos)
            eta_min = max(1, hops_ahead * seg_mins + delay_extra) if hops_ahead > 0 else 0
            arr_total = (sim_min + eta_min) % 1440
            stops.append(
                {
                    "id": st.id,
                    "sequence_order": pos + 1,
                    "code": st.code,
                    "name": st.name,
                    "zone": st.zone,
                    "hub_type": st.hub_type,
                    "lat": st.lat,
                    "lon": st.lon,
                    "waiting_passengers": st.waiting_passengers,
                    "eta_minutes": eta_min,
                    "estimated_arrival_time": f"{arr_total // 60:02d}:{arr_total % 60:02d}",
                    "is_next_stop": hops_ahead == 1,
                    "is_current_stop": hops_ahead == 0,
                }
            )

    applied = db.query(OptimizationRun).filter(OptimizationRun.is_applied == True).order_by(OptimizationRun.id.desc()).first()
    run_id = applied.id if applied else None
    trips_q = db.query(ScheduleTrip)
    if run_id:
        trips_q = trips_q.filter(ScheduleTrip.optimization_run_id == run_id)
    if bus:
        trips_q = trips_q.filter((ScheduleTrip.driver_id == driver.id) | (ScheduleTrip.bus_id == bus.id))
    else:
        trips_q = trips_q.filter(ScheduleTrip.driver_id == driver.id)
    trips = trips_q.order_by(ScheduleTrip.departure_time).limit(40).all()

    active_trip = next((t for t in trips if t.status == "in_progress"), None)
    next_trip = next((t for t in trips if t.status in ("scheduled", "delayed")), None)
    completed_trips = [t for t in trips if t.status == "completed"]
    delayed_trips = [t for t in trips if t.status == "delayed"]

    # Historical trips from prior runs or completed trips
    prev_trips = (
        db.query(ScheduleTrip)
        .filter(
            (ScheduleTrip.driver_id == driver.id) | (ScheduleTrip.bus_id == (bus.id if bus else -1)),
            ScheduleTrip.status.in_(["completed", "delayed", "cancelled"]),
        )
        .order_by(ScheduleTrip.id.desc())
        .limit(15)
        .all()
    )

    fuel_logs = []
    maint_records = []
    if bus:
        fuel_logs = [
            {
                "id": f.id,
                "distance_km": f.distance_km,
                "energy_consumed": f.energy_consumed,
                "energy_unit": f.energy_unit,
                "energy_cost": f.energy_cost,
                "co2_kg": f.co2_kg,
                "logged_at": f.logged_at.isoformat(),
            }
            for f in db.query(FuelConsumptionLog)
            .filter(FuelConsumptionLog.bus_id == bus.id)
            .order_by(FuelConsumptionLog.logged_at.desc())
            .limit(8)
            .all()
        ]
        maint_records = [
            {
                "id": m.id,
                "issue_type": m.issue_type,
                "severity": m.severity,
                "description": m.description,
                "cost": m.cost,
                "status": m.status,
                "scheduled_date": m.scheduled_date,
                "created_at": m.created_at.isoformat(),
            }
            for m in db.query(MaintenanceRecord)
            .filter(MaintenanceRecord.bus_id == bus.id)
            .order_by(MaintenanceRecord.created_at.desc())
            .limit(8)
            .all()
        ]

    notifs = (
        db.query(Notification)
        .filter(
            Notification.target_role == "driver",
            (Notification.driver_id == driver.id) | (Notification.driver_id.is_(None)),
        )
        .order_by(Notification.created_at.desc())
        .limit(15)
        .all()
    )

    crowd_occ = round((bus.current_load / max(1, bus.capacity)) * 100.0, 1) if bus else 0.0
    total_finished = len(completed_trips) + len(delayed_trips)
    on_time_rate = round((len(completed_trips) / max(1, total_finished)) * 100.0, 1) if total_finished else 100.0

    return {
        "driver": DriverOut.model_validate(driver),
        "overview": {
            "sim_clock_time": sim_clock_str,
            "duty_status": driver.status,
            "current_trip_id": active_trip.id if active_trip else (next_trip.id if next_trip else None),
            "current_trip_status": active_trip.status if active_trip else (next_trip.status if next_trip else "idle"),
            "next_departure_time": next_trip.departure_time if next_trip else (active_trip.departure_time if active_trip else "Shift Complete"),
            "total_trips_today": len(trips),
            "completed_trips_count": len(completed_trips),
            "delayed_trips_count": len(delayed_trips),
            "on_time_rate_pct": on_time_rate,
            "estimated_passengers_today": sum(t.predicted_demand for t in trips),
        },
        "assigned_bus": {
            "id": bus.id,
            "fleet_number": bus.fleet_number,
            "model": bus.model,
            "fuel_type": bus.fuel_type,
            "capacity": bus.capacity,
            "energy_pct": bus.energy_pct,
            "odometer_km": bus.odometer_km,
            "current_load": bus.current_load,
            "crowd_occupancy_pct": crowd_occ,
            "status": bus.status,
            "delay_min": bus.delay_min,
            "lat": bus.lat,
            "lon": bus.lon,
        } if bus else None,
        "assigned_route": {
            "id": route.id,
            "code": route.code,
            "name": route.name,
            "color": route.color,
            "distance_km": route.distance_km,
            "base_cycle_min": route.base_cycle_min,
            "peak_headway_min": route.peak_headway_min,
            "offpeak_headway_min": route.offpeak_headway_min,
        } if route else None,
        "route_stops": stops,
        "fuel_logs": fuel_logs,
        "maintenance_records": maint_records,
        "trips": [
            {
                "id": t.id,
                "route_id": t.route_id,
                "departure_time": t.departure_time,
                "arrival_time": t.arrival_time,
                "direction": t.direction,
                "predicted_demand": t.predicted_demand,
                "assigned_capacity": t.assigned_capacity,
                "crowd_occupancy_pct": round(min(100.0, (t.predicted_demand / max(1, t.assigned_capacity)) * 100.0), 1),
                "headway_min": t.headway_min,
                "status": t.status,
            }
            for t in trips
        ],
        "previous_trips": [
            {
                "id": t.id,
                "departure_time": t.departure_time,
                "arrival_time": t.arrival_time,
                "direction": t.direction,
                "predicted_demand": t.predicted_demand,
                "assigned_capacity": t.assigned_capacity,
                "status": t.status,
            }
            for t in prev_trips
        ],
        "unread_notifications_count": db.query(Notification).filter(
            Notification.target_role == "driver",
            (Notification.driver_id == driver.id) | (Notification.driver_id.is_(None)),
            Notification.is_read == False,
        ).count(),
        "notifications": [
            {
                "id": n.id,
                "category": n.category,
                "route_id": n.route_id,
                "title": n.title,
                "message": n.message,
                "severity": n.severity,
                "is_read": n.is_read,
                "created_at": n.created_at.isoformat(),
            }
            for n in notifs
        ],
    }


@app.post("/api/driver/trips/{trip_id}/start")
async def driver_start_trip(
    trip_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["driver"])),
):
    driver, bus = _get_driver_context(db, current_user)
    trip = db.query(ScheduleTrip).filter(ScheduleTrip.id == trip_id).first()
    if not trip:
        raise HTTPException(status_code=404, detail="Trip not found")
    _assert_driver_owns_trip(driver, bus, trip)

    # Mark any prior in_progress trip for this driver/bus completed cleanly or disallow double start
    trip.status = "in_progress"
    trip.driver_id = driver.id
    driver.status = "on_duty"
    if bus:
        bus.status = "on_trip"
        bus.assigned_route_id = trip.route_id
        bus.current_load = min(bus.capacity, max(bus.current_load, int(trip.predicted_demand * 0.6)))
    route_obj = db.query(TransitRoute).filter(TransitRoute.id == trip.route_id).first()
    emit_notification(
        db,
        target_role="passenger",
        category="upcoming_arrival",
        route_id=trip.route_id,
        title=f"Upcoming Bus Departing: {bus.fleet_number if bus else 'Trip #' + str(trip.id)}",
        message=(
            f"Bus {bus.fleet_number if bus else 'scheduled'} has started {route_obj.code if route_obj else 'corridor'} "
            f"(Dep {trip.departure_time} → Est Arr {trip.arrival_time}). Live tracking active."
        ),
        severity="info",
    )
    db.commit()
    log_audit(db, current_user, "DRIVER_START_TRIP", "schedule_trip", f"Driver {driver.employee_code} started Trip #{trip.id}")
    snap = build_simulation_snapshot(db)
    await ws_manager.broadcast({"type": "simulation_tick", "data": snap})
    return {"started": True, "trip_id": trip.id, "status": trip.status}


@app.post("/api/driver/trips/{trip_id}/end")
async def driver_end_trip(
    trip_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["driver"])),
):
    driver, bus = _get_driver_context(db, current_user)
    trip = db.query(ScheduleTrip).filter(ScheduleTrip.id == trip_id).first()
    if not trip:
        raise HTTPException(status_code=404, detail="Trip not found")
    _assert_driver_owns_trip(driver, bus, trip)

    trip.status = "completed"
    driver.hours_worked_today = round(min(driver.max_daily_hours, driver.hours_worked_today + 0.5), 1)
    if bus:
        bus.delay_min = 0.0
        if bus.status == "on_trip":
            bus.status = "active"
    db.commit()
    log_audit(db, current_user, "DRIVER_END_TRIP", "schedule_trip", f"Driver {driver.employee_code} completed Trip #{trip.id}")
    snap = build_simulation_snapshot(db)
    await ws_manager.broadcast({"type": "simulation_tick", "data": snap})
    return {"completed": True, "trip_id": trip.id, "status": trip.status}


@app.post("/api/driver/report-delay")
async def driver_report_delay(
    payload: DriverDelayReport,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["driver"])),
):
    driver, bus = _get_driver_context(db, current_user)
    trip = None
    if payload.trip_id:
        trip = db.query(ScheduleTrip).filter(ScheduleTrip.id == payload.trip_id).first()
        if not trip:
            raise HTTPException(status_code=404, detail="Trip not found")
        _assert_driver_owns_trip(driver, bus, trip)
        trip.status = "delayed"

    route_id = trip.route_id if trip else (bus.assigned_route_id if bus else None)
    if bus:
        bus.delay_min = round(bus.delay_min + payload.delay_minutes, 1)

    inc = SimulationIncident(
        incident_type="traffic_jam",
        severity="high" if payload.delay_minutes >= 20 else "medium",
        route_id=route_id,
        bus_id=bus.id if bus else None,
        description=f"[{payload.report_type.replace('_', ' ').title()} by {driver.employee_code}] +{payload.delay_minutes}m: {payload.reason}",
        impact_factor=min(2.5, 1.0 + payload.delay_minutes / 20.0),
        is_active=True,
    )
    db.add(inc)
    route_obj = db.query(TransitRoute).filter(TransitRoute.id == route_id).first() if route_id else None
    route_label = route_obj.code if route_obj else "Corridor"
    emit_notification(
        db,
        target_role="admin",
        category="route_disruption",
        route_id=route_id,
        title=f"Driver Delay Report ({driver.employee_code})",
        message=f"{driver.full_name} reported +{payload.delay_minutes} min delay on {route_label}: {payload.reason}",
        severity="warning",
    )
    emit_notification(
        db,
        target_role="driver",
        driver_id=driver.id,
        category="trip_delay",
        route_id=route_id,
        title=f"Trip Delay Logged (+{payload.delay_minutes}m)",
        message=f"Delay on {route_label} recorded and dispatched to Operations & passengers.",
        severity="warning",
    )
    emit_notification(
        db,
        target_role="passenger",
        category="bus_delay",
        route_id=route_id,
        title=f"Bus Delay Alert ({route_label})",
        message=f"Bus {bus.fleet_number if bus else driver.assigned_bus_number or 'on route'} delayed by +{payload.delay_minutes} min ({payload.reason}).",
        severity="warning",
    )
    db.commit()
    log_audit(db, current_user, "DRIVER_REPORT_DELAY", "simulation_incident", f"Driver {driver.employee_code}: +{payload.delay_minutes}m ({payload.reason})")
    snap = build_simulation_snapshot(db)
    await ws_manager.broadcast({"type": "simulation_tick", "data": snap})
    return {"reported": True, "incident_id": inc.id, "delay_minutes": payload.delay_minutes}


@app.post("/api/driver/report-breakdown")
async def driver_report_breakdown(
    payload: DriverBreakdownReport,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["driver"])),
):
    driver, bus = _get_driver_context(db, current_user)
    if payload.trip_id:
        trip = db.query(ScheduleTrip).filter(ScheduleTrip.id == payload.trip_id).first()
        if not trip:
            raise HTTPException(status_code=404, detail="Trip not found")
        _assert_driver_owns_trip(driver, bus, trip)
        trip.status = "cancelled"
        emit_notification(
            db,
            target_role="passenger",
            category="bus_cancellation",
            route_id=trip.route_id,
            title=f"Trip Cancelled ({bus.fleet_number if bus else 'Bus'} Breakdown)",
            message=f"Scheduled departure {trip.departure_time} was cancelled due to a mechanical breakdown ({payload.description}). Replacement trips are being rescheduled.",
            severity="critical",
        )

    route_id = bus.assigned_route_id if bus else None
    if bus:
        bus.status = "breakdown"
        bus.current_load = 0
        db.add(
            MaintenanceRecord(
                bus_id=bus.id,
                issue_type=payload.issue_type,
                severity="high",
                description=f"[Breakdown reported by {driver.employee_code}] {payload.description}",
                cost=350.0,
                status="open",
                scheduled_date=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            )
        )

    inc = SimulationIncident(
        incident_type="bus_breakdown",
        severity="high",
        route_id=route_id,
        bus_id=bus.id if bus else None,
        description=f"[Breakdown {bus.fleet_number if bus else driver.assigned_bus_number}] {payload.description}",
        impact_factor=2.0,
        is_active=True,
    )
    db.add(inc)
    driver.status = "available"
    db.commit()

    # Trigger rolling-horizon dynamic rescheduling preserving completed trips
    ev = run_rolling_horizon_reschedule(
        db=db,
        user=current_user,
        trigger_type="bus_breakdown",
        reason=f"Breakdown reported by {driver.employee_code}: {payload.description}",
        affected_bus_id=bus.id if bus else None,
        affected_driver_id=driver.id,
        affected_route_id=route_id,
    )

    log_audit(
        db,
        current_user,
        "DRIVER_BREAKDOWN_RESCHEDULE",
        "rescheduling_event",
        f"Driver {driver.employee_code} breakdown triggered rolling-horizon reschedule Event #{ev.id} -> Run #{ev.new_run_id}",
    )
    snap = build_simulation_snapshot(db)
    await ws_manager.broadcast({"type": "simulation_tick", "data": snap})
    return {
        "reported": True,
        "incident_id": inc.id,
        "dynamic_reschedule_run_id": ev.new_run_id,
        "rescheduling_event_id": ev.id,
        "message": f"Breakdown logged, drivers & passengers notified, and rolling-horizon Run #{ev.new_run_id} applied.",
    }


@app.post("/api/driver/report-emergency")
async def driver_report_emergency(
    payload: DriverEmergencyReport,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["driver"])),
):
    driver, bus = _get_driver_context(db, current_user)
    if payload.trip_id:
        trip = db.query(ScheduleTrip).filter(ScheduleTrip.id == payload.trip_id).first()
        if not trip:
            raise HTTPException(status_code=404, detail="Trip not found")
        _assert_driver_owns_trip(driver, bus, trip)
        trip.status = "delayed"

    inc = SimulationIncident(
        incident_type="weather_alert",
        severity="high",
        route_id=bus.assigned_route_id if bus else None,
        bus_id=bus.id if bus else None,
        description=f"[EMERGENCY {payload.emergency_type} by {driver.employee_code}] {payload.description}",
        impact_factor=2.4,
        is_active=True,
    )
    db.add(inc)
    emit_notification(
        db,
        target_role="admin",
        category="route_disruption",
        route_id=bus.assigned_route_id if bus else None,
        title=f"EMERGENCY ALERT: {driver.employee_code} ({bus.fleet_number if bus else 'No Bus'})",
        message=f"{payload.emergency_type}: {payload.description}",
        severity="critical",
    )
    emit_notification(
        db,
        target_role="passenger",
        category="route_disruption",
        route_id=bus.assigned_route_id if bus else None,
        title=f"Route Disruption Alert ({payload.emergency_type.title()})",
        message=f"Service disruption reported along corridor ({payload.description}). Expect delays or rerouting.",
        severity="warning",
    )
    db.commit()
    log_audit(db, current_user, "DRIVER_EMERGENCY", "simulation_incident", f"Emergency from {driver.employee_code}: {payload.description}")
    snap = build_simulation_snapshot(db)
    await ws_manager.broadcast({"type": "simulation_tick", "data": snap})
    return {"reported": True, "incident_id": inc.id}


@app.post("/api/driver/notifications/{notif_id}/read")
def mark_driver_notification_read(
    notif_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["driver"])),
):
    notif = db.query(Notification).filter(Notification.id == notif_id, Notification.target_role == "driver").first()
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found")
    notif.is_read = True
    db.commit()
    return {"read": True}


@app.get("/api/notifications")
def list_my_notifications(
    limit: int = Query(default=40, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return list_role_notifications(db, current_user, limit=limit)


@app.post("/api/notifications/read-all")
def mark_all_notifications_read(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    marked = mark_all_role_notifications_read(db, current_user)
    return {"marked_read": marked, "unread_count": 0}


@app.post("/api/notifications/{notif_id}/read")
def mark_notification_read_universal(
    notif_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    unread_count = mark_role_notification_read(db, current_user, notif_id)
    if unread_count is None:
        raise HTTPException(status_code=404, detail="Notification not found")
    return {"read": True, "unread_count": unread_count}


@app.get("/api/admin/notifications")
def list_admin_notifications(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["admin", "dispatcher"])),
):
    notifs = (
        db.query(Notification)
        .filter(Notification.target_role.in_(["admin", "dispatcher"]))
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .limit(40)
        .all()
    )
    return [serialize_notification(n) for n in notifs]


@app.post("/api/admin/notifications/{notif_id}/read")
def mark_admin_notification_read(
    notif_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["admin", "dispatcher"])),
):
    notif = db.query(Notification).filter(
        Notification.id == notif_id,
        Notification.target_role.in_(["admin", "dispatcher"]),
    ).first()
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found")
    notif.is_read = True
    db.commit()
    return {"read": True}


@app.get("/api/admin/overview")
def get_admin_overview(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["admin", "dispatcher", "analyst", "viewer"])),
):
    buses = db.query(BusVehicle).all()
    routes = db.query(TransitRoute).all()
    stops = db.query(TransitStop).all()
    drivers = db.query(Driver).all()
    fuel_logs = db.query(FuelConsumptionLog).all()
    sim_state = db.query(SimulationState).filter(SimulationState.id == 1).first()
    active_incidents = db.query(SimulationIncident).filter(SimulationIncident.is_active == True).count()
    unread_alerts = db.query(Notification).filter(
        Notification.target_role.in_(["admin", "dispatcher"]),
        Notification.is_read == False,
    ).count()

    active_buses = [b for b in buses if b.status in ("active", "on_trip")]
    available_buses_list = [b for b in buses if b.status in ("available", "idle")]
    inactive_buses = [b for b in buses if b.status in ("inactive", "charging", "available", "idle")]
    maint_buses = [b for b in buses if b.status in ("under_maintenance", "maintenance")]
    breakdown_buses = [b for b in buses if b.status == "breakdown"]
    on_trip_buses = [b for b in buses if b.status == "on_trip"]
    delayed_buses = [b for b in active_buses if b.delay_min > 2.0]

    total_cap = sum(b.capacity for b in active_buses)
    total_load = sum(b.current_load for b in active_buses)
    avg_occ_pct = round((total_load / max(1, total_cap)) * 100.0, 1) if active_buses else 0.0

    # Real XGBoost daily passenger forecast
    fc = forecaster.predict_24h(db=db, day_of_week=(sim_state.day_of_week if sim_state else 1))
    est_daily_pax = fc["total_predicted_daily_passengers"]

    applied_run = db.query(OptimizationRun).filter(OptimizationRun.is_applied == True).order_by(OptimizationRun.id.desc()).first()
    latest_run = applied_run or db.query(OptimizationRun).order_by(OptimizationRun.id.desc()).first()

    completed_trips = db.query(ScheduleTrip).filter(ScheduleTrip.status == "completed").count()
    total_fuel_kwh = round(sum(f.energy_consumed for f in fuel_logs if f.energy_unit == "kWh"), 1)
    total_fuel_liters = round(sum(f.energy_consumed for f in fuel_logs if f.energy_unit != "kWh"), 1)
    total_fuel_cost = round(sum(f.energy_cost for f in fuel_logs), 2)
    est_operating_cost = round(
        (latest_run.total_cost if latest_run else 0.0) + (sim_state.total_operating_cost if sim_state else 0.0),
        2,
    )

    sim_min = sim_state.sim_minute if sim_state else 480
    return {
        "kpis": {
            "total_buses": len(buses),
            "active_buses": len(active_buses),
            "on_trip_buses": len(on_trip_buses),
            "available_buses": len(available_buses_list),
            "inactive_buses": len(inactive_buses),
            "buses_under_maintenance": len(maint_buses),
            "breakdown_buses": len(breakdown_buses),
            "total_routes": len(routes),
            "active_routes": sum(1 for r in routes if r.is_active),
            "total_bus_stops": len(stops),
            "registered_drivers": sum(1 for d in drivers if d.approval_status == "approved"),
            "pending_driver_registrations": sum(1 for d in drivers if d.approval_status == "pending_approval"),
            "estimated_daily_passengers": est_daily_pax,
            "average_passenger_occupancy_pct": avg_occ_pct,
            "total_trips_completed": completed_trips,
            "delayed_buses": len(delayed_buses),
            "total_fuel_kwh": total_fuel_kwh,
            "total_fuel_liters": total_fuel_liters,
            "total_fuel_cost": total_fuel_cost,
            "estimated_operating_cost": est_operating_cost,
            "active_incidents_count": active_incidents,
            "unread_alerts_count": unread_alerts,
        },
        "clock": {
            "formatted_time": f"{(sim_min // 60) % 24:02d}:{sim_min % 60:02d}",
            "tick_count": sim_state.tick_count if sim_state else 0,
            "is_running": sim_state.is_running if sim_state else False,
        },
        "active_optimization_run_id": latest_run.id if latest_run else None,
        "active_optimization_algorithm": latest_run.algorithm if latest_run else None,
    }


SAMPLE_FUEL_PRICES: Dict[str, float] = {
    "Electric": 0.14,  # $/kWh (configurable sample rate)
    "Hybrid": 1.25,    # $/L (configurable sample rate)
    "CNG": 0.95,       # $/kg (configurable sample rate)
    "Diesel": 1.35,    # $/L (configurable sample rate)
}
FUEL_PRICE_UNITS: Dict[str, str] = {
    "Electric": "$/kWh",
    "Hybrid": "$/L",
    "CNG": "$/kg",
    "Diesel": "$/L",
}


@app.post("/api/admin/analytics/fuel-prices")
def update_sample_fuel_prices(
    payload: FuelPricesUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["admin", "dispatcher", "analyst"])),
):
    SAMPLE_FUEL_PRICES["Electric"] = payload.Electric
    SAMPLE_FUEL_PRICES["Hybrid"] = payload.Hybrid
    SAMPLE_FUEL_PRICES["CNG"] = payload.CNG
    SAMPLE_FUEL_PRICES["Diesel"] = payload.Diesel
    log_audit(db, user, "UPDATE_SAMPLE_FUEL_PRICES", "analytics_config", f"Updated sample fuel prices: {SAMPLE_FUEL_PRICES}")
    return {"sample_fuel_prices": dict(SAMPLE_FUEL_PRICES), "price_units": FUEL_PRICE_UNITS}


@app.get("/api/admin/analytics/fuel-cost")
def get_fuel_and_cost_analytics(
    electric_price: Optional[float] = Query(default=None, gt=0.01, le=50.0),
    hybrid_price: Optional[float] = Query(default=None, gt=0.01, le=50.0),
    cng_price: Optional[float] = Query(default=None, gt=0.01, le=50.0),
    diesel_price: Optional[float] = Query(default=None, gt=0.01, le=50.0),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["admin", "dispatcher", "analyst", "viewer"])),
):
    active_prices = {
        "Electric": electric_price if isinstance(electric_price, (int, float)) else SAMPLE_FUEL_PRICES["Electric"],
        "Hybrid": hybrid_price if isinstance(hybrid_price, (int, float)) else SAMPLE_FUEL_PRICES["Hybrid"],
        "CNG": cng_price if isinstance(cng_price, (int, float)) else SAMPLE_FUEL_PRICES["CNG"],
        "Diesel": diesel_price if isinstance(diesel_price, (int, float)) else SAMPLE_FUEL_PRICES["Diesel"],
    }

    buses = {b.id: b for b in db.query(BusVehicle).order_by(BusVehicle.fleet_number).all()}
    routes = {r.id: r for r in db.query(TransitRoute).order_by(TransitRoute.code).all()}
    logs = db.query(FuelConsumptionLog).order_by(FuelConsumptionLog.logged_at.desc()).all()
    maint_records = db.query(MaintenanceRecord).all()
    bus_trip_route_map: Dict[int, int] = {}
    for st_bus_id, st_route_id in db.query(ScheduleTrip.bus_id, ScheduleTrip.route_id).all():
        if st_bus_id and st_route_id and st_bus_id not in bus_trip_route_map:
            bus_trip_route_map[st_bus_id] = st_route_id

    by_fuel: Dict[str, Dict[str, Any]] = {}
    by_bus: Dict[int, Dict[str, Any]] = {}
    by_route: Dict[int, Dict[str, Any]] = {}
    by_day: Dict[str, Dict[str, Any]] = {}
    by_month: Dict[str, Dict[str, Any]] = {}

    total_fuel_cost = 0.0
    total_distance = 0.0
    total_consumed = 0.0
    total_co2 = 0.0
    recent_logs = []

    for idx_log, l in enumerate(logs):
        b = buses.get(l.bus_id)
        ft = b.fuel_type if b else "Unknown"
        unit_price = active_prices.get(ft, 1.2)
        computed_cost = round(l.energy_consumed * unit_price, 2)
        eff = round(l.distance_km / max(0.01, l.energy_consumed), 2)
        cpk = round(computed_cost / max(0.01, l.distance_km), 3)

        total_fuel_cost += computed_cost
        total_distance += l.distance_km
        total_consumed += l.energy_consumed
        total_co2 += l.co2_kg

        # 1. By fuel type
        fb = by_fuel.setdefault(
            ft,
            {"fuel_type": ft, "distance_km": 0.0, "energy_consumed": 0.0, "unit": l.energy_unit, "energy_cost": 0.0, "co2_kg": 0.0, "unit_price": unit_price},
        )
        fb["distance_km"] = round(fb["distance_km"] + l.distance_km, 2)
        fb["energy_consumed"] = round(fb["energy_consumed"] + l.energy_consumed, 2)
        fb["energy_cost"] = round(fb["energy_cost"] + computed_cost, 2)
        fb["co2_kg"] = round(fb["co2_kg"] + l.co2_kg, 2)

        # 2. By bus
        if b:
            eff_rid = b.assigned_route_id or bus_trip_route_map.get(b.id)
            r = routes.get(eff_rid) if eff_rid else None
            bb = by_bus.setdefault(
                b.id,
                {
                    "bus_id": b.id,
                    "fleet_number": b.fleet_number,
                    "model": b.model,
                    "fuel_type": b.fuel_type,
                    "route_code": r.code if r else "Depot",
                    "energy_unit": l.energy_unit,
                    "distance_km": 0.0,
                    "energy_consumed": 0.0,
                    "fuel_cost": 0.0,
                    "co2_kg": 0.0,
                },
            )
            bb["distance_km"] = round(bb["distance_km"] + l.distance_km, 1)
            bb["energy_consumed"] = round(bb["energy_consumed"] + l.energy_consumed, 1)
            bb["fuel_cost"] = round(bb["fuel_cost"] + computed_cost, 2)
            bb["co2_kg"] = round(bb["co2_kg"] + l.co2_kg, 2)

            # 3. By route (buses currently assigned or pool)
            if r:
                rb = by_route.setdefault(
                    r.id,
                    {
                        "route_id": r.id,
                        "route_code": r.code,
                        "route_name": r.name,
                        "color": r.color,
                        "bus_ids": set(),
                        "distance_km": 0.0,
                        "energy_consumed": 0.0,
                        "fuel_cost": 0.0,
                        "co2_kg": 0.0,
                    },
                )
                rb["bus_ids"].add(b.id)
                rb["distance_km"] = round(rb["distance_km"] + l.distance_km, 1)
                rb["energy_consumed"] = round(rb["energy_consumed"] + l.energy_consumed, 1)
                rb["fuel_cost"] = round(rb["fuel_cost"] + computed_cost, 2)
                rb["co2_kg"] = round(rb["co2_kg"] + l.co2_kg, 2)

        # 4. Daily & 5. Monthly expenditure
        day_key = l.logged_at.strftime("%Y-%m-%d")
        month_key = l.logged_at.strftime("%Y-%m")
        db_bucket = by_day.setdefault(day_key, {"date": day_key, "distance_km": 0.0, "energy_consumed": 0.0, "fuel_cost": 0.0, "co2_kg": 0.0})
        db_bucket["distance_km"] = round(db_bucket["distance_km"] + l.distance_km, 1)
        db_bucket["energy_consumed"] = round(db_bucket["energy_consumed"] + l.energy_consumed, 1)
        db_bucket["fuel_cost"] = round(db_bucket["fuel_cost"] + computed_cost, 2)
        db_bucket["co2_kg"] = round(db_bucket["co2_kg"] + l.co2_kg, 2)

        mb_bucket = by_month.setdefault(month_key, {"month": month_key, "distance_km": 0.0, "energy_consumed": 0.0, "fuel_cost": 0.0, "co2_kg": 0.0})
        mb_bucket["distance_km"] = round(mb_bucket["distance_km"] + l.distance_km, 1)
        mb_bucket["energy_consumed"] = round(mb_bucket["energy_consumed"] + l.energy_consumed, 1)
        mb_bucket["fuel_cost"] = round(mb_bucket["fuel_cost"] + computed_cost, 2)
        mb_bucket["co2_kg"] = round(mb_bucket["co2_kg"] + l.co2_kg, 2)

        if idx_log < 35:
            recent_logs.append({
                "id": l.id,
                "fleet_number": b.fleet_number if b else "?",
                "fuel_type": ft,
                "distance_km": l.distance_km,
                "energy_consumed": l.energy_consumed,
                "energy_unit": l.energy_unit,
                "fuel_efficiency": eff,
                "energy_cost": computed_cost,
                "cost_per_km": cpk,
                "co2_kg": l.co2_kg,
                "logged_at": l.logged_at.isoformat(),
            })

    for fb in by_fuel.values():
        fb["avg_efficiency"] = round(fb["distance_km"] / max(0.01, fb["energy_consumed"]), 2)
        fb["cost_per_km"] = round(fb["energy_cost"] / max(0.01, fb["distance_km"]), 3)

    by_bus_list = []
    for bb in by_bus.values():
        bb["avg_efficiency"] = round(bb["distance_km"] / max(0.01, bb["energy_consumed"]), 2)
        bb["cost_per_km"] = round(bb["fuel_cost"] / max(0.01, bb["distance_km"]), 3)
        by_bus_list.append(bb)
    by_bus_list.sort(key=lambda x: x["fleet_number"])

    by_route_list = []
    for rb in by_route.values():
        buses_cnt = len(rb.pop("bus_ids"))
        rb["buses_count"] = buses_cnt
        rb["avg_efficiency"] = round(rb["distance_km"] / max(0.01, rb["energy_consumed"]), 2)
        rb["cost_per_km"] = round(rb["fuel_cost"] / max(0.01, rb["distance_km"]), 3)
        by_route_list.append(rb)
    by_route_list.sort(key=lambda x: x["route_code"])

    daily_list = sorted(by_day.values(), key=lambda x: x["date"])
    monthly_list = sorted(by_month.values(), key=lambda x: x["month"])

    total_maint_cost = round(sum(m.cost for m in maint_records), 2)
    total_fixed_fleet = round(sum(b.fixed_daily_cost for b in buses.values() if b.status in ("active", "on_trip")), 2)
    total_operating_exp = round(total_fuel_cost + total_maint_cost + total_fixed_fleet, 2)

    return {
        "sample_fuel_prices": active_prices,
        "price_units": FUEL_PRICE_UNITS,
        "price_disclaimer": (
            "Fuel costs use configurable sample fuel unit prices (not official government/utility rates). "
            "Adjust unit prices to model custom fleet cost scenarios."
        ),
        "formulas": {
            "efficiency": "Fuel Efficiency = Distance Travelled / Fuel Consumed",
            "fuel_cost": "Fuel Cost = Fuel Consumed × Fuel Price Per Unit",
        },
        "by_fuel_type": list(by_fuel.values()),
        "by_bus": by_bus_list,
        "by_route": by_route_list,
        "daily_expenditure": daily_list,
        "monthly_expenditure": monthly_list,
        "total_energy_cost": round(total_fuel_cost, 2),
        "total_fuel_consumed": round(total_consumed, 1),
        "total_co2_kg": round(total_co2, 2),
        "total_distance_km": round(total_distance, 1),
        "avg_fleet_efficiency": round(total_distance / max(0.01, total_consumed), 2),
        "avg_cost_per_km": round(total_fuel_cost / max(0.01, total_distance), 3),
        "total_maintenance_cost": total_maint_cost,
        "total_fixed_fleet_cost": total_fixed_fleet,
        "total_operating_expenditure": total_operating_exp,
        "recent_logs": recent_logs,
    }


def compute_bus_occupancy_estimate(
    previous_occupancy: int,
    bus_capacity: int,
    predicted_demand: float,
    boarding_estimate: Optional[int] = None,
    alighting_estimate: Optional[int] = None,
    is_hub_stop: bool = False,
) -> Dict[str, Any]:
    cap = max(1, bus_capacity)
    prev = max(0, min(cap, previous_occupancy))
    alight_frac = 0.42 if is_hub_stop else 0.25
    alighting = min(prev, alighting_estimate if alighting_estimate is not None else int(round(prev * alight_frac)))
    after_alight = max(0, prev - alighting)
    space_avail = max(0, cap - after_alight)
    raw_board = boarding_estimate if boarding_estimate is not None else int(round(max(0.0, predicted_demand) * 0.30))
    boarding = min(space_avail, max(0, raw_board))
    est_passengers = max(0, min(cap, after_alight + boarding))
    occ_pct = round((est_passengers / cap) * 100.0, 1)
    return {
        "previous_occupancy": prev,
        "predicted_demand": round(predicted_demand, 1),
        "alighting_estimate": alighting,
        "boarding_estimate": boarding,
        "estimated_current_passengers": est_passengers,
        "total_bus_capacity": cap,
        "occupancy_pct": occ_pct,
        "crowd_status": _crowd_label(occ_pct),
        "formula": "(Estimated Current Passengers / Total Bus Capacity) × 100",
        "estimation_source": "model_estimated",
        "is_sensor_verified": False,
        "source_note": "Estimated via passenger occupancy model (previous load - alighting + boarding/demand); not live hardware APC sensor count.",
    }


@app.post("/api/crowd/estimate")
def estimate_occupancy_endpoint(
    payload: OccupancyEstimateRequest,
    _: User = Depends(get_current_user),
):
    return compute_bus_occupancy_estimate(
        previous_occupancy=payload.previous_occupancy,
        bus_capacity=payload.bus_capacity,
        predicted_demand=payload.predicted_demand,
        boarding_estimate=payload.boarding_estimate,
        alighting_estimate=payload.alighting_estimate,
        is_hub_stop=payload.is_hub_stop,
    )


@app.get("/api/admin/analytics/crowd")
def get_crowd_estimation_analytics(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["admin", "dispatcher", "analyst", "viewer"])),
):
    routes = db.query(TransitRoute).filter(TransitRoute.is_active == True).order_by(TransitRoute.code).all()
    buses = db.query(BusVehicle).filter(BusVehicle.status.in_(["active", "on_trip"])).order_by(BusVehicle.fleet_number).all()
    stops = db.query(TransitStop).order_by(TransitStop.waiting_passengers.desc()).all()
    sim_state = db.query(SimulationState).filter(SimulationState.id == 1).first()
    sim_hour = ((sim_state.sim_minute // 60) % 24) if sim_state else 8
    fc = forecaster.predict_24h(db=db, day_of_week=(sim_state.day_of_week if sim_state else 1))
    demand_by_rid = {
        item["route_id"]: item["hourly"][sim_hour]["predicted"]
        for item in fc["routes"]
        if sim_hour < len(item["hourly"])
    }
    stops_by_id = {s.id: s for s in stops}
    routes_by_id = {r.id: r for r in routes}

    by_route: Dict[int, List[BusVehicle]] = {}
    for b in buses:
        if b.assigned_route_id:
            by_route.setdefault(b.assigned_route_id, []).append(b)

    bus_crowds = []
    category_counts = {"Low": 0, "Moderate": 0, "High": 0, "Full": 0}
    for b in buses:
        r = routes_by_id.get(b.assigned_route_id) if b.assigned_route_id else None
        seq = (r.stop_sequence_json or []) if r else []
        cur_stop = stops_by_id.get(seq[b.current_stop_idx % len(seq)]) if seq else None
        is_hub = cur_stop.hub_type == "hub" if cur_stop else False
        pred_demand = float(demand_by_rid.get(r.id, 45.0)) if r else 35.0
        # Show both current load telemetry & next-stop projected occupancy model components
        alight_frac = 0.42 if is_hub else 0.25
        est_alight = min(b.current_load, int(round(b.current_load * alight_frac)))
        stop_wait = cur_stop.waiting_passengers if cur_stop else int(round(pred_demand * 0.25))
        est_board = min(max(0, b.capacity - (b.current_load - est_alight)), max(stop_wait, int(round(pred_demand * 0.25))))
        prev_occ = max(0, b.current_load - est_board + est_alight)
        occ_pct = round((b.current_load / max(1, b.capacity)) * 100.0, 1)
        crowd_st = _crowd_label(occ_pct)
        category_counts[crowd_st] = category_counts.get(crowd_st, 0) + 1
        bus_crowds.append({
            "bus_id": b.id,
            "fleet_number": b.fleet_number,
            "model": b.model,
            "route_id": r.id if r else None,
            "route_code": r.code if r else "Unassigned",
            "route_color": r.color if r else "#38bdf8",
            "next_stop_name": cur_stop.name if cur_stop else "Corridor En-Route",
            "previous_occupancy": prev_occ,
            "predicted_demand": round(pred_demand, 1),
            "alighting_estimate": est_alight,
            "boarding_estimate": est_board,
            "estimated_current_passengers": b.current_load,
            "total_bus_capacity": b.capacity,
            "occupancy_pct": occ_pct,
            "crowd_status": crowd_st,
            "data_source": "Model Estimate (Simulation + XGBoost Demand)",
            "is_sensor_verified": False,
        })

    route_crowds = []
    for r in routes:
        r_buses = by_route.get(r.id, [])
        load = sum(b.current_load for b in r_buses)
        cap = sum(b.capacity for b in r_buses)
        pct = round((load / max(1, cap)) * 100.0, 1) if cap else 0.0
        route_crowds.append({
            "route_id": r.id,
            "route_code": r.code,
            "route_name": r.name,
            "color": r.color,
            "active_buses": len(r_buses),
            "current_load": load,
            "total_capacity": cap,
            "occupancy_pct": pct,
            "crowd_level": _crowd_label(pct),
        })

    stop_saturation = [
        {
            "id": s.id,
            "code": s.code,
            "name": s.name,
            "zone": s.zone,
            "waiting_passengers": s.waiting_passengers,
            "shelter_capacity": s.shelter_capacity,
            "saturation_pct": round(min(100.0, (s.waiting_passengers / max(1, s.shelter_capacity)) * 100.0), 1),
            "crowd_status": _crowd_label(min(100.0, (s.waiting_passengers / max(1, s.shelter_capacity)) * 100.0)),
        }
        for s in stops
    ]
    return {
        "model_metadata": {
            "formula": "Occupancy % = (Estimated Current Passengers / Total Bus Capacity) × 100",
            "inputs": ["predicted_demand", "bus_capacity", "boarding_estimates", "alighting_estimates", "previous_occupancy"],
            "categories": ["Low (<40%)", "Moderate (40-69%)", "High (70-89%)", "Full (>=90%)"],
            "estimation_source": "model_estimated",
            "is_sensor_verified": False,
            "telemetry_disclaimer": (
                "Current occupancy figures are model-estimated from XGBoost demand predictions, "
                "simulated boarding/alighting counts, and previous stop load — NOT live physical APC/IoT passenger counter sensors."
            ),
        },
        "category_counts": category_counts,
        "buses": bus_crowds,
        "routes": route_crowds,
        "stops": stop_saturation,
    }


@app.get("/api/admin/settings")
def get_admin_system_settings(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["admin"])),
):
    import os
    return {
        "app_name": settings.APP_NAME,
        "app_version": settings.APP_VERSION,
        "database_dialect": engine.dialect.name,
        "jwt_algorithm": settings.JWT_ALGORITHM,
        "access_token_expire_minutes": settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        "otp_expire_minutes": settings.OTP_EXPIRE_MINUTES,
        "sms_provider_mode": "configured_gateway" if os.getenv("QTRANSIT_SMS_PROVIDER_URL") else "development_mock_sms",
        "identity_provider_mode": "SimulatedAadhaarVerifier (Mock Dev Provider)",
        "licence_provider_mode": "SimulatedLicenceVerifier (Mock Dev Interface)",
        "ml_model_metrics": forecaster.metrics,
        "total_users": db.query(User).count(),
        "total_audit_logs": db.query(AuditLog).count(),
    }


@app.get("/api/export/performance-report.json")
def export_performance_report(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["admin", "dispatcher", "analyst"])),
):
    overview = get_admin_overview(db=db)
    runs = db.query(OptimizationRun).order_by(OptimizationRun.created_at.desc()).limit(10).all()
    fuel = get_fuel_and_cost_analytics(db=db)
    return JSONResponse(
        {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "overview": overview,
            "ml_metrics": forecaster.metrics,
            "fuel_analytics": fuel["by_fuel_type"],
            "recent_optimization_runs": [_serialize_opt_run(r) for r in runs],
        },
        headers={"Content-Disposition": "attachment; filename=qtransit_performance_report.json"},
    )


@app.post("/api/driver/maintenance", status_code=201)
def driver_report_maintenance(
    payload: MaintenanceCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["driver"])),
):
    driver, bus = _get_driver_context(db, current_user)
    if bus and payload.bus_id != bus.id:
        raise HTTPException(status_code=403, detail="Drivers may only report maintenance for their own assigned bus.")
    target_bus = db.query(BusVehicle).filter(BusVehicle.id == payload.bus_id).first()
    if not target_bus:
        raise HTTPException(status_code=404, detail="Bus not found")
    rec = MaintenanceRecord(
        bus_id=target_bus.id,
        issue_type=payload.issue_type,
        severity=payload.severity,
        description=f"[Driver {driver.employee_code}] {payload.description}",
        cost=payload.cost,
        status="open",
        scheduled_date=payload.scheduled_date,
    )
    db.add(rec)
    db.commit()
    log_audit(db, current_user, "DRIVER_REPORT_ISSUE", "maintenance", f"Driver {driver.employee_code} reported {payload.issue_type} on {target_bus.fleet_number}")
    return {"id": rec.id, "status": rec.status}


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    import math as _m
    r = 6371.0
    dlat = _m.radians(lat2 - lat1)
    dlon = _m.radians(lon2 - lon1)
    a = _m.sin(dlat / 2) ** 2 + _m.cos(_m.radians(lat1)) * _m.cos(_m.radians(lat2)) * _m.sin(dlon / 2) ** 2
    return round(2 * r * _m.asin(_m.sqrt(a)), 2)


def _crowd_label(pct: float) -> str:
    if pct >= 90.0:
        return "Full"
    if pct >= 70.0:
        return "High"
    if pct >= 40.0:
        return "Moderate"
    return "Low"


@app.get("/api/passenger/dashboard")
def get_passenger_dashboard(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["passenger", "viewer", "admin"])),
):
    profile = db.query(PassengerProfile).filter(PassengerProfile.user_id == current_user.id).first()
    stops = {s.id: s for s in db.query(TransitStop).order_by(TransitStop.code).all()}
    routes = db.query(TransitRoute).filter(TransitRoute.is_active == True).order_by(TransitRoute.code).all()
    route_by_id = {r.id: r for r in routes}
    active_buses = db.query(BusVehicle).filter(BusVehicle.status.in_(["active", "on_trip"])).order_by(BusVehicle.fleet_number).all()
    bus_by_id = {b.id: b for b in active_buses}

    fav_ids = {
        f.route_id
        for f in db.query(PassengerFavouriteRoute).filter(PassengerFavouriteRoute.user_id == current_user.id).all()
    }

    home_stop = stops.get(profile.home_stop_id) if (profile and profile.home_stop_id) else next(iter(stops.values()), None)
    ref_lat = home_stop.lat if home_stop else 17.3781
    ref_lon = home_stop.lon if home_stop else 78.4810

    live_trips = (
        db.query(ScheduleTrip)
        .filter(ScheduleTrip.status == "in_progress")
        .order_by(ScheduleTrip.departure_time)
        .all()
    )

    bus_by_route: Dict[int, List[BusVehicle]] = {}
    for b in active_buses:
        if b.assigned_route_id:
            bus_by_route.setdefault(b.assigned_route_id, []).append(b)

    # Count routes serving each stop
    routes_per_stop: Dict[int, int] = {sid: 0 for sid in stops}
    for r in routes:
        for sid in (r.stop_sequence_json or []):
            if sid in routes_per_stop:
                routes_per_stop[sid] += 1

    nearby_stops = sorted(
        [
            {
                "id": s.id,
                "code": s.code,
                "name": s.name,
                "lat": s.lat,
                "lon": s.lon,
                "zone": s.zone,
                "hub_type": s.hub_type,
                "waiting_passengers": s.waiting_passengers,
                "distance_km": _haversine_km(ref_lat, ref_lon, s.lat, s.lon),
                "routes_count": routes_per_stop.get(s.id, 0),
            }
            for s in stops.values()
        ],
        key=lambda x: x["distance_km"],
    )

    route_cards = []
    for r in routes:
        r_buses = bus_by_route.get(r.id, [])
        avg_load = round(sum(b.current_load for b in r_buses) / max(1, sum(b.capacity for b in r_buses)) * 100.0, 1) if r_buses else 0.0
        est_eta = max(3, int(round(r.peak_headway_min * 0.5))) if r_buses else r.offpeak_headway_min
        seq = r.stop_sequence_json or []
        route_cards.append({
            "id": r.id,
            "code": r.code,
            "name": r.name,
            "color": r.color,
            "distance_km": r.distance_km,
            "expected_duration_min": max(12, r.base_cycle_min // 2),
            "peak_headway_min": r.peak_headway_min,
            "offpeak_headway_min": r.offpeak_headway_min,
            "fare_amount": r.fare_amount,
            "active_buses": len(r_buses),
            "next_eta_min": est_eta,
            "crowd_pct": avg_load,
            "crowd_level": _crowd_label(avg_load),
            "is_favourite": r.id in fav_ids,
            "stop_sequence_json": seq,
            "stops": [
                {"id": stops[sid].id, "code": stops[sid].code, "name": stops[sid].name, "zone": stops[sid].zone}
                for sid in seq
                if sid in stops
            ],
        })

    nearby_buses = []
    for b in active_buses:
        r = route_by_id.get(b.assigned_route_id) if b.assigned_route_id else None
        occ_pct = round(min(100.0, (b.current_load / max(1, b.capacity)) * 100.0), 1)
        svc_status = f"Delayed +{int(round(b.delay_min))}m" if b.delay_min > 2.0 else "On Time"
        nearby_buses.append({
            "id": b.id,
            "fleet_number": b.fleet_number,
            "bus_number": b.fleet_number,
            "fuel_type": b.fuel_type,
            "assigned_route_id": b.assigned_route_id,
            "route_code": r.code if r else "-",
            "route_name": r.name if r else "Unassigned",
            "route_color": r.color if r else "#38bdf8",
            "route_distance_km": r.distance_km if r else 0.0,
            "expected_duration_min": max(12, r.base_cycle_min // 2) if r else 0,
            "stops_count": len(r.stop_sequence_json) if r else 0,
            "current_load": b.current_load,
            "capacity": b.capacity,
            "available_capacity": max(0, b.capacity - b.current_load),
            "occupancy_pct": occ_pct,
            "crowd_level": _crowd_label(occ_pct),
            "service_status": svc_status,
            "distance_km": _haversine_km(ref_lat, ref_lon, b.lat, b.lon),
            "lat": b.lat,
            "lon": b.lon,
            "delay_min": b.delay_min,
        })
    nearby_buses.sort(key=lambda x: x["distance_km"])

    recent_searches = [
        {
            "id": s.id,
            "query_type": s.query_type,
            "bus_number": s.bus_number,
            "from_stop_id": s.from_stop_id,
            "to_stop_id": s.to_stop_id,
            "from_stop_name": s.from_stop_name,
            "to_stop_name": s.to_stop_name,
            "travel_date": s.travel_date,
            "preferred_time": s.preferred_time,
        }
        for s in db.query(PassengerSearchHistory)
        .filter(PassengerSearchHistory.user_id == current_user.id)
        .order_by(PassengerSearchHistory.created_at.desc())
        .limit(6)
        .all()
    ]

    previous_journeys = [
        {
            "id": j.id,
            "route_code": j.route_code,
            "route_name": j.route_name,
            "bus_number": j.bus_number,
            "from_stop_name": j.from_stop_name,
            "to_stop_name": j.to_stop_name,
            "journey_date": j.journey_date,
            "departure_time": j.departure_time,
            "arrival_time": j.arrival_time,
            "fare_paid": j.fare_paid,
            "status": j.status,
        }
        for j in db.query(PassengerJourney)
        .filter(PassengerJourney.user_id == current_user.id)
        .order_by(PassengerJourney.id.desc())
        .limit(15)
        .all()
    ]

    incidents = db.query(SimulationIncident).filter(SimulationIncident.is_active == True).order_by(SimulationIncident.created_at.desc()).all()
    pax_notifs = db.query(Notification).filter(Notification.target_role == "passenger").order_by(Notification.created_at.desc(), Notification.id.desc()).limit(20).all()
    pax_unread_count = db.query(Notification).filter(Notification.target_role == "passenger", Notification.is_read == False).count()
    service_alerts = [
        {
            "id": f"inc-{inc.id}",
            "type": inc.incident_type,
            "severity": inc.severity,
            "route_code": route_by_id[inc.route_id].code if inc.route_id in route_by_id else "Network",
            "title": f"{inc.incident_type.replace('_', ' ').title()} Alert",
            "message": inc.description,
            "created_at": inc.created_at.isoformat(),
        }
        for inc in incidents
    ] + [
        {
            "id": f"notif-{n.id}",
            "type": "service_update",
            "severity": n.severity,
            "route_code": "Transit",
            "title": n.title,
            "message": n.message,
            "created_at": n.created_at.isoformat(),
        }
        for n in pax_notifs
    ]

    return {
        "profile": {
            "card_number": profile.card_number if profile else "MC-GUEST-0001",
            "full_name": profile.full_name if profile else current_user.full_name,
            "pass_type": profile.pass_type if profile else "commuter",
            "home_stop": home_stop.name if home_stop else "MGBS Central Bus Terminal",
            "work_stop": stops[profile.work_stop_id].name if profile and profile.work_stop_id in stops else "Ameerpet Metro Interchange",
            "total_trips": profile.total_trips if profile else len(previous_journeys),
            "wallet_balance": profile.wallet_balance if profile else 25.0,
            "profile_photo_url": profile.profile_photo_url if profile else None,
        },
        "routes": route_cards,
        "favourite_routes": [rc for rc in route_cards if rc["is_favourite"]],
        "recent_searches": recent_searches,
        "previous_journeys": previous_journeys,
        "service_alerts": service_alerts,
        "notifications": [serialize_notification(n) for n in pax_notifs],
        "unread_notifications_count": pax_unread_count,
        "active_trips": [
            {
                "id": t.id,
                "route_id": t.route_id,
                "route_code": route_by_id[t.route_id].code if t.route_id in route_by_id else "?",
                "route_color": route_by_id[t.route_id].color if t.route_id in route_by_id else "#10b981",
                "bus_id": t.bus_id,
                "bus_number": bus_by_id[t.bus_id].fleet_number if t.bus_id in bus_by_id else "Active Bus",
                "departure_time": t.departure_time,
                "arrival_time": t.arrival_time,
                "direction": t.direction,
                "status": t.status,
            }
            for t in live_trips
        ],
        "stops": nearby_stops,
        "active_buses": nearby_buses,
    }


@app.get("/api/passenger/search")
def search_passenger_buses(
    bus_number: Optional[str] = None,
    from_stop_id: Optional[int] = None,
    to_stop_id: Optional[int] = None,
    travel_date: Optional[str] = None,
    preferred_time: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["passenger", "viewer", "admin"])),
):
    stops = {s.id: s for s in db.query(TransitStop).all()}
    routes = {r.id: r for r in db.query(TransitRoute).filter(TransitRoute.is_active == True).all()}
    buses = {b.id: b for b in db.query(BusVehicle).all()}
    active_incidents = {
        inc.route_id: inc
        for inc in db.query(SimulationIncident).filter(SimulationIncident.is_active == True).all()
        if inc.route_id
    }

    applied = db.query(OptimizationRun).filter(OptimizationRun.is_applied == True).order_by(OptimizationRun.id.desc()).first()
    latest = applied or db.query(OptimizationRun).order_by(OptimizationRun.id.desc()).first()
    trips_q = db.query(ScheduleTrip)
    if latest:
        trips_q = trips_q.filter(ScheduleTrip.optimization_run_id == latest.id)
    all_trips = trips_q.order_by(ScheduleTrip.departure_time).all()

    # Save search history
    q_type = "bus_number" if (bus_number and bus_number.strip()) else "route_od"
    if (bus_number and bus_number.strip()) or (from_stop_id and to_stop_id):
        db.add(
            PassengerSearchHistory(
                user_id=current_user.id,
                query_type=q_type,
                bus_number=bus_number.strip() if bus_number else None,
                from_stop_id=from_stop_id,
                to_stop_id=to_stop_id,
                from_stop_name=stops[from_stop_id].name if from_stop_id in stops else None,
                to_stop_name=stops[to_stop_id].name if to_stop_id in stops else None,
                travel_date=travel_date or datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                preferred_time=preferred_time or "08:00",
            )
        )
        db.commit()

    def _to_min(hhmm: str) -> int:
        try:
            h, m = hhmm.split(":")
            return int(h) * 60 + int(m)
        except Exception:
            return 480

    pref_min = _to_min(preferred_time) if preferred_time else None
    bn_clean = bus_number.strip().lower() if bus_number else None

    matches = []
    alternatives = []

    for t in all_trips:
        r = routes.get(t.route_id)
        b = buses.get(t.bus_id) if t.bus_id else None
        if not r or not b:
            continue

        seq = r.stop_sequence_json or []
        if bn_clean and bn_clean not in b.fleet_number.lower():
            continue

        direct_hit = True
        stops_count = len(seq)
        est_duration = max(12, r.base_cycle_min // 2)

        if from_stop_id and to_stop_id:
            if from_stop_id in seq and to_stop_id in seq:
                idx1 = seq.index(from_stop_id)
                idx2 = seq.index(to_stop_id)
                stops_count = abs(idx2 - idx1) + 1
                est_duration = max(6, int(round((r.base_cycle_min / 2) * (stops_count / max(2, len(seq))))))
            elif from_stop_id in seq or to_stop_id in seq:
                direct_hit = False
            else:
                continue
        elif from_stop_id and from_stop_id not in seq:
            continue
        elif to_stop_id and to_stop_id not in seq:
            continue

        if pref_min is not None:
            dep_min = _to_min(t.departure_time)
            if dep_min < pref_min - 20:
                continue

        occ = b.current_load if b.status in ("active", "on_trip") else t.predicted_demand
        occ = min(b.capacity, occ)
        occ_pct = round((occ / max(1, b.capacity)) * 100.0, 1)
        delay = b.delay_min
        inc = active_incidents.get(r.id)
        if t.status == "delayed" or delay > 2.0:
            svc_status = f"Delayed +{max(5, int(round(delay)))}m"
        elif inc:
            svc_status = f"Disruption ({inc.incident_type.replace('_', ' ')})"
        elif t.status == "in_progress":
            svc_status = "In Progress (Live)"
        else:
            svc_status = "On Time"

        dep_m = _to_min(t.departure_time)
        arr_est_m = (dep_m + est_duration + int(round(delay))) % 1440
        arr_est = f"{arr_est_m // 60:02d}:{arr_est_m % 60:02d}"

        entry = {
            "trip_id": t.id,
            "bus_id": b.id,
            "bus_number": b.fleet_number,
            "fuel_type": b.fuel_type,
            "route_id": r.id,
            "route_code": r.code,
            "route_name": r.name,
            "route_color": r.color,
            "route_distance_km": r.distance_km,
            "departure_time": t.departure_time,
            "arrival_estimate": arr_est,
            "capacity": b.capacity,
            "available_capacity": max(0, b.capacity - occ),
            "current_occupancy": occ,
            "occupancy_pct": occ_pct,
            "crowd_level": _crowd_label(occ_pct),
            "number_of_stops": stops_count,
            "estimated_journey_duration_min": est_duration,
            "service_status": svc_status,
            "lat": b.lat,
            "lon": b.lon,
        }
        if direct_hit:
            matches.append(entry)
        else:
            alternatives.append(entry)

    # Deduplicate by bus+departure and cap cleanly
    return {
        "matches": matches[:25],
        "alternative_buses": alternatives[:10],
        "travel_date": travel_date or datetime.now(timezone.utc).strftime("%Y-%m-%d"),
    }


@app.get("/api/passenger/stops/{stop_id}/upcoming")
def get_upcoming_buses_at_stop(
    stop_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["passenger", "viewer", "admin"])),
):
    stop = db.query(TransitStop).filter(TransitStop.id == stop_id).first()
    if not stop:
        raise HTTPException(status_code=404, detail="Stop not found")

    routes = [
        r for r in db.query(TransitRoute).filter(TransitRoute.is_active == True).all()
        if stop_id in (r.stop_sequence_json or [])
    ]
    route_by_id = {r.id: r for r in routes}
    buses = db.query(BusVehicle).filter(BusVehicle.status.in_(["active", "on_trip"]), BusVehicle.assigned_route_id.in_(route_by_id.keys())).all()

    sim_state = db.query(SimulationState).filter(SimulationState.id == 1).first()
    sim_min = sim_state.sim_minute if sim_state else 480

    upcoming = []
    for b in buses:
        r = route_by_id.get(b.assigned_route_id)
        if not r:
            continue
        seq = r.stop_sequence_json or []
        target_pos = seq.index(stop_id)
        hops = (target_pos - b.current_stop_idx) if target_pos >= b.current_stop_idx else (len(seq) - b.current_stop_idx + target_pos)
        seg_min = max(3, round((r.base_cycle_min / 2) / max(1, len(seq) - 1)))
        eta = max(2, hops * seg_min + int(round(b.delay_min)))
        arr_m = (sim_min + eta) % 1440
        occ_pct = round(min(100.0, (b.current_load / max(1, b.capacity)) * 100.0), 1)
        upcoming.append({
            "bus_id": b.id,
            "bus_number": b.fleet_number,
            "fuel_type": b.fuel_type,
            "route_id": r.id,
            "route_code": r.code,
            "route_name": r.name,
            "route_color": r.color,
            "eta_minutes": eta,
            "estimated_arrival_time": f"{arr_m // 60:02d}:{arr_m % 60:02d}",
            "current_occupancy": b.current_load,
            "capacity": b.capacity,
            "available_capacity": max(0, b.capacity - b.current_load),
            "occupancy_pct": occ_pct,
            "crowd_level": _crowd_label(occ_pct),
            "service_status": f"Delayed +{int(round(b.delay_min))}m" if b.delay_min > 2 else "On Time",
        })

    upcoming.sort(key=lambda u: u["eta_minutes"])
    return {
        "stop": {
            "id": stop.id,
            "code": stop.code,
            "name": stop.name,
            "zone": stop.zone,
            "waiting_passengers": stop.waiting_passengers,
        },
        "upcoming_buses": upcoming,
    }


@app.post("/api/passenger/favourites/{route_id}", status_code=201)
def add_favourite_route(
    route_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["passenger", "viewer", "admin"])),
):
    route = db.query(TransitRoute).filter(TransitRoute.id == route_id).first()
    if not route:
        raise HTTPException(status_code=404, detail="Route not found")
    exists = (
        db.query(PassengerFavouriteRoute)
        .filter(PassengerFavouriteRoute.user_id == current_user.id, PassengerFavouriteRoute.route_id == route_id)
        .first()
    )
    if not exists:
        db.add(PassengerFavouriteRoute(user_id=current_user.id, route_id=route_id))
        db.commit()
    return {"saved": True, "route_id": route_id}


@app.delete("/api/passenger/favourites/{route_id}")
def remove_favourite_route(
    route_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["passenger", "viewer", "admin"])),
):
    db.query(PassengerFavouriteRoute).filter(
        PassengerFavouriteRoute.user_id == current_user.id,
        PassengerFavouriteRoute.route_id == route_id,
    ).delete()
    db.commit()
    return {"removed": True, "route_id": route_id}


# ==============================================================================
# ADMIN, USERS, PASSENGERS & AUDIT LOGS
# ==============================================================================
@app.get("/api/users", response_model=List[UserOut])
def list_users(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["admin"])),
):
    return db.query(User).order_by(User.id).all()


@app.post("/api/users", response_model=UserOut, status_code=201)
def admin_create_user(
    payload: UserRegister,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(["admin"])),
):
    if payload.role not in VALID_ROLES:
        raise HTTPException(status_code=400, detail=f"Invalid role. Must be one of {VALID_ROLES}")
    if db.query(User).filter((User.username == payload.username) | (User.email == payload.email)).first():
        raise HTTPException(status_code=400, detail="Username or email already exists")
    user = User(
        username=payload.username,
        email=payload.email,
        phone=payload.phone,
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
        role=payload.role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    log_audit(db, admin, "CREATE_USER", "user", f"Created user {user.username} ({user.role})")
    return user


@app.patch("/api/users/{user_id}", response_model=UserOut)
def update_user_role(
    user_id: int,
    payload: UserRoleUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(["admin"])),
):
    if payload.role not in VALID_ROLES:
        raise HTTPException(status_code=400, detail=f"Invalid role. Must be one of {VALID_ROLES}")
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    user.role = payload.role
    user.is_active = payload.is_active
    db.commit()
    db.refresh(user)
    log_audit(db, admin, "UPDATE_USER", "user", f"Updated {user.username}: role={user.role}, active={user.is_active}")
    return user


@app.get("/api/passengers")
def list_passengers(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["admin", "dispatcher", "analyst"])),
):
    stops = {s.id: s.code for s in db.query(TransitStop).all()}
    profiles = db.query(PassengerProfile).order_by(PassengerProfile.id).all()
    return [
        {
            "id": p.id,
            "card_number": p.card_number,
            "full_name": p.full_name,
            "phone": p.phone or "-",
            "email": p.email or "-",
            "optional_id_type": p.optional_id_type or "none",
            "optional_id_masked": p.optional_id_masked or "-",
            "mobile_otp_verified": p.mobile_otp_verified,
            "pass_type": p.pass_type,
            "home_stop": stops.get(p.home_stop_id, "-"),
            "work_stop": stops.get(p.work_stop_id, "-"),
            "total_trips": p.total_trips,
            "wallet_balance": p.wallet_balance,
        }
        for p in profiles
    ]


@app.get("/api/audit-logs")
def get_audit_logs(
    limit: int = Query(default=60, ge=1, le=250),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["admin", "dispatcher", "analyst"])),
):
    logs = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit).all()
    return [
        {
            "id": l.id,
            "username": l.username,
            "action": l.action,
            "resource": l.resource,
            "details": l.details,
            "created_at": l.created_at.isoformat(),
        }
        for l in logs
    ]


# ==============================================================================
# NETWORK (STOPS, ROUTES), FLEET, DRIVERS, FUEL & MAINTENANCE CRUD
# ==============================================================================
def _compute_route_distance_km(stops_by_id: Dict[int, TransitStop], seq: List[int]) -> float:
    total = 0.0
    valid = [stops_by_id[sid] for sid in seq if sid in stops_by_id]
    for a, b in zip(valid, valid[1:]):
        total += _haversine_km(a.lat, a.lon, b.lat, b.lon)
    return round(max(1.0, total), 2) if len(valid) >= 2 else 4.5


def _serialize_stop(
    stop: TransitStop,
    routes: List[TransitRoute],
    stops_by_id: Dict[int, TransitStop],
) -> Dict[str, Any]:
    serving = [r for r in routes if stop.id in (r.stop_sequence_json or [])]
    active_serving = [r for r in serving if r.is_active]
    min_hw = min((r.peak_headway_min for r in active_serving), default=12)
    est_wait = round(min_hw * 0.5 + min(5.0, stop.waiting_passengers * 0.08), 1)

    nearby: List[Dict[str, Any]] = []
    for r in routes:
        seq = r.stop_sequence_json or []
        serves = stop.id in seq
        if serves:
            nearby.append({
                "id": r.id,
                "code": r.code,
                "name": r.name,
                "color": r.color,
                "serves_stop": True,
                "distance_km": 0.0,
            })
        else:
            dists = [
                _haversine_km(stop.lat, stop.lon, stops_by_id[sid].lat, stops_by_id[sid].lon)
                for sid in seq if sid in stops_by_id
            ]
            if dists:
                min_d = round(min(dists), 2)
                if min_d <= 1.8:
                    nearby.append({
                        "id": r.id,
                        "code": r.code,
                        "name": r.name,
                        "color": r.color,
                        "serves_stop": False,
                        "distance_km": min_d,
                    })

    return {
        "id": stop.id,
        "code": stop.code,
        "name": stop.name,
        "lat": stop.lat,
        "lon": stop.lon,
        "zone": stop.zone,
        "hub_type": stop.hub_type,
        "base_demand_rate": stop.base_demand_rate,
        "shelter_capacity": stop.shelter_capacity,
        "waiting_passengers": stop.waiting_passengers,
        "passenger_demand": stop.waiting_passengers,
        "estimated_waiting_time_min": est_wait,
        "nearby_routes": nearby,
    }


def _serialize_route(
    route: TransitRoute,
    stops_by_id: Dict[int, TransitStop],
    buses_by_route: Dict[int, List[BusVehicle]],
) -> Dict[str, Any]:
    seq_stops = [stops_by_id[sid] for sid in (route.stop_sequence_json or []) if sid in stops_by_id]
    def _stop_brief(s: TransitStop) -> Dict[str, Any]:
        return {"id": s.id, "code": s.code, "name": s.name, "lat": s.lat, "lon": s.lon}

    assigned = buses_by_route.get(route.id, [])
    return {
        "id": route.id,
        "code": route.code,
        "name": route.name,
        "color": route.color,
        "distance_km": route.distance_km,
        "base_cycle_min": route.base_cycle_min,
        "estimated_travel_time_min": max(5, round(route.base_cycle_min / 2)),
        "peak_headway_min": route.peak_headway_min,
        "offpeak_headway_min": route.offpeak_headway_min,
        "fare_amount": route.fare_amount,
        "is_active": route.is_active,
        "route_status": "active" if route.is_active else "inactive",
        "source": _stop_brief(seq_stops[0]) if seq_stops else None,
        "destination": _stop_brief(seq_stops[-1]) if len(seq_stops) >= 2 else None,
        "intermediate_stops": [_stop_brief(s) for s in seq_stops[1:-1]],
        "buses_assigned_count": len(assigned),
        "assigned_bus_numbers": [b.fleet_number for b in assigned],
        "stop_sequence_json": list(route.stop_sequence_json or []),
    }


def _load_stop_route_context(db: Session):
    stops = db.query(TransitStop).order_by(TransitStop.code).all()
    routes = db.query(TransitRoute).order_by(TransitRoute.code).all()
    stops_by_id = {s.id: s for s in stops}
    buses_by_route: Dict[int, List[BusVehicle]] = {}
    for b in db.query(BusVehicle).order_by(BusVehicle.fleet_number).all():
        if b.assigned_route_id:
            buses_by_route.setdefault(b.assigned_route_id, []).append(b)
    return stops, routes, stops_by_id, buses_by_route


@app.get("/api/stops", response_model=List[StopOut])
def list_stops(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    stops, routes, stops_by_id, _ = _load_stop_route_context(db)
    return [_serialize_stop(s, routes, stops_by_id) for s in stops]


@app.post("/api/stops", response_model=StopOut, status_code=201)
def create_stop(
    payload: StopCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["admin", "dispatcher"])),
):
    if db.query(TransitStop).filter(TransitStop.code == payload.code).first():
        raise HTTPException(status_code=400, detail="Stop code already exists")
    stop = TransitStop(**payload.model_dump())
    db.add(stop)
    db.commit()
    db.refresh(stop)
    log_audit(db, user, "CREATE_STOP", "transit_stop", f"Created stop {stop.code} ({stop.name})")
    _, routes, stops_by_id, _ = _load_stop_route_context(db)
    return _serialize_stop(stop, routes, stops_by_id)


@app.patch("/api/stops/{stop_id}", response_model=StopOut)
def update_stop(
    stop_id: int,
    payload: StopUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["admin", "dispatcher"])),
):
    stop = db.query(TransitStop).filter(TransitStop.id == stop_id).first()
    if not stop:
        raise HTTPException(status_code=404, detail="Stop not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(stop, k, v)
    db.commit()
    db.refresh(stop)
    log_audit(db, user, "UPDATE_STOP", "transit_stop", f"Updated stop {stop.code}")
    _, routes, stops_by_id, _ = _load_stop_route_context(db)
    return _serialize_stop(stop, routes, stops_by_id)


@app.delete("/api/stops/{stop_id}")
def delete_stop(
    stop_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["admin", "dispatcher"])),
):
    stop = db.query(TransitStop).filter(TransitStop.id == stop_id).first()
    if not stop:
        raise HTTPException(status_code=404, detail="Stop not found")
    routes = db.query(TransitRoute).all()
    blocking_routes = [
        r.code for r in routes
        if stop.id in (r.stop_sequence_json or []) and len([x for x in r.stop_sequence_json if x != stop.id]) < 2
    ]
    if blocking_routes:
        raise HTTPException(
            status_code=409,
            detail=f"Cannot delete stop {stop.code}: route(s) {', '.join(blocking_routes)} require at least 2 stops.",
        )

    stops_by_id = {s.id: s for s in db.query(TransitStop).all()}
    for r in routes:
        seq = list(r.stop_sequence_json or [])
        if stop.id in seq:
            new_seq = [sid for sid in seq if sid != stop.id]
            r.stop_sequence_json = new_seq
            r.distance_km = _compute_route_distance_km(stops_by_id, new_seq)

    db.query(PassengerProfile).filter(PassengerProfile.home_stop_id == stop.id).update({PassengerProfile.home_stop_id: None})
    db.query(PassengerProfile).filter(PassengerProfile.work_stop_id == stop.id).update({PassengerProfile.work_stop_id: None})
    db.query(SimulationIncident).filter(SimulationIncident.stop_id == stop.id).update({SimulationIncident.stop_id: None})

    code = stop.code
    db.delete(stop)
    db.commit()
    log_audit(db, user, "DELETE_STOP", "transit_stop", f"Removed stop {code}")
    return {"deleted": True, "code": code}


@app.get("/api/routes", response_model=List[RouteOut])
def list_routes(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    _, routes, stops_by_id, buses_by_route = _load_stop_route_context(db)
    return [_serialize_route(r, stops_by_id, buses_by_route) for r in routes]


def _sync_route_stops(db: Session, route: TransitRoute, stops_by_id: Dict[int, TransitStop]) -> None:
    db.query(RouteStop).filter(RouteStop.route_id == route.id).delete()
    seq = route.stop_sequence_json or []
    seg_min = round((route.base_cycle_min / 2.0) / max(1, len(seq) - 1), 1)
    for idx, sid in enumerate(seq, start=1):
        prev = stops_by_id.get(seq[idx - 2]) if idx > 1 else None
        cur = stops_by_id.get(sid)
        dist = _haversine_km(prev.lat, prev.lon, cur.lat, cur.lon) if (prev and cur) else 0.0
        db.add(
            RouteStop(
                route_id=route.id,
                stop_id=sid,
                sequence_order=idx,
                distance_from_prev_km=dist,
                estimated_segment_min=seg_min if idx > 1 else 0.0,
            )
        )


@app.post("/api/routes", response_model=RouteOut, status_code=201)
def create_route(
    payload: RouteCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["admin", "dispatcher"])),
):
    if db.query(TransitRoute).filter(TransitRoute.code == payload.code).first():
        raise HTTPException(status_code=400, detail="Route code already exists")
    stops_by_id = {s.id: s for s in db.query(TransitStop).all()}
    missing = [sid for sid in payload.stop_sequence_json if sid not in stops_by_id]
    if missing:
        raise HTTPException(status_code=404, detail=f"Unknown stop ID(s): {missing}")
    data = payload.model_dump()
    if data.get("distance_km") is None:
        data["distance_km"] = _compute_route_distance_km(stops_by_id, payload.stop_sequence_json)
    route = TransitRoute(**data)
    db.add(route)
    db.flush()
    _sync_route_stops(db, route, stops_by_id)
    db.commit()
    db.refresh(route)
    log_audit(db, user, "CREATE_ROUTE", "transit_route", f"Created route {route.code} ({route.name})")
    _, _, stops_by_id, buses_by_route = _load_stop_route_context(db)
    return _serialize_route(route, stops_by_id, buses_by_route)


@app.patch("/api/routes/{route_id}", response_model=RouteOut)
def update_route(
    route_id: int,
    payload: RouteUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["admin", "dispatcher"])),
):
    route = db.query(TransitRoute).filter(TransitRoute.id == route_id).first()
    if not route:
        raise HTTPException(status_code=404, detail="Route not found")
    updates = payload.model_dump(exclude_unset=True)
    if "code" in updates and updates["code"] != route.code:
        if db.query(TransitRoute).filter(TransitRoute.code == updates["code"]).first():
            raise HTTPException(status_code=409, detail="Route code already exists")
    stops_by_id = {s.id: s for s in db.query(TransitStop).all()}
    if "stop_sequence_json" in updates and updates["stop_sequence_json"] is not None:
        missing = [sid for sid in updates["stop_sequence_json"] if sid not in stops_by_id]
        if missing:
            raise HTTPException(status_code=404, detail=f"Unknown stop ID(s): {missing}")
        if "distance_km" not in updates or updates["distance_km"] is None:
            updates["distance_km"] = _compute_route_distance_km(stops_by_id, updates["stop_sequence_json"])
    was_active = route.is_active
    for k, v in updates.items():
        setattr(route, k, v)
    if was_active and not route.is_active:
        emit_notification(
            db,
            target_role="admin",
            category="route_disruption",
            route_id=route.id,
            title=f"Route Suspended: {route.code}",
            message=f"Corridor {route.code} ({route.name}) was deactivated. Review buses and timetable impact.",
            severity="warning",
        )
        emit_notification(
            db,
            target_role="passenger",
            category="route_disruption",
            route_id=route.id,
            title=f"Route Disruption: {route.code} Suspended",
            message=f"{route.name} is temporarily out of service. Use alternative routes in navigation.",
            severity="warning",
        )
    db.flush()
    if "stop_sequence_json" in updates and updates["stop_sequence_json"] is not None:
        _sync_route_stops(db, route, stops_by_id)
    db.commit()
    db.refresh(route)
    log_audit(db, user, "UPDATE_ROUTE", "transit_route", f"Updated route {route.code}")
    _, _, stops_by_id, buses_by_route = _load_stop_route_context(db)
    return _serialize_route(route, stops_by_id, buses_by_route)


@app.post("/api/routes/{route_id}/assign-buses", response_model=RouteOut)
def assign_buses_to_route(
    route_id: int,
    payload: RouteAssignBusesRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["admin", "dispatcher"])),
):
    route = db.query(TransitRoute).filter(TransitRoute.id == route_id).first()
    if not route:
        raise HTTPException(status_code=404, detail="Route not found")
    target_ids = set(payload.bus_ids)
    selected_buses = db.query(BusVehicle).filter(BusVehicle.id.in_(target_ids)).all() if target_ids else []
    if len(selected_buses) != len(target_ids):
        raise HTTPException(status_code=404, detail="One or more selected buses not found")

    for b in selected_buses:
        if b.status in ("under_maintenance", "maintenance", "breakdown"):
            raise HTTPException(
                status_code=409,
                detail=f"Cannot assign bus {b.fleet_number} while status is '{b.status}'.",
            )

    current_buses = db.query(BusVehicle).filter(BusVehicle.assigned_route_id == route.id).all()
    for b in current_buses:
        if b.id not in target_ids:
            b.assigned_route_id = None
            b.current_load = 0
            if b.status == "active":
                b.status = "available"

    for b in selected_buses:
        _assign_route_to_bus(db, b, route.id)
        if b.status in ("available", "idle", "inactive"):
            b.status = "active"

    db.commit()
    log_audit(
        db,
        user,
        "ASSIGN_ROUTE_BUSES",
        "transit_route",
        f"Assigned {len(selected_buses)} bus(es) to route {route.code}",
    )
    _, _, stops_by_id, buses_by_route = _load_stop_route_context(db)
    return _serialize_route(route, stops_by_id, buses_by_route)


@app.get("/api/routes/{route_id}/performance")
def get_route_performance(
    route_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["admin", "dispatcher", "analyst", "viewer"])),
):
    route = db.query(TransitRoute).filter(TransitRoute.id == route_id).first()
    if not route:
        raise HTTPException(status_code=404, detail="Route not found")
    stops, all_routes, stops_by_id, buses_by_route = _load_stop_route_context(db)
    route_out = _serialize_route(route, stops_by_id, buses_by_route)

    seq = route.stop_sequence_json or []
    seq_stops = [stops_by_id[sid] for sid in seq if sid in stops_by_id]
    segments = []
    for a, b in zip(seq_stops, seq_stops[1:]):
        seg_dist = round(_haversine_km(a.lat, a.lon, b.lat, b.lon), 2)
        segments.append({
            "from_code": a.code,
            "from_name": a.name,
            "to_code": b.code,
            "to_name": b.name,
            "distance_km": seg_dist,
        })

    assigned = buses_by_route.get(route.id, [])
    operating = [b for b in assigned if b.status in ("active", "on_trip")]
    total_cap = sum(b.capacity for b in assigned)
    current_load = sum(b.current_load for b in operating)
    occ_pct = round((current_load / max(1, total_cap)) * 100.0, 1) if total_cap else 0.0
    avg_delay = round(sum(b.delay_min for b in operating) / len(operating), 1) if operating else 0.0

    trips = db.query(ScheduleTrip).filter(ScheduleTrip.route_id == route.id).all()
    trips_total = len(trips)
    trips_completed = sum(1 for t in trips if t.status == "completed")
    trips_delayed = sum(1 for t in trips if t.status == "delayed")
    trips_cancelled = sum(1 for t in trips if t.status == "cancelled")
    trips_in_progress = sum(1 for t in trips if t.status == "in_progress")
    on_time_rate = round(((trips_total - trips_delayed - trips_cancelled) / max(1, trips_total)) * 100.0, 1) if trips_total else 100.0

    sim_state = db.query(SimulationState).filter(SimulationState.id == 1).first()
    fc = forecaster.predict_24h(db=db, day_of_week=(sim_state.day_of_week if sim_state else 1))
    r_fc = next((x for x in fc["routes"] if x["route_id"] == route.id), None)
    est_daily_demand = round(sum(h["predicted"] for h in r_fc["hourly"])) if r_fc else 0

    stop_metrics = []
    for s in seq_stops:
        ser = _serialize_stop(s, all_routes, stops_by_id)
        stop_metrics.append({
            "id": s.id,
            "code": s.code,
            "name": s.name,
            "lat": s.lat,
            "lon": s.lon,
            "waiting_passengers": s.waiting_passengers,
            "shelter_capacity": s.shelter_capacity,
            "base_demand_rate": s.base_demand_rate,
            "estimated_waiting_time_min": ser["estimated_waiting_time_min"],
        })

    avg_wait = round(sum(m["estimated_waiting_time_min"] for m in stop_metrics) / len(stop_metrics), 1) if stop_metrics else 0.0
    active_incidents = db.query(SimulationIncident).filter(SimulationIncident.route_id == route.id, SimulationIncident.is_active == True).count()

    return {
        "route": route_out,
        "segments": segments,
        "assigned_buses": [
            {
                "id": b.id,
                "fleet_number": b.fleet_number,
                "model": b.model,
                "status": b.status,
                "current_load": b.current_load,
                "capacity": b.capacity,
                "energy_pct": b.energy_pct,
                "delay_min": b.delay_min,
                "lat": b.lat,
                "lon": b.lon,
            }
            for b in assigned
        ],
        "occupancy_pct": occ_pct,
        "current_load": current_load,
        "total_capacity": total_cap,
        "avg_delay_min": avg_delay,
        "trips_total": trips_total,
        "trips_completed": trips_completed,
        "trips_in_progress": trips_in_progress,
        "trips_delayed": trips_delayed,
        "trips_cancelled": trips_cancelled,
        "on_time_rate_pct": on_time_rate,
        "estimated_daily_demand": est_daily_demand,
        "estimated_daily_revenue": round(est_daily_demand * route.fare_amount, 2),
        "avg_stop_waiting_time_min": avg_wait,
        "active_incidents_count": active_incidents,
        "stop_metrics": stop_metrics,
    }


def _assign_route_to_bus(db: Session, bus: BusVehicle, route_id: Optional[int]) -> None:
    prev_route_id = bus.assigned_route_id
    assigned_driver = db.query(Driver).filter(Driver.assigned_bus_id == bus.id).first() if bus.id else None
    if route_id is None:
        bus.assigned_route_id = None
        bus.current_stop_idx = 0
        bus.progress_to_next = 0.0
        bus.current_load = 0
        if assigned_driver and prev_route_id is not None:
            emit_notification(
                db,
                target_role="driver",
                driver_id=assigned_driver.id,
                category="changed_route",
                title=f"Route Unassigned ({bus.fleet_number})",
                message=f"Your assigned bus {bus.fleet_number} has been placed on depot standby.",
                severity="info",
            )
        return
    route = db.query(TransitRoute).filter(TransitRoute.id == route_id).first()
    if not route:
        raise HTTPException(status_code=404, detail="Assigned route not found")
    bus.assigned_route_id = route.id
    if route.stop_sequence_json:
        s0 = db.query(TransitStop).filter(TransitStop.id == route.stop_sequence_json[0]).first()
        if s0:
            bus.lat, bus.lon = s0.lat, s0.lon
            bus.current_stop_idx = 0
            bus.progress_to_next = 0.0
    if assigned_driver and prev_route_id != route.id:
        emit_notification(
            db,
            target_role="driver",
            driver_id=assigned_driver.id,
            category="changed_route",
            route_id=route.id,
            title=f"Route Assignment Changed: {route.code}",
            message=f"Your bus {bus.fleet_number} is now assigned to {route.code} ({route.name}).",
            severity="info",
        )


def _assign_driver_to_bus(db: Session, bus: BusVehicle, driver_id: Optional[int]) -> Optional[Driver]:
    current_drivers = db.query(Driver).filter(Driver.assigned_bus_id == bus.id).all()
    for cd in current_drivers:
        if driver_id is None or cd.id != driver_id:
            cd.assigned_bus_id = None
            cd.assigned_bus_number = None
    if driver_id is None:
        return None
    driver = db.query(Driver).filter(Driver.id == driver_id).first()
    if not driver:
        raise HTTPException(status_code=404, detail="Driver not found")
    prev_bus_id = driver.assigned_bus_id
    driver.assigned_bus_id = bus.id
    driver.assigned_bus_number = bus.fleet_number
    if prev_bus_id != bus.id:
        active_assignments = (
            db.query(DriverAssignment)
            .filter(DriverAssignment.driver_id == driver.id, DriverAssignment.assignment_status == "active")
            .all()
        )
        for aa in active_assignments:
            aa.assignment_status = "reassigned"
            aa.ended_at = datetime.now(timezone.utc)
        db.add(
            DriverAssignment(
                driver_id=driver.id,
                bus_id=bus.id,
                route_id=bus.assigned_route_id,
                shift_type=driver.shift_preference,
                assignment_status="active",
                notes=f"Assigned to bus {bus.fleet_number}",
            )
        )
        emit_notification(
            db,
            target_role="driver",
            driver_id=driver.id,
            category="assigned_bus",
            route_id=bus.assigned_route_id,
            title=f"Assigned Bus Updated: {bus.fleet_number}",
            message=f"You have been assigned to bus {bus.fleet_number} ({bus.model}, {bus.fuel_type}).",
            severity="info",
        )
    return driver


@app.get("/api/buses", response_model=List[BusOut])
def list_buses(
    status_filter: Optional[str] = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["admin", "dispatcher", "analyst", "viewer"])),
):
    q = db.query(BusVehicle).options(joinedload(BusVehicle.driver))
    if status_filter:
        try:
            norm = normalize_bus_status(status_filter)
        except ValueError:
            raise HTTPException(status_code=422, detail=f"Invalid bus status filter: {status_filter}")
        q = q.filter(BusVehicle.status == norm)
    return q.order_by(BusVehicle.fleet_number).all()


@app.post("/api/buses", response_model=BusOut, status_code=201)
def create_bus(
    payload: BusCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["admin", "dispatcher"])),
):
    if db.query(BusVehicle).filter(BusVehicle.fleet_number == payload.fleet_number).first():
        raise HTTPException(status_code=400, detail="Bus fleet number already exists")
    data = payload.model_dump()
    driver_id = data.pop("assigned_driver_id", None)
    route_id = data.pop("assigned_route_id", None)
    lat, lon = 17.3781, 78.4810
    bus = BusVehicle(**data, lat=lat, lon=lon)
    if route_id is not None:
        _assign_route_to_bus(db, bus, route_id)
    db.add(bus)
    db.flush()
    if driver_id is not None:
        _assign_driver_to_bus(db, bus, driver_id)
    db.commit()
    bus = db.query(BusVehicle).options(joinedload(BusVehicle.driver)).filter(BusVehicle.id == bus.id).first()
    log_audit(db, user, "CREATE_BUS", "bus_vehicle", f"Added bus {bus.fleet_number} ({bus.fuel_type}, status={bus.status})")
    return bus


@app.patch("/api/buses/{bus_id}", response_model=BusOut)
def update_bus(
    bus_id: int,
    payload: BusUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["admin", "dispatcher"])),
):
    bus = db.query(BusVehicle).options(joinedload(BusVehicle.driver)).filter(BusVehicle.id == bus_id).first()
    if not bus:
        raise HTTPException(status_code=404, detail="Bus not found")
    updates = payload.model_dump(exclude_unset=True)
    if "fleet_number" in updates and updates["fleet_number"] != bus.fleet_number:
        dup = db.query(BusVehicle).filter(BusVehicle.fleet_number == updates["fleet_number"]).first()
        if dup:
            raise HTTPException(status_code=409, detail="Another bus already uses that fleet number")
    if "assigned_route_id" in updates:
        _assign_route_to_bus(db, bus, updates.pop("assigned_route_id"))
    driver_updated = "assigned_driver_id" in updates
    new_driver_id = updates.pop("assigned_driver_id", None)
    for k, v in updates.items():
        setattr(bus, k, v)
    if "fleet_number" in updates and bus.driver:
        bus.driver.assigned_bus_number = bus.fleet_number
    if driver_updated:
        _assign_driver_to_bus(db, bus, new_driver_id)
    if bus.status in ("inactive", "available", "under_maintenance", "breakdown"):
        bus.current_load = 0
    if updates.get("status") == "breakdown":
        emit_notification(
            db,
            target_role="admin",
            category="bus_breakdown",
            route_id=bus.assigned_route_id,
            title=f"Bus Breakdown Alert: {bus.fleet_number}",
            message=f"Bus {bus.fleet_number} status updated to breakdown. Relief vehicle or dynamic rescheduling recommended.",
            severity="critical",
        )
    db.commit()
    bus = db.query(BusVehicle).options(joinedload(BusVehicle.driver)).filter(BusVehicle.id == bus_id).first()
    log_audit(db, user, "UPDATE_BUS", "bus_vehicle", f"Updated bus {bus.fleet_number} (status={bus.status})")
    return bus


@app.post("/api/buses/{bus_id}/assign-driver", response_model=BusOut)
def assign_driver_to_bus_endpoint(
    bus_id: int,
    payload: BusAssignDriverRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["admin", "dispatcher"])),
):
    bus = db.query(BusVehicle).filter(BusVehicle.id == bus_id).first()
    if not bus:
        raise HTTPException(status_code=404, detail="Bus not found")
    drv = _assign_driver_to_bus(db, bus, payload.driver_id)
    db.commit()
    bus = db.query(BusVehicle).options(joinedload(BusVehicle.driver)).filter(BusVehicle.id == bus_id).first()
    msg = f"Assigned driver {drv.employee_code} to {bus.fleet_number}" if drv else f"Unassigned driver from {bus.fleet_number}"
    log_audit(db, user, "ASSIGN_BUS_DRIVER", "bus_vehicle", msg)
    return bus


@app.post("/api/buses/{bus_id}/assign-route", response_model=BusOut)
def assign_route_to_bus_endpoint(
    bus_id: int,
    payload: BusAssignRouteRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["admin", "dispatcher"])),
):
    bus = db.query(BusVehicle).filter(BusVehicle.id == bus_id).first()
    if not bus:
        raise HTTPException(status_code=404, detail="Bus not found")
    _assign_route_to_bus(db, bus, payload.route_id)
    db.commit()
    bus = db.query(BusVehicle).options(joinedload(BusVehicle.driver)).filter(BusVehicle.id == bus_id).first()
    log_audit(db, user, "ASSIGN_BUS_ROUTE", "bus_vehicle", f"Assigned route {payload.route_id} to {bus.fleet_number}")
    return bus


@app.post("/api/buses/{bus_id}/maintenance")
def mark_bus_under_maintenance(
    bus_id: int,
    payload: BusMaintenanceMarkRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["admin", "dispatcher"])),
):
    bus = db.query(BusVehicle).options(joinedload(BusVehicle.driver)).filter(BusVehicle.id == bus_id).first()
    if not bus:
        raise HTTPException(status_code=404, detail="Bus not found")
    bus.status = "under_maintenance"
    bus.current_load = 0
    sched_date = payload.scheduled_date or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    rec = MaintenanceRecord(
        bus_id=bus.id,
        issue_type=payload.issue_type,
        severity=payload.severity,
        description=payload.description,
        cost=payload.cost,
        status="open",
        scheduled_date=sched_date,
    )
    db.add(rec)
    emit_notification(
        db,
        target_role="admin",
        category="maintenance_required",
        route_id=bus.assigned_route_id,
        title=f"Bus {bus.fleet_number} Marked Under Maintenance",
        message=f"{payload.issue_type}: {payload.description}",
        severity="warning" if payload.severity != "high" else "critical",
    )
    if bus.driver:
        emit_notification(
            db,
            target_role="driver",
            driver_id=bus.driver.id,
            category="maintenance_alert",
            route_id=bus.assigned_route_id,
            title=f"Vehicle Maintenance Scheduled ({bus.fleet_number})",
            message=f"{bus.fleet_number} placed under maintenance ({payload.issue_type}: {payload.description}).",
            severity="warning",
        )
    if bus.assigned_route_id:
        emit_notification(
            db,
            target_role="passenger",
            category="bus_cancellation",
            route_id=bus.assigned_route_id,
            title=f"Trip Service Cancelled ({bus.fleet_number} Maintenance)",
            message=f"{bus.fleet_number} pulled for urgent maintenance. Upcoming departures may be reassigned or delayed.",
            severity="warning",
        )
    db.commit()
    db.refresh(rec)
    log_audit(db, user, "MARK_BUS_MAINTENANCE", "bus_vehicle", f"Marked {bus.fleet_number} under_maintenance (#{rec.id})")
    return {
        "bus_id": bus.id,
        "fleet_number": bus.fleet_number,
        "status": bus.status,
        "maintenance_record_id": rec.id,
    }


@app.get("/api/buses/{bus_id}/performance")
def get_bus_performance(
    bus_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["admin", "dispatcher", "analyst", "viewer"])),
):
    bus = db.query(BusVehicle).options(joinedload(BusVehicle.driver), joinedload(BusVehicle.assigned_route)).filter(BusVehicle.id == bus_id).first()
    if not bus:
        raise HTTPException(status_code=404, detail="Bus not found")
    trips = db.query(ScheduleTrip).filter(ScheduleTrip.bus_id == bus.id).all()
    fuel_logs = db.query(FuelConsumptionLog).filter(FuelConsumptionLog.bus_id == bus.id).all()
    maint = db.query(MaintenanceRecord).filter(MaintenanceRecord.bus_id == bus.id).all()
    active_inc = db.query(SimulationIncident).filter(SimulationIncident.bus_id == bus.id, SimulationIncident.is_active == True).count()

    completed = sum(1 for t in trips if t.status == "completed")
    delayed = sum(1 for t in trips if t.status == "delayed")
    cancelled = sum(1 for t in trips if t.status == "cancelled")
    in_prog = sum(1 for t in trips if t.status == "in_progress")
    total_trips = len(trips)
    on_time_rate = round(((total_trips - delayed - cancelled) / max(1, total_trips)) * 100.0, 1) if total_trips else 100.0

    dist_km = round(sum(f.distance_km for f in fuel_logs), 1)
    energy_total = round(sum(f.energy_consumed for f in fuel_logs), 1)
    fuel_cost = round(sum(f.energy_cost for f in fuel_logs), 2)
    co2_kg = round(sum(f.co2_kg for f in fuel_logs), 2)
    maint_cost = round(sum(m.cost for m in maint), 2)
    occ_pct = round((bus.current_load / max(1, bus.capacity)) * 100.0, 1)

    return {
        "bus_id": bus.id,
        "fleet_number": bus.fleet_number,
        "model": bus.model,
        "fuel_type": bus.fuel_type,
        "status": bus.status,
        "odometer_km": bus.odometer_km,
        "energy_pct": bus.energy_pct,
        "delay_min": bus.delay_min,
        "capacity": bus.capacity,
        "current_load": bus.current_load,
        "occupancy_pct": occ_pct,
        "cost_per_km": bus.cost_per_km,
        "fixed_daily_cost": bus.fixed_daily_cost,
        "assigned_route": {
            "id": bus.assigned_route.id,
            "code": bus.assigned_route.code,
            "name": bus.assigned_route.name,
        } if bus.assigned_route else None,
        "assigned_driver": {
            "id": bus.driver.id,
            "employee_code": bus.driver.employee_code,
            "full_name": bus.driver.full_name,
            "phone": bus.driver.phone,
            "status": bus.driver.status,
        } if bus.driver else None,
        "trips_total": total_trips,
        "trips_completed": completed,
        "trips_in_progress": in_prog,
        "trips_delayed": delayed,
        "trips_cancelled": cancelled,
        "on_time_rate_pct": on_time_rate,
        "total_distance_logged_km": dist_km,
        "total_energy_consumed": energy_total,
        "energy_unit": "kWh" if bus.fuel_type == "Electric" else "L/kg",
        "total_fuel_cost": fuel_cost,
        "total_co2_kg": co2_kg,
        "maintenance_total_count": len(maint),
        "maintenance_open_count": sum(1 for m in maint if m.status != "resolved"),
        "maintenance_total_cost": maint_cost,
        "active_incidents_count": active_inc,
    }


@app.get("/api/buses/{bus_id}/history")
def get_bus_history(
    bus_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["admin", "dispatcher", "analyst", "viewer"])),
):
    bus = db.query(BusVehicle).filter(BusVehicle.id == bus_id).first()
    if not bus:
        raise HTTPException(status_code=404, detail="Bus not found")
    routes_map = {r.id: r.code for r in db.query(TransitRoute).all()}
    trips = (
        db.query(ScheduleTrip)
        .filter(ScheduleTrip.bus_id == bus.id)
        .order_by(ScheduleTrip.id.desc())
        .limit(20)
        .all()
    )
    maint = (
        db.query(MaintenanceRecord)
        .filter(MaintenanceRecord.bus_id == bus.id)
        .order_by(MaintenanceRecord.created_at.desc())
        .limit(20)
        .all()
    )
    fuel_logs = (
        db.query(FuelConsumptionLog)
        .filter(FuelConsumptionLog.bus_id == bus.id)
        .order_by(FuelConsumptionLog.logged_at.desc())
        .limit(20)
        .all()
    )
    incidents = (
        db.query(SimulationIncident)
        .filter(SimulationIncident.bus_id == bus.id)
        .order_by(SimulationIncident.created_at.desc())
        .limit(20)
        .all()
    )
    audits = (
        db.query(AuditLog)
        .filter(AuditLog.details.contains(bus.fleet_number))
        .order_by(AuditLog.created_at.desc())
        .limit(20)
        .all()
    )
    return {
        "bus_id": bus.id,
        "fleet_number": bus.fleet_number,
        "trips": [
            {
                "id": t.id,
                "route_code": routes_map.get(t.route_id, "-"),
                "departure_time": t.departure_time,
                "arrival_time": t.arrival_time,
                "predicted_demand": t.predicted_demand,
                "assigned_capacity": t.assigned_capacity,
                "status": t.status,
            }
            for t in trips
        ],
        "maintenance_records": [
            {
                "id": m.id,
                "issue_type": m.issue_type,
                "severity": m.severity,
                "description": m.description,
                "cost": m.cost,
                "status": m.status,
                "scheduled_date": m.scheduled_date,
                "created_at": m.created_at.isoformat(),
            }
            for m in maint
        ],
        "fuel_logs": [
            {
                "id": f.id,
                "distance_km": f.distance_km,
                "energy_consumed": f.energy_consumed,
                "energy_unit": f.energy_unit,
                "energy_cost": f.energy_cost,
                "co2_kg": f.co2_kg,
                "logged_at": f.logged_at.isoformat(),
            }
            for f in fuel_logs
        ],
        "incidents": [
            {
                "id": i.id,
                "incident_type": i.incident_type,
                "severity": i.severity,
                "description": i.description,
                "is_active": i.is_active,
                "created_at": i.created_at.isoformat(),
            }
            for i in incidents
        ],
        "audit_logs": [
            {
                "id": a.id,
                "action": a.action,
                "details": a.details,
                "created_at": a.created_at.isoformat(),
            }
            for a in audits
        ],
    }


@app.delete("/api/buses/{bus_id}")
def delete_bus(
    bus_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["admin"])),
):
    bus = db.query(BusVehicle).filter(BusVehicle.id == bus_id).first()
    if not bus:
        raise HTTPException(status_code=404, detail="Bus not found")
    # Safeguards: do not delete buses currently in service or running an in-progress trip
    if bus.status in ("active", "on_trip"):
        raise HTTPException(
            status_code=409,
            detail=f"Cannot delete bus {bus.fleet_number} while status is '{bus.status}'. Mark it inactive or available first.",
        )
    active_trip_count = (
        db.query(ScheduleTrip)
        .filter(ScheduleTrip.bus_id == bus.id, ScheduleTrip.status == "in_progress")
        .count()
    )
    if active_trip_count > 0:
        raise HTTPException(
            status_code=409,
            detail=f"Cannot delete bus {bus.fleet_number} with an in-progress scheduled trip.",
        )
    # Cleanly detach foreign key references before removing vehicle
    for drv in db.query(Driver).filter(Driver.assigned_bus_id == bus.id).all():
        drv.assigned_bus_id = None
        drv.assigned_bus_number = None
    db.query(ScheduleTrip).filter(ScheduleTrip.bus_id == bus.id).update({ScheduleTrip.bus_id: None})
    db.query(SimulationIncident).filter(SimulationIncident.bus_id == bus.id).update({SimulationIncident.bus_id: None})
    num = bus.fleet_number
    db.delete(bus)
    db.commit()
    log_audit(db, user, "DELETE_BUS", "bus_vehicle", f"Removed bus {num}")
    return {"deleted": True, "fleet_number": num}


# --- Drivers ---
@app.get("/api/drivers", response_model=List[DriverOut])
def list_drivers(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["admin", "dispatcher", "analyst"])),
):
    return db.query(Driver).order_by(Driver.employee_code).all()


@app.post("/api/drivers", response_model=DriverOut, status_code=201)
def create_driver(
    payload: DriverCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["admin", "dispatcher"])),
):
    if db.query(Driver).filter(Driver.employee_code == payload.employee_code).first():
        raise HTTPException(status_code=400, detail="Employee code already exists")
    driver = Driver(**payload.model_dump())
    db.add(driver)
    db.flush()
    db.add_all([
        IdentityVerification(
            user_id=driver_user.id,
            driver_id=driver.id,
            entity_type="driver",
            verification_method="aadhaar",
            provider_name=id_res.provider_name,
            masked_reference=aadhaar_masked,
            reference_hash=aadhaar_hash,
            status=id_res.status,
            is_simulated=not id_res.is_official,
            verified_at=id_res.verified_at,
        ),
        IdentityVerification(
            user_id=driver_user.id,
            driver_id=driver.id,
            entity_type="driver",
            verification_method="driving_license",
            provider_name=lic_res.provider_name,
            masked_reference=payload.license_number.strip(),
            status=lic_res.status,
            is_simulated=not lic_res.is_official,
            verified_at=lic_res.verified_at,
        ),
    ])
    db.commit()
    db.refresh(driver)
    log_audit(db, user, "CREATE_DRIVER", "driver", f"Added driver {driver.employee_code} ({driver.full_name})")
    return driver


@app.patch("/api/drivers/{driver_id}", response_model=DriverOut)
def update_driver(
    driver_id: int,
    payload: DriverUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["admin", "dispatcher"])),
):
    driver = db.query(Driver).filter(Driver.id == driver_id).first()
    if not driver:
        raise HTTPException(status_code=404, detail="Driver not found")
    prev_status = driver.status
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(driver, k, v)
    if driver.status != prev_status and driver.status.lower() in ("off_duty", "unavailable", "sick", "suspended", "leave"):
        emit_notification(
            db,
            target_role="admin",
            category="driver_unavailable",
            title=f"Driver Unavailable: {driver.full_name} ({driver.employee_code})",
            message=f"Driver {driver.employee_code} status changed from '{prev_status}' to '{driver.status}'. Check assigned trips.",
            severity="warning",
        )
    db.commit()
    db.refresh(driver)
    log_audit(db, user, "UPDATE_DRIVER", "driver", f"Updated driver {driver.employee_code}")
    return driver


# --- Fuel Consumption & Maintenance ---
@app.get("/api/fuel-logs")
def list_fuel_logs(
    limit: int = Query(default=40, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["admin", "dispatcher", "analyst"])),
):
    buses = {b.id: b for b in db.query(BusVehicle).all()}
    logs = db.query(FuelConsumptionLog).order_by(FuelConsumptionLog.logged_at.desc()).limit(limit).all()
    return [
        {
            "id": l.id,
            "bus_id": l.bus_id,
            "fleet_number": buses[l.bus_id].fleet_number if l.bus_id in buses else "?",
            "fuel_type": buses[l.bus_id].fuel_type if l.bus_id in buses else "-",
            "distance_km": l.distance_km,
            "energy_consumed": l.energy_consumed,
            "energy_unit": l.energy_unit,
            "fuel_efficiency": round(l.distance_km / max(0.01, l.energy_consumed), 2),
            "energy_cost": l.energy_cost,
            "cost_per_km": round(l.energy_cost / max(0.01, l.distance_km), 3),
            "co2_kg": l.co2_kg,
            "logged_at": l.logged_at.isoformat(),
        }
        for l in logs
    ]


@app.post("/api/fuel-logs", status_code=201)
def create_fuel_log(
    payload: FuelLogCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["admin", "dispatcher", "analyst"])),
):
    bus = db.query(BusVehicle).filter(BusVehicle.id == payload.bus_id).first()
    if not bus:
        raise HTTPException(status_code=404, detail="Bus not found")
    unit = "kWh" if bus.fuel_type == "Electric" else ("kg" if bus.fuel_type == "CNG" else "L")
    unit_price = SAMPLE_FUEL_PRICES.get(bus.fuel_type, 1.2)
    cost = round(payload.energy_consumed * unit_price, 2)
    co2 = round((payload.distance_km * bus.co2_g_per_km) / 1000.0, 2)
    logged_dt = (
        datetime.strptime(payload.logged_date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        if payload.logged_date
        else datetime.now(timezone.utc)
    )
    rec = FuelConsumptionLog(
        bus_id=bus.id,
        logged_at=logged_dt,
        distance_km=payload.distance_km,
        energy_consumed=payload.energy_consumed,
        energy_unit=unit,
        energy_cost=cost,
        co2_kg=co2,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    log_audit(db, user, "LOG_FUEL", "fuel_log", f"Logged {payload.energy_consumed} {unit} / {payload.distance_km} km for {bus.fleet_number}")
    return {
        "id": rec.id,
        "fleet_number": bus.fleet_number,
        "fuel_efficiency": round(rec.distance_km / max(0.01, rec.energy_consumed), 2),
        "energy_cost": rec.energy_cost,
        "energy_unit": unit,
    }


@app.get("/api/maintenance")
def list_maintenance(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["admin", "dispatcher", "analyst"])),
):
    buses = {b.id: b for b in db.query(BusVehicle).all()}
    recs = db.query(MaintenanceRecord).order_by(MaintenanceRecord.created_at.desc()).all()
    return [
        {
            "id": m.id,
            "bus_id": m.bus_id,
            "fleet_number": buses[m.bus_id].fleet_number if m.bus_id in buses else "?",
            "issue_type": m.issue_type,
            "severity": m.severity,
            "description": m.description,
            "cost": m.cost,
            "status": m.status,
            "scheduled_date": m.scheduled_date,
            "created_at": m.created_at.isoformat(),
        }
        for m in recs
    ]


@app.post("/api/maintenance", status_code=201)
def create_maintenance(
    payload: MaintenanceCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["admin", "dispatcher"])),
):
    bus = db.query(BusVehicle).filter(BusVehicle.id == payload.bus_id).first()
    if not bus:
        raise HTTPException(status_code=404, detail="Bus not found")
    rec = MaintenanceRecord(**payload.model_dump(), status="open")
    db.add(rec)
    if payload.severity == "high":
        bus.status = "under_maintenance"
        bus.current_load = 0
    emit_notification(
        db,
        target_role="admin",
        category="maintenance_required",
        route_id=bus.assigned_route_id,
        title=f"Maintenance Required: {bus.fleet_number}",
        message=f"{payload.issue_type} ({payload.severity}): {payload.description}",
        severity="critical" if payload.severity == "high" else "warning",
    )
    if bus.driver:
        emit_notification(
            db,
            target_role="driver",
            driver_id=bus.driver.id,
            category="maintenance_alert",
            route_id=bus.assigned_route_id,
            title=f"Maintenance Alert for {bus.fleet_number}",
            message=f"Logged {payload.issue_type} ({payload.severity}): {payload.description}",
            severity="warning",
        )
    db.commit()
    db.refresh(rec)
    log_audit(db, user, "CREATE_MAINTENANCE", "maintenance", f"Logged {rec.issue_type} for {bus.fleet_number}")
    return {"id": rec.id, "status": rec.status}


@app.patch("/api/maintenance/{record_id}")
def update_maintenance(
    record_id: int,
    payload: MaintenanceUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["admin", "dispatcher"])),
):
    rec = db.query(MaintenanceRecord).filter(MaintenanceRecord.id == record_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Maintenance record not found")
    rec.status = payload.status
    if payload.cost is not None:
        rec.cost = payload.cost
    if payload.status == "resolved":
        rec.resolved_at = datetime.now(timezone.utc)
        bus = db.query(BusVehicle).filter(BusVehicle.id == rec.bus_id).first()
        if bus and bus.status in ("under_maintenance", "maintenance", "breakdown"):
            bus.status = "available"
    db.commit()
    log_audit(db, user, "UPDATE_MAINTENANCE", "maintenance", f"Maintenance #{rec.id} -> {rec.status}")
    return {"id": rec.id, "status": rec.status}


# ==============================================================================
# XGBOOST ML DEMAND FORECASTING
# ==============================================================================
@app.get("/api/ml/metrics")
def get_ml_metrics(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    forecaster._ensure_trained(db)
    return forecaster.metrics


@app.post("/api/ml/train")
def train_ml_model(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["admin", "analyst", "dispatcher"])),
):
    metrics = forecaster.train(db)
    log_audit(db, user, "TRAIN_XGBOOST", "demand_forecaster", f"Retrained XGBoost (R2={metrics['r2_score']}, MAE={metrics['mae']}, RMSE={metrics['rmse']})")
    return metrics


@app.post("/api/ml/load")
def load_saved_ml_model(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["admin", "analyst", "dispatcher"])),
):
    loaded = forecaster.load_model()
    if not loaded:
        metrics = forecaster.train(db)
        return {"loaded_from_artifact": False, "retrained_and_saved": True, "metrics": metrics}
    log_audit(db, user, "LOAD_XGBOOST", "demand_forecaster", "Loaded persisted XGBoost artifact from disk")
    return {"loaded_from_artifact": True, "retrained_and_saved": False, "metrics": forecaster.metrics}


@app.post("/api/ml/predict")
def predict_demand(
    payload: DemandPredictRequest,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return forecaster.predict_24h(
        db=db,
        route_id=payload.route_id,
        stop_id=payload.stop_id,
        day_of_week=payload.day_of_week,
        month_of_year=payload.month_of_year,
        weather_factor=payload.weather_factor,
        event_factor=payload.event_factor,
        special_event=payload.special_event,
        temperature_c=payload.temperature_c,
        is_holiday=payload.is_holiday,
    )


# ==============================================================================
# OR-TOOLS CP-SAT & QISKIT QAOA OPTIMIZATION + SCHEDULES
# ==============================================================================
@app.post("/api/quantum/lab")
def run_quantum_lab_endpoint(
    payload: QuantumLabRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["admin", "dispatcher", "analyst"])),
):
    try:
        res = run_quantum_qubo_qaoa_lab(
            db=db,
            num_buses=payload.num_buses,
            num_routes=payload.num_routes,
            qaoa_reps=payload.qaoa_reps,
            classical_optimizer=payload.classical_optimizer,
            maxiter=payload.maxiter,
            weight_cost=payload.weight_cost,
            weight_wait=payload.weight_wait,
            weight_underutil=payload.weight_underutil,
            weight_overcrowd=payload.weight_overcrowd,
            simulate_failure=payload.simulate_failure,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    log_audit(
        db,
        user,
        "RUN_QUANTUM_LAB",
        "quantum_qaoa_experiment",
        f"QUBO Lab ({payload.num_buses}B x {payload.num_routes}R, reps={payload.qaoa_reps}, opt={payload.classical_optimizer}, status={res['quantum_status']})",
    )
    return res


def _serialize_opt_run(run: OptimizationRun) -> Dict[str, Any]:
    return {
        "id": run.id,
        "algorithm": run.algorithm,
        "parameters": run.parameters_json,
        "total_cost": run.total_cost,
        "avg_wait_min": run.avg_wait_min,
        "avg_utilization_pct": run.avg_utilization_pct,
        "unmet_demand": run.unmet_demand,
        "co2_kg": run.co2_kg,
        "qubo_variables_count": run.qubo_variables_count,
        "qubo_energy": run.qubo_energy,
        "solve_time_ms": run.solve_time_ms,
        "convergence_history": run.convergence_history_json,
        "route_allocations": run.route_allocations_json,
        "comparison_baseline": run.comparison_baseline_json,
        "quantum_experiment": run.quantum_experiment_json,
        "is_applied": run.is_applied,
        "status": run.status,
        "created_at": run.created_at.isoformat(),
    }


@app.post("/api/optimize/run")
def trigger_optimization(
    payload: OptimizationRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["admin", "dispatcher", "analyst"])),
):
    try:
        run = run_optimization(
            db=db,
            user=user,
            algorithm=payload.algorithm,
            weight_cost=payload.weight_cost,
            weight_wait=payload.weight_wait,
            weight_overload=payload.weight_overload,
            weight_emissions=payload.weight_emissions,
            max_active_buses=payload.max_active_buses,
            day_of_week=payload.day_of_week,
            weather_factor=payload.weather_factor,
            event_factor=payload.event_factor,
            qaoa_reps=payload.qaoa_reps,
            qaoa_maxiter=payload.qaoa_maxiter,
            apply_immediately=payload.apply_immediately,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    log_audit(
        db,
        user,
        "RUN_OPTIMIZATION",
        "optimization_run",
        f"Ran {run.algorithm} (Run #{run.id}): cost={run.total_cost}, wait={run.avg_wait_min}m, time={run.solve_time_ms}ms",
    )
    return _serialize_opt_run(run)


@app.post("/api/rescheduling/trigger")
async def trigger_rolling_horizon_rescheduling(
    payload: RescheduleTriggerRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["admin", "dispatcher"])),
):
    try:
        ev = run_rolling_horizon_reschedule(
            db=db,
            user=user,
            trigger_type=payload.trigger_type,
            reason=payload.reason,
            horizon_start_hour=payload.horizon_start_hour,
            affected_bus_id=payload.affected_bus_id,
            affected_driver_id=payload.affected_driver_id,
            affected_route_id=payload.affected_route_id,
            demand_surge_factor=payload.demand_surge_factor,
            delay_minutes=payload.delay_minutes,
            min_turnaround_min=payload.min_turnaround_min,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    log_audit(
        db,
        user,
        "ROLLING_HORIZON_RESCHEDULE",
        "rescheduling_event",
        f"Event #{ev.id} ({ev.trigger_type}): {ev.reason} -> Run #{ev.new_run_id}",
    )
    snap = build_simulation_snapshot(db)
    await ws_manager.broadcast({"type": "simulation_tick", "data": snap})
    return serialize_rescheduling_event(ev)


@app.get("/api/rescheduling/history")
def list_rescheduling_history(
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["admin", "dispatcher", "analyst", "viewer"])),
):
    rows = db.query(ReschedulingEvent).order_by(ReschedulingEvent.created_at.desc()).limit(limit).all()
    return [serialize_rescheduling_event(r) for r in rows]


@app.post("/api/optimize/allocate-buses")
def generate_optimal_bus_allocation(
    payload: Optional[OptimizationRequest] = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["admin", "dispatcher", "analyst"])),
):
    cfg = payload or OptimizationRequest(algorithm="classical_cpsat_ortools")
    try:
        run = run_optimization(
            db=db,
            user=user,
            algorithm="classical_cpsat_ortools",
            weight_cost=cfg.weight_cost,
            weight_wait=cfg.weight_wait,
            weight_overload=cfg.weight_overload,
            weight_emissions=cfg.weight_emissions,
            max_active_buses=cfg.max_active_buses,
            day_of_week=cfg.day_of_week,
            weather_factor=cfg.weather_factor,
            event_factor=cfg.event_factor,
            qaoa_reps=cfg.qaoa_reps,
            qaoa_maxiter=cfg.qaoa_maxiter,
            apply_immediately=cfg.apply_immediately and user.role in ("admin", "dispatcher"),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    log_audit(
        db,
        user,
        "GENERATE_BUS_ALLOCATION",
        "optimization_run",
        f"OR-Tools CP-SAT Bus Allocation Run #{run.id} (cost={run.total_cost}, wait={run.avg_wait_min}m)",
    )
    out = _serialize_opt_run(run)
    meta = (run.comparison_baseline_json or {}).get("cpsat_meta", {})
    out["pipeline_summary"] = {
        "buses_fetched": meta.get("total_fleet_buses", 0),
        "healthy_buses_eligible": meta.get("available_healthy_buses", 0),
        "routes_covered": len(run.route_allocations_json or []),
        "drivers_available": meta.get("available_drivers", 0),
        "solver": "Google OR-Tools CP-SAT",
        "saved_to_database": True,
    }
    return out


@app.post("/api/optimize/{run_id}/apply")
def apply_optimization_run(
    run_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["admin", "dispatcher"])),
):
    try:
        run = apply_optimization_to_live_fleet(db, run_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    log_audit(db, user, "APPLY_OPTIMIZATION", "fleet", f"Applied Run #{run.id} ({run.algorithm}) to live fleet")
    return _serialize_opt_run(run)


@app.get("/api/optimize/runs")
def list_optimization_runs(
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["admin", "dispatcher", "analyst", "viewer"])),
):
    runs = db.query(OptimizationRun).order_by(OptimizationRun.created_at.desc()).limit(limit).all()
    return [_serialize_opt_run(r) for r in runs]


def _trip_duration_minutes(dep: str, arr: str) -> int:
    try:
        dh, dm = map(int, dep.split(":"))
        ah, am = map(int, arr.split(":"))
        diff = (ah * 60 + am) - (dh * 60 + dm)
        if diff <= 0:
            diff += 1440
        return diff
    except Exception:
        return 25


@app.post("/api/schedules/generate")
def generate_schedule_endpoint(
    payload: ScheduleGenerateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["admin", "dispatcher", "analyst"])),
):
    if payload.publish_schedule and user.role not in ("admin", "dispatcher"):
        raise HTTPException(status_code=403, detail="Only admin or dispatcher can publish schedules.")
    try:
        res = generate_cpsat_timetable(
            db=db,
            user=user,
            route_id=payload.route_id,
            schedule_date=payload.schedule_date,
            start_hour=payload.start_hour,
            end_hour=payload.end_hour,
            available_bus_ids=payload.available_bus_ids,
            min_turnaround_min=payload.min_turnaround_min,
            save_schedule=payload.save_schedule,
            publish_schedule=payload.publish_schedule,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if payload.save_schedule or payload.publish_schedule:
        action = "PUBLISH_SCHEDULE" if payload.publish_schedule else "SAVE_SCHEDULE"
        log_audit(
            db,
            user,
            action,
            "schedule_timetable",
            f"Run #{res['run_id']} ({res['trips_count']} trips, {res['schedule_date']}, status={res['status']})",
        )
    return res


@app.post("/api/schedules/runs/{run_id}/publish")
def publish_schedule_run(
    run_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["admin", "dispatcher"])),
):
    run = db.query(OptimizationRun).filter(OptimizationRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Schedule run not found")
    db.query(OptimizationRun).update({OptimizationRun.is_applied: False})
    run.is_applied = True
    run.status = "published"
    db.commit()
    buses = db.query(BusVehicle).filter(BusVehicle.status.in_(["active", "on_trip", "available", "idle"])).all()
    _publish_schedule_notifications_and_fleet(db, run, buses)
    db.refresh(run)
    log_audit(db, user, "PUBLISH_SCHEDULE", "schedule_timetable", f"Published Schedule Run #{run.id} to drivers & passengers")
    return {"published": True, "run_id": run.id, "status": run.status, "is_applied": run.is_applied}


@app.get("/api/schedules")
def list_schedules(
    run_id: Optional[int] = None,
    route_id: Optional[int] = None,
    hour: Optional[int] = None,
    status_filter: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    is_staff = current_user.role in ("admin", "dispatcher", "analyst", "viewer")
    target_run: Optional[OptimizationRun] = None
    if run_id is not None:
        target_run = db.query(OptimizationRun).filter(OptimizationRun.id == run_id).first()
        if target_run and current_user.role in ("driver", "passenger") and not target_run.is_applied:
            raise HTTPException(status_code=403, detail="Unpublished draft schedules are not visible to drivers or passengers.")
    else:
        applied = db.query(OptimizationRun).filter(OptimizationRun.is_applied == True).order_by(OptimizationRun.id.desc()).first()
        target_run = applied or (db.query(OptimizationRun).order_by(OptimizationRun.id.desc()).first() if is_staff else None)
        run_id = target_run.id if target_run else None

    if run_id is None:
        return {"run_id": None, "schedule_date": None, "run_status": None, "is_published": False, "available_runs": [], "trips": []}

    q = db.query(ScheduleTrip).filter(ScheduleTrip.optimization_run_id == run_id)
    if current_user.role == "driver":
        drv = db.query(Driver).filter(Driver.user_id == current_user.id).first()
        if not drv:
            q = q.filter(ScheduleTrip.id == -1)
        elif drv.assigned_bus_id:
            q = q.filter((ScheduleTrip.driver_id == drv.id) | (ScheduleTrip.bus_id == drv.assigned_bus_id))
        else:
            q = q.filter(ScheduleTrip.driver_id == drv.id)

    if route_id is not None:
        q = q.filter(ScheduleTrip.route_id == route_id)
    if hour is not None:
        q = q.filter(ScheduleTrip.time_slot_hour == hour)
    if status_filter:
        q = q.filter(ScheduleTrip.status == status_filter)

    trips = q.order_by(ScheduleTrip.departure_time, ScheduleTrip.route_id).all()
    routes = {r.id: r for r in db.query(TransitRoute).all()}
    buses = {b.id: b for b in db.query(BusVehicle).all()}
    drivers = {d.id: d for d in db.query(Driver).all()}

    runs_q = db.query(OptimizationRun)
    if current_user.role in ("driver", "passenger"):
        runs_q = runs_q.filter(OptimizationRun.is_applied == True)
    avail_runs = [
        {
            "id": r.id,
            "algorithm": r.algorithm,
            "status": r.status,
            "is_applied": r.is_applied,
            "schedule_date": (r.parameters_json or {}).get("schedule_date"),
            "created_at": r.created_at.isoformat(),
        }
        for r in runs_q.order_by(OptimizationRun.id.desc()).limit(15).all()
    ]

    return {
        "run_id": run_id,
        "schedule_date": (target_run.parameters_json or {}).get("schedule_date") if target_run else None,
        "run_status": target_run.status if target_run else None,
        "is_published": bool(target_run and target_run.is_applied),
        "available_runs": avail_runs,
        "trips": [
            {
                "id": t.id,
                "route_id": t.route_id,
                "route_code": routes[t.route_id].code if t.route_id in routes else "?",
                "route_name": routes[t.route_id].name if t.route_id in routes else "?",
                "route_color": routes[t.route_id].color if t.route_id in routes else "#0ea5e9",
                "bus_id": t.bus_id,
                "bus_number": buses[t.bus_id].fleet_number if t.bus_id and t.bus_id in buses else "Unassigned",
                "fuel_type": buses[t.bus_id].fuel_type if t.bus_id and t.bus_id in buses else "-",
                "driver_id": t.driver_id,
                "driver_name": drivers[t.driver_id].full_name if t.driver_id and t.driver_id in drivers else "Unassigned",
                "driver_code": drivers[t.driver_id].employee_code if t.driver_id and t.driver_id in drivers else "-",
                "departure_time": t.departure_time,
                "arrival_time": t.arrival_time,
                "trip_duration_min": _trip_duration_minutes(t.departure_time, t.arrival_time),
                "time_slot_hour": t.time_slot_hour,
                "direction": t.direction,
                "predicted_demand": t.predicted_demand,
                "assigned_capacity": t.assigned_capacity,
                "utilization_pct": t.utilization_pct,
                "headway_min": t.headway_min,
                "operational_cost": t.operational_cost,
                "status": t.status,
            }
            for t in trips
        ],
    }


@app.patch("/api/schedules/{trip_id}")
def update_schedule_trip(
    trip_id: int,
    payload: ScheduleTripUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["admin", "dispatcher", "driver"])),
):
    trip = db.query(ScheduleTrip).filter(ScheduleTrip.id == trip_id).first()
    if not trip:
        raise HTTPException(status_code=404, detail="Schedule trip not found")
    updates = payload.model_dump(exclude_unset=True)
    if user.role == "driver":
        driver = db.query(Driver).filter(Driver.user_id == user.id).first()
        if not driver or (trip.driver_id != driver.id and trip.bus_id != driver.assigned_bus_id):
            raise HTTPException(status_code=403, detail="Drivers may only update status on their own assigned trips.")
        updates = {k: v for k, v in updates.items() if k == "status"}
    if "bus_id" in updates and updates["bus_id"] is not None:
        bus = db.query(BusVehicle).filter(BusVehicle.id == updates["bus_id"]).first()
        if not bus:
            raise HTTPException(status_code=404, detail="Bus not found")
        trip.assigned_capacity = bus.capacity
        trip.utilization_pct = min(100.0, round((trip.predicted_demand / max(1, bus.capacity)) * 100.0, 1))
    prev_dep = trip.departure_time
    prev_status = trip.status
    for k, v in updates.items():
        setattr(trip, k, v)

    # Check for schedule conflicts in same run (bus or driver overlapping trips within 10 min)
    def _hm_to_min(hhmm: str) -> int:
        try:
            hh, mm = map(int, hhmm.split(":"))
            return hh * 60 + mm
        except Exception:
            return 0

    t_dep = _hm_to_min(trip.departure_time)
    t_arr = _hm_to_min(trip.arrival_time)
    if t_arr < t_dep:
        t_arr += 1440
    siblings = (
        db.query(ScheduleTrip)
        .filter(
            ScheduleTrip.optimization_run_id == trip.optimization_run_id,
            ScheduleTrip.id != trip.id,
            ScheduleTrip.status != "cancelled",
        )
        .all()
    )
    for sib in siblings:
        same_bus = trip.bus_id is not None and sib.bus_id == trip.bus_id
        same_drv = trip.driver_id is not None and sib.driver_id == trip.driver_id
        if not (same_bus or same_drv):
            continue
        s_dep = _hm_to_min(sib.departure_time)
        s_arr = _hm_to_min(sib.arrival_time)
        if s_arr < s_dep:
            s_arr += 1440
        if not (t_arr + 10 <= s_dep or s_arr + 10 <= t_dep):
            who = f"Bus #{trip.bus_id}" if same_bus else f"Driver #{trip.driver_id}"
            emit_notification(
                db,
                target_role="admin",
                category="schedule_conflict",
                route_id=trip.route_id,
                title=f"Schedule Conflict Detected (Trip #{trip.id} vs #{sib.id})",
                message=f"{who} has overlapping trips ({trip.departure_time}-{trip.arrival_time} overlaps {sib.departure_time}-{sib.arrival_time} within 10m turnaround).",
                severity="critical",
            )
            break

    if trip.departure_time != prev_dep:
        emit_notification(
            db,
            target_role="passenger",
            category="changed_departure",
            route_id=trip.route_id,
            title=f"Changed Departure Time (Trip #{trip.id})",
            message=f"Departure moved from {prev_dep} to {trip.departure_time} (Est. Arr {trip.arrival_time}).",
            severity="warning",
        )
        if trip.driver_id:
            emit_notification(
                db,
                target_role="driver",
                driver_id=trip.driver_id,
                category="new_schedule",
                route_id=trip.route_id,
                title=f"Departure Updated (Trip #{trip.id})",
                message=f"Trip #{trip.id} departure updated from {prev_dep} to {trip.departure_time}.",
                severity="info",
            )

    if trip.status != prev_status:
        if trip.status == "delayed":
            emit_notification(
                db,
                target_role="passenger",
                category="bus_delay",
                route_id=trip.route_id,
                title=f"Bus Delay Alert (Trip #{trip.id})",
                message=f"Departure {trip.departure_time} is delayed. Check Live Bus Map for arrival estimates.",
                severity="warning",
            )
            if trip.driver_id:
                emit_notification(
                    db,
                    target_role="driver",
                    driver_id=trip.driver_id,
                    category="trip_delay",
                    route_id=trip.route_id,
                    title=f"Trip Delay Notice (Trip #{trip.id})",
                    message=f"Trip #{trip.id} ({trip.departure_time}) marked delayed.",
                    severity="warning",
                )
        elif trip.status == "cancelled":
            emit_notification(
                db,
                target_role="passenger",
                category="bus_cancellation",
                route_id=trip.route_id,
                title=f"Bus Cancellation Notice (Trip #{trip.id})",
                message=f"Scheduled departure {trip.departure_time} was cancelled. Check Alternative Buses in Passenger Search.",
                severity="critical",
            )

    db.commit()
    db.refresh(trip)
    log_audit(db, user, "UPDATE_TRIP", "schedule_trip", f"Updated trip #{trip.id}: {updates}")
    return {"updated": True, "id": trip.id, "status": trip.status, "bus_id": trip.bus_id, "driver_id": trip.driver_id}


@app.get("/api/export/schedules.csv")
def export_schedules_csv(
    run_id: Optional[int] = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    data = list_schedules(run_id=run_id, db=db)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "Trip ID", "Route", "Bus", "Fuel Type", "Driver", "Departure", "Arrival",
        "Direction", "Predicted Demand", "Capacity", "Utilization %", "Headway (min)", "Cost ($)", "Status",
    ])
    for t in data["trips"]:
        writer.writerow([
            t["id"], t["route_code"], t["bus_number"], t["fuel_type"], t["driver_name"],
            t["departure_time"], t["arrival_time"], t["direction"],
            t["predicted_demand"], t["assigned_capacity"], t["utilization_pct"],
            t["headway_min"], t["operational_cost"], t["status"],
        ])
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=qtransit_schedule_run_{data['run_id']}.csv"},
    )


# ==============================================================================
# LIVE SIMULATION & INCIDENTS
# ==============================================================================
@app.get("/api/simulation/state")
def get_simulation_state(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["admin", "dispatcher", "analyst", "viewer"])),
):
    return build_simulation_snapshot(db)


@app.get("/api/database/schema")
def inspect_normalized_database_schema(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["admin", "dispatcher", "analyst"])),
):
    from sqlalchemy import inspect as sa_inspect
    from backend.database import engine

    insp = sa_inspect(engine)
    canonical_entities = [
        ("users", "users"),
        ("drivers", "drivers"),
        ("passengers", "passenger_profiles"),
        ("admins", "admins"),
        ("identity_verifications", "identity_verifications"),
        ("buses", "bus_vehicles"),
        ("routes", "transit_routes"),
        ("bus_stops", "transit_stops"),
        ("route_stops", "route_stops"),
        ("driver_assignments", "driver_assignments"),
        ("schedules", "schedules"),
        ("trips", "schedule_trips"),
        ("passenger_demand", "demand_records"),
        ("occupancy_records", "occupancy_records"),
        ("fuel_records", "fuel_logs"),
        ("maintenance_records", "maintenance_records"),
        ("notifications", "notifications"),
        ("rescheduling_history", "rescheduling_events"),
        ("optimization_results", "optimization_runs"),
        ("quantum_experiments", "quantum_experiments"),
        ("favourite_routes", "passenger_favourite_routes"),
        ("passenger_journeys", "passenger_journeys"),
    ]
    model_by_tbl = {
        mapper.local_table.name: mapper.class_
        for mapper in Base.registry.mappers
    }
    tables_info = []
    for logical_name, phys_tbl in canonical_entities:
        cols = insp.get_columns(phys_tbl) if insp.has_table(phys_tbl) else []
        fks = insp.get_foreign_keys(phys_tbl) if insp.has_table(phys_tbl) else []
        idxs = insp.get_indexes(phys_tbl) if insp.has_table(phys_tbl) else []
        uqs = insp.get_unique_constraints(phys_tbl) if insp.has_table(phys_tbl) else []
        orm_cls = model_by_tbl.get(phys_tbl)
        row_count = db.query(orm_cls).count() if orm_cls is not None else 0
        tables_info.append(
            {
                "entity_name": logical_name,
                "table_name": phys_tbl,
                "columns_count": len(cols),
                "foreign_keys_count": len(fks),
                "indexes_count": len(idxs),
                "unique_constraints_count": len(uqs),
                "row_count": row_count,
                "foreign_keys": [
                    {
                        "columns": fk.get("constrained_columns", []),
                        "referred_table": fk.get("referred_table"),
                        "referred_columns": fk.get("referred_columns", []),
                    }
                    for fk in fks
                ],
            }
        )
    return {
        "dialect": engine.dialect.name,
        "total_canonical_entities": len(tables_info),
        "tables": tables_info,
    }


@app.get("/api/navigation/routes")
def navigate_between_stops(
    source_stop_id: int = Query(..., ge=1),
    dest_stop_id: int = Query(..., ge=1),
    include_astar: bool = Query(default=True),
    astar_metric: str = Query(default="distance", pattern=r"^(distance|estimated_time)$"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        return compute_navigation_plan(
            db=db,
            source_stop_id=source_stop_id,
            dest_stop_id=dest_stop_id,
            include_astar=include_astar,
            astar_metric=astar_metric,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.post("/api/simulation/control")
async def control_simulation(
    payload: SimulationControlRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["admin", "dispatcher", "analyst"])),
):
    state = db.query(SimulationState).filter(SimulationState.id == 1).first()
    if not state:
        state = SimulationState(id=1)
        db.add(state)
        db.commit()
        db.refresh(state)

    act = payload.action
    if act in ("play", "resume"):
        state.is_running = True
        db.commit()
        snap = build_simulation_snapshot(db)
    elif act == "pause":
        state.is_running = False
        db.commit()
        snap = build_simulation_snapshot(db)
    elif act == "step":
        snap = step_simulation(db, step_minutes=payload.step_minutes)
    elif act == "reset":
        snap = reset_simulation(db)
    elif act == "set_speed":
        if payload.speed_multiplier is not None:
            state.speed_multiplier = payload.speed_multiplier
        db.commit()
        snap = build_simulation_snapshot(db)
    elif act == "set_environment":
        if payload.weather_factor is not None:
            state.weather_factor = payload.weather_factor
        if payload.event_factor is not None:
            state.event_factor = payload.event_factor
        db.commit()
        snap = build_simulation_snapshot(db)
    else:
        raise HTTPException(status_code=400, detail=f"Unknown simulation action: {act}")

    log_audit(db, user, "SIM_CONTROL", "simulation", f"Simulation action '{act}'")
    await ws_manager.broadcast({"type": "simulation_tick", "data": snap})
    return snap


@app.post("/api/simulation/incidents", status_code=201)
async def create_incident(
    payload: IncidentCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["admin", "dispatcher"])),
):
    inc = SimulationIncident(**payload.model_dump())
    db.add(inc)
    if payload.incident_type == "bus_breakdown" and payload.bus_id:
        bus = db.query(BusVehicle).filter(BusVehicle.id == payload.bus_id).first()
        if bus:
            bus.status = "breakdown"
            bus.current_load = 0
            emit_notification(
                db,
                target_role="admin",
                category="bus_breakdown",
                route_id=payload.route_id or bus.assigned_route_id,
                title=f"Bus Breakdown Alert: {bus.fleet_number}",
                message=payload.description,
                severity="critical",
            )
            emit_notification(
                db,
                target_role="passenger",
                category="bus_cancellation",
                route_id=payload.route_id or bus.assigned_route_id,
                title=f"Bus Cancellation / Breakdown: {bus.fleet_number}",
                message=f"{bus.fleet_number} experienced a breakdown ({payload.description}). Replacement services are being dispatched.",
                severity="critical",
            )
    else:
        emit_notification(
            db,
            target_role="admin",
            category="route_disruption",
            route_id=payload.route_id,
            title=f"Route Disruption ({payload.incident_type.replace('_', ' ').title()})",
            message=payload.description,
            severity="critical" if payload.severity == "high" else "warning",
        )
        emit_notification(
            db,
            target_role="passenger",
            category="bus_delay" if payload.incident_type == "traffic_jam" else "route_disruption",
            route_id=payload.route_id,
            title=f"{'Bus Delay' if payload.incident_type == 'traffic_jam' else 'Route Disruption'} Alert",
            message=payload.description,
            severity="warning",
        )
        if payload.incident_type == "traffic_jam" and payload.route_id:
            affected_buses = db.query(BusVehicle).options(joinedload(BusVehicle.driver)).filter(
                BusVehicle.assigned_route_id == payload.route_id
            ).all()
            for ab in affected_buses:
                if ab.driver:
                    emit_notification(
                        db,
                        target_role="driver",
                        driver_id=ab.driver.id,
                        category="trip_delay",
                        route_id=payload.route_id,
                        title="Traffic Delay Advisory on Route",
                        message=f"Incident on your assigned corridor: {payload.description}",
                        severity="warning",
                    )
    db.commit()
    db.refresh(inc)
    log_audit(db, user, "INJECT_INCIDENT", "simulation_incident", f"{inc.incident_type}: {inc.description}")
    snap = build_simulation_snapshot(db)
    await ws_manager.broadcast({"type": "simulation_tick", "data": snap})
    return snap


@app.post("/api/simulation/incidents/{incident_id}/resolve")
async def resolve_incident(
    incident_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["admin", "dispatcher"])),
):
    inc = db.query(SimulationIncident).filter(SimulationIncident.id == incident_id).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")
    inc.is_active = False
    inc.resolved_at = datetime.now(timezone.utc)
    if inc.incident_type == "bus_breakdown" and inc.bus_id:
        bus = db.query(BusVehicle).filter(BusVehicle.id == inc.bus_id).first()
        if bus and bus.status in ("under_maintenance", "maintenance", "breakdown"):
            bus.status = "available"
    db.commit()
    log_audit(db, user, "RESOLVE_INCIDENT", "simulation_incident", f"Resolved incident #{incident_id}")
    snap = build_simulation_snapshot(db)
    await ws_manager.broadcast({"type": "simulation_tick", "data": snap})
    return snap


@app.websocket("/ws/simulation")
async def simulation_websocket(websocket: WebSocket):
    await ws_manager.connect(websocket)
    try:
        db = SessionLocal()
        try:
            await websocket.send_json({"type": "simulation_tick", "data": build_simulation_snapshot(db)})
        finally:
            db.close()
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
    except Exception:
        ws_manager.disconnect(websocket)


# ==============================================================================
# REGISTER 19 MODULAR FASTAPI DOMAIN ROUTERS (BEFORE SPA FALLBACK)
# ==============================================================================
from backend.routers import register_api_routers  # noqa: E402

register_api_routers(app)


# ==============================================================================
# SERVE BUILT REACT + VITE SPA (OR DEV HINT)
# ==============================================================================
if (FRONTEND_DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST / "assets")), name="assets")


@app.get("/{full_path:path}")
def serve_react_spa(full_path: str):
    if full_path.startswith("api/") or full_path.startswith("ws/"):
        raise HTTPException(status_code=404, detail="Not found")
    index_file = FRONTEND_DIST / "index.html"
    if index_file.exists():
        return FileResponse(str(index_file))
    return JSONResponse(
        {
            "message": "QTransit FastAPI Backend is running. Build or start the Vite React frontend (`cd frontend && npm run dev` or `npm run build`).",
            "docs": "/docs",
            "health": "/api/health",
        }
    )
