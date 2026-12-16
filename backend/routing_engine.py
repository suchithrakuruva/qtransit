"""Route Navigation & Optional Experimental A* Stop-Graph Routing Engine."""

from __future__ import annotations

import heapq
import math
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from backend.models import BusVehicle, SimulationIncident, TransitRoute, TransitStop


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 2)


def _route_delay_factors(db: Session) -> Dict[int, float]:
    incidents = (
        db.query(SimulationIncident)
        .filter(SimulationIncident.is_active == True)
        .all()
    )
    factors: Dict[int, float] = {}
    for inc in incidents:
        if inc.incident_type == "traffic_jam" and inc.route_id:
            factors[inc.route_id] = max(factors.get(inc.route_id, 1.0), inc.impact_factor)
    return factors


def _build_stop_graph(
    stops_by_id: Dict[int, TransitStop],
    routes: List[TransitRoute],
    delay_factors: Dict[int, float],
) -> Tuple[Dict[int, List[Dict[str, Any]]], int]:
    """Build bidirectional stop-to-stop graph edges from active sample corridors."""
    adj: Dict[int, List[Dict[str, Any]]] = {sid: [] for sid in stops_by_id}
    edge_count = 0

    for route in routes:
        if not route.is_active:
            continue
        seq = route.stop_sequence_json or []
        if len(seq) < 2:
            continue
        n_segs = max(1, len(seq) - 1)
        delay_mult = delay_factors.get(route.id, 1.0)
        base_seg_min = max(2.5, (route.base_cycle_min / 2.0) / n_segs)
        est_seg_min = round(base_seg_min * delay_mult, 1)

        for i in range(len(seq) - 1):
            u_id, v_id = seq[i], seq[i + 1]
            u, v = stops_by_id.get(u_id), stops_by_id.get(v_id)
            if not u or not v:
                continue
            dist_km = max(0.3, _haversine_km(u.lat, u.lon, v.lat, v.lon))
            for src, dst in ((u_id, v_id), (v_id, u_id)):
                adj[src].append(
                    {
                        "to_stop_id": dst,
                        "route_id": route.id,
                        "route_code": route.code,
                        "route_name": route.name,
                        "route_color": route.color,
                        "distance_km": dist_km,
                        "duration_min": est_seg_min,
                        "delay_factor": delay_mult,
                    }
                )
                edge_count += 1

    return adj, edge_count


def _segment_metrics(
    seq_slice: List[int],
    stops_by_id: Dict[int, TransitStop],
    route: TransitRoute,
    delay_mult: float,
) -> Tuple[float, float, List[List[float]]]:
    dist = 0.0
    coords: List[List[float]] = []
    for idx, sid in enumerate(seq_slice):
        st = stops_by_id.get(sid)
        if not st:
            continue
        coords.append([st.lat, st.lon])
        if idx > 0:
            prev = stops_by_id.get(seq_slice[idx - 1])
            if prev:
                dist += _haversine_km(prev.lat, prev.lon, st.lat, st.lon)
    total_segs = max(1, len(route.stop_sequence_json or []) - 1)
    used_segs = max(1, len(seq_slice) - 1)
    base_one_way = max(8.0, route.base_cycle_min / 2.0)
    est_min = round(base_one_way * (used_segs / total_segs) * delay_mult, 1)
    return round(dist, 2), max(3.0, est_min), coords


def astar_route_search(
    stops_by_id: Dict[int, TransitStop],
    adj: Dict[int, List[Dict[str, Any]]],
    source_stop_id: int,
    dest_stop_id: int,
    metric: str = "distance",
) -> Dict[str, Any]:
    """Experimental A* search over the Hyderabad sample stop-connection graph."""
    src = stops_by_id.get(source_stop_id)
    dst = stops_by_id.get(dest_stop_id)
    if not src or not dst:
        return {
            "found": False,
            "algorithm": "A* (A-Star) Experimental Stop-Graph Search",
            "metric": metric,
            "is_experimental": True,
            "nodes_explored": 0,
            "total_distance_km": 0.0,
            "estimated_duration_min": 0.0,
            "transfer_count": 0,
            "steps": [],
            "path_coordinates": [],
        }

    def heuristic(stop_id: int) -> float:
        st = stops_by_id[stop_id]
        straight_km = _haversine_km(st.lat, st.lon, dst.lat, dst.lon)
        if metric == "estimated_time":
            # Optimistic upper speed ~55 km/h keeps A* heuristic admissible
            return (straight_km / 55.0) * 60.0
        return straight_km

    counter = 0
    # State tuple: (f_score, counter, stop_id, current_route_id)
    start_state = (source_stop_id, None)
    pq: List[Tuple[float, int, int, Optional[int]]] = [
        (heuristic(source_stop_id), counter, source_stop_id, None)
    ]
    g_score: Dict[Tuple[int, Optional[int]], float] = {start_state: 0.0}
    came_from: Dict[Tuple[int, Optional[int]], Tuple[Tuple[int, Optional[int]], Dict[str, Any]]] = {}
    visited = set()

    goal_state: Optional[Tuple[int, Optional[int]]] = None

    while pq:
        _, _, cur_stop, cur_route = heapq.heappop(pq)
        state_key = (cur_stop, cur_route)
        if state_key in visited:
            continue
        visited.add(state_key)

        if cur_stop == dest_stop_id:
            goal_state = state_key
            break

        for edge in adj.get(cur_stop, []):
            nxt_stop = edge["to_stop_id"]
            nxt_route = edge["route_id"]
            # Minor transfer penalty in graph units so unnecessary route hops are avoided cleanly
            transfer_penalty = 0.0
            if cur_route is not None and cur_route != nxt_route:
                transfer_penalty = 4.0 if metric == "estimated_time" else 0.4

            step_weight = (
                edge["duration_min"] if metric == "estimated_time" else edge["distance_km"]
            ) + transfer_penalty

            nxt_key = (nxt_stop, nxt_route)
            tentative_g = g_score[state_key] + step_weight
            if tentative_g < g_score.get(nxt_key, float("inf")):
                g_score[nxt_key] = tentative_g
                came_from[nxt_key] = (state_key, edge)
                counter += 1
                f = tentative_g + heuristic(nxt_stop)
                heapq.heappush(pq, (f, counter, nxt_stop, nxt_route))

    if goal_state is None:
        return {
            "found": False,
            "algorithm": "A* (A-Star) Experimental Stop-Graph Search",
            "metric": metric,
            "is_experimental": True,
            "nodes_explored": len(visited),
            "total_distance_km": 0.0,
            "estimated_duration_min": 0.0,
            "transfer_count": 0,
            "steps": [],
            "path_coordinates": [],
        }

    # Reconstruct edge sequence
    edges_taken: List[Dict[str, Any]] = []
    cur_k = goal_state
    while cur_k in came_from:
        prev_k, edge_info = came_from[cur_k]
        edges_taken.append({"from_stop_id": prev_k[0], **edge_info})
        cur_k = prev_k
    edges_taken.reverse()

    steps: List[Dict[str, Any]] = [
        {
            "stop_id": src.id,
            "stop_code": src.code,
            "stop_name": src.name,
            "lat": src.lat,
            "lon": src.lon,
            "via_route_code": edges_taken[0]["route_code"] if edges_taken else None,
            "segment_distance_km": 0.0,
            "segment_duration_min": 0.0,
        }
    ]
    total_km = 0.0
    total_min = 0.0
    prev_r: Optional[int] = None
    transfers = 0

    for ed in edges_taken:
        st = stops_by_id[ed["to_stop_id"]]
        if prev_r is not None and prev_r != ed["route_id"]:
            transfers += 1
            total_min += 4.0  # Nominal transfer waiting allowance in experimental estimate
        prev_r = ed["route_id"]
        total_km += ed["distance_km"]
        total_min += ed["duration_min"]
        steps.append(
            {
                "stop_id": st.id,
                "stop_code": st.code,
                "stop_name": st.name,
                "lat": st.lat,
                "lon": st.lon,
                "via_route_code": ed["route_code"],
                "segment_distance_km": ed["distance_km"],
                "segment_duration_min": ed["duration_min"],
            }
        )

    return {
        "found": True,
        "algorithm": "A* (A-Star) Experimental Stop-Graph Search",
        "metric": metric,
        "is_experimental": True,
        "nodes_explored": len(visited),
        "total_distance_km": round(total_km, 2),
        "estimated_duration_min": round(total_min, 1),
        "transfer_count": transfers,
        "steps": steps,
        "path_coordinates": [[s["lat"], s["lon"]] for s in steps],
    }


def compute_navigation_plan(
    db: Session,
    source_stop_id: int,
    dest_stop_id: int,
    include_astar: bool = True,
    astar_metric: str = "distance",
) -> Dict[str, Any]:
    stops = db.query(TransitStop).order_by(TransitStop.id).all()
    routes = db.query(TransitRoute).filter(TransitRoute.is_active == True).order_by(TransitRoute.id).all()
    buses = db.query(BusVehicle).filter(BusVehicle.status.in_(["active", "on_trip"])).all()

    stops_by_id = {s.id: s for s in stops}
    src = stops_by_id.get(source_stop_id)
    dst = stops_by_id.get(dest_stop_id)
    if not src or not dst:
        raise ValueError("Source or destination bus stop not found")

    delay_factors = _route_delay_factors(db)
    adj, edge_count = _build_stop_graph(stops_by_id, routes, delay_factors)

    # 1. Direct corridor matches along TransitRoutes
    candidates: List[Dict[str, Any]] = []
    buses_by_route: Dict[int, List[BusVehicle]] = {}
    for b in buses:
        if b.assigned_route_id:
            buses_by_route.setdefault(b.assigned_route_id, []).append(b)

    for r in routes:
        seq = r.stop_sequence_json or []
        if source_stop_id in seq and dest_stop_id in seq and source_stop_id != dest_stop_id:
            i1, i2 = seq.index(source_stop_id), seq.index(dest_stop_id)
            sl = seq[i1 : i2 + 1] if i1 <= i2 else list(reversed(seq[i2 : i1 + 1]))
            d_mult = delay_factors.get(r.id, 1.0)
            dist_km, est_min, coords = _segment_metrics(sl, stops_by_id, r, d_mult)
            candidates.append(
                {
                    "id": f"direct-{r.id}",
                    "route_type": "direct_corridor",
                    "label": f"{r.code} — {r.name}",
                    "route_codes": [r.code],
                    "color": r.color,
                    "distance_km": dist_km,
                    "estimated_duration_min": est_min,
                    "transfer_count": 0,
                    "stop_count": len(sl),
                    "delay_factor": d_mult,
                    "live_buses_on_route": len(buses_by_route.get(r.id, [])),
                    "stops": [
                        {
                            "id": stops_by_id[sid].id,
                            "code": stops_by_id[sid].code,
                            "name": stops_by_id[sid].name,
                            "lat": stops_by_id[sid].lat,
                            "lon": stops_by_id[sid].lon,
                        }
                        for sid in sl
                        if sid in stops_by_id
                    ],
                    "coordinates": coords,
                    "transfer_note": None,
                }
            )

    # 2. 1-transfer alternative corridors via shared interchange hubs
    src_routes = [r for r in routes if source_stop_id in (r.stop_sequence_json or [])]
    dst_routes = [r for r in routes if dest_stop_id in (r.stop_sequence_json or [])]
    seen_pairs = set()
    for r1 in src_routes:
        for r2 in dst_routes:
            if r1.id == r2.id or (r1.id, r2.id) in seen_pairs:
                continue
            seq1 = r1.stop_sequence_json or []
            seq2 = r2.stop_sequence_json or []
            shared = [sid for sid in seq1 if sid in seq2 and sid not in (source_stop_id, dest_stop_id)]
            if not shared:
                continue
            # Prefer hub interchange first
            shared.sort(key=lambda sid: (0 if stops_by_id[sid].hub_type == "hub" else 1, sid))
            hub_id = shared[0]
            hub = stops_by_id.get(hub_id)
            if not hub:
                continue
            seen_pairs.add((r1.id, r2.id))

            i1, h1 = seq1.index(source_stop_id), seq1.index(hub_id)
            sl1 = seq1[i1 : h1 + 1] if i1 <= h1 else list(reversed(seq1[h1 : i1 + 1]))
            d1, t1, c1 = _segment_metrics(sl1, stops_by_id, r1, delay_factors.get(r1.id, 1.0))

            h2, i2 = seq2.index(hub_id), seq2.index(dest_stop_id)
            sl2 = seq2[h2 : i2 + 1] if h2 <= i2 else list(reversed(seq2[i2 : h2 + 1]))
            d2, t2, c2 = _segment_metrics(sl2, stops_by_id, r2, delay_factors.get(r2.id, 1.0))

            combined_sl = sl1 + sl2[1:]
            combined_coords = c1 + c2[1:]
            transfer_wait = round(max(4.0, (r2.peak_headway_min or 10) * 0.5), 1)
            candidates.append(
                {
                    "id": f"transfer-{r1.id}-{r2.id}",
                    "route_type": "1_transfer_alternative",
                    "label": f"{r1.code} → {r2.code} (Transfer at {hub.name})",
                    "route_codes": [r1.code, r2.code],
                    "color": "#a855f7",
                    "distance_km": round(d1 + d2, 2),
                    "estimated_duration_min": round(t1 + t2 + transfer_wait, 1),
                    "transfer_count": 1,
                    "stop_count": len(combined_sl),
                    "delay_factor": max(delay_factors.get(r1.id, 1.0), delay_factors.get(r2.id, 1.0)),
                    "live_buses_on_route": len(buses_by_route.get(r1.id, [])) + len(buses_by_route.get(r2.id, [])),
                    "stops": [
                        {
                            "id": stops_by_id[sid].id,
                            "code": stops_by_id[sid].code,
                            "name": stops_by_id[sid].name,
                            "lat": stops_by_id[sid].lat,
                            "lon": stops_by_id[sid].lon,
                        }
                        for sid in combined_sl
                        if sid in stops_by_id
                    ],
                    "coordinates": combined_coords,
                    "transfer_note": f"Change from {r1.code} to {r2.code} at {hub.code} ({hub.name}), ~{transfer_wait} min wait",
                }
            )

    candidates.sort(key=lambda c: (c["transfer_count"], c["estimated_duration_min"], c["distance_km"]))
    primary_route = candidates[0] if candidates else None
    alternative_routes = candidates[1:5]

    astar_result = None
    if include_astar and source_stop_id != dest_stop_id:
        astar_result = astar_route_search(
            stops_by_id=stops_by_id,
            adj=adj,
            source_stop_id=source_stop_id,
            dest_stop_id=dest_stop_id,
            metric=astar_metric if astar_metric in ("distance", "estimated_time") else "distance",
        )

    return {
        "source_stop": {
            "id": src.id,
            "code": src.code,
            "name": src.name,
            "lat": src.lat,
            "lon": src.lon,
        },
        "dest_stop": {
            "id": dst.id,
            "code": dst.code,
            "name": dst.name,
            "lat": dst.lat,
            "lon": dst.lon,
        },
        "routing_source": "hyderabad_sample_route_graph",
        "routing_source_label": (
            "Sample Route Graph (Hyderabad Stops & Corridors) — no external road routing service configured; "
            "distances calculated from stop coordinates and corridor segments."
        ),
        "shortest_path_disclaimer": (
            "Notice: Shortest stop-graph path is NOT guaranteed to be the fastest real-world route. "
            "Actual journey times depend on bus headways, transfer waits, intersection delays, and live traffic congestion."
        ),
        "graph_stats": {
            "total_nodes": len(stops_by_id),
            "total_directed_edges": edge_count,
            "active_corridors": len([r for r in routes if r.is_active]),
        },
        "primary_route": primary_route,
        "alternative_routes": alternative_routes,
        "astar_result": astar_result,
    }
