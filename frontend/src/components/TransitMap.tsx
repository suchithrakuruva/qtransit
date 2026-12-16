import React from "react";
import { CircleMarker, MapContainer, Polyline, Popup, TileLayer, useMapEvents } from "react-leaflet";
import type { BusVehicle, SimulationIncident, TransitRoute, TransitStop } from "../types";

export interface HighlightedNavPath {
  id: string;
  label: string;
  color: string;
  coordinates: [number, number][];
  dashed?: boolean;
  weight?: number;
  distance_km?: number;
  estimated_duration_min?: number;
}

interface TransitMapProps {
  stops: TransitStop[];
  routes: TransitRoute[];
  buses: BusVehicle[];
  incidents?: SimulationIncident[];
  routeFilter: string;
  selectedBusId?: number | null;
  selectedStopId?: number | null;
  sourceStopId?: number | null;
  destStopId?: number | null;
  highlightedPaths?: HighlightedNavPath[];
  heightClass?: string;
  onMapClick?: (lat: number, lon: number) => void;
  pickedPoint?: [number, number] | null;
}

const MapClickWatcher: React.FC<{ onPick?: (lat: number, lon: number) => void }> = ({ onPick }) => {
  useMapEvents({
    click(e) {
      if (onPick) {
        onPick(Number(e.latlng.lat.toFixed(6)), Number(e.latlng.lng.toFixed(6)));
      }
    },
  });
  return null;
};

export const TransitMap: React.FC<TransitMapProps> = ({
  stops,
  routes,
  buses,
  incidents = [],
  routeFilter,
  selectedBusId,
  selectedStopId,
  sourceStopId,
  destStopId,
  highlightedPaths = [],
  heightClass = "h-[440px]",
  onMapClick,
  pickedPoint,
}) => {
  const stopMap = new Map(stops.map((s) => [s.id, s]));
  const routeMap = new Map(routes.map((r) => [r.id, r]));
  const congestedRoutes = new Set(
    incidents.filter((i) => i.incident_type === "traffic_jam" && i.route_id).map((i) => i.route_id)
  );
  const surgedStops = new Set(
    incidents.filter((i) => i.incident_type === "demand_surge" && i.stop_id).map((i) => i.stop_id)
  );

  const visibleRoutes =
    routeFilter === "all" ? routes : routes.filter((r) => String(r.id) === routeFilter);

  const visibleStops =
    routeFilter === "all"
      ? stops
      : stops.filter((s) => visibleRoutes.some((r) => (r.stop_sequence_json || []).includes(s.id)));

  const visibleBuses = buses.filter((b) => {
    if (b.status !== "active" && b.status !== "on_trip") return false;
    if (routeFilter !== "all" && String(b.assigned_route_id) !== routeFilter) return false;
    return true;
  });

  return (
    <div className={`${heightClass} w-full rounded-xl overflow-hidden border border-slate-800`}>
      <MapContainer center={[17.410, 78.455]} zoom={11} className="h-full w-full">
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        {onMapClick && <MapClickWatcher onPick={onMapClick} />}

        {visibleRoutes.map((route) => {
          const coords = (route.stop_sequence_json || [])
            .map((sid) => stopMap.get(sid))
            .filter((s): s is TransitStop => Boolean(s))
            .map((s) => [s.lat, s.lon] as [number, number]);
          if (coords.length < 2) return null;
          const isJammed = congestedRoutes.has(route.id);

          return (
            <React.Fragment key={route.id}>
              {isJammed && (
                <Polyline
                  positions={coords}
                  pathOptions={{ color: "#f43f5e", weight: 10, opacity: 0.35 }}
                />
              )}
              <Polyline
                positions={coords}
                pathOptions={{
                  color: route.color,
                  weight: routeFilter === "all" ? 4 : 6,
                  opacity: route.is_active ? 0.85 : 0.3,
                  dashArray: isJammed ? "8 6" : undefined,
                }}
              >
                <Popup>
                  <div className="text-slate-900 text-xs space-y-0.5">
                    <strong>
                      {route.code} — {route.name}
                    </strong>
                    <div>Distance: {route.distance_km} km • Est. Travel: {route.estimated_travel_time_min ?? Math.round(route.base_cycle_min / 2)} min</div>
                    <div>Peak HW: {route.peak_headway_min} min • Buses Assigned: {route.buses_assigned_count ?? "-"}</div>
                  </div>
                </Popup>
              </Polyline>
            </React.Fragment>
          );
        })}

        {highlightedPaths.map((hp) =>
          hp.coordinates.length >= 2 ? (
            <Polyline
              key={`nav-${hp.id}`}
              positions={hp.coordinates}
              pathOptions={{
                color: hp.color,
                weight: hp.weight ?? 6,
                opacity: 0.95,
                dashArray: hp.dashed ? "10 8" : undefined,
              }}
            >
              <Popup>
                <div className="text-slate-900 text-xs space-y-0.5">
                  <strong>{hp.label}</strong>
                  {hp.distance_km !== undefined && (
                    <div>Distance: {hp.distance_km} km • Est. Duration: {hp.estimated_duration_min} min</div>
                  )}
                </div>
              </Popup>
            </Polyline>
          ) : null
        )}

        {visibleStops.map((stop) => {
          const isHub = stop.hub_type === "hub";
          const isSurge = surgedStops.has(stop.id);
          const isSelected = selectedStopId === stop.id;
          const isSource = sourceStopId === stop.id;
          const isDest = destStopId === stop.id;
          return (
            <CircleMarker
              key={stop.id}
              center={[stop.lat, stop.lon]}
              radius={isSource || isDest ? 13 : isSelected ? 12 : isSurge ? 11 : isHub ? 8 : 6}
              pathOptions={{
                color: isSource ? "#10b981" : isDest ? "#f97316" : isSelected ? "#facc15" : isSurge ? "#f59e0b" : "#f8fafc",
                fillColor: isSource ? "#34d399" : isDest ? "#fb923c" : isSurge ? "#f59e0b" : isHub ? "#0ea5e9" : "#1e293b",
                fillOpacity: 0.95,
                weight: isSource || isDest || isSelected ? 3.5 : 2,
              }}
            >
              <Popup>
                <div className="text-slate-900 text-xs space-y-1">
                  <div className="font-bold flex items-center gap-1.5">
                    <span>{stop.code} — {stop.name}</span>
                    {isSource && <span className="px-1.5 py-0.5 rounded bg-emerald-100 text-emerald-800 text-[10px]">SOURCE</span>}
                    {isDest && <span className="px-1.5 py-0.5 rounded bg-orange-100 text-orange-800 text-[10px]">DESTINATION</span>}
                  </div>
                  <div>
                    Zone: {stop.zone} ({stop.hub_type})
                  </div>
                  <div>
                    Demand: <strong>{stop.waiting_passengers}</strong> waiting / {stop.shelter_capacity} cap
                  </div>
                  {stop.estimated_waiting_time_min !== undefined && (
                    <div>
                      Est. Wait: <strong>{stop.estimated_waiting_time_min} min</strong>
                    </div>
                  )}
                </div>
              </Popup>
            </CircleMarker>
          );
        })}

        {visibleBuses.map((bus) => {
          const route = bus.assigned_route_id ? routeMap.get(bus.assigned_route_id) : undefined;
          const delayed = bus.delay_min > 3;
          const isSelected = selectedBusId === bus.id;
          return (
            <CircleMarker
              key={bus.id}
              center={[bus.lat, bus.lon]}
              radius={isSelected ? 13 : 9}
              pathOptions={{
                color: isSelected ? "#facc15" : delayed ? "#f43f5e" : "#020617",
                fillColor: route ? route.color : "#38bdf8",
                fillOpacity: 1,
                weight: isSelected ? 4 : delayed ? 3 : 2,
              }}
            >
              <Popup>
                <div className="text-slate-900 text-xs space-y-1 min-w-[205px]">
                  <div className="flex items-center justify-between gap-2 font-bold">
                    <span>Bus {bus.fleet_number} ({bus.fuel_type})</span>
                    <span className="px-1.5 py-0.5 rounded bg-sky-100 text-sky-800 text-[10px] font-semibold">
                      {bus.is_simulated_gps !== false ? "SIM GPS" : "LIVE GPS"}
                    </span>
                  </div>
                  <div>Route: <strong>{route ? `${route.code} — ${route.name}` : "Unassigned"}</strong></div>
                  <div>Status: <strong>{bus.status}</strong> • Speed: <strong>{bus.speed_kmh ?? 0} km/h</strong></div>
                  <div>
                    GPS: {bus.lat.toFixed(4)}, {bus.lon.toFixed(4)}
                    {bus.current_stop_name ? ` (Near ${bus.current_stop_name})` : ""}
                  </div>
                  {bus.upcoming_stops && bus.upcoming_stops.length > 0 && (
                    <div className="border-t border-slate-200 pt-1 mt-1">
                      <div className="font-semibold text-[11px] text-slate-700">Upcoming Stops &amp; ETAs:</div>
                      {bus.upcoming_stops.slice(0, 2).map((u) => (
                        <div key={u.stop_id} className="flex justify-between text-[11px]">
                          <span>{u.stop_code} {u.stop_name}</span>
                          <span className="font-semibold">{u.estimated_arrival_time} ({u.eta_min}m)</span>
                        </div>
                      ))}
                    </div>
                  )}
                  <div>
                    Occupancy: <strong>{bus.current_load} / {bus.capacity}</strong> ({bus.occupancy_pct ?? Math.round((bus.current_load / Math.max(1, bus.capacity)) * 100)}%)
                  </div>
                  <div>
                    Fuel/Bat: <strong>{bus.energy_pct}%</strong> • Delay: <strong>{bus.delay_min}m</strong>
                  </div>
                </div>
              </Popup>
            </CircleMarker>
          );
        })}

        {pickedPoint && (
          <CircleMarker
            center={pickedPoint}
            radius={10}
            pathOptions={{ color: "#22c55e", fillColor: "#4ade80", fillOpacity: 0.9, weight: 3 }}
          >
            <Popup>
              <div className="text-slate-900 text-xs font-semibold">
                Selected New Stop Coordinates ({pickedPoint[0].toFixed(4)}, {pickedPoint[1].toFixed(4)})
              </div>
            </Popup>
          </CircleMarker>
        )}
      </MapContainer>
    </div>
  );
};
