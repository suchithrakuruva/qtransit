"""Pydantic request and response schemas with strict input validation."""

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, field_validator


# --- Auth, OTP & Users ---
class UserRegister(BaseModel):
    username: str = Field(..., min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_.-]+$")
    email: str = Field(..., min_length=5, max_length=128)
    phone: Optional[str] = Field(default=None, max_length=32)
    full_name: str = Field(..., min_length=2, max_length=128)
    password: str = Field(..., min_length=6, max_length=128)
    role: str = Field(default="viewer")

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        if "@" not in v or "." not in v.split("@")[-1]:
            raise ValueError("Invalid email address format")
        return v.strip().lower()


class UserLogin(BaseModel):
    username: str = Field(..., min_length=2, max_length=64)
    password: str = Field(..., min_length=1, max_length=128)


class OTPRequest(BaseModel):
    identifier: str = Field(..., min_length=3, max_length=128, description="Username or email")
    purpose: str = Field(default="login", pattern=r"^(login|verify|reset)$")


class OTPVerify(BaseModel):
    identifier: str = Field(..., min_length=3, max_length=128)
    otp_code: str = Field(..., min_length=6, max_length=6, pattern=r"^\d{6}$")
    purpose: str = Field(default="login", pattern=r"^(login|verify|reset)$")


class DriverMobileOTPRequest(BaseModel):
    mobile_number: str = Field(..., min_length=8, max_length=20)
    purpose: str = Field(default="driver_login", pattern=r"^(driver_login|driver_register)$")


class DriverMobileOTPVerify(BaseModel):
    mobile_number: str = Field(..., min_length=8, max_length=20)
    otp_code: str = Field(..., min_length=6, max_length=6, pattern=r"^\d{6}$")
    purpose: str = Field(default="driver_login", pattern=r"^(driver_login|driver_register)$")


class DriverRegisterRequest(BaseModel):
    # Personal details
    full_name: str = Field(..., min_length=2, max_length=128)
    date_of_birth: str = Field(..., min_length=8, max_length=32)
    gender: Optional[str] = Field(default=None, max_length=32)
    mobile_number: str = Field(..., min_length=8, max_length=20)
    email: Optional[str] = Field(default=None, max_length=128)
    residential_address: str = Field(..., min_length=5, max_length=400)

    # Identity verification (raw Aadhaar validated & masked/hashed only — never stored unmasked)
    aadhaar_number: str = Field(..., min_length=12, max_length=16)

    # Driving details
    license_number: str = Field(..., min_length=5, max_length=64)
    license_issuing_authority: str = Field(..., min_length=2, max_length=128)
    license_expiry_date: str = Field(..., min_length=8, max_length=32)
    commercial_transport_authorized: bool = Field(...)

    # Employment and bus details
    employee_code: str = Field(..., min_length=2, max_length=32)
    assigned_bus_number: str = Field(..., min_length=2, max_length=32)
    bus_registration_number: str = Field(..., min_length=4, max_length=32)
    bus_type: str = Field(..., pattern=r"^(Electric|Hybrid|CNG|Diesel)$")
    assigned_route_code: str = Field(..., min_length=2, max_length=16)
    depot_division: str = Field(..., min_length=2, max_length=64)
    employment_status: str = Field(default="full_time", pattern=r"^(full_time|contract|probation)$")

    # Additional & OTP verification proof
    emergency_contact: str = Field(..., min_length=8, max_length=64)
    profile_photo_url: Optional[str] = Field(default=None, max_length=200000)
    mobile_verification_token: str = Field(..., min_length=10)


class DriverApprovalDecision(BaseModel):
    decision: str = Field(..., pattern=r"^(approve|reject)$")
    rejection_reason: Optional[str] = Field(default=None, max_length=300)


class PassengerMobileOTPRequest(BaseModel):
    mobile_number: str = Field(..., min_length=8, max_length=20)
    purpose: str = Field(default="passenger_login", pattern=r"^(passenger_login|passenger_register)$")


class PassengerMobileOTPVerify(BaseModel):
    mobile_number: str = Field(..., min_length=8, max_length=20)
    otp_code: str = Field(..., min_length=6, max_length=6, pattern=r"^\d{6}$")
    purpose: str = Field(default="passenger_login", pattern=r"^(passenger_login|passenger_register)$")


class PassengerRegisterRequest(BaseModel):
    # Personal details
    full_name: str = Field(..., min_length=2, max_length=128)
    date_of_birth: str = Field(..., min_length=8, max_length=32)
    gender: Optional[str] = Field(default=None, max_length=32)
    mobile_number: str = Field(..., min_length=8, max_length=20)
    email: Optional[str] = Field(default=None, max_length=128)
    residential_address: Optional[str] = Field(default=None, max_length=400)

    # Optional identity verification (Aadhaar is strictly optional for ordinary passengers)
    optional_id_type: Optional[str] = Field(
        default="none",
        pattern=r"^(none|student_id|senior_id|passport_or_voter|aadhaar_optional)$",
    )
    optional_id_number: Optional[str] = Field(default=None, max_length=32)

    # Additional optional details & mobile OTP verification proof
    emergency_contact: Optional[str] = Field(default=None, max_length=64)
    profile_photo_url: Optional[str] = Field(default=None, max_length=200000)
    pass_type: str = Field(default="commuter", pattern=r"^(commuter|student|senior|day_pass)$")
    mobile_verification_token: str = Field(..., min_length=10)


class UserOut(BaseModel):
    id: int
    username: str
    email: str
    phone: Optional[str] = None
    full_name: str
    role: str
    is_active: bool
    is_verified: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class UserRoleUpdate(BaseModel):
    role: str
    is_active: bool = True


# --- Network: Stops & Routes ---
class StopCreate(BaseModel):
    code: str = Field(..., min_length=2, max_length=16)
    name: str = Field(..., min_length=2, max_length=128)
    lat: float = Field(..., ge=-90.0, le=90.0)
    lon: float = Field(..., ge=-180.0, le=180.0)
    zone: str = "Central"
    hub_type: str = Field(default="standard", pattern=r"^(hub|major|standard)$")
    base_demand_rate: float = Field(default=1.0, ge=0.1, le=10.0)
    shelter_capacity: int = Field(default=40, ge=10, le=500)


class StopUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=128)
    lat: Optional[float] = Field(default=None, ge=-90.0, le=90.0)
    lon: Optional[float] = Field(default=None, ge=-180.0, le=180.0)
    zone: Optional[str] = None
    hub_type: Optional[str] = Field(default=None, pattern=r"^(hub|major|standard)$")
    base_demand_rate: Optional[float] = Field(default=None, ge=0.1, le=10.0)
    shelter_capacity: Optional[int] = Field(default=None, ge=10, le=500)


class StopOut(BaseModel):
    id: int
    code: str
    name: str
    lat: float
    lon: float
    zone: str
    hub_type: str
    base_demand_rate: float
    shelter_capacity: int
    waiting_passengers: int
    passenger_demand: int = 0
    estimated_waiting_time_min: float = 0.0
    nearby_routes: List[Dict[str, Any]] = []

    model_config = {"from_attributes": True}


class RouteCreate(BaseModel):
    code: str = Field(..., min_length=2, max_length=16)
    name: str = Field(..., min_length=2, max_length=128)
    color: str = Field(default="#38bdf8", pattern=r"^#[0-9a-fA-F]{6}$")
    distance_km: Optional[float] = Field(default=None, gt=0.5, le=200.0)
    base_cycle_min: int = Field(default=40, ge=10, le=300)
    peak_headway_min: int = Field(default=10, ge=3, le=120)
    offpeak_headway_min: int = Field(default=20, ge=5, le=180)
    fare_amount: float = Field(default=2.5, ge=0.5, le=50.0)
    is_active: bool = True
    stop_sequence_json: List[int] = Field(..., min_length=2)


class RouteUpdate(BaseModel):
    code: Optional[str] = Field(default=None, min_length=2, max_length=16)
    name: Optional[str] = Field(default=None, min_length=2, max_length=128)
    color: Optional[str] = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    distance_km: Optional[float] = Field(default=None, gt=0.5, le=200.0)
    base_cycle_min: Optional[int] = Field(default=None, ge=10, le=300)
    peak_headway_min: Optional[int] = Field(default=None, ge=3, le=120)
    offpeak_headway_min: Optional[int] = Field(default=None, ge=5, le=180)
    fare_amount: Optional[float] = Field(default=None, ge=0.5, le=50.0)
    is_active: Optional[bool] = None
    stop_sequence_json: Optional[List[int]] = Field(default=None, min_length=2)


class RouteAssignBusesRequest(BaseModel):
    bus_ids: List[int] = Field(default_factory=list)


class RouteOut(BaseModel):
    id: int
    code: str
    name: str
    color: str
    distance_km: float
    base_cycle_min: int
    estimated_travel_time_min: int = 20
    peak_headway_min: int
    offpeak_headway_min: int
    fare_amount: float
    is_active: bool
    route_status: str = "active"
    source: Optional[Dict[str, Any]] = None
    destination: Optional[Dict[str, Any]] = None
    intermediate_stops: List[Dict[str, Any]] = []
    buses_assigned_count: int = 0
    assigned_bus_numbers: List[str] = []
    stop_sequence_json: List[int]

    model_config = {"from_attributes": True}


# --- Fleet, Drivers, Fuel & Maintenance ---
BUS_STATUS_ALIASES = {
    "idle": "available",
    "charging": "inactive",
    "maintenance": "under_maintenance",
}
CANONICAL_BUS_STATUSES = (
    "active",
    "inactive",
    "on_trip",
    "available",
    "under_maintenance",
    "breakdown",
)


def normalize_bus_status(value: str) -> str:
    cleaned = value.strip().lower().replace(" ", "_")
    mapped = BUS_STATUS_ALIASES.get(cleaned, cleaned)
    if mapped not in CANONICAL_BUS_STATUSES:
        raise ValueError(f"Bus status must be one of: {', '.join(CANONICAL_BUS_STATUSES)}")
    return mapped


class BusCreate(BaseModel):
    fleet_number: str = Field(..., min_length=2, max_length=32)
    model: str = Field(..., min_length=2, max_length=64)
    fuel_type: str = Field(default="Electric", pattern=r"^(Electric|Hybrid|CNG|Diesel)$")
    capacity: int = Field(default=60, ge=15, le=180)
    energy_pct: float = Field(default=95.0, ge=0.0, le=100.0)
    cost_per_km: float = Field(default=1.1, ge=0.1, le=20.0)
    fixed_daily_cost: float = Field(default=110.0, ge=10.0, le=1000.0)
    co2_g_per_km: float = Field(default=0.0, ge=0.0, le=2500.0)
    status: str = Field(default="available")
    assigned_route_id: Optional[int] = None
    assigned_driver_id: Optional[int] = None

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str) -> str:
        return normalize_bus_status(v)


class BusUpdate(BaseModel):
    fleet_number: Optional[str] = Field(default=None, min_length=2, max_length=32)
    model: Optional[str] = Field(default=None, min_length=2, max_length=64)
    fuel_type: Optional[str] = Field(default=None, pattern=r"^(Electric|Hybrid|CNG|Diesel)$")
    status: Optional[str] = Field(default=None)
    assigned_route_id: Optional[int] = None
    assigned_driver_id: Optional[int] = None
    energy_pct: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    capacity: Optional[int] = Field(default=None, ge=15, le=180)
    cost_per_km: Optional[float] = Field(default=None, ge=0.1, le=20.0)
    fixed_daily_cost: Optional[float] = Field(default=None, ge=10.0, le=1000.0)
    co2_g_per_km: Optional[float] = Field(default=None, ge=0.0, le=2500.0)
    odometer_km: Optional[float] = Field(default=None, ge=0.0, le=2000000.0)

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: Optional[str]) -> Optional[str]:
        return normalize_bus_status(v) if v is not None else None


class BusAssignDriverRequest(BaseModel):
    driver_id: Optional[int] = None


class BusAssignRouteRequest(BaseModel):
    route_id: Optional[int] = None


class BusMaintenanceMarkRequest(BaseModel):
    issue_type: str = Field(default="scheduled_preventive_service", min_length=2, max_length=64)
    severity: str = Field(default="medium", pattern=r"^(low|medium|high)$")
    description: str = Field(..., min_length=3, max_length=500)
    cost: float = Field(default=220.0, ge=0.0, le=50000.0)
    scheduled_date: Optional[str] = Field(default=None, max_length=32)


class BusOut(BaseModel):
    id: int
    fleet_number: str
    model: str
    fuel_type: str
    capacity: int
    energy_pct: float
    cost_per_km: float
    fixed_daily_cost: float
    co2_g_per_km: float
    odometer_km: float
    status: str
    assigned_route_id: Optional[int]
    assigned_driver_id: Optional[int] = None
    assigned_driver_name: Optional[str] = None
    assigned_driver_code: Optional[str] = None
    current_stop_idx: int
    progress_to_next: float
    direction: int
    current_load: int
    lat: float
    lon: float
    delay_min: float

    model_config = {"from_attributes": True}


class DriverCreate(BaseModel):
    employee_code: str = Field(..., min_length=2, max_length=32)
    full_name: str = Field(..., min_length=2, max_length=128)
    license_number: str = Field(..., min_length=4, max_length=64)
    phone: str = Field(..., min_length=5, max_length=32)
    shift_preference: str = Field(default="morning", pattern=r"^(morning|evening|split)$")
    max_daily_hours: float = Field(default=8.0, ge=4.0, le=12.0)
    status: str = Field(default="available", pattern=r"^(available|on_duty|off_duty)$")
    assigned_bus_id: Optional[int] = None


class DriverUpdate(BaseModel):
    shift_preference: Optional[str] = Field(default=None, pattern=r"^(morning|evening|split)$")
    status: Optional[str] = Field(default=None, pattern=r"^(available|on_duty|off_duty|unavailable|sick|leave)$")
    assigned_bus_id: Optional[int] = None
    hours_worked_today: Optional[float] = Field(default=None, ge=0.0, le=16.0)


class DriverOut(BaseModel):
    id: int
    user_id: Optional[int] = None
    employee_code: str
    full_name: str
    date_of_birth: Optional[str] = None
    gender: Optional[str] = None
    phone: str
    email: Optional[str] = None
    residential_address: Optional[str] = None
    mobile_otp_verified: bool = True
    aadhaar_masked: Optional[str] = None
    aadhaar_verification_provider: str = "mock_dev_simulator"
    aadhaar_verification_status: str = "simulated_verified"
    identity_verification_date: Optional[datetime] = None
    license_number: str
    license_issuing_authority: Optional[str] = None
    license_expiry_date: Optional[str] = None
    license_verification_status: str = "simulated_verified"
    commercial_transport_authorized: bool = True
    shift_preference: str
    max_daily_hours: float
    hours_worked_today: float
    status: str
    assigned_bus_id: Optional[int] = None
    assigned_bus_number: Optional[str] = None
    bus_registration_number: Optional[str] = None
    bus_type: Optional[str] = None
    assigned_route_code: Optional[str] = None
    depot_division: Optional[str] = None
    employment_status: str = "full_time"
    emergency_contact: Optional[str] = None
    profile_photo_url: Optional[str] = None
    approval_status: str = "approved"
    rejection_reason: Optional[str] = None
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class MaintenanceCreate(BaseModel):
    bus_id: int
    issue_type: str = Field(..., min_length=2, max_length=64)
    severity: str = Field(default="medium", pattern=r"^(low|medium|high)$")
    description: str = Field(..., min_length=4, max_length=500)
    cost: float = Field(default=180.0, ge=0.0, le=50000.0)
    scheduled_date: str = Field(default="2026-12-09")


class MaintenanceUpdate(BaseModel):
    status: str = Field(..., pattern=r"^(open|in_progress|resolved)$")
    cost: Optional[float] = Field(default=None, ge=0.0, le=50000.0)


# --- ML Demand Forecasting ---
class DemandPredictRequest(BaseModel):
    route_id: Optional[int] = None
    stop_id: Optional[int] = None
    day_of_week: int = Field(default=1, ge=0, le=6)
    month_of_year: int = Field(default=12, ge=1, le=12)
    weather_factor: float = Field(default=1.0, ge=0.5, le=2.0)
    event_factor: float = Field(default=1.0, ge=0.8, le=2.5)
    special_event: bool = False
    temperature_c: float = Field(default=22.0, ge=-15.0, le=48.0)
    is_holiday: bool = False


# --- Optimization ---
class OptimizationRequest(BaseModel):
    algorithm: str = Field(
        default="hybrid_quantum_classical",
        pattern=r"^(classical_cpsat_ortools|quantum_qaoa_qiskit|hybrid_quantum_classical)$",
    )
    weight_cost: float = Field(default=0.30, ge=0.0, le=1.0)
    weight_wait: float = Field(default=0.35, ge=0.0, le=1.0)
    weight_overload: float = Field(default=0.25, ge=0.0, le=1.0)
    weight_emissions: float = Field(default=0.10, ge=0.0, le=1.0)
    max_active_buses: Optional[int] = Field(default=None, ge=1, le=100)
    day_of_week: int = Field(default=1, ge=0, le=6)
    weather_factor: float = Field(default=1.0, ge=0.5, le=2.0)
    event_factor: float = Field(default=1.0, ge=0.8, le=2.5)
    qaoa_reps: int = Field(default=2, ge=1, le=4)
    qaoa_maxiter: int = Field(default=35, ge=10, le=120)
    apply_immediately: bool = False


class ScheduleTripUpdate(BaseModel):
    bus_id: Optional[int] = None
    driver_id: Optional[int] = None
    status: Optional[str] = Field(default=None, pattern=r"^(scheduled|in_progress|completed|delayed|cancelled)$")
    departure_time: Optional[str] = None
    arrival_time: Optional[str] = None


class ScheduleGenerateRequest(BaseModel):
    route_id: Optional[int] = None
    schedule_date: str = Field(default="2026-12-10", pattern=r"^\d{4}-\d{2}-\d{2}$")
    start_hour: int = Field(default=6, ge=0, le=22)
    end_hour: int = Field(default=22, ge=1, le=23)
    available_bus_ids: Optional[List[int]] = None
    min_turnaround_min: int = Field(default=8, ge=2, le=45)
    save_schedule: bool = False
    publish_schedule: bool = False
    preview_trips: Optional[List[Dict[str, Any]]] = None


# --- Simulation ---
class SimulationControlRequest(BaseModel):
    action: str = Field(..., pattern=r"^(play|pause|resume|step|reset|set_speed|set_environment)$")
    speed_multiplier: Optional[float] = Field(default=None, ge=0.5, le=20.0)
    weather_factor: Optional[float] = Field(default=None, ge=0.5, le=2.0)
    event_factor: Optional[float] = Field(default=None, ge=0.8, le=2.5)
    step_minutes: int = Field(default=5, ge=1, le=60)


class IncidentCreate(BaseModel):
    incident_type: str = Field(..., pattern=r"^(traffic_jam|bus_breakdown|demand_surge|weather_alert)$")
    severity: str = Field(default="medium", pattern=r"^(low|medium|high)$")
    route_id: Optional[int] = None
    stop_id: Optional[int] = None
    bus_id: Optional[int] = None
    description: str = Field(..., min_length=3, max_length=400)
    impact_factor: float = Field(default=1.5, ge=1.0, le=3.5)


class DriverDelayReport(BaseModel):
    trip_id: Optional[int] = None
    delay_minutes: int = Field(default=10, ge=2, le=90)
    reason: str = Field(..., min_length=3, max_length=300)
    report_type: str = Field(default="traffic_delay", pattern=r"^(traffic_delay|route_disruption)$")


class DriverBreakdownReport(BaseModel):
    trip_id: Optional[int] = None
    issue_type: str = Field(default="mechanical_breakdown", min_length=3, max_length=64)
    description: str = Field(..., min_length=4, max_length=400)


class DriverEmergencyReport(BaseModel):
    trip_id: Optional[int] = None
    emergency_type: str = Field(default="medical_or_safety", min_length=3, max_length=64)
    description: str = Field(..., min_length=4, max_length=400)


class RescheduleTriggerRequest(BaseModel):
    trigger_type: str = Field(
        default="bus_breakdown",
        pattern=r"^(bus_breakdown|driver_unavailable|demand_increase|route_disruption|bus_unavailable|significant_delay)$",
    )
    reason: str = Field(..., min_length=3, max_length=400)
    horizon_start_hour: Optional[int] = Field(default=None, ge=0, le=22)
    affected_bus_id: Optional[int] = None
    affected_driver_id: Optional[int] = None
    affected_route_id: Optional[int] = None
    demand_surge_factor: float = Field(default=1.35, ge=1.0, le=2.5)
    delay_minutes: int = Field(default=15, ge=2, le=90)
    min_turnaround_min: int = Field(default=8, ge=2, le=45)


class OccupancyEstimateRequest(BaseModel):
    previous_occupancy: int = Field(default=28, ge=0, le=200)
    bus_capacity: int = Field(default=70, ge=15, le=180)
    predicted_demand: float = Field(default=45.0, ge=0.0, le=500.0)
    boarding_estimate: Optional[int] = Field(default=None, ge=0, le=200)
    alighting_estimate: Optional[int] = Field(default=None, ge=0, le=200)
    is_hub_stop: bool = False


class FuelPricesUpdate(BaseModel):
    Electric: float = Field(default=0.14, gt=0.01, le=50.0)
    Hybrid: float = Field(default=1.25, gt=0.01, le=50.0)
    CNG: float = Field(default=0.95, gt=0.01, le=50.0)
    Diesel: float = Field(default=1.35, gt=0.01, le=50.0)


class FuelLogCreate(BaseModel):
    bus_id: int
    distance_km: float = Field(..., gt=0.5, le=2000.0)
    energy_consumed: float = Field(..., gt=0.1, le=2000.0)
    logged_date: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")


class QuantumLabRequest(BaseModel):
    num_buses: int = Field(default=3, ge=2, le=4)
    num_routes: int = Field(default=2, ge=2, le=3)
    qaoa_reps: int = Field(default=2, ge=1, le=4)
    classical_optimizer: str = Field(default="COBYLA", pattern=r"^(COBYLA|SLSQP)$")
    maxiter: int = Field(default=35, ge=10, le=100)
    weight_cost: float = Field(default=0.25, ge=0.0, le=1.0)
    weight_wait: float = Field(default=0.25, ge=0.0, le=1.0)
    weight_underutil: float = Field(default=0.25, ge=0.0, le=1.0)
    weight_overcrowd: float = Field(default=0.25, ge=0.0, le=1.0)
    simulate_failure: bool = False
