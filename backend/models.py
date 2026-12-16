"""Relational SQLAlchemy ORM models compatible with PostgreSQL and SQLite."""

from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from backend.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(64), unique=True, nullable=False, index=True)
    email = Column(String(128), unique=True, nullable=False, index=True)
    phone = Column(String(32), nullable=True)
    full_name = Column(String(128), nullable=False)
    password_hash = Column(String(256), nullable=False)
    role = Column(String(32), nullable=False, default="viewer")  # admin, dispatcher, analyst, driver, passenger, viewer
    is_active = Column(Boolean, default=True, nullable=False)
    is_verified = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    optimization_runs = relationship("OptimizationRun", back_populates="created_by")
    audit_logs = relationship("AuditLog", back_populates="user")
    admin_profile = relationship("AdminProfile", back_populates="user", uselist=False)
    driver_profile = relationship("Driver", back_populates="user", foreign_keys="Driver.user_id", uselist=False)
    passenger_profile = relationship("PassengerProfile", back_populates="user", uselist=False)
    identity_verifications = relationship("IdentityVerification", back_populates="user", cascade="all, delete-orphan")


class AdminProfile(Base):
    __tablename__ = "admins"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    admin_code = Column(String(32), unique=True, nullable=False, index=True)
    department = Column(String(64), nullable=False, default="Transit Control & Operations")
    designation = Column(String(64), nullable=False, default="Transport Administrator")
    access_level = Column(String(32), nullable=False, default="full_control")
    is_super_admin = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    user = relationship("User", back_populates="admin_profile")


class OTPCode(Base):
    __tablename__ = "otp_codes"

    id = Column(Integer, primary_key=True, index=True)
    identifier = Column(String(128), nullable=False, index=True)  # email or username
    purpose = Column(String(32), nullable=False, default="login")
    otp_hash = Column(String(128), nullable=False)
    attempts = Column(Integer, nullable=False, default=0)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    consumed = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class TransitStop(Base):
    __tablename__ = "transit_stops"
    __table_args__ = (
        CheckConstraint("lat >= -90 AND lat <= 90", name="ck_stop_lat_range"),
        CheckConstraint("lon >= -180 AND lon <= 180", name="ck_stop_lon_range"),
        CheckConstraint("shelter_capacity > 0", name="ck_stop_shelter_cap_pos"),
        CheckConstraint("waiting_passengers >= 0", name="ck_stop_waiting_nonneg"),
    )

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(16), unique=True, nullable=False, index=True)
    name = Column(String(128), nullable=False)
    lat = Column(Float, nullable=False)
    lon = Column(Float, nullable=False)
    zone = Column(String(64), nullable=False, default="Central")
    hub_type = Column(String(32), nullable=False, default="standard")  # hub, major, standard
    base_demand_rate = Column(Float, nullable=False, default=1.0)
    shelter_capacity = Column(Integer, nullable=False, default=40)
    waiting_passengers = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    route_stops = relationship("RouteStop", back_populates="stop", cascade="all, delete-orphan")


class TransitRoute(Base):
    __tablename__ = "transit_routes"
    __table_args__ = (
        CheckConstraint("distance_km >= 0", name="ck_route_distance_nonneg"),
        CheckConstraint("base_cycle_min > 0", name="ck_route_cycle_pos"),
        CheckConstraint("fare_amount >= 0", name="ck_route_fare_nonneg"),
    )

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(16), unique=True, nullable=False, index=True)
    name = Column(String(128), nullable=False)
    color = Column(String(16), nullable=False, default="#38bdf8")
    distance_km = Column(Float, nullable=False)
    base_cycle_min = Column(Integer, nullable=False)
    peak_headway_min = Column(Integer, nullable=False, default=10)
    offpeak_headway_min = Column(Integer, nullable=False, default=20)
    fare_amount = Column(Float, nullable=False, default=2.5)
    is_active = Column(Boolean, default=True, nullable=False)
    stop_sequence_json = Column(JSON, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    buses = relationship("BusVehicle", back_populates="assigned_route")
    route_stops = relationship("RouteStop", back_populates="route", cascade="all, delete-orphan", order_by="RouteStop.sequence_order")
    demand_records = relationship("DemandRecord", back_populates="route", cascade="all, delete-orphan")
    schedule_trips = relationship("ScheduleTrip", back_populates="route", cascade="all, delete-orphan")


class RouteStop(Base):
    __tablename__ = "route_stops"
    __table_args__ = (
        UniqueConstraint("route_id", "sequence_order", name="uq_route_stops_sequence"),
        Index("ix_route_stops_route_stop", "route_id", "stop_id"),
        CheckConstraint("sequence_order >= 1", name="ck_route_stops_seq_pos"),
    )

    id = Column(Integer, primary_key=True, index=True)
    route_id = Column(Integer, ForeignKey("transit_routes.id", ondelete="CASCADE"), nullable=False, index=True)
    stop_id = Column(Integer, ForeignKey("transit_stops.id", ondelete="CASCADE"), nullable=False, index=True)
    sequence_order = Column(Integer, nullable=False)
    distance_from_prev_km = Column(Float, nullable=False, default=0.0)
    estimated_segment_min = Column(Float, nullable=False, default=5.0)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    route = relationship("TransitRoute", back_populates="route_stops")
    stop = relationship("TransitStop", back_populates="route_stops")


class BusVehicle(Base):
    __tablename__ = "bus_vehicles"
    __table_args__ = (
        CheckConstraint("capacity > 0", name="ck_bus_capacity_pos"),
        CheckConstraint("energy_pct >= 0 AND energy_pct <= 100", name="ck_bus_energy_range"),
        CheckConstraint("current_load >= 0", name="ck_bus_load_nonneg"),
    )

    id = Column(Integer, primary_key=True, index=True)
    fleet_number = Column(String(32), unique=True, nullable=False, index=True)
    model = Column(String(64), nullable=False)
    fuel_type = Column(String(32), nullable=False)  # Electric, Hybrid, CNG, Diesel
    capacity = Column(Integer, nullable=False, default=60)
    energy_pct = Column(Float, nullable=False, default=92.0)
    cost_per_km = Column(Float, nullable=False, default=1.4)
    fixed_daily_cost = Column(Float, nullable=False, default=120.0)
    co2_g_per_km = Column(Float, nullable=False, default=0.0)
    odometer_km = Column(Float, nullable=False, default=14500.0)
    status = Column(String(32), nullable=False, default="active")  # active, inactive, on_trip, available, under_maintenance, breakdown
    assigned_route_id = Column(Integer, ForeignKey("transit_routes.id", ondelete="SET NULL"), nullable=True)
    current_stop_idx = Column(Integer, nullable=False, default=0)
    progress_to_next = Column(Float, nullable=False, default=0.0)
    direction = Column(Integer, nullable=False, default=1)
    current_load = Column(Integer, nullable=False, default=0)
    lat = Column(Float, nullable=False, default=0.0)
    lon = Column(Float, nullable=False, default=0.0)
    delay_min = Column(Float, nullable=False, default=0.0)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    assigned_route = relationship("TransitRoute", back_populates="buses")
    schedule_trips = relationship("ScheduleTrip", back_populates="bus")
    fuel_logs = relationship("FuelConsumptionLog", back_populates="bus", cascade="all, delete-orphan")
    maintenance_records = relationship("MaintenanceRecord", back_populates="bus", cascade="all, delete-orphan")
    occupancy_records = relationship("OccupancyRecord", back_populates="bus", cascade="all, delete-orphan")
    driver = relationship("Driver", back_populates="assigned_bus", uselist=False)

    @property
    def assigned_driver_id(self):
        return self.driver.id if self.driver else None

    @property
    def assigned_driver_name(self):
        return self.driver.full_name if self.driver else None

    @property
    def assigned_driver_code(self):
        return self.driver.employee_code if self.driver else None


class Driver(Base):
    __tablename__ = "drivers"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    employee_code = Column(String(32), unique=True, nullable=False, index=True)
    full_name = Column(String(128), nullable=False)
    date_of_birth = Column(String(32), nullable=True)
    gender = Column(String(32), nullable=True)
    phone = Column(String(32), unique=True, nullable=False, index=True)
    email = Column(String(128), nullable=True)
    residential_address = Column(Text, nullable=True)
    mobile_otp_verified = Column(Boolean, nullable=False, default=True)

    # Masked Aadhaar reference only — never store unmasked Aadhaar numbers
    aadhaar_masked = Column(String(32), nullable=True)
    aadhaar_ref_hash = Column(String(128), unique=True, nullable=True, index=True)
    aadhaar_verification_provider = Column(String(64), nullable=False, default="mock_dev_simulator")
    aadhaar_verification_status = Column(String(64), nullable=False, default="simulated_verified")
    identity_verification_date = Column(DateTime(timezone=True), nullable=True)

    # Driving Licence & Commercial Authorization
    license_number = Column(String(64), unique=True, nullable=False)
    license_issuing_authority = Column(String(128), nullable=True)
    license_expiry_date = Column(String(32), nullable=True)
    license_verification_status = Column(String(64), nullable=False, default="simulated_verified")
    commercial_transport_authorized = Column(Boolean, nullable=False, default=True)

    # Employment & Bus Assignment
    shift_preference = Column(String(32), nullable=False, default="morning")  # morning, evening, split
    max_daily_hours = Column(Float, nullable=False, default=8.0)
    hours_worked_today = Column(Float, nullable=False, default=0.0)
    status = Column(String(32), nullable=False, default="available")  # available, on_duty, off_duty
    assigned_bus_id = Column(Integer, ForeignKey("bus_vehicles.id", ondelete="SET NULL"), nullable=True)
    assigned_bus_number = Column(String(32), nullable=True)
    bus_registration_number = Column(String(32), nullable=True)
    bus_type = Column(String(32), nullable=True)
    assigned_route_code = Column(String(16), nullable=True)
    depot_division = Column(String(64), nullable=True, default="Central Metro Depot")
    employment_status = Column(String(32), nullable=False, default="full_time")

    # Additional & Approval Workflow
    emergency_contact = Column(String(64), nullable=True)
    profile_photo_url = Column(Text, nullable=True)
    approval_status = Column(String(32), nullable=False, default="approved", index=True)  # approved, pending_approval, rejected
    rejection_reason = Column(Text, nullable=True)
    approved_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    approved_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    user = relationship("User", back_populates="driver_profile", foreign_keys=[user_id])
    assigned_bus = relationship("BusVehicle", back_populates="driver")
    schedule_trips = relationship("ScheduleTrip", back_populates="driver")
    assignments = relationship("DriverAssignment", back_populates="driver", cascade="all, delete-orphan")
    identity_verifications = relationship("IdentityVerification", back_populates="driver", cascade="all, delete-orphan")


class DriverAssignment(Base):
    __tablename__ = "driver_assignments"
    __table_args__ = (
        Index("ix_driver_assignments_driver_status", "driver_id", "assignment_status"),
    )

    id = Column(Integer, primary_key=True, index=True)
    driver_id = Column(Integer, ForeignKey("drivers.id", ondelete="CASCADE"), nullable=False, index=True)
    bus_id = Column(Integer, ForeignKey("bus_vehicles.id", ondelete="SET NULL"), nullable=True, index=True)
    route_id = Column(Integer, ForeignKey("transit_routes.id", ondelete="SET NULL"), nullable=True, index=True)
    shift_type = Column(String(32), nullable=False, default="morning")
    assignment_status = Column(String(32), nullable=False, default="active")  # active | completed | reassigned | cancelled
    assigned_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    ended_at = Column(DateTime(timezone=True), nullable=True)
    notes = Column(Text, nullable=True)

    driver = relationship("Driver", back_populates="assignments")


class IdentityVerification(Base):
    __tablename__ = "identity_verifications"
    __table_args__ = (
        Index("ix_identity_verif_entity", "entity_type", "verification_method"),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    driver_id = Column(Integer, ForeignKey("drivers.id", ondelete="CASCADE"), nullable=True, index=True)
    passenger_id = Column(Integer, ForeignKey("passenger_profiles.id", ondelete="CASCADE"), nullable=True, index=True)
    entity_type = Column(String(32), nullable=False, default="driver")  # driver | passenger
    verification_method = Column(String(48), nullable=False)  # aadhaar | driving_license | optional_id
    provider_name = Column(String(96), nullable=False, default="mock_dev_simulator")
    masked_reference = Column(String(64), nullable=True)
    reference_hash = Column(String(128), nullable=True, index=True)
    status = Column(String(48), nullable=False, default="simulated_verified")
    is_simulated = Column(Boolean, nullable=False, default=True)
    verified_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    user = relationship("User", back_populates="identity_verifications")
    driver = relationship("Driver", back_populates="identity_verifications")
    passenger = relationship("PassengerProfile", back_populates="identity_verifications")


class PassengerProfile(Base):
    __tablename__ = "passenger_profiles"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    card_number = Column(String(32), unique=True, nullable=False, index=True)
    full_name = Column(String(128), nullable=False)
    date_of_birth = Column(String(32), nullable=True)
    gender = Column(String(32), nullable=True)
    phone = Column(String(32), unique=True, nullable=True, index=True)
    email = Column(String(128), nullable=True)
    residential_address = Column(Text, nullable=True)
    optional_id_type = Column(String(64), nullable=True)  # none | student_id | senior_id | voter_or_passport | aadhaar_optional
    optional_id_masked = Column(String(64), nullable=True)
    emergency_contact = Column(String(64), nullable=True)
    profile_photo_url = Column(Text, nullable=True)
    mobile_otp_verified = Column(Boolean, nullable=False, default=True)
    pass_type = Column(String(32), nullable=False, default="commuter")  # commuter, student, senior, day_pass
    home_stop_id = Column(Integer, ForeignKey("transit_stops.id", ondelete="SET NULL"), nullable=True)
    work_stop_id = Column(Integer, ForeignKey("transit_stops.id", ondelete="SET NULL"), nullable=True)
    total_trips = Column(Integer, nullable=False, default=0)
    wallet_balance = Column(Float, nullable=False, default=25.0)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    user = relationship("User", back_populates="passenger_profile")
    identity_verifications = relationship("IdentityVerification", back_populates="passenger", cascade="all, delete-orphan")


class FuelConsumptionLog(Base):
    __tablename__ = "fuel_logs"

    id = Column(Integer, primary_key=True, index=True)
    bus_id = Column(Integer, ForeignKey("bus_vehicles.id", ondelete="CASCADE"), nullable=False, index=True)
    logged_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    distance_km = Column(Float, nullable=False)
    energy_consumed = Column(Float, nullable=False)  # kWh for EV, Liters/kg for Hybrid/CNG/Diesel
    energy_unit = Column(String(16), nullable=False, default="kWh")
    energy_cost = Column(Float, nullable=False)
    co2_kg = Column(Float, nullable=False, default=0.0)

    bus = relationship("BusVehicle", back_populates="fuel_logs")


class MaintenanceRecord(Base):
    __tablename__ = "maintenance_records"

    id = Column(Integer, primary_key=True, index=True)
    bus_id = Column(Integer, ForeignKey("bus_vehicles.id", ondelete="CASCADE"), nullable=False, index=True)
    issue_type = Column(String(64), nullable=False)  # battery_check, brake_service, hvac, inverter_fault, tire_replacement
    severity = Column(String(16), nullable=False, default="medium")
    description = Column(Text, nullable=False)
    cost = Column(Float, nullable=False, default=0.0)
    status = Column(String(32), nullable=False, default="open")  # open, in_progress, resolved
    scheduled_date = Column(String(32), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    resolved_at = Column(DateTime(timezone=True), nullable=True)

    bus = relationship("BusVehicle", back_populates="maintenance_records")


class DemandRecord(Base):
    __tablename__ = "demand_records"

    id = Column(Integer, primary_key=True, index=True)
    route_id = Column(Integer, ForeignKey("transit_routes.id", ondelete="CASCADE"), nullable=False, index=True)
    stop_id = Column(Integer, ForeignKey("transit_stops.id", ondelete="CASCADE"), nullable=True, index=True)
    timestamp = Column(DateTime(timezone=True), nullable=False, index=True)
    hour_of_day = Column(Integer, nullable=False, index=True)
    day_of_week = Column(Integer, nullable=False)
    passenger_count = Column(Integer, nullable=False)
    weather_factor = Column(Float, nullable=False, default=1.0)
    event_factor = Column(Float, nullable=False, default=1.0)
    temperature_c = Column(Float, nullable=False, default=22.0)
    is_holiday = Column(Boolean, nullable=False, default=False)

    route = relationship("TransitRoute", back_populates="demand_records")


class OptimizationRun(Base):
    __tablename__ = "optimization_runs"

    id = Column(Integer, primary_key=True, index=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    algorithm = Column(String(64), nullable=False, index=True)
    parameters_json = Column(JSON, nullable=False)
    total_cost = Column(Float, nullable=False)
    avg_wait_min = Column(Float, nullable=False)
    avg_utilization_pct = Column(Float, nullable=False)
    unmet_demand = Column(Float, nullable=False)
    co2_kg = Column(Float, nullable=False)
    qubo_variables_count = Column(Integer, nullable=False, default=0)
    qubo_energy = Column(Float, nullable=True)
    solve_time_ms = Column(Float, nullable=False)
    convergence_history_json = Column(JSON, nullable=False)
    route_allocations_json = Column(JSON, nullable=False)
    comparison_baseline_json = Column(JSON, nullable=False)
    quantum_experiment_json = Column(JSON, nullable=True)
    is_applied = Column(Boolean, nullable=False, default=False)
    status = Column(String(32), nullable=False, default="completed")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    created_by = relationship("User", back_populates="optimization_runs")
    schedule_trips = relationship("ScheduleTrip", back_populates="optimization_run", cascade="all, delete-orphan")


class Schedule(Base):
    __tablename__ = "schedules"
    __table_args__ = (
        CheckConstraint("start_hour >= 0 AND start_hour <= 23", name="ck_schedule_start_hr"),
        CheckConstraint("end_hour >= 0 AND end_hour <= 23", name="ck_schedule_end_hr"),
    )

    id = Column(Integer, primary_key=True, index=True)
    optimization_run_id = Column(Integer, ForeignKey("optimization_runs.id", ondelete="CASCADE"), unique=True, nullable=True, index=True)
    route_id = Column(Integer, ForeignKey("transit_routes.id", ondelete="SET NULL"), nullable=True, index=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    schedule_date = Column(String(32), nullable=False, index=True)
    start_hour = Column(Integer, nullable=False, default=6)
    end_hour = Column(Integer, nullable=False, default=22)
    min_turnaround_min = Column(Integer, nullable=False, default=10)
    status = Column(String(32), nullable=False, default="draft", index=True)  # draft | published | archived
    is_published = Column(Boolean, nullable=False, default=False)
    published_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    trips = relationship("ScheduleTrip", back_populates="schedule", cascade="all, delete-orphan")


class ScheduleTrip(Base):
    __tablename__ = "schedule_trips"

    id = Column(Integer, primary_key=True, index=True)
    schedule_id = Column(Integer, ForeignKey("schedules.id", ondelete="CASCADE"), nullable=True, index=True)
    route_id = Column(Integer, ForeignKey("transit_routes.id", ondelete="CASCADE"), nullable=False, index=True)
    bus_id = Column(Integer, ForeignKey("bus_vehicles.id", ondelete="SET NULL"), nullable=True, index=True)
    driver_id = Column(Integer, ForeignKey("drivers.id", ondelete="SET NULL"), nullable=True, index=True)
    optimization_run_id = Column(Integer, ForeignKey("optimization_runs.id", ondelete="CASCADE"), nullable=True)
    departure_time = Column(String(16), nullable=False)
    arrival_time = Column(String(16), nullable=False)
    time_slot_hour = Column(Integer, nullable=False, index=True)
    direction = Column(String(16), nullable=False, default="outbound")
    predicted_demand = Column(Integer, nullable=False, default=0)
    assigned_capacity = Column(Integer, nullable=False, default=60)
    utilization_pct = Column(Float, nullable=False, default=0.0)
    headway_min = Column(Integer, nullable=False, default=15)
    operational_cost = Column(Float, nullable=False, default=0.0)
    status = Column(String(32), nullable=False, default="scheduled")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    schedule = relationship("Schedule", back_populates="trips")
    route = relationship("TransitRoute", back_populates="schedule_trips")
    bus = relationship("BusVehicle", back_populates="schedule_trips")
    driver = relationship("Driver", back_populates="schedule_trips")
    optimization_run = relationship("OptimizationRun", back_populates="schedule_trips")


class OccupancyRecord(Base):
    __tablename__ = "occupancy_records"
    __table_args__ = (
        CheckConstraint("bus_capacity > 0", name="ck_occ_cap_pos"),
        CheckConstraint("estimated_passengers >= 0", name="ck_occ_pax_nonneg"),
        CheckConstraint("occupancy_pct >= 0 AND occupancy_pct <= 100", name="ck_occ_pct_range"),
        Index("ix_occupancy_bus_time", "bus_id", "recorded_at"),
    )

    id = Column(Integer, primary_key=True, index=True)
    bus_id = Column(Integer, ForeignKey("bus_vehicles.id", ondelete="CASCADE"), nullable=False, index=True)
    route_id = Column(Integer, ForeignKey("transit_routes.id", ondelete="SET NULL"), nullable=True, index=True)
    trip_id = Column(Integer, ForeignKey("schedule_trips.id", ondelete="SET NULL"), nullable=True)
    stop_id = Column(Integer, ForeignKey("transit_stops.id", ondelete="SET NULL"), nullable=True)
    estimated_passengers = Column(Integer, nullable=False, default=0)
    bus_capacity = Column(Integer, nullable=False, default=60)
    occupancy_pct = Column(Float, nullable=False, default=0.0)
    crowd_level = Column(String(16), nullable=False, default="Low")  # Low | Moderate | High | Full
    is_sensor_verified = Column(Boolean, nullable=False, default=False)
    source_type = Column(String(32), nullable=False, default="simulated_model")
    recorded_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    bus = relationship("BusVehicle", back_populates="occupancy_records")


class QuantumExperiment(Base):
    __tablename__ = "quantum_experiments"
    __table_args__ = (
        CheckConstraint("num_buses >= 1", name="ck_qe_buses_pos"),
        CheckConstraint("num_routes >= 1", name="ck_qe_routes_pos"),
    )

    id = Column(Integer, primary_key=True, index=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    optimization_run_id = Column(Integer, ForeignKey("optimization_runs.id", ondelete="SET NULL"), nullable=True, index=True)
    problem_label = Column(String(128), nullable=False, default="Bus-to-Route QUBO Experiment")
    num_buses = Column(Integer, nullable=False)
    num_routes = Column(Integer, nullable=False)
    num_binary_vars = Column(Integer, nullable=False)
    num_qubits = Column(Integer, nullable=False)
    qaoa_reps = Column(Integer, nullable=False, default=1)
    classical_optimizer = Column(String(32), nullable=False, default="COBYLA")
    simulator_backend = Column(String(64), nullable=False, default="Qiskit StatevectorSampler")
    quantum_status = Column(String(32), nullable=False, default="completed")
    error_message = Column(Text, nullable=True)
    qubo_formulation_json = Column(JSON, nullable=False, default=dict)
    classical_objective = Column(Float, nullable=False, default=0.0)
    classical_time_ms = Column(Float, nullable=False, default=0.0)
    classical_violations = Column(Integer, nullable=False, default=0)
    quantum_objective = Column(Float, nullable=True)
    quantum_time_ms = Column(Float, nullable=True)
    quantum_violations = Column(Integer, nullable=True)
    optimality_gap_pct = Column(Float, nullable=True)
    best_bitstring = Column(String(64), nullable=True)
    convergence_trace_json = Column(JSON, nullable=False, default=list)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class SimulationIncident(Base):
    __tablename__ = "simulation_incidents"

    id = Column(Integer, primary_key=True, index=True)
    incident_type = Column(String(32), nullable=False)
    severity = Column(String(16), nullable=False, default="medium")
    route_id = Column(Integer, ForeignKey("transit_routes.id", ondelete="SET NULL"), nullable=True)
    stop_id = Column(Integer, ForeignKey("transit_stops.id", ondelete="SET NULL"), nullable=True)
    bus_id = Column(Integer, ForeignKey("bus_vehicles.id", ondelete="SET NULL"), nullable=True)
    description = Column(Text, nullable=False)
    impact_factor = Column(Float, nullable=False, default=1.5)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    resolved_at = Column(DateTime(timezone=True), nullable=True)


class SimulationState(Base):
    __tablename__ = "simulation_state"

    id = Column(Integer, primary_key=True)
    sim_minute = Column(Integer, nullable=False, default=480)
    day_of_week = Column(Integer, nullable=False, default=1)
    tick_count = Column(Integer, nullable=False, default=0)
    is_running = Column(Boolean, nullable=False, default=False)
    speed_multiplier = Column(Float, nullable=False, default=1.0)
    weather_factor = Column(Float, nullable=False, default=1.0)
    event_factor = Column(Float, nullable=False, default=1.0)
    total_passengers_served = Column(Integer, nullable=False, default=0)
    total_revenue = Column(Float, nullable=False, default=0.0)
    total_operating_cost = Column(Float, nullable=False, default=0.0)
    total_co2_kg = Column(Float, nullable=False, default=0.0)
    avg_wait_time_min = Column(Float, nullable=False, default=6.5)
    on_time_pct = Column(Float, nullable=False, default=94.0)
    updated_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    username = Column(String(64), nullable=False, default="system")
    action = Column(String(64), nullable=False)
    resource = Column(String(64), nullable=False)
    details = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    user = relationship("User", back_populates="audit_logs")


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)
    target_role = Column(String(32), nullable=False, index=True)  # driver | admin | dispatcher | passenger
    driver_id = Column(Integer, ForeignKey("drivers.id", ondelete="CASCADE"), nullable=True, index=True)
    category = Column(String(48), nullable=False, default="general", index=True)
    route_id = Column(Integer, nullable=True)
    title = Column(String(160), nullable=False)
    message = Column(Text, nullable=False)
    severity = Column(String(16), nullable=False, default="info")  # info | warning | critical
    is_read = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class PassengerFavouriteRoute(Base):
    __tablename__ = "passenger_favourite_routes"
    __table_args__ = (
        UniqueConstraint("user_id", "route_id", name="uq_passenger_favourite_user_route"),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    route_id = Column(Integer, ForeignKey("transit_routes.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class PassengerSearchHistory(Base):
    __tablename__ = "passenger_search_history"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    query_type = Column(String(32), nullable=False, default="route_od")  # route_od | bus_number
    bus_number = Column(String(32), nullable=True)
    from_stop_id = Column(Integer, ForeignKey("transit_stops.id", ondelete="SET NULL"), nullable=True)
    to_stop_id = Column(Integer, ForeignKey("transit_stops.id", ondelete="SET NULL"), nullable=True)
    from_stop_name = Column(String(128), nullable=True)
    to_stop_name = Column(String(128), nullable=True)
    travel_date = Column(String(32), nullable=True)
    preferred_time = Column(String(16), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class PassengerJourney(Base):
    __tablename__ = "passenger_journeys"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    route_code = Column(String(16), nullable=False)
    route_name = Column(String(128), nullable=False)
    bus_number = Column(String(32), nullable=False)
    from_stop_name = Column(String(128), nullable=False)
    to_stop_name = Column(String(128), nullable=False)
    journey_date = Column(String(32), nullable=False)
    departure_time = Column(String(16), nullable=False)
    arrival_time = Column(String(16), nullable=False)
    fare_paid = Column(Float, nullable=False, default=2.5)
    status = Column(String(32), nullable=False, default="completed")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class ReschedulingEvent(Base):
    __tablename__ = "rescheduling_events"

    id = Column(Integer, primary_key=True, index=True)
    trigger_type = Column(String(64), nullable=False, index=True)
    reason = Column(Text, nullable=False)
    horizon_start_hour = Column(Integer, nullable=False, default=8)
    old_run_id = Column(Integer, nullable=True)
    new_run_id = Column(Integer, ForeignKey("optimization_runs.id", ondelete="SET NULL"), nullable=True)
    affected_buses_json = Column(JSON, nullable=False, default=list)
    affected_routes_json = Column(JSON, nullable=False, default=list)
    preserved_completed_count = Column(Integer, nullable=False, default=0)
    reoptimized_trips_count = Column(Integer, nullable=False, default=0)
    old_timetable_json = Column(JSON, nullable=False, default=list)
    new_timetable_json = Column(JSON, nullable=False, default=list)
    passenger_impact_json = Column(JSON, nullable=False, default=dict)
    cost_before = Column(Float, nullable=False, default=0.0)
    cost_after = Column(Float, nullable=False, default=0.0)
    cost_delta = Column(Float, nullable=False, default=0.0)
    cost_change_pct = Column(Float, nullable=False, default=0.0)
    notifications_sent_count = Column(Integer, nullable=False, default=0)
    triggered_by = Column(String(64), nullable=False, default="system")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
