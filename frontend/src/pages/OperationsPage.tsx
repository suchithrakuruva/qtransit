import React, { useEffect, useRef, useState } from "react";
import { AlertTriangle, Pause, Play, Radio, RotateCcw, SkipForward } from "lucide-react";
import apiClient from "../api/client";
import { TransitMap } from "../components/TransitMap";
import { useAuth } from "../context/AuthContext";
import type { SimulationSnapshot } from "../types";

export const OperationsPage: React.FC = () => {
  const { hasRole } = useAuth();
  const [snap, setSnap] = useState<SimulationSnapshot | null>(null);
  const [wsConnected, setWsConnected] = useState(false);
  const [routeFilter, setRouteFilter] = useState("all");
  const [selectedBusId, setSelectedBusId] = useState<number | null>(null);
  const [weatherSlider, setWeatherSlider] = useState(1.0);
  const [eventSlider, setEventSlider] = useState(1.0);
  const [speedSlider, setSpeedSlider] = useState(1.0);
  const [showIncidentModal, setShowIncidentModal] = useState(false);
  const [incType, setIncType] = useState("traffic_jam");
  const [incSeverity, setIncSeverity] = useState("medium");
  const [incRouteId, setIncRouteId] = useState<number>(1);
  const [incStopId, setIncStopId] = useState<number>(1);
  const [incBusId, setIncBusId] = useState<number>(1);
  const [incDesc, setIncDesc] = useState("Arterial traffic congestion near MGBS / Ameerpet corridor");
  const [error, setError] = useState("");
  const wsRef = useRef<WebSocket | null>(null);

  const canSim = hasRole("admin", "dispatcher", "analyst");
  const canMutateIncidents = hasRole("admin", "dispatcher");

  useEffect(() => {
    apiClient.get<SimulationSnapshot>("/simulation/state").then((res) => {
      setSnap(res.data);
      setWeatherSlider(res.data.clock.weather_factor);
      setEventSlider(res.data.clock.event_factor);
      setSpeedSlider(res.data.clock.speed_multiplier);
      if (res.data.routes.length) setIncRouteId(res.data.routes[0].id);
      if (res.data.stops.length) setIncStopId(res.data.stops[0].id);
      const activeBus = res.data.buses.find((b) => b.status === "active" || b.status === "on_trip");
      if (activeBus) setIncBusId(activeBus.id);
    });

    let closedByUser = false;
    let reconnectTimer: number | undefined;
    const connectWs = () => {
      if (closedByUser) return;
      const proto = window.location.protocol === "https:" ? "wss" : "ws";
      const ws = new WebSocket(`${proto}://${window.location.host}/ws/simulation`);
      wsRef.current = ws;
      ws.onopen = () => setWsConnected(true);
      ws.onclose = () => {
        setWsConnected(false);
        if (!closedByUser) {
          reconnectTimer = window.setTimeout(connectWs, 2500);
        }
      };
      ws.onmessage = (ev) => {
        try {
          const msg = JSON.parse(ev.data);
          if (msg.type === "simulation_tick" && msg.data) setSnap(msg.data);
        } catch (_) {}
      };
    };
    connectWs();
    return () => {
      closedByUser = true;
      if (reconnectTimer) window.clearTimeout(reconnectTimer);
      wsRef.current?.close();
    };
  }, []);

  const controlSim = async (payload: Record<string, unknown>) => {
    setError("");
    try {
      const res = await apiClient.post<SimulationSnapshot>("/simulation/control", payload);
      setSnap(res.data);
    } catch (err: any) {
      setError(err.message);
    }
  };

  const injectIncident = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      const impact = incSeverity === "high" ? 2.2 : incSeverity === "medium" ? 1.5 : 1.25;
      const res = await apiClient.post<SimulationSnapshot>("/simulation/incidents", {
        incident_type: incType,
        severity: incSeverity,
        route_id: incRouteId,
        stop_id: incStopId,
        bus_id: incBusId,
        description: incDesc,
        impact_factor: impact,
      });
      setSnap(res.data);
      setShowIncidentModal(false);
    } catch (err: any) {
      setError(err.message);
    }
  };

  const resolveIncident = async (id: number) => {
    try {
      const res = await apiClient.post<SimulationSnapshot>(`/simulation/incidents/${id}/resolve`);
      setSnap(res.data);
    } catch (err: any) {
      setError(err.message);
    }
  };

  if (!snap) {
    return <div className="text-slate-400 text-sm">Loading live transit telemetry...</div>;
  }

  const { clock, kpis, incidents, routes, stops, buses } = snap;

  return (
    <div className="space-y-5">
      {/* Header Bar */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Live Operations Command</h1>
          <p className="text-xs text-slate-400">
            Real-time Leaflet + OpenStreetMap fleet telemetry, WebSocket GPS stream &amp; incident response
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <div className="flex items-center gap-2 px-3 py-1.5 rounded-full bg-[#0e1526] border border-slate-800 text-xs">
            <span className={`w-2 h-2 rounded-full ${wsConnected ? "bg-emerald-400" : "bg-amber-400"}`} />
            <span>{wsConnected ? "WebSocket Live" : "Connecting..."}</span>
          </div>
          <div className="flex items-center gap-2 px-3 py-1.5 rounded-full bg-[#0e1526] border border-slate-800 text-xs">
            <span className="text-slate-400">{clock.day_name}</span>
            <strong className="text-sky-400">{clock.formatted_time}</strong>
            <span className="text-slate-500">Tick #{clock.tick_count}</span>
          </div>
          {canSim && (
            <div className="flex flex-wrap items-center gap-1.5">
              {!clock.is_running ? (
                <button
                  onClick={() => controlSim({ action: clock.tick_count > 0 ? "resume" : "play" })}
                  className="flex items-center gap-1 px-3 py-1.5 rounded-lg bg-sky-500 hover:bg-sky-600 text-white text-xs font-semibold"
                >
                  <Play className="w-3.5 h-3.5" /> {clock.tick_count > 0 ? "Resume Simulation" : "Start Simulation"}
                </button>
              ) : (
                <button
                  onClick={() => controlSim({ action: "pause" })}
                  className="flex items-center gap-1 px-3 py-1.5 rounded-lg border border-amber-500/50 bg-amber-500/10 text-amber-300 hover:border-amber-400 text-xs font-semibold"
                >
                  <Pause className="w-3.5 h-3.5" /> Pause Simulation
                </button>
              )}
              <button
                onClick={() => controlSim({ action: "step", step_minutes: 5 })}
                className="flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-700 hover:border-sky-500 text-xs font-semibold"
              >
                <SkipForward className="w-3.5 h-3.5" /> +5m Step
              </button>
              <button
                onClick={() => controlSim({ action: "reset" })}
                className="flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-700 hover:border-rose-400 text-xs font-semibold"
              >
                <RotateCcw className="w-3.5 h-3.5" /> Reset Simulation
              </button>
            </div>
          )}
        </div>
      </div>

      {/* Simulation GPS Disclosure Banner */}
      <div className="flex flex-wrap items-center justify-between gap-2 px-3.5 py-2.5 rounded-xl bg-sky-500/10 border border-sky-500/30 text-xs">
        <div className="flex items-center gap-2 text-sky-200">
          <Radio className="w-4 h-4 text-sky-400 shrink-0" />
          <span>
            <strong>Simulated GPS Mode:</strong>{" "}
            {clock.data_source_notice ??
              "Real-time Hyderabad sample corridors with Python simulation telemetry (live hardware GPS feeds unavailable)."}
          </span>
        </div>
        <span className="px-2 py-0.5 rounded-full bg-sky-500/20 border border-sky-400/40 text-sky-300 font-semibold text-[11px]">
          {clock.hardware_gps_connected ? "Hardware GPS Connected" : "GPS Source: Simulated Engine"}
        </span>
      </div>

      {error && (
        <div className="text-xs bg-rose-500/15 border border-rose-500/40 text-rose-300 px-3 py-2 rounded-lg">
          {error}
        </div>
      )}

      {/* KPI Strip */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
        {[
          ["Active Fleet", `${kpis.active_buses} / ${kpis.total_fleet}`, `${kpis.ev_active} EVs active`, "text-sky-400"],
          ["Passengers Aboard", `${kpis.passengers_aboard}`, `${kpis.passengers_waiting} waiting`, "text-emerald-400"],
          ["Avg Wait Time", `${kpis.avg_wait_time_min.toFixed(1)} min`, `On-time: ${kpis.on_time_pct}%`, "text-amber-400"],
          ["Fleet Utilization", `${kpis.fleet_utilization_pct}%`, `${kpis.total_passengers_served} served`, "text-violet-400"],
          ["Revenue / Cost", `$${kpis.total_revenue.toFixed(0)} / $${kpis.total_operating_cost.toFixed(0)}`, `CO₂: ${kpis.total_co2_kg.toFixed(1)} kg`, "text-sky-400"],
          ["Active Incidents", `${kpis.active_incidents_count}`, kpis.active_incidents_count > 0 ? "Disruption active" : "Nominal flow", kpis.active_incidents_count > 0 ? "text-rose-400" : "text-emerald-400"],
        ].map(([label, val, sub, cls]) => (
          <div key={label} className="bg-[#121c31] border border-slate-800 rounded-xl p-3.5">
            <div className="text-[11px] uppercase tracking-wider text-slate-400 font-semibold">{label}</div>
            <div className={`text-xl font-bold mt-1 ${cls}`}>{val}</div>
            <div className="text-[11px] text-slate-400 mt-0.5">{sub}</div>
          </div>
        ))}
      </div>

      {/* Main Map + Control Column */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 bg-[#121c31] border border-slate-800 rounded-xl p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="font-semibold text-sm">Hyderabad Sample Network — Live OSM Simulation Map</h2>
              <p className="text-xs text-slate-400">Simulated GPS markers update continuously over WebSocket without page refresh</p>
            </div>
            <select
              value={routeFilter}
              onChange={(e) => setRouteFilter(e.target.value)}
              className="bg-[#0a101d] border border-slate-800 rounded-lg px-2.5 py-1.5 text-xs"
            >
              <option value="all">All Routes</option>
              {routes.map((r) => (
                <option key={r.id} value={String(r.id)}>
                  {r.code} — {r.name.split(":")[0]}
                </option>
              ))}
            </select>
          </div>
          <TransitMap
            stops={stops}
            routes={routes}
            buses={buses}
            incidents={incidents}
            routeFilter={routeFilter}
            selectedBusId={selectedBusId}
          />
        </div>

        <div className="space-y-4">
          <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="font-semibold text-sm">Simulation Environment</h2>
              {canSim && (
                <button
                  onClick={() => controlSim({ action: "reset" })}
                  className="flex items-center gap-1 text-xs px-2.5 py-1 rounded-lg border border-slate-700 hover:border-sky-500"
                >
                  <RotateCcw className="w-3 h-3" /> Reset
                </button>
              )}
            </div>
            <div>
              <div className="text-xs text-slate-400 mb-1.5 flex justify-between">
                <span>Simulation Speed</span>
                <strong className="text-slate-200">{clock.speed_multiplier}x</strong>
              </div>
              <div className="grid grid-cols-4 gap-1.5 mb-2">
                {[1, 2, 5, 10].map((sp) => (
                  <button
                    key={sp}
                    disabled={!canSim}
                    onClick={() => {
                      setSpeedSlider(sp);
                      controlSim({ action: "set_speed", speed_multiplier: sp });
                    }}
                    className={`py-1 rounded-lg text-xs font-semibold border ${
                      clock.speed_multiplier === sp
                        ? "border-sky-500 text-sky-400 bg-sky-500/10"
                        : "border-slate-800 text-slate-400"
                    }`}
                  >
                    {sp}x
                  </button>
                ))}
              </div>
              <input
                type="range"
                min="0.5"
                max="15"
                step="0.5"
                disabled={!canSim}
                value={speedSlider}
                onChange={(e) => setSpeedSlider(Number(e.target.value))}
                onMouseUp={() => controlSim({ action: "set_speed", speed_multiplier: speedSlider })}
                onTouchEnd={() => controlSim({ action: "set_speed", speed_multiplier: speedSlider })}
                className="w-full accent-sky-500"
              />
            </div>
            <div>
              <div className="text-xs text-slate-400 flex justify-between">
                <span>Weather Factor</span>
                <strong>{weatherSlider.toFixed(2)}x</strong>
              </div>
              <input
                type="range"
                min="0.7"
                max="1.8"
                step="0.05"
                value={weatherSlider}
                onChange={(e) => setWeatherSlider(Number(e.target.value))}
                className="w-full accent-sky-500"
              />
            </div>
            <div>
              <div className="text-xs text-slate-400 flex justify-between">
                <span>City Event Surge</span>
                <strong>{eventSlider.toFixed(2)}x</strong>
              </div>
              <input
                type="range"
                min="0.8"
                max="2.2"
                step="0.05"
                value={eventSlider}
                onChange={(e) => setEventSlider(Number(e.target.value))}
                className="w-full accent-sky-500"
              />
            </div>
            <button
              disabled={!canSim}
              onClick={() =>
                controlSim({ action: "set_environment", weather_factor: weatherSlider, event_factor: eventSlider })
              }
              className="w-full py-2 rounded-lg bg-sky-500 hover:bg-sky-600 disabled:opacity-40 text-white text-xs font-semibold"
            >
              Apply Environment Factors
            </button>
          </div>

          <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="font-semibold text-sm">Live Incidents</h2>
              <button
                disabled={!canMutateIncidents}
                onClick={() => setShowIncidentModal(true)}
                className="flex items-center gap-1 px-2.5 py-1 rounded-lg bg-amber-500/15 border border-amber-500/40 text-amber-300 text-xs font-semibold disabled:opacity-40"
              >
                <AlertTriangle className="w-3.5 h-3.5" /> Inject
              </button>
            </div>
            {!incidents.length ? (
              <p className="text-xs text-slate-400">No active disruptions. Network operating normally.</p>
            ) : (
              <div className="space-y-2 max-h-52 overflow-y-auto">
                {incidents.map((inc) => (
                  <div
                    key={inc.id}
                    className={`p-2.5 rounded-lg bg-[#0a101d] border border-slate-800 border-l-4 ${
                      inc.severity === "high" ? "border-l-rose-500" : "border-l-amber-400"
                    } flex items-center justify-between gap-2 text-xs`}
                  >
                    <div>
                      <div className="font-semibold uppercase">{inc.incident_type.replace("_", " ")}</div>
                      <div className="text-slate-400">{inc.description}</div>
                    </div>
                    <button
                      disabled={!canMutateIncidents}
                      onClick={() => resolveIncident(inc.id)}
                      className="px-2 py-1 rounded border border-slate-700 hover:border-emerald-400 text-emerald-400 text-[11px]"
                    >
                      Resolve
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Live Fleet Telemetry, Upcoming Stops & ETA Stream */}
      <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="font-semibold text-sm">Live Fleet Telemetry &amp; Upcoming Stop ETAs</h2>
            <p className="text-xs text-slate-400">
              Click any bus row to focus on the map • Displays simulated GPS coordinates, speed, fuel delta, occupancy &amp; ETAs
            </p>
          </div>
          <span className="text-xs text-slate-400">
            Showing {buses.filter((b) => routeFilter === "all" || String(b.assigned_route_id) === routeFilter).length} buses
          </span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead>
              <tr className="border-b border-slate-800 text-slate-400">
                <th className="py-2 pr-3">Bus</th>
                <th className="py-2 pr-3">Route</th>
                <th className="py-2 pr-3">Status</th>
                <th className="py-2 pr-3">Current Location (Sim GPS)</th>
                <th className="py-2 pr-3">Speed</th>
                <th className="py-2 pr-3">Upcoming Stops &amp; ETAs</th>
                <th className="py-2 pr-3">Occupancy</th>
                <th className="py-2">Fuel / Delay</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {buses
                .filter((b) => routeFilter === "all" || String(b.assigned_route_id) === routeFilter)
                .map((b) => {
                  const occPct = b.occupancy_pct ?? Math.round((b.current_load / Math.max(1, b.capacity)) * 100);
                  const isSel = selectedBusId === b.id;
                  return (
                    <tr
                      key={b.id}
                      onClick={() => setSelectedBusId(isSel ? null : b.id)}
                      className={`cursor-pointer hover:bg-slate-800/40 ${isSel ? "bg-sky-500/10" : ""}`}
                    >
                      <td className="py-2 pr-3 font-semibold text-slate-100 whitespace-nowrap">
                        {b.fleet_number}
                        <div className="text-[10px] text-sky-400 font-normal">{b.fuel_type} • SIM GPS</div>
                      </td>
                      <td className="py-2 pr-3 whitespace-nowrap">
                        <span className="font-medium text-slate-200">{b.route_code ?? "Unassigned"}</span>
                        {b.route_name && <div className="text-[10px] text-slate-400 max-w-[160px] truncate">{b.route_name}</div>}
                      </td>
                      <td className="py-2 pr-3">
                        <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold uppercase ${
                          b.status === "on_trip" || b.status === "active"
                            ? "bg-emerald-500/15 text-emerald-300"
                            : b.status === "breakdown"
                            ? "bg-rose-500/15 text-rose-300"
                            : "bg-slate-700 text-slate-300"
                        }`}>
                          {b.status.replace("_", " ")}
                        </span>
                      </td>
                      <td className="py-2 pr-3">
                        <div className="text-slate-200">{b.current_stop_name ?? "Depot Standby"}</div>
                        <div className="text-[10px] text-slate-400 font-mono">
                          {b.lat.toFixed(4)}, {b.lon.toFixed(4)}
                        </div>
                      </td>
                      <td className="py-2 pr-3 whitespace-nowrap">
                        <span className="font-semibold text-sky-300">{b.speed_kmh ?? 0} km/h</span>
                        {b.travel_time_min ? (
                          <div className="text-[10px] text-slate-400">Trip ~{b.travel_time_min}m</div>
                        ) : null}
                      </td>
                      <td className="py-2 pr-3">
                        {b.upcoming_stops && b.upcoming_stops.length > 0 ? (
                          <div className="space-y-0.5">
                            {b.upcoming_stops.slice(0, 2).map((u) => (
                              <div key={u.stop_id} className="text-[11px] flex items-center gap-1.5">
                                <span className="text-slate-300 truncate max-w-[140px]">{u.stop_code} {u.stop_name}</span>
                                <span className="text-emerald-300 font-semibold whitespace-nowrap">
                                  {u.estimated_arrival_time} ({u.eta_min}m)
                                </span>
                              </div>
                            ))}
                          </div>
                        ) : (
                          <span className="text-slate-500">—</span>
                        )}
                      </td>
                      <td className="py-2 pr-3 whitespace-nowrap">
                        <div>
                          <strong>{b.current_load}</strong> / {b.capacity} ({occPct}%)
                        </div>
                        <div className="text-[10px] text-slate-400">
                          {b.crowd_level ?? "Low"}{b.last_boarding ? ` • +${b.last_boarding}/-${b.last_alighting ?? 0}` : ""}
                        </div>
                      </td>
                      <td className="py-2 whitespace-nowrap">
                        <div>{b.energy_pct}%</div>
                        <div className={`text-[10px] ${b.delay_min > 3 ? "text-rose-400 font-semibold" : "text-slate-400"}`}>
                          Delay: {b.delay_min}m
                        </div>
                      </td>
                    </tr>
                  );
                })}
            </tbody>
          </table>
        </div>
      </div>

      {/* Inject Incident Modal */}
      {showIncidentModal && (
        <div className="fixed inset-0 z-50 bg-slate-950/75 flex items-center justify-center p-4">
          <form
            onSubmit={injectIncident}
            className="w-full max-w-md bg-[#121c31] border border-slate-800 rounded-2xl p-5 space-y-3"
          >
            <div className="flex items-center justify-between">
              <h3 className="font-bold">Inject Live Disruption</h3>
              <button type="button" onClick={() => setShowIncidentModal(false)} className="text-slate-400">
                ✕
              </button>
            </div>
            <div className="grid grid-cols-2 gap-2 text-xs">
              <div>
                <label className="block text-slate-400 mb-1">Type</label>
                <select value={incType} onChange={(e) => setIncType(e.target.value)} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2">
                  <option value="traffic_jam">Traffic Jam</option>
                  <option value="demand_surge">Demand Surge</option>
                  <option value="bus_breakdown">Bus Breakdown</option>
                  <option value="weather_alert">Weather Alert</option>
                </select>
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Severity</label>
                <select value={incSeverity} onChange={(e) => setIncSeverity(e.target.value)} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2">
                  <option value="low">Low (1.25x)</option>
                  <option value="medium">Medium (1.5x)</option>
                  <option value="high">High (2.2x)</option>
                </select>
              </div>
            </div>
            <div className="grid grid-cols-3 gap-2 text-xs">
              <div>
                <label className="block text-slate-400 mb-1">Route</label>
                <select value={incRouteId} onChange={(e) => setIncRouteId(Number(e.target.value))} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2">
                  {routes.map((r) => (
                    <option key={r.id} value={r.id}>{r.code}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Stop</label>
                <select value={incStopId} onChange={(e) => setIncStopId(Number(e.target.value))} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2">
                  {stops.map((s) => (
                    <option key={s.id} value={s.id}>{s.code}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Bus</label>
                <select value={incBusId} onChange={(e) => setIncBusId(Number(e.target.value))} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2">
                  {buses.map((b) => (
                    <option key={b.id} value={b.id}>{b.fleet_number}</option>
                  ))}
                </select>
              </div>
            </div>
            <div className="text-xs">
              <label className="block text-slate-400 mb-1">Description</label>
              <input value={incDesc} onChange={(e) => setIncDesc(e.target.value)} required className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
            </div>
            <button type="submit" className="w-full py-2 rounded-lg bg-amber-500 hover:bg-amber-600 text-slate-950 font-bold text-xs">
              Inject Into Live Simulation
            </button>
          </form>
        </div>
      )}
    </div>
  );
};
