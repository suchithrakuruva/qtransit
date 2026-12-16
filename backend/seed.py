"""Deterministic MetroCity transit network, fleet, drivers, passengers, fuel, maintenance & demand seeder."""

from datetime import datetime, timedelta, timezone
import math
import os
import numpy as np
from sqlalchemy.orm import Session

from backend.auth import hash_password
from backend.models import (
    AdminProfile,
    AuditLog,
    BusVehicle,
    DemandRecord,
    Driver,
    DriverAssignment,
    FuelConsumptionLog,
    IdentityVerification,
    MaintenanceRecord,
    Notification,
    OccupancyRecord,
    PassengerFavouriteRoute,
    PassengerJourney,
    PassengerProfile,
    PassengerSearchHistory,
    RouteStop,
    SimulationState,
    TransitRoute,
    TransitStop,
    User,
)


def seed_database(db: Session) -> None:
    """Populate database with MetroCity transit network & historical data if empty."""
    if db.query(User).count() > 0:
        return

    # 1. Seed Development/Demo RBAC Users (passwords configurable via QTRANSIT_DEMO_* env vars)
    users = [
        User(
            username="admin",
            email="admin@qtransit.city",
            phone="+1-555-0101",
            full_name="Elena Vance (Demo Transit Director)",
            password_hash=hash_password(os.getenv("QTRANSIT_DEMO_ADMIN_PASSWORD", "Admin@123")),
            role="admin",
            is_verified=True,
        ),
        User(
            username="dispatcher",
            email="dispatch@qtransit.city",
            phone="+1-555-0102",
            full_name="Marcus Chen (Demo Lead Dispatcher)",
            password_hash=hash_password(os.getenv("QTRANSIT_DEMO_DISPATCH_PASSWORD", "Dispatch@123")),
            role="dispatcher",
            is_verified=True,
        ),
        User(
            username="analyst",
            email="quantum@qtransit.city",
            phone="+1-555-0103",
            full_name="Dr. Priya Nair (Demo Quantum & ML Analyst)",
            password_hash=hash_password(os.getenv("QTRANSIT_DEMO_ANALYST_PASSWORD", "Analyst@123")),
            role="analyst",
            is_verified=True,
        ),
        User(
            username="driver1",
            email="driver1@qtransit.city",
            phone="+1-555-0104",
            full_name="Carlos Rivera (Demo EV Operator)",
            password_hash=hash_password(os.getenv("QTRANSIT_DEMO_DRIVER_PASSWORD", "Driver@123")),
            role="driver",
            is_verified=True,
        ),
        User(
            username="passenger1",
            email="commuter@qtransit.city",
            phone="+919876500105",
            full_name="Aisha Khan (Demo Metro Commuter)",
            password_hash=hash_password(os.getenv("QTRANSIT_DEMO_PASSENGER_PASSWORD", "Passenger@123")),
            role="passenger",
            is_verified=True,
        ),
        User(
            username="viewer",
            email="viewer@qtransit.city",
            phone="+1-555-0106",
            full_name="Samira Patel (Demo Operations Observer)",
            password_hash=hash_password(os.getenv("QTRANSIT_DEMO_VIEWER_PASSWORD", "Viewer@123")),
            role="viewer",
            is_verified=True,
        ),
    ]
    db.add_all(users)
    db.flush()

    # Seed normalized Admin profiles (admins table)
    db.add(
        AdminProfile(
            user_id=users[0].id,
            admin_code="ADM-001",
            department="Hyderabad Central Transit Control",
            designation="Chief Transport Administrator",
            access_level="full_control",
            is_super_admin=True,
        )
    )
    db.add(
        AdminProfile(
            user_id=users[1].id,
            admin_code="ADM-002",
            department="Fleet Dispatch & Rescheduling",
            designation="Lead Transit Dispatcher",
            access_level="operations_dispatch",
            is_super_admin=False,
        )
    )

    # 2. Seed 14 Hyderabad Sample Transit Stops (real Hyderabad coordinates for Leaflet OSM map - clearly simulated sample data)
    stops_data = [
        ("S01", "MGBS Central Bus Terminal", 17.3781, 78.4810, "Central", "hub", 1.85, 160, 28),
        ("S02", "Ameerpet Metro Interchange", 17.4375, 78.4483, "Central-West", "hub", 1.75, 140, 24),
        ("S03", "Secunderabad Junction Hub", 17.4344, 78.5016, "North-East", "hub", 1.70, 145, 25),
        ("S04", "HITEC City Cyber Towers", 17.4435, 78.3772, "West IT Corridor", "hub", 1.68, 130, 22),
        ("S05", "RGIA Shamshabad Airport", 17.2403, 78.4294, "South", "hub", 1.60, 120, 18),
        ("S06", "Gachibowli Financial District", 17.4192, 78.3485, "West", "major", 1.50, 100, 18),
        ("S07", "Uppal Ring Road Depot", 17.3984, 78.5583, "East", "major", 1.35, 110, 14),
        ("S08", "Miyapur X-Road Terminal", 17.4968, 78.3614, "North-West", "hub", 1.55, 115, 19),
        ("S09", "Kukatpally KPHB Colony", 17.4933, 78.4013, "North-West", "major", 1.40, 95, 16),
        ("S10", "LB Nagar Ring Road", 17.3457, 78.5522, "South-East", "major", 1.30, 90, 15),
        ("S11", "Charminar Old City Hub", 17.3616, 78.4747, "South-Central", "major", 1.25, 80, 13),
        ("S12", "Jubilee Hills Checkpost", 17.4286, 78.4126, "West-Central", "standard", 1.15, 70, 11),
        ("S13", "Lakdikapul Secretariat", 17.3914, 78.4650, "Central", "standard", 1.20, 75, 12),
        ("S14", "Tank Bund Necklace Hub", 17.4106, 78.4694, "Central", "major", 1.30, 85, 14),
    ]
    stop_objs = [
        TransitStop(
            code=code, name=name, lat=lat, lon=lon, zone=zone, hub_type=hub_type,
            base_demand_rate=rate, shelter_capacity=cap, waiting_passengers=waiting,
        )
        for code, name, lat, lon, zone, hub_type, rate, cap, waiting in stops_data
    ]
    db.add_all(stop_objs)
    db.flush()
    stop_by_code = {s.code: s for s in stop_objs}

    # 3. Seed 6 Interconnected Hyderabad Sample Routes (simulated route data)
    routes_data = [
        ("R1", "Red Corridor: MGBS - HITEC City", "#0ea5e9", 21.4, 58, 8, 15, 3.0, ["S01", "S13", "S02", "S12", "S04", "S06"]),
        ("R2", "IT Express: Miyapur - Gachibowli", "#10b981", 18.2, 48, 10, 18, 2.5, ["S08", "S09", "S02", "S12", "S04", "S06"]),
        ("R3", "Pushpak Express: Secunderabad - RGIA", "#f59e0b", 33.5, 68, 10, 20, 3.5, ["S03", "S14", "S01", "S11", "S05"]),
        ("R4", "Metro Feeder: Uppal - Jubilee Hills", "#8b5cf6", 19.6, 50, 12, 20, 2.25, ["S07", "S03", "S14", "S02", "S12"]),
        ("R5", "ORR Link: LB Nagar - HITEC City", "#f43f5e", 26.8, 60, 12, 22, 2.75, ["S10", "S01", "S11", "S13", "S04"]),
        ("R6", "Heritage Lake Loop: Charminar - Miyapur", "#06b6d4", 24.5, 56, 12, 24, 2.5, ["S11", "S01", "S13", "S14", "S02", "S09", "S08"]),
    ]
    route_objs = [
        TransitRoute(
            code=code, name=name, color=color, distance_km=dist, base_cycle_min=cycle,
            peak_headway_min=peak_hw, offpeak_headway_min=off_hw, fare_amount=fare,
            is_active=True, stop_sequence_json=[stop_by_code[c].id for c in seq],
        )
        for code, name, color, dist, cycle, peak_hw, off_hw, fare, seq in routes_data
    ]
    db.add_all(route_objs)
    db.flush()

    # Populate normalized route_stops junction table
    def _dist_km(a: TransitStop, b: TransitStop) -> float:
        r_earth = 6371.0
        p1, p2 = math.radians(a.lat), math.radians(b.lat)
        dp, dl = math.radians(b.lat - a.lat), math.radians(b.lon - a.lon)
        hav = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
        return round(r_earth * 2 * math.atan2(math.sqrt(hav), math.sqrt(1 - hav)), 2)

    route_stop_rows = []
    for rt, (_, _, _, _, cyc, _, _, _, seq_codes) in zip(route_objs, routes_data):
        seg_min = round((cyc / 2.0) / max(1, len(seq_codes) - 1), 1)
        for order_idx, sc in enumerate(seq_codes, start=1):
            prev_stop = stop_by_code[seq_codes[order_idx - 2]] if order_idx > 1 else None
            cur_stop = stop_by_code[sc]
            route_stop_rows.append(
                RouteStop(
                    route_id=rt.id,
                    stop_id=cur_stop.id,
                    sequence_order=order_idx,
                    distance_from_prev_km=_dist_km(prev_stop, cur_stop) if prev_stop else 0.0,
                    estimated_segment_min=seg_min if order_idx > 1 else 0.0,
                )
            )
    db.add_all(route_stop_rows)
    db.flush()

    # 4. Seed 18 Realistic Mixed-Fuel Buses
    fleet_specs = [
        ("QT-101", "BYD K9M Pro EV", "Electric", 70, 94.0, 0.78, 130.0, 0.0, "on_trip", 0, 0),
        ("QT-102", "BYD K9M Pro EV", "Electric", 70, 88.0, 0.78, 130.0, 0.0, "on_trip", 0, 2),
        ("QT-103", "Proterra ZX5 Max", "Electric", 65, 91.0, 0.80, 125.0, 0.0, "active", 0, 4),
        ("QT-104", "Volvo 7900 Electric", "Electric", 75, 86.0, 0.82, 135.0, 0.0, "on_trip", 1, 1),
        ("QT-105", "Volvo 7900 Electric", "Electric", 75, 90.0, 0.82, 135.0, 0.0, "active", 1, 3),
        ("QT-106", "New Flyer Xcelsior EV", "Electric", 80, 79.0, 0.85, 140.0, 0.0, "active", 2, 0),
        ("QT-107", "New Flyer Xcelsior EV", "Electric", 80, 83.0, 0.85, 140.0, 0.0, "active", 2, 3),
        ("QT-108", "Mercedes eCitaro", "Electric", 68, 92.0, 0.79, 128.0, 0.0, "active", 3, 1),
        ("QT-109", "Mercedes eCitaro", "Electric", 68, 84.0, 0.79, 128.0, 0.0, "active", 4, 0),
        ("QT-110", "MAN Lion's City Hybrid", "Hybrid", 65, 89.0, 1.15, 115.0, 410.0, "active", 3, 3),
        ("QT-111", "MAN Lion's City Hybrid", "Hybrid", 65, 81.0, 1.15, 115.0, 410.0, "active", 4, 2),
        ("QT-112", "Scania Citywide Hybrid", "Hybrid", 72, 76.0, 1.18, 118.0, 430.0, "active", 5, 1),
        ("QT-113", "Scania Citywide Hybrid", "Hybrid", 72, 93.0, 1.18, 118.0, 430.0, "active", 5, 3),
        ("QT-114", "Tata Starbus CNG", "CNG", 55, 85.0, 1.32, 98.0, 620.0, "active", 1, 4),
        ("QT-115", "Tata Starbus CNG", "CNG", 55, 77.0, 1.32, 98.0, 620.0, "available", None, 0),
        ("QT-116", "Ashok Eco CNG", "CNG", 58, 90.0, 1.34, 96.0, 640.0, "available", None, 0),
        ("QT-117", "BYD K9M Pro EV", "Electric", 70, 34.0, 0.78, 130.0, 0.0, "inactive", None, 0),
        ("QT-118", "Volvo B8R Euro-6", "Diesel", 64, 88.0, 1.65, 105.0, 920.0, "under_maintenance", None, 0),
    ]

    buses = []
    for i, (num, model, fuel, cap, soc, cpk, fixed, co2, status, r_idx, s_idx) in enumerate(fleet_specs):
        route = route_objs[r_idx] if r_idx is not None else None
        if route:
            seq = route.stop_sequence_json
            idx = min(s_idx, len(seq) - 1)
            stop = db.query(TransitStop).filter(TransitStop.id == seq[idx]).first()
            lat, lon = stop.lat, stop.lon
            load = int(cap * (0.40 + 0.12 * (i % 3)))
        else:
            idx = 0
            lat, lon = stop_objs[0].lat, stop_objs[0].lon
            load = 0
        buses.append(
            BusVehicle(
                fleet_number=num, model=model, fuel_type=fuel, capacity=cap,
                energy_pct=soc, cost_per_km=cpk, fixed_daily_cost=fixed,
                co2_g_per_km=co2, odometer_km=12400.0 + i * 850.0, status=status,
                assigned_route_id=route.id if route else None,
                current_stop_idx=idx, progress_to_next=0.25 if route else 0.0,
                direction=1, current_load=load, lat=lat, lon=lon, delay_min=0.0,
            )
        )
    db.add_all(buses)
    db.flush()

    # 5. Seed 20 Approved Transit Drivers + 1 Pending Approval Applicant
    driver_names = [
        "Carlos Rivera", "Hannah Kim", "David Okafor", "Mei-Ling Zhou", "Tariq Al-Mansoor",
        "Lucas Bergstrom", "Nadia Kowalski", "Rajesh Sharma", "Sofia Morales", "Liam O'Connor",
        "Fatima Zahra", "Kenji Takahashi", "Chloe Bennett", "Omar Farooq", "Elena Rossi",
        "Mateo Silva", "Grace Mensah", "Noah Goldstein", "Ananya Rao", "Victor Petrov",
    ]
    drivers = []
    for i, dname in enumerate(driver_names):
        assigned_bus = buses[i] if i < 14 else None
        mobile = f"+919876543{210 + i:03d}"
        drivers.append(
            Driver(
                user_id=users[3].id if i == 0 else None,
                employee_code=f"DRV-{101 + i}",
                full_name=dname,
                date_of_birth=f"198{i % 9}-0{(i % 9) + 1}-15",
                gender="Unspecified",
                phone=mobile,
                email=f"drv{101 + i}@qtransit.city",
                residential_address=f"{100 + i} Metro Transit Quarters, Sector {(i % 8) + 1}",
                mobile_otp_verified=True,
                aadhaar_masked=f"XXXX-XXXX-{4100 + i}",
                aadhaar_ref_hash=None,
                aadhaar_verification_provider="SimulatedAadhaarVerifier (Seeded Dev Record)",
                aadhaar_verification_status="simulated_verified",
                identity_verification_date=datetime.now(timezone.utc),
                license_number=f"CDL-MC-{88400 + i}",
                license_issuing_authority="MetroCity Regional Transport Authority",
                license_expiry_date="2030-12-31",
                license_verification_status="simulated_verified",
                commercial_transport_authorized=True,
                shift_preference=["morning", "evening", "split"][i % 3],
                max_daily_hours=8.0 if i < 16 else 6.0,
                hours_worked_today=round(2.5 + (i % 4) * 0.8, 1) if assigned_bus else 0.0,
                status="on_duty" if assigned_bus else ("available" if i < 18 else "off_duty"),
                assigned_bus_id=assigned_bus.id if assigned_bus else None,
                assigned_bus_number=assigned_bus.fleet_number if assigned_bus else None,
                bus_registration_number=f"DL-01-QT-{1100 + i}" if assigned_bus else None,
                bus_type=assigned_bus.fuel_type if assigned_bus else "Electric",
                assigned_route_code=route_objs[i % len(route_objs)].code if assigned_bus else None,
                depot_division="MGBS Hyderabad Central Depot" if i % 2 == 0 else "Miyapur-HITEC EV Depot",
                employment_status="full_time",
                emergency_contact=f"+919811000{100 + i:03d}",
                approval_status="approved",
                approved_by_id=users[0].id,
                approved_at=datetime.now(timezone.utc),
            )
        )

    # Seed one pending driver registration for Admin Approval Queue demo
    drivers.append(
        Driver(
            employee_code="DRV-199",
            full_name="Arjun Mehta",
            date_of_birth="1992-05-14",
            gender="Male",
            phone="+919876549999",
            email="arjun.mehta@qtransit.city",
            residential_address="42 Green Park Avenue, South Zone",
            mobile_otp_verified=True,
            aadhaar_masked="XXXX-XXXX-8821",
            aadhaar_verification_provider="SimulatedAadhaarVerifier (Mock Dev Provider)",
            aadhaar_verification_status="simulated_verified",
            identity_verification_date=datetime.now(timezone.utc),
            license_number="CDL-MC-99199",
            license_issuing_authority="Telangana RTA (Hyderabad-Central)",
            license_expiry_date="2031-08-20",
            license_verification_status="simulated_verified",
            commercial_transport_authorized=True,
            shift_preference="morning",
            max_daily_hours=8.0,
            hours_worked_today=0.0,
            status="off_duty",
            assigned_bus_number="QT-115",
            bus_registration_number="TS-09-QT-1115",
            bus_type="CNG",
            assigned_route_code="R2",
            depot_division="LB Nagar Ring Road Depot",
            employment_status="probation",
            emergency_contact="+919811998877",
            approval_status="pending_approval",
        )
    )
    db.add_all(drivers)
    db.flush()

    # Seed normalized driver_assignments & identity_verifications records
    for drv in drivers:
        if drv.assigned_bus_id:
            bus_match = next((b for b in buses if b.id == drv.assigned_bus_id), None)
            db.add(
                DriverAssignment(
                    driver_id=drv.id,
                    bus_id=drv.assigned_bus_id,
                    route_id=bus_match.assigned_route_id if bus_match else None,
                    shift_type=drv.shift_preference,
                    assignment_status="active",
                    notes="Initial seeded fleet assignment",
                )
            )
        db.add(
            IdentityVerification(
                user_id=drv.user_id,
                driver_id=drv.id,
                entity_type="driver",
                verification_method="aadhaar",
                provider_name=drv.aadhaar_verification_provider,
                masked_reference=drv.aadhaar_masked,
                reference_hash=drv.aadhaar_ref_hash,
                status=drv.aadhaar_verification_status,
                is_simulated=True,
                verified_at=drv.identity_verification_date,
            )
        )
        db.add(
            IdentityVerification(
                user_id=drv.user_id,
                driver_id=drv.id,
                entity_type="driver",
                verification_method="driving_license",
                provider_name=drv.license_issuing_authority or "SimulatedRTO",
                masked_reference=drv.license_number,
                status=drv.license_verification_status,
                is_simulated=True,
                verified_at=drv.identity_verification_date,
            )
        )

    for b in buses:
        if b.status in ("active", "on_trip"):
            occ_pct = round((b.current_load / max(1, b.capacity)) * 100.0, 1)
            db.add(
                OccupancyRecord(
                    bus_id=b.id,
                    route_id=b.assigned_route_id,
                    estimated_passengers=b.current_load,
                    bus_capacity=b.capacity,
                    occupancy_pct=occ_pct,
                    crowd_level="Full" if occ_pct >= 90 else "High" if occ_pct >= 70 else "Moderate" if occ_pct >= 40 else "Low",
                    is_sensor_verified=False,
                    source_type="simulated_model",
                )
            )

    # 6. Seed Passenger Profiles
    passenger_profiles = [
        PassengerProfile(
            user_id=users[4].id, card_number="MC-PASS-9001", full_name="Aisha Khan",
            date_of_birth="1995-03-22", gender="Female", phone="+919876500105",
            email="commuter@qtransit.city", residential_address="14 Northgate Plaza",
            optional_id_type="none", mobile_otp_verified=True,
            pass_type="commuter", home_stop_id=stop_by_code["S08"].id, work_stop_id=stop_by_code["S02"].id,
            total_trips=148, wallet_balance=42.50,
        ),
        PassengerProfile(
            card_number="MC-PASS-9002", full_name="Rohan Verma",
            date_of_birth="2003-09-10", phone="+919876500106",
            optional_id_type="student_id", optional_id_masked="STU-XXXX-4412", mobile_otp_verified=True,
            pass_type="student", home_stop_id=stop_by_code["S11"].id, work_stop_id=stop_by_code["S03"].id,
            total_trips=96, wallet_balance=19.75,
        ),
        PassengerProfile(
            card_number="MC-PASS-9003", full_name="Margaret Holloway",
            date_of_birth="1958-11-04", phone="+919876500107",
            optional_id_type="senior_id", optional_id_masked="SNR-XXXX-0091", mobile_otp_verified=True,
            pass_type="senior", home_stop_id=stop_by_code["S09"].id, work_stop_id=stop_by_code["S04"].id,
            total_trips=64, wallet_balance=31.00,
        ),
        PassengerProfile(
            card_number="MC-PASS-9004", full_name="Daniel Park",
            date_of_birth="1989-07-18", phone="+919876500108",
            optional_id_type="none", mobile_otp_verified=True,
            pass_type="day_pass", home_stop_id=stop_by_code["S05"].id, work_stop_id=stop_by_code["S01"].id,
            total_trips=22, wallet_balance=15.00,
        ),
    ]
    db.add_all(passenger_profiles)

    # 7. Seed Multi-Day & Multi-Month Sample Fuel Consumption Logs + Maintenance Records
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    sample_fuel_prices = {"Electric": 0.14, "Hybrid": 1.25, "CNG": 0.95, "Diesel": 1.35}
    fuel_logs = []
    # Today/recent logs across buses + historical month buckets (30d & 60d prior)
    day_offsets = [0, 1, 2, 3, 18, 35, 62]
    for d_idx, d_off in enumerate(day_offsets):
        for idx, b in enumerate(buses):
            if d_off > 3 and idx % 2 != 0:
                continue
            dist = round(135.0 + idx * 10.0 + (d_idx * 7) % 25, 1)
            is_ev = b.fuel_type == "Electric"
            unit = "kWh" if is_ev else ("kg" if b.fuel_type == "CNG" else "L")
            rate = 1.15 if is_ev else (0.31 if b.fuel_type == "Hybrid" else (0.29 if b.fuel_type == "CNG" else 0.36))
            consumed = round(dist * rate, 1)
            unit_price = sample_fuel_prices.get(b.fuel_type, 1.2)
            cost = round(consumed * unit_price, 2)
            co2 = round((dist * b.co2_g_per_km) / 1000.0, 2)
            fuel_logs.append(
                FuelConsumptionLog(
                    bus_id=b.id,
                    logged_at=now - timedelta(days=d_off, hours=(idx % 8) + 1),
                    distance_km=dist,
                    energy_consumed=consumed,
                    energy_unit=unit,
                    energy_cost=cost,
                    co2_kg=co2,
                )
            )
    db.add_all(fuel_logs)

    maint_records = [
        MaintenanceRecord(
            bus_id=buses[17].id, issue_type="diesel_dpf_service", severity="high",
            description="Scheduled Euro-6 DPF regeneration & brake pad inspection",
            cost=480.0, status="in_progress", scheduled_date="2026-12-08",
        ),
        MaintenanceRecord(
            bus_id=buses[16].id, issue_type="battery_thermal_check", severity="low",
            description="Routine high-voltage battery cell balancing during depot fast charge",
            cost=95.0, status="open", scheduled_date="2026-12-09",
        ),
        MaintenanceRecord(
            bus_id=buses[9].id, issue_type="hvac_filter_swap", severity="low",
            description="Replaced cabin HEPA air filtration modules",
            cost=120.0, status="resolved", scheduled_date="2026-12-06", resolved_at=now - timedelta(days=2),
        ),
    ]
    db.add_all(maint_records)

    # 8. Seed 21 Days x 24 Hours of Clearly Labelled Synthetic Historical Demand Records
    # (Covers every route AND cycles across every stop on each route, weighted by stop demand rate)
    rng = np.random.default_rng(42)
    start_dt = now - timedelta(days=21)
    route_base_demand = {"R1": 165, "R2": 135, "R3": 125, "R4": 105, "R5": 95, "R6": 90}
    stop_map_by_id = {s.id: s for s in stop_objs}

    demand_rows = []
    for day_offset in range(21):
        day_dt = start_dt + timedelta(days=day_offset)
        dow = day_dt.weekday()
        is_weekend = dow >= 5
        is_holiday = (day_offset == 13)
        weather = float(rng.choice([1.0, 1.0, 1.0, 1.18, 0.92, 1.28], p=[0.45, 0.15, 0.15, 0.12, 0.08, 0.05]))
        temp = float(21.0 + 5.0 * math.sin(day_offset * 0.4) + rng.normal(0, 1.5))

        for hour in range(24):
            ts = day_dt + timedelta(hours=hour)
            if is_weekend or is_holiday:
                time_curve = (
                    0.12
                    + 0.72 * math.exp(-((hour - 13.5) ** 2) / 18.0)
                    + 0.30 * math.exp(-((hour - 19.0) ** 2) / 10.0)
                )
            else:
                morning_peak = 1.15 * math.exp(-((hour - 8.5) ** 2) / 4.8)
                evening_peak = 1.22 * math.exp(-((hour - 17.8) ** 2) / 5.5)
                midday_base = 0.52 * math.exp(-((hour - 13.0) ** 2) / 16.0)
                night_floor = 0.08 if (hour < 5 or hour >= 23) else 0.18
                time_curve = night_floor + morning_peak + evening_peak + midday_base

            event_factor = 1.38 if (dow in (4, 5) and hour in (18, 19, 20) and day_offset % 3 == 0) else 1.0

            for route in route_objs:
                base = route_base_demand[route.code]
                seq = route.stop_sequence_json or [stop_objs[0].id]
                stop_id = seq[(hour + day_offset) % len(seq)]
                st = stop_map_by_id.get(stop_id)
                stop_mult = (0.70 + 0.30 * st.base_demand_rate) if st else 1.0
                noise = rng.normal(1.0, 0.06)
                raw = base * stop_mult * time_curve * weather * event_factor * noise
                count = max(4, int(round(raw)))
                demand_rows.append(
                    DemandRecord(
                        route_id=route.id,
                        stop_id=stop_id,
                        timestamp=ts,
                        hour_of_day=hour,
                        day_of_week=dow,
                        passenger_count=count,
                        weather_factor=round(weather, 2),
                        event_factor=round(event_factor, 2),
                        temperature_c=round(temp + 3.0 * math.sin((hour - 9) / 24 * 2 * math.pi), 1),
                        is_holiday=is_holiday,
                    )
                )

    db.bulk_save_objects(demand_rows)

    # 9. Seed Simulation State & Audit Log
    db.add(
        SimulationState(
            id=1, sim_minute=480, day_of_week=1, tick_count=0, is_running=False,
            speed_multiplier=1.0, weather_factor=1.0, event_factor=1.0,
            total_passengers_served=0, total_revenue=0.0, total_operating_cost=0.0,
            total_co2_kg=0.0, avg_wait_time_min=6.8, on_time_pct=94.5,
        )
    )
    db.add(
        AuditLog(
            user_id=users[0].id,
            username="system",
            action="INIT_SEED",
            resource="database",
            details=f"Seeded {len(stop_objs)} stops, {len(route_objs)} routes, {len(buses)} buses, {len(drivers)} drivers, and {len(demand_rows)} demand records.",
        )
    )
    db.add(
        Notification(
            target_role="driver",
            driver_id=None,
            category="new_schedule",
            title="Morning Peak Schedule Active",
            message="Hybrid Quantum-Classical timetable is active. Maintain peak headways across Hyderabad sample corridors.",
            severity="info",
        )
    )
    db.add(
        Notification(
            target_role="passenger",
            driver_id=None,
            category="upcoming_arrival",
            title="Express Peak Frequency Active",
            message="Extra electric buses deployed on R1 (MGBS – HITEC City) and R2 (Miyapur – Gachibowli) during peak hours.",
            severity="info",
        )
    )
    db.add(
        PassengerFavouriteRoute(
            user_id=users[4].id,
            route_id=route_objs[0].id,
        )
    )
    db.add(
        PassengerSearchHistory(
            user_id=users[4].id,
            query_type="route_od",
            from_stop_id=stop_by_code["S01"].id,
            to_stop_id=stop_by_code["S02"].id,
            from_stop_name="MGBS Central Bus Terminal",
            to_stop_name="Ameerpet Metro Interchange",
            travel_date="2026-12-08",
            preferred_time="08:30",
        )
    )
    db.add_all([
        PassengerJourney(
            user_id=users[4].id,
            route_code="R1",
            route_name=route_objs[0].name,
            bus_number="QT-101",
            from_stop_name="MGBS Central Bus Terminal",
            to_stop_name="Ameerpet Metro Interchange",
            journey_date="2026-12-07",
            departure_time="08:15",
            arrival_time="08:38",
            fare_paid=3.0,
            status="completed",
        ),
        PassengerJourney(
            user_id=users[4].id,
            route_code="R6",
            route_name=route_objs[5].name,
            bus_number="QT-112",
            from_stop_name="Charminar Old City Hub",
            to_stop_name="MGBS Central Bus Terminal",
            journey_date="2026-12-06",
            departure_time="17:40",
            arrival_time="18:04",
            fare_paid=2.0,
            status="completed",
        ),
    ])
    db.commit()
