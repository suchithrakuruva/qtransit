import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import apiClient from "../../api/client";
import { TransitMap } from "../../components/TransitMap";
import type { SimulationSnapshot } from "../../types";

export const AdminOverviewPage: React.FC = () => {
  const navigate = useNavigate();
  const [overview, setOverview] = useState<any>(null);
  const [sim, setSim] = useState<SimulationSnapshot | null>(null);
  const [fuel, setFuel] = useState<any>(null);
  const [crowd, setCrowd] = useState<any>(null);
  const [error, setError] = useState("");

  const loadAll = async () => {
    try {
      const [ov, s, fl, cr] = await Promise.all([
        apiClient.get("/admin/overview"),
        apiClient.get<SimulationSnapshot>("/simulation/state"),
        apiClient.get("/admin/analytics/fuel-cost"),
        apiClient.get("/admin/analytics/crowd"),
      ]);
      setOverview(ov.data);
      setSim(s.data);
      setFuel(fl.data);
      setCrowd(cr.data);
    } catch (err: any) {
      setError(err.message);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  if (!overview || !sim) {
    return <div className="text-sm text-slate-400">Loading live network overview...</div>;
  }

  const k = overview.kpis;
  const cards = [
    ["Total Buses", k.total_buses, `${k.active_buses} active • ${k.inactive_buses} inactive`, "text-sky-400"],
    ["Active Buses", k.active_buses, `Delayed: ${k.delayed_buses} buses`, "text-emerald-400"],
    ["Inactive Buses", k.inactive_buses, "Idle or charging at depot", "text-slate-300"],
    ["Under Maintenance", k.buses_under_maintenance, "Offline for service", k.buses_under_maintenance > 0 ? "text-rose-400" : "text-emerald-400"],
    ["Total Routes", k.total_routes, `${k.active_routes} active routes`, "text-sky-400"],
    ["Active Routes", k.active_routes, `${k.total_bus_stops} bus stops total`, "text-emerald-400"],
    ["Total Bus Stops", k.total_bus_stops, "Hubs, major & standard", "text-violet-400"],
    ["Registered Drivers", k.registered_drivers, `${k.pending_driver_registrations} pending approval`, "text-amber-400"],
    ["Pending Approvals", k.pending_driver_registrations, "Driver registrations awaiting review", k.pending_driver_registrations > 0 ? "text-amber-400" : "text-emerald-400"],
    ["Est. Daily Passengers", k.estimated_daily_passengers.toLocaleString(), "XGBoost ML 24h forecast", "text-sky-400"],
    ["Avg Occupancy", `${k.average_passenger_occupancy_pct}%`, "Live fleet load / capacity", "text-violet-400"],
    ["Trips Completed", k.total_trips_completed, "Recorded completed trips", "text-emerald-400"],
    ["Delayed Buses", k.delayed_buses, `${k.active_incidents_count} active incidents`, k.delayed_buses > 0 ? "text-rose-400" : "text-emerald-400"],
    ["Fuel Consumption", `${k.total_fuel_kwh} kWh / ${k.total_fuel_liters} L`, `Energy cost: $${k.total_fuel_cost}`, "text-amber-300"],
    ["Est. Operating Cost", `$${k.estimated_operating_cost.toFixed(0)}`, `Active Run #${overview.active_optimization_run_id || "-"}`, "text-sky-300"],
  ];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Transport Control Center Overview</h1>
          <p className="text-xs text-slate-400">
            Live KPIs computed directly from PostgreSQL/SQLite, XGBoost ML, OR-Tools/Qiskit Run #{overview.active_optimization_run_id || "-"}, and simulation telemetry
          </p>
        </div>
        <div className="flex gap-2 text-xs">
          {k.pending_driver_registrations > 0 && (
            <button onClick={() => navigate("/drivers-mgmt")} className="px-3 py-1.5 rounded-lg bg-amber-500 text-slate-950 font-bold">
              Review {k.pending_driver_registrations} Pending Driver(s)
            </button>
          )}
          <button onClick={loadAll} className="px-3 py-1.5 rounded-lg border border-slate-700 hover:border-sky-400">
            ↻ Refresh Overview
          </button>
        </div>
      </div>

      {error && <div className="text-xs bg-rose-500/15 border border-rose-500/40 text-rose-300 px-3 py-2 rounded-lg">{error}</div>}

      {/* All 15 Live Overview Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
        {cards.map(([label, val, sub, cls]) => (
          <div key={String(label)} className="bg-[#121c31] border border-slate-800 rounded-xl p-3.5">
            <div className="text-[11px] uppercase tracking-wider text-slate-400 font-semibold">{label}</div>
            <div className={`text-xl font-bold mt-1 ${cls}`}>{val}</div>
            <div className="text-[11px] text-slate-400 mt-0.5">{sub}</div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 bg-[#121c31] border border-slate-800 rounded-xl p-4 space-y-2.5">
          <div className="flex items-center justify-between">
            <h2 className="font-semibold text-sm">Live Network Map (OpenStreetMap)</h2>
            <button onClick={() => navigate("/live-monitoring")} className="text-xs text-sky-400 underline">
              Open Full Simulation Controls →
            </button>
          </div>
          <TransitMap stops={sim.stops} routes={sim.routes} buses={sim.buses} incidents={sim.incidents} routeFilter="all" />
        </div>

        <div className="space-y-4">
          <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4">
            <h2 className="font-semibold text-sm mb-2">Route Crowd Occupancy (%)</h2>
            <div className="h-48">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={crowd?.routes || []}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="route_code" stroke="#94a3b8" fontSize={11} />
                  <YAxis stroke="#94a3b8" fontSize={11} domain={[0, 100]} />
                  <Tooltip contentStyle={{ backgroundColor: "#0e1526", borderColor: "#1e293b" }} />
                  <Bar dataKey="occupancy_pct" name="Occupancy %" fill="#38bdf8" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4">
            <h2 className="font-semibold text-sm mb-2">Energy Cost by Fuel Type ($)</h2>
            <div className="h-44">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={fuel?.by_fuel_type || []}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="fuel_type" stroke="#94a3b8" fontSize={11} />
                  <YAxis stroke="#94a3b8" fontSize={11} />
                  <Tooltip contentStyle={{ backgroundColor: "#0e1526", borderColor: "#1e293b" }} />
                  <Bar dataKey="energy_cost" name="Cost ($)" fill="#34d399" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
