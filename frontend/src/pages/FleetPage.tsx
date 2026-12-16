import React, { useEffect, useState } from "react";
import apiClient from "../api/client";
import { useAuth } from "../context/AuthContext";
import type { BusVehicle, Driver, FuelLog, MaintenanceRecord, TransitRoute, TransitStop } from "../types";

export const FleetPage: React.FC = () => {
  const { hasRole } = useAuth();
  const [tab, setTab] = useState<"buses" | "drivers" | "routes" | "fuel" | "maintenance">("buses");
  const [buses, setBuses] = useState<BusVehicle[]>([]);
  const [drivers, setDrivers] = useState<Driver[]>([]);
  const [routes, setRoutes] = useState<TransitRoute[]>([]);
  const [stops, setStops] = useState<TransitStop[]>([]);
  const [fuelLogs, setFuelLogs] = useState<FuelLog[]>([]);
  const [maint, setMaint] = useState<MaintenanceRecord[]>([]);
  const [showAddBus, setShowAddBus] = useState(false);
  const [showAddMaint, setShowAddMaint] = useState(false);
  const [error, setError] = useState("");

  // Add Bus state
  const [nbNum, setNbNum] = useState("QT-119");
  const [nbModel, setNbModel] = useState("BYD K9M Pro EV");
  const [nbFuel, setNbFuel] = useState("Electric");
  const [nbCap, setNbCap] = useState(70);

  // Add Maintenance state
  const [nmBusId, setNmBusId] = useState<number>(1);
  const [nmIssue, setNmIssue] = useState("battery_thermal_check");
  const [nmSev, setNmSev] = useState("medium");
  const [nmDesc, setNmDesc] = useState("Routine preventive inspection");
  const [nmCost, setNmCost] = useState(150);

  const canEdit = hasRole("admin", "dispatcher");
  const isAdmin = hasRole("admin");

  const loadAll = async () => {
    const [b, d, r, s, f, m] = await Promise.all([
      apiClient.get<BusVehicle[]>("/buses"),
      apiClient.get<Driver[]>("/drivers"),
      apiClient.get<TransitRoute[]>("/routes"),
      apiClient.get<TransitStop[]>("/stops"),
      apiClient.get<FuelLog[]>("/fuel-logs"),
      apiClient.get<MaintenanceRecord[]>("/maintenance"),
    ]);
    setBuses(b.data);
    setDrivers(d.data);
    setRoutes(r.data);
    setStops(s.data);
    setFuelLogs(f.data);
    setMaint(m.data);
    if (b.data.length) setNmBusId(b.data[0].id);
  };

  useEffect(() => {
    loadAll().catch((e) => setError(e.message));
  }, []);

  const addBus = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiClient.post("/buses", {
        fleet_number: nbNum,
        model: nbModel,
        fuel_type: nbFuel,
        capacity: nbCap,
        cost_per_km: nbFuel === "Electric" ? 0.78 : 1.25,
        co2_g_per_km: nbFuel === "Electric" ? 0 : nbFuel === "Hybrid" ? 410 : 620,
        status: "available",
      });
      setShowAddBus(false);
      await loadAll();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const cycleBusStatus = async (bus: BusVehicle) => {
    const order: BusVehicle["status"][] = ["active", "on_trip", "available", "inactive", "under_maintenance", "breakdown"];
    const idx = order.indexOf(bus.status);
    const next = order[(idx >= 0 ? idx + 1 : 0) % order.length];
    await apiClient.patch(`/buses/${bus.id}`, { status: next });
    await loadAll();
  };

  const addMaintenance = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiClient.post("/maintenance", {
        bus_id: nmBusId,
        issue_type: nmIssue,
        severity: nmSev,
        description: nmDesc,
        cost: nmCost,
      });
      setShowAddMaint(false);
      await loadAll();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const resolveMaint = async (id: number) => {
    await apiClient.patch(`/maintenance/${id}`, { status: "resolved" });
    await loadAll();
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Fleet, Drivers, Fuel &amp; Maintenance</h1>
          <p className="text-xs text-slate-400">
            Manage vehicles, CDL drivers, route headways, energy logs &amp; maintenance tickets
          </p>
        </div>
        <div className="flex gap-2">
          {canEdit && (
            <>
              <button onClick={() => setShowAddBus(true)} className="px-3 py-1.5 rounded-lg bg-sky-500 hover:bg-sky-600 text-white text-xs font-semibold">
                + Add Bus
              </button>
              <button onClick={() => setShowAddMaint(true)} className="px-3 py-1.5 rounded-lg border border-amber-500/40 text-amber-300 text-xs font-semibold">
                + Log Maintenance
              </button>
            </>
          )}
        </div>
      </div>

      {error && <div className="text-xs bg-rose-500/15 border border-rose-500/40 text-rose-300 px-3 py-2 rounded-lg">{error}</div>}

      <div className="flex flex-wrap gap-2 border-b border-slate-800 pb-2 text-xs font-semibold">
        {(
          [
            ["buses", `Buses (${buses.length})`],
            ["drivers", `Drivers (${drivers.length})`],
            ["routes", `Routes (${routes.length}) & Stops (${stops.length})`],
            ["fuel", `Fuel & Energy Logs (${fuelLogs.length})`],
            ["maintenance", `Maintenance (${maint.length})`],
          ] as const
        ).map(([k, lbl]) => (
          <button
            key={k}
            onClick={() => setTab(k)}
            className={`px-3 py-1.5 rounded-lg transition ${
              tab === k ? "bg-sky-500/15 text-sky-400 border border-sky-500/30" : "text-slate-400 hover:text-slate-200"
            }`}
          >
            {lbl}
          </button>
        ))}
      </div>

      <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 overflow-x-auto">
        {tab === "buses" && (
          <table className="w-full text-xs text-left">
            <thead className="text-slate-400 uppercase border-b border-slate-800">
              <tr>
                <th className="py-2 px-2">Fleet #</th>
                <th className="py-2 px-2">Model</th>
                <th className="py-2 px-2">Fuel</th>
                <th className="py-2 px-2">Cap</th>
                <th className="py-2 px-2">Energy %</th>
                <th className="py-2 px-2">Odometer</th>
                <th className="py-2 px-2">Status</th>
                <th className="py-2 px-2">Actions</th>
              </tr>
            </thead>
            <tbody>
              {buses.map((b) => (
                <tr key={b.id} className="border-b border-slate-800/60">
                  <td className="py-2 px-2 font-bold">{b.fleet_number}</td>
                  <td className="py-2 px-2">{b.model}</td>
                  <td className="py-2 px-2">{b.fuel_type}</td>
                  <td className="py-2 px-2">{b.capacity}</td>
                  <td className="py-2 px-2">{b.energy_pct}%</td>
                  <td className="py-2 px-2">{b.odometer_km?.toFixed(0)} km</td>
                  <td className="py-2 px-2">
                    <span className="px-2 py-0.5 rounded-full bg-sky-500/15 text-sky-300">{b.status}</span>
                  </td>
                  <td className="py-2 px-2 flex gap-1.5">
                    <button disabled={!canEdit} onClick={() => cycleBusStatus(b)} className="px-2 py-1 rounded border border-slate-700 hover:border-sky-400 disabled:opacity-40">
                      Cycle Status
                    </button>
                    {isAdmin && (
                      <button
                        onClick={async () => {
                          setError("");
                          try {
                            await apiClient.delete(`/buses/${b.id}`);
                            await loadAll();
                          } catch (err: any) {
                            setError(err.message);
                          }
                        }}
                        className="px-2 py-1 rounded border border-rose-500/40 text-rose-400"
                      >
                        Delete
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}

        {tab === "drivers" && (
          <table className="w-full text-xs text-left">
            <thead className="text-slate-400 uppercase border-b border-slate-800">
              <tr>
                <th className="py-2 px-2">Code</th>
                <th className="py-2 px-2">Name</th>
                <th className="py-2 px-2">License</th>
                <th className="py-2 px-2">Shift</th>
                <th className="py-2 px-2">Hours Today / Max</th>
                <th className="py-2 px-2">Status</th>
                <th className="py-2 px-2">Action</th>
              </tr>
            </thead>
            <tbody>
              {drivers.map((d) => (
                <tr key={d.id} className="border-b border-slate-800/60">
                  <td className="py-2 px-2 font-bold">{d.employee_code}</td>
                  <td className="py-2 px-2">{d.full_name}</td>
                  <td className="py-2 px-2">{d.license_number}</td>
                  <td className="py-2 px-2 capitalize">{d.shift_preference}</td>
                  <td className="py-2 px-2">{d.hours_worked_today}h / {d.max_daily_hours}h</td>
                  <td className="py-2 px-2">{d.status}</td>
                  <td className="py-2 px-2">
                    <button
                      disabled={!canEdit}
                      onClick={async () => {
                        const next = d.status === "off_duty" ? "available" : "off_duty";
                        await apiClient.patch(`/drivers/${d.id}`, { status: next });
                        await loadAll();
                      }}
                      className="px-2 py-1 rounded border border-slate-700 hover:border-sky-400 disabled:opacity-40"
                    >
                      Toggle Duty
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}

        {tab === "routes" && (
          <div className="space-y-4">
            <table className="w-full text-xs text-left">
              <thead className="text-slate-400 uppercase border-b border-slate-800">
                <tr>
                  <th className="py-2 px-2">Code</th>
                  <th className="py-2 px-2">Route Name</th>
                  <th className="py-2 px-2">Dist / Cycle</th>
                  <th className="py-2 px-2">Peak HW</th>
                  <th className="py-2 px-2">Fare</th>
                  <th className="py-2 px-2">Active</th>
                </tr>
              </thead>
              <tbody>
                {routes.map((r) => (
                  <tr key={r.id} className="border-b border-slate-800/60">
                    <td className="py-2 px-2 font-bold" style={{ color: r.color }}>{r.code}</td>
                    <td className="py-2 px-2">{r.name}</td>
                    <td className="py-2 px-2">{r.distance_km} km / {r.base_cycle_min}m</td>
                    <td className="py-2 px-2">{r.peak_headway_min} min</td>
                    <td className="py-2 px-2">${r.fare_amount.toFixed(2)}</td>
                    <td className="py-2 px-2">
                      <button
                        disabled={!canEdit}
                        onClick={async () => {
                          await apiClient.patch(`/routes/${r.id}`, { is_active: !r.is_active });
                          await loadAll();
                        }}
                        className="px-2 py-1 rounded border border-slate-700 disabled:opacity-40"
                      >
                        {r.is_active ? "Active" : "Paused"}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {tab === "fuel" && (
          <table className="w-full text-xs text-left">
            <thead className="text-slate-400 uppercase border-b border-slate-800">
              <tr>
                <th className="py-2 px-2">Bus</th>
                <th className="py-2 px-2">Fuel Type</th>
                <th className="py-2 px-2">Distance</th>
                <th className="py-2 px-2">Energy Consumed</th>
                <th className="py-2 px-2">Cost</th>
                <th className="py-2 px-2">CO₂ (kg)</th>
              </tr>
            </thead>
            <tbody>
              {fuelLogs.map((f) => (
                <tr key={f.id} className="border-b border-slate-800/60">
                  <td className="py-2 px-2 font-bold">{f.fleet_number}</td>
                  <td className="py-2 px-2">{f.fuel_type}</td>
                  <td className="py-2 px-2">{f.distance_km} km</td>
                  <td className="py-2 px-2">{f.energy_consumed} {f.energy_unit}</td>
                  <td className="py-2 px-2">${f.energy_cost.toFixed(2)}</td>
                  <td className="py-2 px-2">{f.co2_kg.toFixed(2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}

        {tab === "maintenance" && (
          <table className="w-full text-xs text-left">
            <thead className="text-slate-400 uppercase border-b border-slate-800">
              <tr>
                <th className="py-2 px-2">Bus</th>
                <th className="py-2 px-2">Issue</th>
                <th className="py-2 px-2">Severity</th>
                <th className="py-2 px-2">Description</th>
                <th className="py-2 px-2">Cost</th>
                <th className="py-2 px-2">Status</th>
                <th className="py-2 px-2">Action</th>
              </tr>
            </thead>
            <tbody>
              {maint.map((m) => (
                <tr key={m.id} className="border-b border-slate-800/60">
                  <td className="py-2 px-2 font-bold">{m.fleet_number}</td>
                  <td className="py-2 px-2">{m.issue_type}</td>
                  <td className="py-2 px-2">{m.severity}</td>
                  <td className="py-2 px-2">{m.description}</td>
                  <td className="py-2 px-2">${m.cost.toFixed(0)}</td>
                  <td className="py-2 px-2">{m.status}</td>
                  <td className="py-2 px-2">
                    {m.status !== "resolved" && (
                      <button disabled={!canEdit} onClick={() => resolveMaint(m.id)} className="px-2 py-1 rounded border border-emerald-500/40 text-emerald-400 disabled:opacity-40">
                        Resolve
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {showAddBus && (
        <div className="fixed inset-0 z-50 bg-slate-950/75 flex items-center justify-center p-4">
          <form onSubmit={addBus} className="w-full max-w-md bg-[#121c31] border border-slate-800 rounded-2xl p-5 space-y-3 text-xs">
            <div className="flex justify-between"><h3 className="font-bold text-sm">Add Bus Vehicle</h3><button type="button" onClick={() => setShowAddBus(false)}>✕</button></div>
            <input value={nbNum} onChange={(e) => setNbNum(e.target.value)} required placeholder="Fleet #" className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
            <input value={nbModel} onChange={(e) => setNbModel(e.target.value)} required placeholder="Model" className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
            <div className="grid grid-cols-2 gap-2">
              <select value={nbFuel} onChange={(e) => setNbFuel(e.target.value)} className="bg-[#0a101d] border border-slate-800 rounded-lg p-2">
                <option value="Electric">Electric</option>
                <option value="Hybrid">Hybrid</option>
                <option value="CNG">CNG</option>
                <option value="Diesel">Diesel</option>
              </select>
              <input type="number" value={nbCap} onChange={(e) => setNbCap(Number(e.target.value))} className="bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
            </div>
            <button type="submit" className="w-full py-2 rounded-lg bg-sky-500 text-white font-semibold">Create Bus</button>
          </form>
        </div>
      )}

      {showAddMaint && (
        <div className="fixed inset-0 z-50 bg-slate-950/75 flex items-center justify-center p-4">
          <form onSubmit={addMaintenance} className="w-full max-w-md bg-[#121c31] border border-slate-800 rounded-2xl p-5 space-y-3 text-xs">
            <div className="flex justify-between"><h3 className="font-bold text-sm">Log Maintenance Ticket</h3><button type="button" onClick={() => setShowAddMaint(false)}>✕</button></div>
            <select value={nmBusId} onChange={(e) => setNmBusId(Number(e.target.value))} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2">
              {buses.map((b) => <option key={b.id} value={b.id}>{b.fleet_number}</option>)}
            </select>
            <input value={nmIssue} onChange={(e) => setNmIssue(e.target.value)} required className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
            <div className="grid grid-cols-2 gap-2">
              <select value={nmSev} onChange={(e) => setNmSev(e.target.value)} className="bg-[#0a101d] border border-slate-800 rounded-lg p-2">
                <option value="low">Low</option><option value="medium">Medium</option><option value="high">High</option>
              </select>
              <input type="number" value={nmCost} onChange={(e) => setNmCost(Number(e.target.value))} className="bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
            </div>
            <input value={nmDesc} onChange={(e) => setNmDesc(e.target.value)} required className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
            <button type="submit" className="w-full py-2 rounded-lg bg-amber-500 text-slate-950 font-bold">Submit Ticket</button>
          </form>
        </div>
      )}
    </div>
  );
};
