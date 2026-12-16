"""Real-time stateful transit simulation engine backed by PostgreSQL/SQLite."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import numpy as np
from sqlalchemy.orm import Session

from backend.ml_engine import forecaster
from backend.notifications_service import emit_notification
from backend.models import (
    BusVehicle,
    FuelConsumptionLog,
    OccupancyRecord,
    SimulationIncident,
    SimulationState,
    TransitRoute,
    TransitStop,
)

# Per-tick transient telemetry cache keyed by bus.id (boarding, alighting, fuel delta)
_LAST_TICK_DELTA: Dict[int, Dict[str, Any]] = {}


def _crowd_category(pct: float) -> str:
    if pct >= 90.0:
        return "Full"
    if pct >= 70.0:
        return "High"
    if pct >= 40.0:
        return "Moderate"
    return "Low"


def _compute_bus_telemetry(
    bus: BusVehicle,
    route: Optional[TransitRoute],
    stop_map: Dict[int, TransitStop],
    sim_minute: int,
    delay_mult: float,
) -> Dict[str, Any]:
    occ_pct = round((bus.current_load / max(1, bus.capacity)) * 100.0, 1)
    crowd_lvl = _crowd_category(occ_pct)
    delta = _LAST_TICK_DELTA.get(bus.id, {})
    base = {
        "route_code": route.code if route else None,
        "route_name": route.name if route else None,
        "odometer_km": round(bus.odometer_km, 2),
        "occupancy_pct": occ_pct,
        "crowd_level": crowd_lvl,
        "speed_kmh": 0.0,
        "travel_time_min": round(route.base_cycle_min / 2.0, 1) if route else 0.0,
        "current_stop_code": None,
        "current_stop_name": None,
        "next_stop_code": None,
        "next_stop_name": None,
        "upcoming_stops": [],
        "last_boarding": int(delta.get("boarding", 0)),
        "last_alighting": int(delta.get("alighting", 0)),
        "last_fuel_used": float(delta.get("fuel_used", 0.0)),
        "fuel_unit": "kWh" if bus.fuel_type == "Electric" else "L",
        "gps_source": "simulated_engine",
        "is_simulated_gps": True,
    }
    if not route or not route.stop_sequence_json:
        return base

    seq = route.stop_sequence_json
    n_stops = len(seq)
    cur_idx = max(0, min(n_stops - 1, bus.current_stop_idx))
    cur_stop = stop_map.get(seq[cur_idx])
    if cur_stop:
        base["current_stop_code"] = cur_stop.code
        base["current_stop_name"] = cur_stop.name

    one_way_min = max(8.0, (route.base_cycle_min * delay_mult) / 2.0)
    base["travel_time_min"] = round(one_way_min, 1)

    is_moving = bus.status in ("active", "on_trip") and n_stops >= 2
    if is_moving:
        avg_speed = route.distance_km / (one_way_min / 60.0)
        # Apply subtle realistic corridor variation capped between 14 and 65 km/h
        base["speed_kmh"] = round(min(65.0, max(14.0, avg_speed)), 1)

    if n_stops >= 2:
        segment_duration = max(1.0, (route.base_cycle_min * delay_mult) / max(1, (n_stops - 1) * 2))
        upcoming: List[Dict[str, Any]] = []
        idx = cur_idx
        d = 1 if bus.direction >= 0 else -1
        rem_first = max(0.05, 1.0 - max(0.0, min(1.0, bus.progress_to_next)))
        cumulative_min = bus.delay_min * 0.25

        for step_i in range(min(3, n_stops)):
            nxt = idx + d
            if nxt >= n_stops:
                d = -1
                nxt = max(0, n_stops - 2)
            elif nxt < 0:
                d = 1
                nxt = min(n_stops - 1, 1)
            seg_min = segment_duration * (rem_first if step_i == 0 else 1.0)
            cumulative_min += seg_min
            eta_min = max(1, int(round(cumulative_min)))
            arr_minute = (sim_minute + eta_min) % 1440
            nxt_stop = stop_map.get(seq[nxt])
            if nxt_stop:
                upcoming.append(
                    {
                        "stop_id": nxt_stop.id,
                        "stop_code": nxt_stop.code,
                        "stop_name": nxt_stop.name,
                        "eta_min": eta_min,
                        "estimated_arrival_time": f"{arr_minute // 60:02d}:{arr_minute % 60:02d}",
                    }
                )
            idx = nxt

        base["upcoming_stops"] = upcoming
        if upcoming:
            base["next_stop_code"] = upcoming[0]["stop_code"]
            base["next_stop_name"] = upcoming[0]["stop_name"]

    return base


def _get_or_init_state(db: Session) -> SimulationState:
    state = db.query(SimulationState).filter(SimulationState.id == 1).first()
    if not state:
        state = SimulationState(id=1)
        db.add(state)
        db.commit()
        db.refresh(state)
    return state


def step_simulation(db: Session, step_minutes: int = 5) -> Dict[str, Any]:
    """Advance simulation by `step_minutes`, updating GPS positions, passenger queues, fuel logs & KPIs."""
    state = _get_or_init_state(db)
    state.sim_minute = (state.sim_minute + step_minutes) % 1440
    if state.sim_minute < step_minutes:
        state.day_of_week = (state.day_of_week + 1) % 7
    state.tick_count += 1

    sim_hour = state.sim_minute // 60
    routes = {r.id: r for r in db.query(TransitRoute).all()}
    stops = {s.id: s for s in db.query(TransitStop).all()}
    buses = db.query(BusVehicle).order_by(BusVehicle.id).all()
    active_incidents = (
        db.query(SimulationIncident)
        .filter(SimulationIncident.is_active == True)
        .all()
    )

    route_delay_factor: Dict[int, float] = {}
    stop_surge_factor: Dict[int, float] = {}
    global_weather_mult = state.weather_factor
    for inc in active_incidents:
        if inc.incident_type == "traffic_jam" and inc.route_id:
            route_delay_factor[inc.route_id] = max(route_delay_factor.get(inc.route_id, 1.0), inc.impact_factor)
        elif inc.incident_type == "demand_surge" and inc.stop_id:
            stop_surge_factor[inc.stop_id] = max(stop_surge_factor.get(inc.stop_id, 1.0), inc.impact_factor)
        elif inc.incident_type == "weather_alert":
            global_weather_mult = max(global_weather_mult, inc.impact_factor)

    forecast = forecaster.predict_24h(
        db=db,
        day_of_week=state.day_of_week,
        weather_factor=global_weather_mult,
        event_factor=state.event_factor,
    )
    hourly_demand_by_route = {
        r["route_id"]: r["hourly"][sim_hour]["predicted"] for r in forecast["routes"]
    }

    rng = np.random.default_rng(state.tick_count + 100)
    stop_arrival_rate: Dict[int, float] = {sid: 0.0 for sid in stops}
    for rid, route in routes.items():
        if not route.is_active:
            continue
        r_demand = hourly_demand_by_route.get(rid, 40.0)
        seq = route.stop_sequence_json
        if not seq:
            continue
        per_stop_hr = r_demand / len(seq)
        for sid in seq:
            if sid in stops:
                stop_arrival_rate[sid] += per_stop_hr

    for sid, stop in stops.items():
        arrivals_per_min = (stop_arrival_rate[sid] / 60.0) * stop.base_demand_rate * stop_surge_factor.get(sid, 1.0)
        new_pax = int(rng.poisson(max(0.2, arrivals_per_min * step_minutes)))
        stop.waiting_passengers = min(stop.shelter_capacity * 2, stop.waiting_passengers + new_pax)

    step_cost = 0.0
    step_co2 = 0.0
    step_served = 0
    step_revenue = 0.0
    active_buses_count = 0
    on_time_count = 0

    for bus in buses:
        if bus.status in ("charging", "inactive") and bus.energy_pct < 95.0:
            bus.energy_pct = min(100.0, round(bus.energy_pct + 1.8 * (step_minutes / 5.0), 1))
            if bus.energy_pct >= 95.0 and bus.status == "charging":
                bus.status = "available"
            continue
        if bus.status not in ("active", "on_trip") or not bus.assigned_route_id:
            continue

        route = routes.get(bus.assigned_route_id)
        if not route or len(route.stop_sequence_json) < 2:
            continue

        active_buses_count += 1
        seq = route.stop_sequence_json
        n_stops = len(seq)

        delay_mult = route_delay_factor.get(route.id, 1.0)
        cycle = max(15, route.base_cycle_min) * delay_mult
        segment_duration = cycle / max(1, (n_stops - 1) * 2)
        progress_delta = step_minutes / max(1.0, segment_duration)

        if delay_mult > 1.1:
            bus.delay_min = round(min(25.0, bus.delay_min + 0.8 * (delay_mult - 1.0) * (step_minutes / 5.0)), 1)
        else:
            bus.delay_min = round(max(0.0, bus.delay_min - 0.4 * (step_minutes / 5.0)), 1)

        if bus.delay_min <= 3.0:
            on_time_count += 1

        km_traveled = (route.distance_km / max(10.0, cycle)) * step_minutes
        bus.odometer_km = round(bus.odometer_km + km_traveled, 2)
        bus_step_cost = km_traveled * bus.cost_per_km
        bus_step_co2 = (km_traveled * bus.co2_g_per_km) / 1000.0
        step_cost += bus_step_cost
        step_co2 += bus_step_co2

        drain_rate = 0.35 if bus.fuel_type == "Electric" else 0.22
        bus.energy_pct = max(5.0, round(bus.energy_pct - km_traveled * drain_rate, 1))

        # Log fuel/energy consumption on each active tick for real-time telemetry accuracy
        is_ev = bus.fuel_type == "Electric"
        consumed = round(km_traveled * (1.15 if is_ev else 0.34), 3)
        db.add(
            FuelConsumptionLog(
                bus_id=bus.id,
                distance_km=round(km_traveled, 2),
                energy_consumed=consumed,
                energy_unit="kWh" if is_ev else "L",
                energy_cost=round(consumed * (0.14 if is_ev else 1.35), 2),
                co2_kg=round(bus_step_co2, 3),
            )
        )

        bus.progress_to_next += progress_delta
        arrived_stop_id = None
        total_boarded = 0
        total_alighted = 0
        while bus.progress_to_next >= 1.0:
            bus.progress_to_next -= 1.0
            next_idx = bus.current_stop_idx + bus.direction
            if next_idx >= n_stops:
                bus.direction = -1
                next_idx = max(0, n_stops - 2)
            elif next_idx < 0:
                bus.direction = 1
                next_idx = min(n_stops - 1, 1)
            bus.current_stop_idx = next_idx
            arrived_stop_id = seq[bus.current_stop_idx]
            if arrived_stop_id in stops:
                stop = stops[arrived_stop_id]
                alight_frac = 0.42 if stop.hub_type == "hub" else 0.25
                alighting = int(round(bus.current_load * alight_frac))
                bus.current_load = max(0, bus.current_load - alighting)
                total_alighted += alighting

                space_avail = max(0, bus.capacity - bus.current_load)
                boarding = min(space_avail, stop.waiting_passengers)
                stop.waiting_passengers -= boarding
                bus.current_load += boarding
                total_boarded += boarding
                step_served += boarding
                step_revenue += boarding * route.fare_amount

        _LAST_TICK_DELTA[bus.id] = {
            "boarding": total_boarded,
            "alighting": total_alighted,
            "fuel_used": consumed,
        }

        occ_pct_now = min(100.0, round((bus.current_load / max(1, bus.capacity)) * 100.0, 1))
        db.add(
            OccupancyRecord(
                bus_id=bus.id,
                route_id=route.id,
                stop_id=seq[bus.current_stop_idx] if seq else None,
                estimated_passengers=bus.current_load,
                bus_capacity=bus.capacity,
                occupancy_pct=occ_pct_now,
                crowd_level=_crowd_category(occ_pct_now),
                is_sensor_verified=False,
                source_type="simulated_model",
            )
        )

        cur_idx = max(0, min(n_stops - 1, bus.current_stop_idx))
        nxt_idx = cur_idx + bus.direction
        if nxt_idx >= n_stops or nxt_idx < 0:
            nxt_idx = cur_idx
        s1 = stops.get(seq[cur_idx])
        s2 = stops.get(seq[nxt_idx])
        if s1 and s2:
            t = max(0.0, min(1.0, bus.progress_to_next))
            bus.lat = round(s1.lat + (s2.lat - s1.lat) * t, 6)
            bus.lon = round(s1.lon + (s2.lon - s1.lon) * t, 6)
            # Upcoming bus arrival alert when approaching major/hub stop
            if t >= 0.70 and s2.id != s1.id and s2.hub_type in ("hub", "major"):
                emit_notification(
                    db,
                    target_role="passenger",
                    category="upcoming_arrival",
                    route_id=route.id,
                    title=f"Upcoming Arrival: {bus.fleet_number} at {s2.code}",
                    message=f"{bus.fleet_number} on {route.code} is arriving at {s2.name} within ~2–3 min ({bus.current_load}/{bus.capacity} aboard).",
                    severity="info",
                    deduplicate_unread=True,
                )

        # Dynamic overcrowded bus, maintenance & delay backend events
        if (bus.current_load / max(1, bus.capacity)) >= 0.90:
            emit_notification(
                db,
                target_role="admin",
                category="overcrowded_bus",
                route_id=route.id,
                title=f"Overcrowded Bus Alert: {bus.fleet_number}",
                message=f"{bus.fleet_number} on {route.code} reached {bus.current_load}/{bus.capacity} pax ({round((bus.current_load / max(1, bus.capacity)) * 100)}%). Consider relief dispatch.",
                severity="warning",
                deduplicate_unread=True,
            )

        if bus.energy_pct <= 18.0:
            emit_notification(
                db,
                target_role="admin",
                category="maintenance_required",
                route_id=route.id,
                title=f"Maintenance / Recharge Required: {bus.fleet_number}",
                message=f"{bus.fleet_number} energy dropped to {bus.energy_pct}% on {route.code}. Schedule depot service.",
                severity="critical",
                deduplicate_unread=True,
            )
            if bus.driver:
                emit_notification(
                    db,
                    target_role="driver",
                    driver_id=bus.driver.id,
                    category="maintenance_alert",
                    route_id=route.id,
                    title=f"Low Energy / Maintenance Alert ({bus.fleet_number})",
                    message=f"Vehicle {bus.fleet_number} energy is at {bus.energy_pct}%. Proceed to depot check after current trip.",
                    severity="warning",
                    deduplicate_unread=True,
                )

        if bus.delay_min >= 5.0:
            emit_notification(
                db,
                target_role="passenger",
                category="bus_delay",
                route_id=route.id,
                title=f"Bus Delay Notice: {bus.fleet_number} ({route.code})",
                message=f"{bus.fleet_number} on {route.code} is experiencing a +{bus.delay_min} min delay.",
                severity="warning",
                deduplicate_unread=True,
            )

    state.total_passengers_served += step_served
    state.total_revenue = round(state.total_revenue + step_revenue, 2)
    state.total_operating_cost = round(state.total_operating_cost + step_cost, 2)
    state.total_co2_kg = round(state.total_co2_kg + step_co2, 2)
    state.on_time_pct = round((on_time_count / max(1, active_buses_count)) * 100.0, 1)

    total_waiting = sum(s.waiting_passengers for s in stops.values())
    route_bus_counts = {}
    for b in buses:
        if b.status in ("active", "on_trip") and b.assigned_route_id:
            route_bus_counts[b.assigned_route_id] = route_bus_counts.get(b.assigned_route_id, 0) + 1
    avg_hw = np.mean([
        r.base_cycle_min / max(1, route_bus_counts.get(r.id, 1))
        for r in routes.values() if r.is_active
    ]) if routes else 15.0
    queue_penalty = min(8.0, total_waiting / max(1.0, active_buses_count * 12.0))
    state.avg_wait_time_min = round(float(avg_hw * 0.45 + queue_penalty), 2)
    state.updated_at = datetime.now(timezone.utc)

    db.commit()
    return build_simulation_snapshot(db)


def build_simulation_snapshot(db: Session) -> Dict[str, Any]:
    state = _get_or_init_state(db)
    stops = db.query(TransitStop).order_by(TransitStop.id).all()
    routes = db.query(TransitRoute).order_by(TransitRoute.id).all()
    buses = db.query(BusVehicle).order_by(BusVehicle.id).all()
    incidents = (
        db.query(SimulationIncident)
        .filter(SimulationIncident.is_active == True)
        .order_by(SimulationIncident.created_at.desc())
        .all()
    )

    active_buses = [b for b in buses if b.status in ("active", "on_trip")]
    total_cap = sum(b.capacity for b in active_buses)
    total_aboard = sum(b.current_load for b in active_buses)
    total_waiting = sum(s.waiting_passengers for s in stops)
    util_pct = round((total_aboard / max(1, total_cap)) * 100.0, 1)

    sim_hr = state.sim_minute // 60
    sim_min = state.sim_minute % 60
    day_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    stop_map = {s.id: s for s in stops}
    route_map = {r.id: r for r in routes}
    route_delay_factor: Dict[int, float] = {}
    for inc in incidents:
        if inc.incident_type == "traffic_jam" and inc.route_id:
            route_delay_factor[inc.route_id] = max(route_delay_factor.get(inc.route_id, 1.0), inc.impact_factor)

    return {
        "clock": {
            "sim_minute": state.sim_minute,
            "formatted_time": f"{sim_hr:02d}:{sim_min:02d}",
            "day_of_week": state.day_of_week,
            "day_name": day_names[state.day_of_week % 7],
            "tick_count": state.tick_count,
            "is_running": state.is_running,
            "speed_multiplier": state.speed_multiplier,
            "weather_factor": state.weather_factor,
            "event_factor": state.event_factor,
            "simulation_mode": "simulated_gps_fallback",
            "hardware_gps_connected": False,
            "data_source_notice": (
                "Simulation Mode Active: Displaying Hyderabad sample routes and Python-simulated GPS coordinates "
                "(live hardware GPS feeds not connected)."
            ),
        },
        "kpis": {
            "active_buses": len(active_buses),
            "total_fleet": len(buses),
            "ev_active": sum(1 for b in active_buses if b.fuel_type == "Electric"),
            "passengers_aboard": total_aboard,
            "passengers_waiting": total_waiting,
            "fleet_utilization_pct": util_pct,
            "avg_wait_time_min": state.avg_wait_time_min,
            "on_time_pct": state.on_time_pct,
            "total_passengers_served": state.total_passengers_served,
            "total_revenue": state.total_revenue,
            "total_operating_cost": state.total_operating_cost,
            "total_co2_kg": state.total_co2_kg,
            "active_incidents_count": len(incidents),
        },
        "stops": [
            {
                "id": s.id,
                "code": s.code,
                "name": s.name,
                "lat": s.lat,
                "lon": s.lon,
                "zone": s.zone,
                "hub_type": s.hub_type,
                "waiting_passengers": s.waiting_passengers,
                "shelter_capacity": s.shelter_capacity,
                "estimated_waiting_time_min": round(max(2.0, 4.0 + s.waiting_passengers * 0.22), 1),
            }
            for s in stops
        ],
        "routes": [
            {
                "id": r.id,
                "code": r.code,
                "name": r.name,
                "color": r.color,
                "distance_km": r.distance_km,
                "base_cycle_min": r.base_cycle_min,
                "estimated_travel_time_min": round(r.base_cycle_min / 2.0, 1),
                "peak_headway_min": r.peak_headway_min,
                "offpeak_headway_min": r.offpeak_headway_min,
                "fare_amount": r.fare_amount,
                "is_active": r.is_active,
                "stop_sequence_json": r.stop_sequence_json,
            }
            for r in routes
        ],
        "buses": [
            {
                "id": b.id,
                "fleet_number": b.fleet_number,
                "model": b.model,
                "fuel_type": b.fuel_type,
                "capacity": b.capacity,
                "energy_pct": b.energy_pct,
                "status": b.status,
                "assigned_route_id": b.assigned_route_id,
                "current_load": b.current_load,
                "lat": b.lat,
                "lon": b.lon,
                "delay_min": b.delay_min,
                "direction": b.direction,
                **_compute_bus_telemetry(
                    b,
                    route_map.get(b.assigned_route_id) if b.assigned_route_id else None,
                    stop_map,
                    state.sim_minute,
                    route_delay_factor.get(b.assigned_route_id or -1, 1.0),
                ),
            }
            for b in buses
        ],
        "incidents": [
            {
                "id": inc.id,
                "incident_type": inc.incident_type,
                "severity": inc.severity,
                "route_id": inc.route_id,
                "stop_id": inc.stop_id,
                "bus_id": inc.bus_id,
                "description": inc.description,
                "impact_factor": inc.impact_factor,
                "created_at": inc.created_at.isoformat(),
            }
            for inc in incidents
        ],
    }


def reset_simulation(db: Session) -> Dict[str, Any]:
    _LAST_TICK_DELTA.clear()
    state = _get_or_init_state(db)
    state.sim_minute = 480
    state.day_of_week = 1
    state.tick_count = 0
    state.is_running = False
    state.weather_factor = 1.0
    state.event_factor = 1.0
    state.total_passengers_served = 0
    state.total_revenue = 0.0
    state.total_operating_cost = 0.0
    state.total_co2_kg = 0.0
    state.avg_wait_time_min = 6.8
    state.on_time_pct = 94.5

    for inc in db.query(SimulationIncident).filter(SimulationIncident.is_active == True).all():
        inc.is_active = False
        inc.resolved_at = datetime.now(timezone.utc)

    stops = {s.id: s for s in db.query(TransitStop).all()}
    for s in stops.values():
        s.waiting_passengers = 15 if s.hub_type == "hub" else 8

    routes = {r.id: r for r in db.query(TransitRoute).all()}
    for b in db.query(BusVehicle).all():
        b.delay_min = 0.0
        if b.assigned_route_id and b.assigned_route_id in routes:
            seq = routes[b.assigned_route_id].stop_sequence_json
            if seq:
                sid = seq[b.current_stop_idx % len(seq)]
                if sid in stops:
                    b.lat = stops[sid].lat
                    b.lon = stops[sid].lon
                b.current_load = int(b.capacity * 0.4)

    db.commit()
    return build_simulation_snapshot(db)
