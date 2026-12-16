import React, { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import apiClient from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import type { OptimizationRun, SimulationSnapshot, User } from "../../types";

/* 7. BUS ALLOCATION (Google OR-Tools CP-SAT + Before/After Comparisons) */
export const BusAllocationView: React.FC = () => {
  const { hasRole } = useAuth();
  const [runs, setRuns] = useState<OptimizationRun[]>([]);
  const [selectedRun, setSelectedRun] = useState<OptimizationRun | null>(null);
  const [autoApply, setAutoApply] = useState(false);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");
  const canRun = hasRole("admin", "dispatcher", "analyst");
  const canApply = hasRole("admin", "dispatcher");

  const load = async () => {
    const res = await apiClient.get<OptimizationRun[]>("/optimize/runs");
    setRuns(res.data);
    setSelectedRun((prev) => {
      if (prev) {
        const refreshed = res.data.find((r) => r.id === prev.id);
        if (refreshed) return refreshed;
      }
      return res.data.find((r) => r.is_applied) || res.data[0] || null;
    });
  };
  useEffect(() => {
    load().catch((e) => setError(e.message));
  }, []);

  const generateOptimalAllocation = async () => {
    setBusy(true);
    setError("");
    setMsg("");
    try {
      const res = await apiClient.post<OptimizationRun & { pipeline_summary?: any }>("/optimize/allocate-buses", {
        algorithm: "classical_cpsat_ortools",
        apply_immediately: autoApply && canApply,
      });
      setSelectedRun(res.data);
      const ps = res.data.pipeline_summary;
      setMsg(
        `OR-Tools CP-SAT Run #${res.data.id} saved to database (${ps?.healthy_buses_eligible ?? "-"} eligible buses, ${ps?.routes_covered ?? "-"} routes, ${ps?.drivers_available ?? "-"} drivers, solved in ${res.data.solve_time_ms} ms).`
      );
      await load();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const activeRun = selectedRun || runs.find((r) => r.is_applied) || runs[0];
  const bva = activeRun?.comparison_baseline?.before_vs_after;
  const meta = activeRun?.comparison_baseline?.cpsat_meta || {};
  const reserve = activeRun?.comparison_baseline?.reserve_buses || [];

  const comparisonChartData = bva
    ? [
        { metric: "Avg Wait (min)", Before: bva.before_avg_wait_min, After: bva.after_avg_wait_min },
        { metric: "Coverage (%)", Before: bva.before_coverage_pct, After: bva.after_coverage_pct },
        { metric: "Utilization (%)", Before: bva.before_utilization_pct, After: bva.after_utilization_pct },
        { metric: "Buses Used", Before: bva.before_buses_deployed, After: bva.after_buses_deployed },
      ]
    : [];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap justify-between items-center gap-3">
        <div>
          <h1 className="text-2xl font-bold">Intelligent Bus Allocation (Google OR-Tools CP-SAT)</h1>
          <p className="text-xs text-slate-400">
            Optimizes specific bus-to-route &amp; driver assignments across capacity, demand, maintenance, frequency &amp; driver-hour constraints
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {canApply && (
            <label className="flex items-center gap-1.5 text-xs text-slate-300 bg-[#121c31] border border-slate-800 rounded-lg px-2.5 py-2 cursor-pointer">
              <input type="checkbox" checked={autoApply} onChange={(e) => setAutoApply(e.target.checked)} />
              <span>Auto-apply to fleet</span>
            </label>
          )}
          {canRun && (
            <button
              disabled={busy}
              onClick={generateOptimalAllocation}
              className="px-4 py-2 rounded-lg bg-emerald-500 hover:bg-emerald-400 disabled:opacity-45 text-slate-950 text-xs font-extrabold tracking-wide shadow"
            >
              {busy ? "Solving OR-Tools CP-SAT..." : "GENERATE OPTIMAL BUS ALLOCATION"}
            </button>
          )}
          {activeRun && canApply && (
            <button
              onClick={async () => {
                setError("");
                await apiClient.post(`/optimize/${activeRun.id}/apply`);
                setMsg(`Applied OR-Tools allocation Run #${activeRun.id} to live bus fleet.`);
                await load();
              }}
              className="px-3.5 py-2 rounded-lg bg-sky-500 hover:bg-sky-400 text-white text-xs font-semibold"
            >
              {activeRun.is_applied ? "Synced to Fleet" : "Apply Allocation to Fleet"}
            </button>
          )}
        </div>
      </div>

      {msg && <div className="text-xs bg-emerald-500/15 border border-emerald-500/40 text-emerald-300 px-3 py-2 rounded-lg">{msg}</div>}
      {error && <div className="text-xs bg-rose-500/15 border border-rose-500/40 text-rose-300 px-3 py-2 rounded-lg">{error}</div>}

      {/* Constraint Audit Row */}
      {activeRun && (
        <div className="grid grid-cols-2 md:grid-cols-5 gap-3 text-xs">
          <div className="bg-[#121c31] border border-slate-800 rounded-xl p-3">
            <div className="text-slate-400 text-[11px] uppercase">Solver Status</div>
            <div className="text-lg font-bold text-emerald-400">{meta.solver_status || "OPTIMAL"}</div>
            <div className="text-[11px] text-slate-400">Run #{activeRun.id} • {activeRun.solve_time_ms} ms</div>
          </div>
          <div className="bg-[#121c31] border border-slate-800 rounded-xl p-3">
            <div className="text-slate-400 text-[11px] uppercase">Healthy Buses</div>
            <div className="text-lg font-bold text-sky-300">{meta.available_healthy_buses ?? "-"} / {meta.total_fleet_buses ?? "-"}</div>
            <div className="text-[11px] text-slate-400">Maint: {meta.excluded_maintenance_buses ?? 0} • Brk: {meta.excluded_breakdown_buses ?? 0}</div>
          </div>
          <div className="bg-[#121c31] border border-slate-800 rounded-xl p-3">
            <div className="text-slate-400 text-[11px] uppercase">Drivers &amp; Hours</div>
            <div className="text-lg font-bold text-violet-300">{meta.available_drivers ?? "-"} drivers</div>
            <div className="text-[11px] text-slate-400">{meta.driver_hours_available ?? "-"} hrs available</div>
          </div>
          <div className="bg-[#121c31] border border-slate-800 rounded-xl p-3">
            <div className="text-slate-400 text-[11px] uppercase">Passenger Coverage</div>
            <div className="text-lg font-bold text-emerald-300">{bva ? `${bva.after_coverage_pct}%` : "-"}</div>
            <div className="text-[11px] text-slate-400">Unmet: {activeRun.unmet_demand} pax/day</div>
          </div>
          <div className="bg-[#121c31] border border-slate-800 rounded-xl p-3">
            <div className="text-slate-400 text-[11px] uppercase">Reserve Fleet Saved</div>
            <div className="text-lg font-bold text-amber-300">{reserve.length} buses</div>
            <div className="text-[11px] text-slate-400">Utilization: {activeRun.avg_utilization_pct}%</div>
          </div>
        </div>
      )}

      {/* Before vs After Optimization Comparison */}
      {bva && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 space-y-3">
            <h2 className="font-semibold text-sm">Before vs After Optimization Summary</h2>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5 text-xs">
              {[
                ["Operating Cost", `$${bva.before_total_cost}`, `$${bva.after_total_cost}`],
                ["Avg Wait Time", `${bva.before_avg_wait_min} min`, `${bva.after_avg_wait_min} min`],
                ["Passenger Coverage", `${bva.before_coverage_pct}%`, `${bva.after_coverage_pct}%`],
                ["Vehicle Utilization", `${bva.before_utilization_pct}%`, `${bva.after_utilization_pct}%`],
                ["Buses Deployed", `${bva.before_buses_deployed}`, `${bva.after_buses_deployed}`],
                ["CO2 Emissions", `${bva.before_co2_kg} kg`, `${bva.after_co2_kg} kg`],
              ].map(([lbl, beforeVal, afterVal]) => (
                <div key={String(lbl)} className="bg-[#0a101d] border border-slate-800 rounded-lg p-2.5">
                  <div className="text-[10px] text-slate-400 uppercase">{lbl}</div>
                  <div className="text-[11px] text-slate-400 mt-1">Before: <span className="line-through">{beforeVal}</span></div>
                  <div className="text-sm font-bold text-emerald-400">After: {afterVal}</div>
                </div>
              ))}
            </div>
          </div>

          <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4">
            <h2 className="font-semibold text-sm mb-2">Before vs After Performance Chart</h2>
            <div className="h-48">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={comparisonChartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="metric" stroke="#94a3b8" fontSize={11} />
                  <YAxis stroke="#94a3b8" fontSize={11} />
                  <Tooltip contentStyle={{ backgroundColor: "#0e1526", borderColor: "#1e293b" }} />
                  <Legend />
                  <Bar dataKey="Before" fill="#64748b" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="After" fill="#10b981" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      )}

      {/* Optimized Bus-to-Route Assignments & Period Schedule */}
      {activeRun && (
        <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 overflow-x-auto space-y-3">
          <div className="flex justify-between items-center">
            <h2 className="font-semibold text-sm">Optimized Bus-to-Route Assignments (Run #{activeRun.id})</h2>
            <span className="text-[11px] text-slate-400">
              {reserve.length > 0 ? `Unassigned Reserve: ${reserve.map((b) => b.fleet_number).join(", ")}` : "Full healthy fleet deployed"}
            </span>
          </div>
          <table className="w-full text-xs text-left">
            <thead className="text-slate-400 uppercase border-b border-slate-800">
              <tr>
                <th className="py-2 pr-2">Route</th>
                <th className="py-2 pr-2">Before → After</th>
                <th className="py-2 pr-2">Specific Buses &amp; Drivers Assigned (CP-SAT)</th>
                <th className="py-2 pr-2">Morning Peak</th>
                <th className="py-2 pr-2">Midday Base</th>
                <th className="py-2 pr-2">Evening Peak</th>
                <th className="py-2">Night Off-Peak</th>
              </tr>
            </thead>
            <tbody>
              {activeRun.route_allocations.map((ra) => (
                <tr key={ra.route_id} className="border-b border-slate-800/60 align-top">
                  <td className="py-2.5 pr-2 font-bold" style={{ color: ra.color }}>
                    {ra.route_code} — {ra.route_name.split(":")[0]}
                  </td>
                  <td className="py-2.5 pr-2">
                    <span className="text-slate-400">{ra.before_bus_count ?? "-"}</span> →{" "}
                    <span className="px-2 py-0.5 rounded-full bg-emerald-500/20 text-emerald-300 font-bold">
                      {ra.after_bus_count ?? ra.peak_buses}
                    </span>
                  </td>
                  <td className="py-2.5 pr-2">
                    <div className="flex flex-wrap gap-1">
                      {(ra.assigned_buses || []).length === 0 ? (
                        <span className="text-slate-500">{ra.peak_buses} fleet slots</span>
                      ) : (
                        (ra.assigned_buses || []).map((ab) => (
                          <span
                            key={ab.bus_id}
                            title={`${ab.model} (${ab.fuel_type}, ${ab.capacity} cap)`}
                            className="px-2 py-0.5 rounded bg-[#0a101d] border border-slate-700 text-[11px]"
                          >
                            <b className="text-sky-300">{ab.fleet_number}</b> ({ab.capacity}p
                            {ab.driver_code ? ` • ${ab.driver_code}` : ""})
                          </span>
                        ))
                      )}
                    </div>
                  </td>
                  {ra.periods.map((p) => (
                    <td key={p.period} className="py-2.5 pr-2">
                      <strong>{p.buses_assigned} bus</strong>{" "}
                      <span className="text-slate-400">({p.headway_min}m • {p.utilization_pct}%)</span>
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};

/* 8. DYNAMIC RESCHEDULING – ROLLING HORIZON */
const RESCHED_TRIGGERS = [
  { value: "bus_breakdown", label: "Bus Breakdown" },
  { value: "driver_unavailable", label: "Driver Unavailable" },
  { value: "demand_increase", label: "Passenger Demand Increase" },
  { value: "route_disruption", label: "Route Disruption" },
  { value: "bus_unavailable", label: "Bus Unavailable" },
  { value: "significant_delay", label: "Significant Delay" },
];

export const DynamicReschedulingView: React.FC = () => {
  const { hasRole } = useAuth();
  const [sim, setSim] = useState<SimulationSnapshot | null>(null);
  const [history, setHistory] = useState<any[]>([]);
  const [selectedEvent, setSelectedEvent] = useState<any | null>(null);
  const [routes, setRoutes] = useState<any[]>([]);
  const [buses, setBuses] = useState<any[]>([]);
  const [drivers, setDrivers] = useState<any[]>([]);

  const [triggerType, setTriggerType] = useState("bus_breakdown");
  const [reason, setReason] = useState("Traction inverter warning — rolling-horizon recovery needed");
  const [horizonHour, setHorizonHour] = useState<number>(9);
  const [targetBusId, setTargetBusId] = useState<string>("");
  const [targetDriverId, setTargetDriverId] = useState<string>("");
  const [targetRouteId, setTargetRouteId] = useState<string>("");
  const [surgeFactor, setSurgeFactor] = useState(1.4);
  const [delayMin, setDelayMin] = useState(15);

  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");
  const canRun = hasRole("admin", "dispatcher");

  const load = async () => {
    const [s, h, r, b, d] = await Promise.all([
      apiClient.get<SimulationSnapshot>("/simulation/state"),
      apiClient.get<any[]>("/rescheduling/history"),
      apiClient.get<any[]>("/routes"),
      apiClient.get<any[]>("/buses"),
      apiClient.get<any[]>("/drivers"),
    ]);
    setSim(s.data);
    setHistory(h.data);
    setRoutes(r.data);
    setBuses(b.data);
    setDrivers(d.data);
    setSelectedEvent((prev: any) => (prev ? h.data.find((x) => x.id === prev.id) || h.data[0] || null : h.data[0] || null));
  };
  useEffect(() => {
    load().catch((e) => setError(e.message));
  }, []);

  const triggerReschedule = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setMsg("");
    setError("");
    try {
      const res = await apiClient.post("/rescheduling/trigger", {
        trigger_type: triggerType,
        reason,
        horizon_start_hour: horizonHour,
        affected_bus_id: targetBusId ? Number(targetBusId) : null,
        affected_driver_id: targetDriverId ? Number(targetDriverId) : null,
        affected_route_id: targetRouteId ? Number(targetRouteId) : null,
        demand_surge_factor: surgeFactor,
        delay_minutes: delayMin,
      });
      setSelectedEvent(res.data);
      setMsg(
        `Rolling-Horizon Reschedule #${res.data.id} executed from ${String(res.data.horizon_start_hour).padStart(2, "0")}:00 — preserved ${res.data.preserved_completed_count} completed/past trips, re-optimized ${res.data.reoptimized_trips_count} trips, notified ${res.data.notifications_sent_count} driver/passenger channels.`
      );
      await load();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-bold">Rolling-Horizon Dynamic Rescheduling</h1>
        <p className="text-xs text-slate-400">
          Re-optimizes remaining horizon trips from current schedule baseline without disturbing completed trips, and notifies affected drivers &amp; passengers
        </p>
      </div>
      {msg && <div className="text-xs bg-emerald-500/15 border border-emerald-500/40 text-emerald-300 px-3 py-2 rounded-lg">{msg}</div>}
      {error && <div className="text-xs bg-rose-500/15 border border-rose-500/40 text-rose-300 px-3 py-2 rounded-lg">{error}</div>}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <form onSubmit={triggerReschedule} className="lg:col-span-2 bg-[#121c31] border border-slate-800 rounded-xl p-4 space-y-3 text-xs">
          <div className="flex justify-between items-center">
            <h2 className="font-semibold text-sm text-sky-300">Rolling-Horizon Disruption Trigger</h2>
            <span className="text-[11px] text-slate-400">Sim Clock: {sim?.clock.formatted_time || "-"}</span>
          </div>
          <div className="grid grid-cols-2 md:grid-cols-3 gap-2.5">
            <div>
              <label className="text-[11px] text-slate-400">Disruption Trigger</label>
              <select value={triggerType} onChange={(e) => setTriggerType(e.target.value)} className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2">
                {RESCHED_TRIGGERS.map((rt) => (
                  <option key={rt.value} value={rt.value}>{rt.label}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="text-[11px] text-slate-400">Horizon Start Hour</label>
              <select value={horizonHour} onChange={(e) => setHorizonHour(Number(e.target.value))} className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2">
                {Array.from({ length: 16 }, (_, i) => i + 6).map((h) => (
                  <option key={h} value={h}>{String(h).padStart(2, "0")}:00 onward</option>
                ))}
              </select>
            </div>
            <div>
              <label className="text-[11px] text-slate-400">Affected Route</label>
              <select value={targetRouteId} onChange={(e) => setTargetRouteId(e.target.value)} className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2">
                <option value="">All Corridors</option>
                {routes.map((r) => (
                  <option key={r.id} value={String(r.id)}>{r.code} — {r.name}</option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid grid-cols-2 md:grid-cols-4 gap-2.5">
            <div>
              <label className="text-[11px] text-slate-400">Affected Bus (Opt.)</label>
              <select value={targetBusId} onChange={(e) => setTargetBusId(e.target.value)} className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2">
                <option value="">None / Auto</option>
                {buses.map((b) => (
                  <option key={b.id} value={String(b.id)}>{b.fleet_number} ({b.status})</option>
                ))}
              </select>
            </div>
            <div>
              <label className="text-[11px] text-slate-400">Affected Driver (Opt.)</label>
              <select value={targetDriverId} onChange={(e) => setTargetDriverId(e.target.value)} className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2">
                <option value="">None / Auto</option>
                {drivers.map((d) => (
                  <option key={d.id} value={String(d.id)}>{d.employee_code} • {d.full_name}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="text-[11px] text-slate-400">Demand Surge (x)</label>
              <input type="number" step="0.05" min={1.0} max={2.5} value={surgeFactor} onChange={(e) => setSurgeFactor(Number(e.target.value))} className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
            </div>
            <div>
              <label className="text-[11px] text-slate-400">Delay Impact (min)</label>
              <input type="number" min={2} max={90} value={delayMin} onChange={(e) => setDelayMin(Number(e.target.value))} className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
            </div>
          </div>

          <div>
            <label className="text-[11px] text-slate-400">Reason for Rescheduling</label>
            <input required value={reason} onChange={(e) => setReason(e.target.value)} className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
          </div>

          <button disabled={!canRun || busy} type="submit" className="w-full py-2.5 rounded-lg bg-rose-500 hover:bg-rose-400 disabled:opacity-45 text-white font-bold">
            {busy ? "Computing Rolling-Horizon Timetable..." : "Trigger Rescheduling"}
          </button>
        </form>

        <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 space-y-2 text-xs">
          <h2 className="font-semibold text-sm">Active Network Disruptions ({sim?.incidents.length || 0})</h2>
          {!sim?.incidents.length ? (
            <p className="text-slate-400">No active incidents requiring recovery.</p>
          ) : (
            <div className="space-y-1.5 max-h-56 overflow-y-auto">
              {sim.incidents.map((inc) => (
                <div key={inc.id} className="p-2.5 rounded-lg bg-[#0a101d] border border-slate-800 border-l-4 border-l-rose-400">
                  <strong className="uppercase">{inc.incident_type.replace("_", " ")}</strong> — {inc.description}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Selected Rescheduling Event Detail (Impact, Cost Delta, Old vs New Timetable) */}
      {selectedEvent && (
        <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 space-y-4 text-xs">
          <div className="flex flex-wrap justify-between items-start gap-2">
            <div>
              <h2 className="font-bold text-base text-sky-300">
                Rescheduling Event #{selectedEvent.id} — {selectedEvent.trigger_type.replace("_", " ").toUpperCase()}
              </h2>
              <p className="text-slate-300 mt-0.5">Reason: {selectedEvent.reason}</p>
              <div className="text-[11px] text-slate-400 mt-1 flex flex-wrap gap-3">
                <span>Affected Buses: <b className="text-slate-200">{(selectedEvent.affected_buses || []).join(", ") || "-"}</b></span>
                <span>Affected Routes: <b className="text-slate-200">{(selectedEvent.affected_routes || []).join(", ") || "-"}</b></span>
                <span>Completed/Past Untouched: <b className="text-emerald-300">{selectedEvent.preserved_completed_count} trips</b></span>
              </div>
            </div>
            <span className="px-2.5 py-1 rounded-full bg-emerald-500/15 text-emerald-300 font-semibold">
              {selectedEvent.notifications_sent_count} notifications sent (Drivers &amp; Passengers)
            </span>
          </div>

          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <div className="bg-[#0a101d] border border-slate-800 rounded-xl p-3">
              <div className="text-[11px] text-slate-400">Passenger Impact</div>
              <div className="text-lg font-bold text-sky-300">{selectedEvent.passenger_impact?.affected_passengers ?? "-"} pax</div>
              <div className="text-[10px] text-slate-400">
                Wait: {selectedEvent.passenger_impact?.avg_wait_before_min}m → {selectedEvent.passenger_impact?.avg_wait_after_min}m
              </div>
            </div>
            <div className="bg-[#0a101d] border border-slate-800 rounded-xl p-3">
              <div className="text-[11px] text-slate-400">Passenger Coverage</div>
              <div className="text-lg font-bold text-emerald-400">{selectedEvent.passenger_impact?.coverage_after_pct ?? "-"}%</div>
              <div className="text-[10px] text-slate-400">Before: {selectedEvent.passenger_impact?.coverage_before_pct ?? "-"}%</div>
            </div>
            <div className="bg-[#0a101d] border border-slate-800 rounded-xl p-3">
              <div className="text-[11px] text-slate-400">Estimated Cost Change</div>
              <div className={`text-lg font-bold ${selectedEvent.cost_delta > 0 ? "text-amber-300" : "text-emerald-400"}`}>
                {selectedEvent.cost_delta >= 0 ? "+" : ""}${selectedEvent.cost_delta} ({selectedEvent.cost_change_pct}%)
              </div>
              <div className="text-[10px] text-slate-400">${selectedEvent.cost_before} → ${selectedEvent.cost_after}</div>
            </div>
            <div className="bg-[#0a101d] border border-slate-800 rounded-xl p-3">
              <div className="text-[11px] text-slate-400">Horizon Trips</div>
              <div className="text-lg font-bold text-violet-300">{selectedEvent.reoptimized_trips_count} new</div>
              <div className="text-[10px] text-slate-400">From {String(selectedEvent.horizon_start_hour).padStart(2, "0")}:00 onward</div>
            </div>
          </div>

          {/* Old vs New Timetable Side by Side */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
            <div className="bg-[#0a101d] border border-slate-800 rounded-xl p-3 overflow-x-auto">
              <h3 className="font-semibold text-slate-300 mb-2">Old Future Timetable ({(selectedEvent.old_timetable || []).length} shown)</h3>
              <table className="w-full text-[11px] text-left">
                <thead className="text-slate-400 border-b border-slate-800">
                  <tr><th className="py-1">Route</th><th className="py-1">Bus</th><th className="py-1">Dep → Arr</th><th className="py-1">Pax/Cap</th></tr>
                </thead>
                <tbody>
                  {(selectedEvent.old_timetable || []).slice(0, 12).map((t: any, i: number) => (
                    <tr key={i} className="border-b border-slate-800/50 text-slate-400">
                      <td className="py-1 font-semibold">{t.route_code}</td>
                      <td className="py-1">{t.bus_number}</td>
                      <td className="py-1">{t.departure_time} → {t.arrival_time}</td>
                      <td className="py-1">{t.predicted_demand}/{t.assigned_capacity}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="bg-[#0a101d] border border-emerald-500/30 rounded-xl p-3 overflow-x-auto">
              <h3 className="font-semibold text-emerald-300 mb-2">New Re-Optimized Timetable ({(selectedEvent.new_timetable || []).length} shown)</h3>
              <table className="w-full text-[11px] text-left">
                <thead className="text-slate-400 border-b border-slate-800">
                  <tr><th className="py-1">Route</th><th className="py-1">Bus &amp; Driver</th><th className="py-1">Dep → Arr</th><th className="py-1">Pax/Cap</th></tr>
                </thead>
                <tbody>
                  {(selectedEvent.new_timetable || []).slice(0, 12).map((t: any, i: number) => (
                    <tr key={i} className="border-b border-slate-800/50">
                      <td className="py-1 font-bold text-sky-300">{t.route_code}</td>
                      <td className="py-1">{t.bus_number} • {t.driver_name}</td>
                      <td className="py-1 text-emerald-300">{t.departure_time} → {t.arrival_time}</td>
                      <td className="py-1">{t.predicted_demand}/{t.assigned_capacity}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* Saved Rescheduling History Table */}
      <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 overflow-x-auto">
        <h2 className="font-semibold text-sm mb-2">Saved Rescheduling History (PostgreSQL / SQLite)</h2>
        <table className="w-full text-xs text-left">
          <thead className="text-slate-400 uppercase border-b border-slate-800">
            <tr>
              <th className="py-2">Event</th>
              <th className="py-2">Trigger &amp; Reason</th>
              <th className="py-2">Affected Routes / Buses</th>
              <th className="py-2">Completed Kept</th>
              <th className="py-2">Cost Change</th>
              <th className="py-2">Inspect</th>
            </tr>
          </thead>
          <tbody>
            {history.map((ev) => (
              <tr key={ev.id} className="border-b border-slate-800/60">
                <td className="py-2 font-bold">#{ev.id}</td>
                <td className="py-2">
                  <div className="font-semibold text-amber-300">{ev.trigger_type.replace("_", " ")}</div>
                  <div className="text-[11px] text-slate-400 truncate max-w-[260px]">{ev.reason}</div>
                </td>
                <td className="py-2">
                  <div>{(ev.affected_routes || []).join(", ")}</div>
                  <div className="text-[10px] text-slate-400">{(ev.affected_buses || []).slice(0, 4).join(", ")}</div>
                </td>
                <td className="py-2 text-emerald-300">{ev.preserved_completed_count} kept</td>
                <td className="py-2">{ev.cost_delta >= 0 ? "+" : ""}${ev.cost_delta} ({ev.cost_change_pct}%)</td>
                <td className="py-2">
                  <button
                    onClick={() => setSelectedEvent(ev)}
                    className={`px-2 py-1 rounded border ${selectedEvent?.id === ev.id ? "border-sky-400 text-sky-300" : "border-slate-700 text-slate-300"}`}
                  >
                    Compare
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};

/* 9. CROWD ESTIMATION */
const CROWD_STYLE: Record<string, { bar: string; badge: string; text: string }> = {
  Low: { bar: "bg-emerald-500", badge: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30", text: "text-emerald-400" },
  Moderate: { bar: "bg-amber-400", badge: "bg-amber-500/15 text-amber-300 border-amber-500/30", text: "text-amber-300" },
  High: { bar: "bg-orange-500", badge: "bg-orange-500/15 text-orange-300 border-orange-500/30", text: "text-orange-300" },
  Full: { bar: "bg-rose-600", badge: "bg-rose-600/20 text-rose-200 border-rose-500/40", text: "text-rose-400" },
};

export const CrowdEstimationView: React.FC = () => {
  const [data, setData] = useState<any>(null);
  const [filterLevel, setFilterLevel] = useState<string>("all");
  const [prevOcc, setPrevOcc] = useState(28);
  const [busCap, setBusCap] = useState(70);
  const [predDemand, setPredDemand] = useState(65);
  const [boardEst, setBoardEst] = useState<string>("");
  const [alightEst, setAlightEst] = useState<string>("");
  const [isHub, setIsHub] = useState(false);
  const [calcResult, setCalcResult] = useState<any | null>(null);

  const load = async () => {
    const res = await apiClient.get("/admin/analytics/crowd");
    setData(res.data);
  };
  useEffect(() => {
    load();
  }, []);

  const runEstimate = async (e: React.FormEvent) => {
    e.preventDefault();
    const res = await apiClient.post("/crowd/estimate", {
      previous_occupancy: prevOcc,
      bus_capacity: busCap,
      predicted_demand: predDemand,
      boarding_estimate: boardEst.trim() ? Number(boardEst) : null,
      alighting_estimate: alightEst.trim() ? Number(alightEst) : null,
      is_hub_stop: isHub,
    });
    setCalcResult(res.data);
  };

  if (!data) return <div className="text-sm text-slate-400">Loading crowd occupancy model...</div>;

  const meta = data.model_metadata || {};
  const counts = data.category_counts || { Low: 0, Moderate: 0, High: 0, Full: 0 };
  const buses: any[] = (data.buses || []).filter((b: any) => filterLevel === "all" || b.crowd_status === filterLevel);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap justify-between items-center gap-2">
        <div>
          <h1 className="text-2xl font-bold">Crowd &amp; Passenger Occupancy Estimation</h1>
          <p className="text-xs text-slate-400">
            Formula: {meta.formula || "Occupancy % = (Estimated Current Passengers / Total Bus Capacity) × 100"}
          </p>
        </div>
        <button onClick={load} className="px-3 py-1.5 rounded-lg border border-slate-700 hover:border-sky-400 text-xs">
          Refresh Estimates
        </button>
      </div>

      {/* Estimates vs Sensor Telemetry Clear Attribution */}
      <div className="bg-amber-500/10 border border-amber-500/35 rounded-xl px-4 py-2.5 text-xs text-amber-200 flex flex-wrap justify-between items-center gap-2">
        <div>
          <strong className="text-amber-300">Telemetry Source Notice (Model Estimates vs Hardware Sensors):</strong>{" "}
          {meta.telemetry_disclaimer ||
            "Current occupancy counts are model-estimated from XGBoost demand predictions, boarding/alighting flows, and previous occupancy — NOT live hardware APC passenger counter sensors."}
        </div>
        <span className="px-2.5 py-0.5 rounded-full bg-slate-900 border border-slate-700 text-[11px] text-amber-300 font-semibold">
          {meta.is_sensor_verified ? "Sensor Verified" : "Model Estimate (No Live APC Sensor)"}
        </span>
      </div>

      {/* 4 Crowd Category Summary Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
        {(["Low", "Moderate", "High", "Full"] as const).map((lvl) => {
          const st = CROWD_STYLE[lvl];
          const range = lvl === "Low" ? "< 40%" : lvl === "Moderate" ? "40% – 69%" : lvl === "High" ? "70% – 89%" : ">= 90%";
          return (
            <button
              key={lvl}
              onClick={() => setFilterLevel(filterLevel === lvl ? "all" : lvl)}
              className={`text-left bg-[#121c31] border rounded-xl p-3.5 transition ${
                filterLevel === lvl ? "border-sky-400" : "border-slate-800 hover:border-slate-700"
              }`}
            >
              <div className="flex justify-between items-center">
                <span className="text-[11px] uppercase text-slate-400 font-semibold">{lvl} Crowd ({range})</span>
                <span className={`px-2 py-0.5 rounded-full border text-[10px] font-semibold ${st.badge}`}>{lvl}</span>
              </div>
              <div className={`text-2xl font-bold mt-1 ${st.text}`}>{counts[lvl] ?? 0} buses</div>
            </button>
          );
        })}
      </div>

      {/* Per-Bus Occupancy Progress Bars & Model Inputs Table */}
      <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 overflow-x-auto space-y-3">
        <div className="flex flex-wrap justify-between items-center gap-2">
          <h2 className="font-semibold text-sm">Fleet Occupancy Breakdown ({buses.length} active buses)</h2>
          <div className="flex gap-1 text-[11px]">
            {["all", "Low", "Moderate", "High", "Full"].map((lvl) => (
              <button
                key={lvl}
                onClick={() => setFilterLevel(lvl)}
                className={`px-2.5 py-0.5 rounded border ${
                  filterLevel === lvl ? "bg-sky-500/20 text-sky-300 border-sky-500/40" : "border-slate-800 text-slate-400"
                }`}
              >
                {lvl === "all" ? "All" : lvl}
              </button>
            ))}
          </div>
        </div>
        <table className="w-full text-xs text-left">
          <thead className="text-slate-400 uppercase border-b border-slate-800">
            <tr>
              <th className="py-2 pr-2">Bus &amp; Route</th>
              <th className="py-2 pr-2">Model Inputs (Prev / Alight / Board / Demand)</th>
              <th className="py-2 pr-2">Est. Pax / Cap</th>
              <th className="py-2 pr-2 min-w-[180px]">Occupancy %</th>
              <th className="py-2 pr-2">Crowd Status</th>
              <th className="py-2">Data Source</th>
            </tr>
          </thead>
          <tbody>
            {buses.map((b: any) => {
              const st = CROWD_STYLE[b.crowd_status] || CROWD_STYLE.Low;
              return (
                <tr key={b.bus_id} className="border-b border-slate-800/60">
                  <td className="py-2.5 pr-2">
                    <div className="font-bold text-slate-100">{b.fleet_number}</div>
                    <div className="text-[11px]" style={{ color: b.route_color }}>{b.route_code} • {b.next_stop_name}</div>
                  </td>
                  <td className="py-2.5 pr-2 text-[11px] text-slate-300">
                    Prev: <b>{b.previous_occupancy}</b> • -{b.alighting_estimate} alight • +{b.boarding_estimate} board
                    <div className="text-[10px] text-slate-400">XGBoost Route Demand: {b.predicted_demand} pax/hr</div>
                  </td>
                  <td className="py-2.5 pr-2 font-bold">
                    {b.estimated_current_passengers} / {b.total_bus_capacity}
                  </td>
                  <td className="py-2.5 pr-2">
                    <div className="flex items-center gap-2">
                      <div className="flex-1 h-2.5 bg-slate-900 rounded-full overflow-hidden border border-slate-800">
                        <div className={`h-full ${st.bar}`} style={{ width: `${Math.min(100, b.occupancy_pct)}%` }} />
                      </div>
                      <span className={`font-bold w-11 text-right ${st.text}`}>{b.occupancy_pct}%</span>
                    </div>
                  </td>
                  <td className="py-2.5 pr-2">
                    <span className={`px-2 py-0.5 rounded-full border text-[11px] font-semibold ${st.badge}`}>
                      {b.crowd_status}
                    </span>
                  </td>
                  <td className="py-2.5 text-[11px] text-amber-300/90">
                    Model Estimate
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {/* Interactive Occupancy Estimator + Route BarChart */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <form onSubmit={runEstimate} className="bg-[#121c31] border border-slate-800 rounded-xl p-4 space-y-3 text-xs">
          <h2 className="font-semibold text-sm text-sky-300">Interactive Occupancy Model Estimator</h2>
          <div className="grid grid-cols-3 gap-2">
            <div>
              <label className="text-[11px] text-slate-400">Previous Occupancy</label>
              <input type="number" min={0} max={180} value={prevOcc} onChange={(e) => setPrevOcc(Number(e.target.value))} className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
            </div>
            <div>
              <label className="text-[11px] text-slate-400">Bus Capacity</label>
              <input type="number" min={15} max={180} value={busCap} onChange={(e) => setBusCap(Number(e.target.value))} className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
            </div>
            <div>
              <label className="text-[11px] text-slate-400">Predicted Demand</label>
              <input type="number" min={0} max={500} value={predDemand} onChange={(e) => setPredDemand(Number(e.target.value))} className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
            </div>
          </div>
          <div className="grid grid-cols-3 gap-2 items-end">
            <div>
              <label className="text-[11px] text-slate-400">Boarding Est. (blank=auto)</label>
              <input type="number" min={0} value={boardEst} onChange={(e) => setBoardEst(e.target.value)} placeholder="Auto" className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
            </div>
            <div>
              <label className="text-[11px] text-slate-400">Alighting Est. (blank=auto)</label>
              <input type="number" min={0} value={alightEst} onChange={(e) => setAlightEst(e.target.value)} placeholder="Auto" className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
            </div>
            <label className="flex items-center gap-2 pb-2 cursor-pointer">
              <input type="checkbox" checked={isHub} onChange={(e) => setIsHub(e.target.checked)} />
              <span>Major Hub Stop</span>
            </label>
          </div>
          <button type="submit" className="w-full py-2 rounded-lg bg-sky-500 hover:bg-sky-400 text-white font-semibold">
            Calculate Estimated Occupancy
          </button>
          {calcResult && (
            <div className="bg-[#0a101d] border border-slate-800 rounded-xl p-3 space-y-2">
              <div className="flex justify-between items-center">
                <span>
                  Estimated Passengers: <b>{calcResult.estimated_current_passengers}</b> / {calcResult.total_bus_capacity} (Alight -{calcResult.alighting_estimate}, Board +{calcResult.boarding_estimate})
                </span>
                <span className={`px-2 py-0.5 rounded-full border font-bold ${(CROWD_STYLE[calcResult.crowd_status] || CROWD_STYLE.Low).badge}`}>
                  {calcResult.crowd_status} ({calcResult.occupancy_pct}%)
                </span>
              </div>
              <div className="h-2.5 bg-slate-900 rounded-full overflow-hidden border border-slate-800">
                <div className={`h-full ${(CROWD_STYLE[calcResult.crowd_status] || CROWD_STYLE.Low).bar}`} style={{ width: `${Math.min(100, calcResult.occupancy_pct)}%` }} />
              </div>
              <div className="text-[10px] text-amber-300">{calcResult.source_note}</div>
            </div>
          )}
        </form>

        <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4">
          <h2 className="font-semibold text-sm mb-3">Route Crowd Occupancy (%)</h2>
          <div className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.routes}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="route_code" stroke="#94a3b8" fontSize={11} />
                <YAxis stroke="#94a3b8" fontSize={11} domain={[0, 100]} />
                <Tooltip contentStyle={{ backgroundColor: "#0e1526", borderColor: "#1e293b" }} />
                <Bar dataKey="occupancy_pct" name="Occupancy %" fill="#a78bfa" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Bus Stop Queue Saturation with Progress Bars */}
      <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 overflow-x-auto">
        <h2 className="font-semibold text-sm mb-2">Bus Stop Queue Saturation (Model Estimate)</h2>
        <table className="w-full text-xs text-left">
          <thead className="text-slate-400 uppercase border-b border-slate-800">
            <tr><th className="py-2">Stop</th><th className="py-2">Zone</th><th className="py-2">Waiting / Shelter Cap</th><th className="py-2 min-w-[180px]">Saturation %</th><th className="py-2">Crowd Status</th></tr>
          </thead>
          <tbody>
            {data.stops.map((s: any) => {
              const lvl = s.crowd_status || (s.saturation_pct >= 90 ? "Full" : s.saturation_pct >= 70 ? "High" : s.saturation_pct >= 40 ? "Moderate" : "Low");
              const st = CROWD_STYLE[lvl] || CROWD_STYLE.Low;
              return (
                <tr key={s.id} className="border-b border-slate-800/60">
                  <td className="py-2 font-bold">{s.code} — {s.name}</td>
                  <td className="py-2">{s.zone}</td>
                  <td className="py-2">{s.waiting_passengers} / {s.shelter_capacity}</td>
                  <td className="py-2">
                    <div className="flex items-center gap-2">
                      <div className="flex-1 h-2 bg-slate-900 rounded-full overflow-hidden border border-slate-800">
                        <div className={`h-full ${st.bar}`} style={{ width: `${Math.min(100, s.saturation_pct)}%` }} />
                      </div>
                      <span className={`font-semibold w-11 text-right ${st.text}`}>{s.saturation_pct}%</span>
                    </div>
                  </td>
                  <td className="py-2"><span className={`px-2 py-0.5 rounded-full border text-[10px] ${st.badge}`}>{lvl}</span></td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
};

/* 10. FUEL & COST ANALYTICS */
export const FuelAnalyticsView: React.FC = () => {
  const { hasRole } = useAuth();
  const [data, setData] = useState<any>(null);
  const [buses, setBuses] = useState<any[]>([]);
  const [prices, setPrices] = useState({ Electric: 0.14, Hybrid: 1.25, CNG: 0.95, Diesel: 1.35 });
  const [cpkMode, setCpkMode] = useState<"route" | "bus">("route");
  const [showLogModal, setShowLogModal] = useState(false);
  const [logBusId, setLogBusId] = useState<number>(1);
  const [logDist, setLogDist] = useState<number>(150);
  const [logConsumed, setLogConsumed] = useState<number>(50);
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");
  const canEdit = hasRole("admin", "dispatcher", "analyst");

  const load = async (customPrices?: typeof prices) => {
    const p = customPrices || prices;
    const [fc, b] = await Promise.all([
      apiClient.get("/admin/analytics/fuel-cost", {
        params: {
          electric_price: p.Electric,
          hybrid_price: p.Hybrid,
          cng_price: p.CNG,
          diesel_price: p.Diesel,
        },
      }),
      apiClient.get("/buses"),
    ]);
    setData(fc.data);
    if (fc.data.sample_fuel_prices) {
      setPrices(fc.data.sample_fuel_prices);
    }
    setBuses(b.data);
    if (b.data.length && !logBusId) setLogBusId(b.data[0].id);
  };

  useEffect(() => {
    load().catch((e) => setError(e.message));
  }, []);

  const saveSamplePrices = async (e: React.FormEvent) => {
    e.preventDefault();
    setMsg("");
    setError("");
    try {
      await apiClient.post("/admin/analytics/fuel-prices", prices);
      setMsg("Updated configurable sample fuel prices and recalculated fleet expenditure.");
      await load(prices);
    } catch (err: any) {
      setError(err.message);
    }
  };

  const createFuelEntry = async (e: React.FormEvent) => {
    e.preventDefault();
    setMsg("");
    setError("");
    try {
      const res = await apiClient.post("/fuel-logs", {
        bus_id: logBusId,
        distance_km: logDist,
        energy_consumed: logConsumed,
      });
      setShowLogModal(false);
      setMsg(`Logged ${logConsumed} ${res.data.energy_unit} for ${res.data.fleet_number} (Eff: ${res.data.fuel_efficiency} km/${res.data.energy_unit}, Cost: $${res.data.energy_cost}).`);
      await load(prices);
    } catch (err: any) {
      setError(err.message);
    }
  };

  if (!data) return <div className="text-sm text-slate-400">Loading fuel &amp; cost analytics...</div>;

  const cpkData =
    cpkMode === "route"
      ? (data.by_route || []).map((r: any) => ({ name: r.route_code, cost_per_km: r.cost_per_km, efficiency: r.avg_efficiency }))
      : (data.by_bus || []).map((b: any) => ({ name: b.fleet_number, cost_per_km: b.cost_per_km, efficiency: b.avg_efficiency }));

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap justify-between items-center gap-2">
        <div>
          <h1 className="text-2xl font-bold">Fuel Consumption &amp; Cost Analytics</h1>
          <p className="text-xs text-slate-400">
            Efficiency = Distance / Consumed • Cost = Consumed × Configurable Sample Fuel Price • Total Operating Expenditure Breakdown
          </p>
        </div>
        {canEdit && (
          <button onClick={() => setShowLogModal(true)} className="px-3.5 py-2 rounded-lg bg-sky-500 hover:bg-sky-400 text-white text-xs font-semibold">
            + Log Fuel / Energy Entry
          </button>
        )}
      </div>

      {/* Configurable Sample Fuel Price Disclaimer & Controls */}
      <div className="bg-amber-500/10 border border-amber-500/30 rounded-xl p-3.5 text-xs space-y-2.5">
        <div className="text-amber-200">
          <strong className="text-amber-300">Configurable Sample Fuel Prices (Non-Official):</strong> {data.price_disclaimer}
        </div>
        <form onSubmit={saveSamplePrices} className="grid grid-cols-2 sm:grid-cols-5 gap-2 items-end">
          {(["Electric", "Hybrid", "CNG", "Diesel"] as const).map((ft) => (
            <div key={ft}>
              <label className="text-[11px] text-slate-300">{ft} ({data.price_units?.[ft] || "$/unit"})</label>
              <input
                type="number"
                step="0.01"
                min={0.01}
                disabled={!canEdit}
                value={prices[ft]}
                onChange={(e) => setPrices({ ...prices, [ft]: Number(e.target.value) })}
                className="w-full mt-1 bg-[#0a101d] border border-slate-700 rounded-lg px-2.5 py-1.5"
              />
            </div>
          ))}
          {canEdit && (
            <button type="submit" className="py-1.5 px-3 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 font-bold">
              Apply Sample Prices
            </button>
          )}
        </form>
      </div>

      {msg && <div className="text-xs bg-emerald-500/15 border border-emerald-500/40 text-emerald-300 px-3 py-2 rounded-lg">{msg}</div>}
      {error && <div className="text-xs bg-rose-500/15 border border-rose-500/40 text-rose-300 px-3 py-2 rounded-lg">{error}</div>}

      {/* Top KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-3 text-xs">
        <div className="bg-[#121c31] border border-slate-800 rounded-xl p-3.5">
          <div className="text-slate-400 uppercase text-[10px] font-semibold">Total Fuel Cost</div>
          <div className="text-2xl font-bold text-emerald-400">${data.total_energy_cost.toFixed(2)}</div>
          <div className="text-[11px] text-slate-400">Consumed: {data.total_fuel_consumed} units</div>
        </div>
        <div className="bg-[#121c31] border border-slate-800 rounded-xl p-3.5">
          <div className="text-slate-400 uppercase text-[10px] font-semibold">Total Operating Exp.</div>
          <div className="text-2xl font-bold text-amber-300">${data.total_operating_expenditure.toFixed(2)}</div>
          <div className="text-[11px] text-slate-400">Maint ${data.total_maintenance_cost} + Fixed ${data.total_fixed_fleet_cost}</div>
        </div>
        <div className="bg-[#121c31] border border-slate-800 rounded-xl p-3.5">
          <div className="text-slate-400 uppercase text-[10px] font-semibold">Distance Travelled</div>
          <div className="text-2xl font-bold text-sky-400">{data.total_distance_km.toLocaleString()} km</div>
          <div className="text-[11px] text-slate-400">Across {(data.by_bus || []).length} logged buses</div>
        </div>
        <div className="bg-[#121c31] border border-slate-800 rounded-xl p-3.5">
          <div className="text-slate-400 uppercase text-[10px] font-semibold">Avg Fuel Efficiency</div>
          <div className="text-2xl font-bold text-violet-300">{data.avg_fleet_efficiency} km/u</div>
          <div className="text-[11px] text-slate-400">Distance / Fuel Consumed</div>
        </div>
        <div className="bg-[#121c31] border border-slate-800 rounded-xl p-3.5">
          <div className="text-slate-400 uppercase text-[10px] font-semibold">Avg Cost / km &amp; CO₂</div>
          <div className="text-2xl font-bold text-rose-300">${data.avg_cost_per_km}/km</div>
          <div className="text-[11px] text-slate-400">Total CO₂: {data.total_co2_kg.toFixed(1)} kg</div>
        </div>
      </div>

      {/* 5 Interactive Fuel & Cost Analytics Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4">
          <h2 className="font-semibold text-sm mb-2">1. Fuel Consumption by Bus</h2>
          <div className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.by_bus || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="fleet_number" stroke="#94a3b8" fontSize={10} />
                <YAxis stroke="#94a3b8" fontSize={11} />
                <Tooltip contentStyle={{ backgroundColor: "#0e1526", borderColor: "#1e293b" }} />
                <Legend />
                <Bar dataKey="energy_consumed" name="Consumed (kWh/L/kg)" fill="#38bdf8" radius={[4, 4, 0, 0]} />
                <Bar dataKey="fuel_cost" name="Fuel Cost ($)" fill="#34d399" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4">
          <h2 className="font-semibold text-sm mb-2">2. Fuel Consumption by Route</h2>
          <div className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.by_route || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="route_code" stroke="#94a3b8" fontSize={11} />
                <YAxis stroke="#94a3b8" fontSize={11} />
                <Tooltip contentStyle={{ backgroundColor: "#0e1526", borderColor: "#1e293b" }} />
                <Legend />
                <Bar dataKey="energy_consumed" name="Route Fuel Consumed" fill="#818cf8" radius={[4, 4, 0, 0]} />
                <Bar dataKey="fuel_cost" name="Route Fuel Cost ($)" fill="#10b981" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4">
          <h2 className="font-semibold text-sm mb-2">3. Daily Fuel Expenditure ($)</h2>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={data.daily_expenditure || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="date" stroke="#94a3b8" fontSize={10} />
                <YAxis stroke="#94a3b8" fontSize={11} />
                <Tooltip contentStyle={{ backgroundColor: "#0e1526", borderColor: "#1e293b" }} />
                <Legend />
                <Line type="monotone" dataKey="fuel_cost" name="Daily Fuel Cost ($)" stroke="#34d399" strokeWidth={2.5} dot={{ r: 3 }} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4">
          <h2 className="font-semibold text-sm mb-2">4. Monthly Fuel Expenditure ($)</h2>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.monthly_expenditure || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="month" stroke="#94a3b8" fontSize={11} />
                <YAxis stroke="#94a3b8" fontSize={11} />
                <Tooltip contentStyle={{ backgroundColor: "#0e1526", borderColor: "#1e293b" }} />
                <Legend />
                <Bar dataKey="fuel_cost" name="Monthly Expenditure ($)" fill="#f59e0b" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* 5. Cost Per Kilometre Comparison Chart */}
      <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4">
        <div className="flex flex-wrap justify-between items-center gap-2 mb-2">
          <h2 className="font-semibold text-sm">5. Cost per Kilometre ($/km) Comparison Across Routes &amp; Vehicles</h2>
          <div className="flex gap-1 text-xs">
            <button onClick={() => setCpkMode("route")} className={`px-2.5 py-1 rounded border ${cpkMode === "route" ? "bg-sky-500/20 border-sky-500/40 text-sky-300" : "border-slate-800 text-slate-400"}`}>
              Compare Routes
            </button>
            <button onClick={() => setCpkMode("bus")} className={`px-2.5 py-1 rounded border ${cpkMode === "bus" ? "bg-sky-500/20 border-sky-500/40 text-sky-300" : "border-slate-800 text-slate-400"}`}>
              Compare Vehicles
            </button>
          </div>
        </div>
        <div className="h-56">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={cpkData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis dataKey="name" stroke="#94a3b8" fontSize={11} />
              <YAxis stroke="#94a3b8" fontSize={11} />
              <Tooltip contentStyle={{ backgroundColor: "#0e1526", borderColor: "#1e293b" }} />
              <Legend />
              <Bar dataKey="cost_per_km" name="Cost per km ($)" fill="#fb7185" radius={[4, 4, 0, 0]} />
              <Bar dataKey="efficiency" name="Efficiency (km/unit)" fill="#a78bfa" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Route-Wise & Vehicle-Wise Comparison Tables */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 overflow-x-auto">
          <h2 className="font-semibold text-sm mb-2">Route-Wise Consumption &amp; Cost Comparison</h2>
          <table className="w-full text-xs text-left">
            <thead className="text-slate-400 uppercase border-b border-slate-800">
              <tr><th className="py-2">Route</th><th className="py-2">Buses</th><th className="py-2">Distance</th><th className="py-2">Consumed</th><th className="py-2">Avg Eff.</th><th className="py-2">Cost</th><th className="py-2">$/km</th></tr>
            </thead>
            <tbody>
              {(data.by_route || []).map((r: any) => (
                <tr key={r.route_id} className="border-b border-slate-800/60">
                  <td className="py-2 font-bold" style={{ color: r.color }}>{r.route_code}</td>
                  <td className="py-2">{r.buses_count}</td>
                  <td className="py-2">{r.distance_km} km</td>
                  <td className="py-2">{r.energy_consumed}</td>
                  <td className="py-2 text-violet-300">{r.avg_efficiency} km/u</td>
                  <td className="py-2 text-emerald-300 font-semibold">${r.fuel_cost.toFixed(2)}</td>
                  <td className="py-2">${r.cost_per_km}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 overflow-x-auto max-h-96 overflow-y-auto">
          <h2 className="font-semibold text-sm mb-2">Vehicle-Wise Consumption &amp; Efficiency Comparison</h2>
          <table className="w-full text-xs text-left">
            <thead className="text-slate-400 uppercase border-b border-slate-800">
              <tr><th className="py-2">Bus #</th><th className="py-2">Fuel (Route)</th><th className="py-2">Distance</th><th className="py-2">Consumed</th><th className="py-2">Avg Eff.</th><th className="py-2">Fuel Cost</th><th className="py-2">$/km</th></tr>
            </thead>
            <tbody>
              {(data.by_bus || []).map((b: any) => (
                <tr key={b.bus_id} className="border-b border-slate-800/60">
                  <td className="py-2 font-bold">{b.fleet_number}</td>
                  <td className="py-2">{b.fuel_type} <span className="text-slate-400">({b.route_code})</span></td>
                  <td className="py-2">{b.distance_km} km</td>
                  <td className="py-2">{b.energy_consumed} {b.energy_unit}</td>
                  <td className="py-2 text-violet-300">{b.avg_efficiency} km/{b.energy_unit}</td>
                  <td className="py-2 text-emerald-300 font-semibold">${b.fuel_cost.toFixed(2)}</td>
                  <td className="py-2">${b.cost_per_km}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Add Fuel Log Modal */}
      {showLogModal && (
        <div className="fixed inset-0 z-50 bg-slate-950/75 flex items-center justify-center p-4">
          <form onSubmit={createFuelEntry} className="w-full max-w-md bg-[#121c31] border border-slate-800 rounded-2xl p-5 space-y-3 text-xs">
            <div className="flex justify-between items-center">
              <h3 className="font-bold text-sm">Log Bus Fuel / Energy Entry</h3>
              <button type="button" onClick={() => setShowLogModal(false)}>✕</button>
            </div>
            <div>
              <label className="text-[11px] text-slate-400">Bus Vehicle</label>
              <select value={logBusId} onChange={(e) => setLogBusId(Number(e.target.value))} className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2">
                {buses.map((b) => (
                  <option key={b.id} value={b.id}>{b.fleet_number} ({b.fuel_type} • {b.model})</option>
                ))}
              </select>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="text-[11px] text-slate-400">Distance Travelled (km)</label>
                <input type="number" step="0.1" min={0.5} value={logDist} onChange={(e) => setLogDist(Number(e.target.value))} className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
              </div>
              <div>
                <label className="text-[11px] text-slate-400">Fuel/Energy Consumed</label>
                <input type="number" step="0.1" min={0.1} value={logConsumed} onChange={(e) => setLogConsumed(Number(e.target.value))} className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
              </div>
            </div>
            <button type="submit" className="w-full py-2.5 rounded-lg bg-sky-500 text-white font-semibold">
              Save Fuel Log &amp; Compute Cost
            </button>
          </form>
        </div>
      )}
    </div>
  );
};

/* 11. REPORTS & PERFORMANCE */
export const ReportsView: React.FC = () => {
  const [runs, setRuns] = useState<OptimizationRun[]>([]);
  const [overview, setOverview] = useState<any>(null);
  useEffect(() => {
    Promise.all([apiClient.get<OptimizationRun[]>("/optimize/runs"), apiClient.get("/admin/overview")]).then(([r, o]) => {
      setRuns(r.data);
      setOverview(o.data);
    });
  }, []);

  const downloadFile = async (url: string, filename: string) => {
    const res = await apiClient.get(url, { responseType: "blob" });
    const blobUrl = URL.createObjectURL(new Blob([res.data]));
    const a = document.createElement("a");
    a.href = blobUrl;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(blobUrl);
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap justify-between items-center gap-2">
        <div><h1 className="text-2xl font-bold">Reports and Performance</h1><p className="text-xs text-slate-400">Export operational schedules, quantum vs classical savings benchmarks &amp; fleet KPIs</p></div>
        <div className="flex gap-2 text-xs">
          <button onClick={() => downloadFile("/export/schedules.csv", "qtransit_schedules.csv")} className="px-3.5 py-2 rounded-lg bg-sky-500 text-white font-semibold">Download Schedules CSV</button>
          <button onClick={() => downloadFile("/export/performance-report.json", "qtransit_performance_report.json")} className="px-3.5 py-2 rounded-lg border border-slate-700 hover:border-sky-400 font-semibold">Download JSON Report</button>
        </div>
      </div>
      {overview && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs">
          <div className="bg-[#121c31] border border-slate-800 rounded-xl p-3.5"><div className="text-slate-400">Est. Daily Pax</div><div className="text-xl font-bold text-sky-400">{overview.kpis.estimated_daily_passengers.toLocaleString()}</div></div>
          <div className="bg-[#121c31] border border-slate-800 rounded-xl p-3.5"><div className="text-slate-400">Avg Occupancy</div><div className="text-xl font-bold text-emerald-400">{overview.kpis.average_passenger_occupancy_pct}%</div></div>
          <div className="bg-[#121c31] border border-slate-800 rounded-xl p-3.5"><div className="text-slate-400">Trips Completed</div><div className="text-xl font-bold text-violet-400">{overview.kpis.total_trips_completed}</div></div>
          <div className="bg-[#121c31] border border-slate-800 rounded-xl p-3.5"><div className="text-slate-400">Est. Daily Cost</div><div className="text-xl font-bold text-amber-400">${overview.kpis.estimated_operating_cost.toFixed(0)}</div></div>
        </div>
      )}
      <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 overflow-x-auto">
        <h2 className="font-semibold text-sm mb-2">Optimization Savings Benchmark Report</h2>
        <table className="w-full text-xs text-left">
          <thead className="text-slate-400 uppercase border-b border-slate-800"><tr><th className="py-2">Run</th><th className="py-2">Algorithm</th><th className="py-2">Cost ($)</th><th className="py-2">Cost Savings</th><th className="py-2">Wait Reduction</th><th className="py-2">CO₂ Reduction</th><th className="py-2">Time</th></tr></thead>
          <tbody>
            {runs.map((r) => (
              <tr key={r.id} className="border-b border-slate-800/60">
                <td className="py-2 font-bold">#{r.id}</td><td className="py-2">{r.algorithm}</td><td className="py-2">${r.total_cost.toFixed(0)}</td>
                <td className="py-2 text-emerald-400">{r.comparison_baseline.cost_savings_pct}%</td>
                <td className="py-2 text-sky-400">{r.comparison_baseline.wait_reduction_pct}%</td>
                <td className="py-2 text-amber-300">{r.comparison_baseline.co2_reduction_pct}%</td>
                <td className="py-2">{r.solve_time_ms} ms</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};

/* 12. ALERTS & NOTIFICATIONS */
export const AlertsView: React.FC = () => {
  const { hasRole } = useAuth();
  const [alerts, setAlerts] = useState<any[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [catFilter, setCatFilter] = useState("all");
  const [logs, setLogs] = useState<any[]>([]);
  const canAlert = hasRole("admin", "dispatcher");

  const load = async () => {
    const [a, l] = await Promise.all([
      canAlert ? apiClient.get("/notifications") : Promise.resolve({ data: { items: [], unread_count: 0 } }),
      apiClient.get("/audit-logs?limit=60"),
    ]);
    setAlerts(a.data.items || []);
    setUnreadCount(a.data.unread_count || 0);
    setLogs(l.data);
  };
  useEffect(() => { load(); }, []);

  const categories = Array.from(new Set(alerts.map((a) => a.category || "general")));
  const filteredAlerts = alerts.filter((a) => catFilter === "all" || a.category === catFilter);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-2xl font-bold">Alerts, Notifications &amp; Audit Log</h1>
          <p className="text-xs text-slate-400">
            Backend-event alerts (breakdowns, unavailable drivers, disruptions, overcrowded buses, schedule conflicts, maintenance) &amp; immutable audit trail
          </p>
        </div>
        {unreadCount > 0 && canAlert && (
          <button
            onClick={async () => { await apiClient.post("/notifications/read-all"); await load(); }}
            className="px-3 py-1.5 rounded-lg bg-sky-500/15 border border-sky-500/40 text-sky-300 text-xs font-semibold"
          >
            Mark All Read ({unreadCount} unread)
          </button>
        )}
      </div>

      <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-semibold text-sm">
            Operations Alert Centre ({alerts.length} • <span className="text-rose-400">{unreadCount} unread</span>)
          </h2>
          <div className="flex flex-wrap gap-1.5 text-[11px]">
            <button
              onClick={() => setCatFilter("all")}
              className={`px-2.5 py-0.5 rounded-full border ${catFilter === "all" ? "border-sky-400 text-sky-300 bg-sky-500/10" : "border-slate-700 text-slate-400"}`}
            >
              All
            </button>
            {categories.map((c) => (
              <button
                key={c}
                onClick={() => setCatFilter(c)}
                className={`px-2.5 py-0.5 rounded-full border ${catFilter === c ? "border-sky-400 text-sky-300 bg-sky-500/10" : "border-slate-700 text-slate-400"}`}
              >
                {c.replace(/_/g, " ")}
              </button>
            ))}
          </div>
        </div>
        {!filteredAlerts.length ? <p className="text-xs text-slate-400">No active alerts.</p> : filteredAlerts.map((a) => (
          <div key={a.id} className={`p-3 rounded-lg bg-[#0a101d] border border-slate-800 text-xs flex justify-between items-center gap-2 ${a.is_read ? "opacity-60" : a.severity === "critical" ? "border-l-4 border-l-rose-500" : "border-l-4 border-l-amber-400"}`}>
            <div className="space-y-0.5">
              <span className="inline-block px-1.5 py-0.5 rounded bg-slate-800 text-slate-300 text-[10px] uppercase font-semibold mr-2">
                {(a.category || "alert").replace(/_/g, " ")}
              </span>
              <strong className={a.severity === "critical" ? "text-rose-400" : "text-amber-300"}>{a.title}</strong>
              <div className="text-slate-300 mt-0.5">{a.message}</div>
            </div>
            {!a.is_read && canAlert && (
              <button onClick={async () => { await apiClient.post(`/notifications/${a.id}/read`); await load(); }} className="px-2.5 py-1 rounded border border-slate-700 text-sky-300 shrink-0">
                Mark Read
              </button>
            )}
          </div>
        ))}
      </div>
      <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 overflow-x-auto max-h-96 overflow-y-auto">
        <h2 className="font-semibold text-sm mb-2">System Audit Logs</h2>
        <table className="w-full text-xs text-left">
          <thead className="text-slate-400 uppercase border-b border-slate-800"><tr><th className="py-2">Time</th><th className="py-2">User</th><th className="py-2">Action</th><th className="py-2">Resource</th><th className="py-2">Details</th></tr></thead>
          <tbody>
            {logs.map((l) => (
              <tr key={l.id} className="border-b border-slate-800/60">
                <td className="py-2 text-slate-400">{new Date(l.created_at).toLocaleTimeString()}</td><td className="py-2 font-semibold">{l.username}</td>
                <td className="py-2 text-sky-400">{l.action}</td><td className="py-2">{l.resource}</td><td className="py-2">{l.details}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};

/* 13. SYSTEM SETTINGS (RBAC Users + Runtime Config) */
export const SystemSettingsView: React.FC = () => {
  const [users, setUsers] = useState<User[]>([]);
  const [cfg, setCfg] = useState<any>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [uName, setUName] = useState("");
  const [uEmail, setUEmail] = useState("");
  const [uFull, setUFull] = useState("");
  const [uPass, setUPass] = useState("");
  const [uRole, setURole] = useState("dispatcher");
  const [error, setError] = useState("");

  const load = async () => {
    const [u, s] = await Promise.all([apiClient.get<User[]>("/users"), apiClient.get("/admin/settings")]);
    setUsers(u.data);
    setCfg(s.data);
  };
  useEffect(() => { load().catch((e) => setError(e.message)); }, []);

  return (
    <div className="space-y-4">
      <div className="flex justify-between items-center">
        <div><h1 className="text-2xl font-bold">System Settings &amp; RBAC</h1><p className="text-xs text-slate-400">Role-based access accounts, database dialect, OTP policy &amp; provider status</p></div>
        <button onClick={() => setShowCreate(true)} className="px-3.5 py-2 rounded-lg bg-sky-500 text-white text-xs font-semibold">+ Create User</button>
      </div>
      {error && <div className="text-xs bg-rose-500/15 border border-rose-500/40 text-rose-300 px-3 py-2 rounded-lg">{error}</div>}
      {cfg && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs">
          <div className="bg-[#121c31] border border-slate-800 rounded-xl p-3.5"><div className="text-slate-400">Database Engine</div><div className="font-bold text-sky-400 text-sm uppercase">{cfg.database_dialect}</div></div>
          <div className="bg-[#121c31] border border-slate-800 rounded-xl p-3.5"><div className="text-slate-400">OTP / JWT Policy</div><div className="font-bold text-emerald-400 text-sm">{cfg.otp_expire_minutes}m OTP • {cfg.jwt_algorithm}</div></div>
          <div className="bg-[#121c31] border border-slate-800 rounded-xl p-3.5"><div className="text-slate-400">SMS Provider</div><div className="font-bold text-amber-300 text-sm">{cfg.sms_provider_mode}</div></div>
          <div className="bg-[#121c31] border border-slate-800 rounded-xl p-3.5"><div className="text-slate-400">Identity Provider</div><div className="font-bold text-violet-300 text-sm truncate">{cfg.identity_provider_mode}</div></div>
        </div>
      )}
      <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 overflow-x-auto">
        <h2 className="font-semibold text-sm mb-2">Platform User Accounts</h2>
        <table className="w-full text-xs text-left">
          <thead className="text-slate-400 uppercase border-b border-slate-800"><tr><th className="py-2">Username</th><th className="py-2">Full Name</th><th className="py-2">Email</th><th className="py-2">Role</th><th className="py-2">Active</th></tr></thead>
          <tbody>
            {users.map((u) => (
              <tr key={u.id} className="border-b border-slate-800/60">
                <td className="py-2 font-bold">{u.username}</td><td className="py-2">{u.full_name}</td><td className="py-2 text-slate-400">{u.email}</td>
                <td className="py-2">
                  <select value={u.role} onChange={async (e) => { await apiClient.patch(`/users/${u.id}`, { role: e.target.value, is_active: u.is_active }); await load(); }} className="bg-[#0a101d] border border-slate-800 rounded px-2 py-1">
                    {["admin", "dispatcher", "analyst", "driver", "passenger", "viewer"].map((r) => <option key={r} value={r}>{r}</option>)}
                  </select>
                </td>
                <td className="py-2">
                  <button onClick={async () => { await apiClient.patch(`/users/${u.id}`, { role: u.role, is_active: !u.is_active }); await load(); }} className={`px-2 py-0.5 rounded-full ${u.is_active ? "bg-emerald-500/20 text-emerald-300" : "bg-rose-500/20 text-rose-300"}`}>
                    {u.is_active ? "Active" : "Disabled"}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {showCreate && (
        <div className="fixed inset-0 z-50 bg-slate-950/75 flex items-center justify-center p-4">
          <form onSubmit={async (e) => { e.preventDefault(); try { await apiClient.post("/users", { username: uName, email: uEmail, full_name: uFull, password: uPass, role: uRole }); setShowCreate(false); await load(); } catch (err: any) { setError(err.message); } }} className="w-full max-w-md bg-[#121c31] border border-slate-800 rounded-2xl p-5 space-y-3 text-xs">
            <div className="flex justify-between"><h3 className="font-bold text-sm">Create User</h3><button type="button" onClick={() => setShowCreate(false)}>✕</button></div>
            <input required placeholder="Full Name" value={uFull} onChange={(e) => setUFull(e.target.value)} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
            <input required placeholder="Username" value={uName} onChange={(e) => setUName(e.target.value)} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
            <input required type="email" placeholder="Email" value={uEmail} onChange={(e) => setUEmail(e.target.value)} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
            <input required type="password" minLength={6} placeholder="Password" value={uPass} onChange={(e) => setUPass(e.target.value)} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
            <select value={uRole} onChange={(e) => setURole(e.target.value)} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2">
              {["dispatcher", "analyst", "admin", "viewer"].map((r) => <option key={r} value={r}>{r}</option>)}
            </select>
            <button type="submit" className="w-full py-2 rounded-lg bg-sky-500 text-white font-semibold">Create User</button>
          </form>
        </div>
      )}
    </div>
  );
};
