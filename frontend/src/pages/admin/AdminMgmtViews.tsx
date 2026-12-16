import React, { useEffect, useState } from "react";
import apiClient from "../../api/client";
import { TransitMap } from "../../components/TransitMap";
import { useAuth } from "../../context/AuthContext";
import type { BusStatus, BusVehicle, MaintenanceRecord, SimulationIncident, TransitRoute, TransitStop } from "../../types";

const BUS_STATUS_META: { value: BusStatus; label: string; badge: string }[] = [
  { value: "active", label: "Active", badge: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30" },
  { value: "on_trip", label: "On Trip", badge: "bg-sky-500/15 text-sky-300 border-sky-500/30" },
  { value: "available", label: "Available", badge: "bg-teal-500/15 text-teal-300 border-teal-500/30" },
  { value: "inactive", label: "Inactive", badge: "bg-slate-700/60 text-slate-300 border-slate-600" },
  { value: "under_maintenance", label: "Under Maintenance", badge: "bg-amber-500/15 text-amber-300 border-amber-500/30" },
  { value: "breakdown", label: "Breakdown", badge: "bg-rose-500/15 text-rose-300 border-rose-500/30" },
];

const statusLabel = (s: string) => BUS_STATUS_META.find((m) => m.value === s)?.label || s;
const statusBadge = (s: string) => BUS_STATUS_META.find((m) => m.value === s)?.badge || "bg-slate-800 text-slate-300 border-slate-700";

/* 1. BUS MANAGEMENT (All 9 Actions + 6 Statuses) */
export const BusManagementView: React.FC = () => {
  const { hasRole } = useAuth();
  const [buses, setBuses] = useState<BusVehicle[]>([]);
  const [routes, setRoutes] = useState<TransitRoute[]>([]);
  const [drivers, setDrivers] = useState<any[]>([]);
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [searchQ, setSearchQ] = useState("");
  const [feedback, setFeedback] = useState("");
  const [error, setError] = useState("");

  // Add / Edit Bus modal state
  const [showBusForm, setShowBusForm] = useState<"add" | "edit" | null>(null);
  const [editingBusId, setEditingBusId] = useState<number | null>(null);
  const [num, setNum] = useState("QT-119");
  const [model, setModel] = useState("BYD K9M Pro EV");
  const [fuel, setFuel] = useState("Electric");
  const [cap, setCap] = useState(70);
  const [energyPct, setEnergyPct] = useState(95);
  const [costPerKm, setCostPerKm] = useState(0.78);
  const [fixedCost, setFixedCost] = useState(130);
  const [busStatus, setBusStatus] = useState<BusStatus>("available");
  const [routeId, setRouteId] = useState<string>("");
  const [driverId, setDriverId] = useState<string>("");

  // Maintenance modal state
  const [maintBus, setMaintBus] = useState<BusVehicle | null>(null);
  const [maintIssue, setMaintIssue] = useState("scheduled_preventive_service");
  const [maintSeverity, setMaintSeverity] = useState<"low" | "medium" | "high">("medium");
  const [maintCost, setMaintCost] = useState(250);
  const [maintDesc, setMaintDesc] = useState("Brake pad, battery thermal & diagnostic inspection");

  // Performance & History modal state
  const [perfData, setPerfData] = useState<any | null>(null);
  const [histData, setHistData] = useState<any | null>(null);

  const canEdit = hasRole("admin", "dispatcher");
  const isAdmin = hasRole("admin");

  const load = async () => {
    const [b, r, d] = await Promise.all([
      apiClient.get<BusVehicle[]>("/buses"),
      apiClient.get<TransitRoute[]>("/routes"),
      apiClient.get<any[]>(isAdmin ? "/admin/drivers" : "/drivers"),
    ]);
    setBuses(b.data);
    setRoutes(r.data);
    setDrivers(d.data.filter((drv) => !drv.approval_status || drv.approval_status === "approved"));
  };
  useEffect(() => { load().catch((e) => setError(e.message)); }, []);

  const routeMap = new Map(routes.map((r) => [r.id, r]));

  const openAddModal = () => {
    setEditingBusId(null);
    setNum(`QT-${119 + buses.length}`);
    setModel("BYD K9M Pro EV");
    setFuel("Electric");
    setCap(70);
    setEnergyPct(95);
    setCostPerKm(0.78);
    setFixedCost(130);
    setBusStatus("available");
    setRouteId("");
    setDriverId("");
    setShowBusForm("add");
  };

  const openEditModal = (b: BusVehicle) => {
    setEditingBusId(b.id);
    setNum(b.fleet_number);
    setModel(b.model);
    setFuel(b.fuel_type);
    setCap(b.capacity);
    setEnergyPct(b.energy_pct);
    setCostPerKm(b.cost_per_km ?? 1.1);
    setFixedCost(b.fixed_daily_cost ?? 110);
    setBusStatus(b.status);
    setRouteId(b.assigned_route_id ? String(b.assigned_route_id) : "");
    setDriverId(b.assigned_driver_id ? String(b.assigned_driver_id) : "");
    setShowBusForm("edit");
  };

  const saveBusForm = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setFeedback("");
    const co2 = fuel === "Electric" ? 0 : fuel === "Hybrid" ? 410 : fuel === "CNG" ? 620 : 920;
    try {
      if (showBusForm === "add") {
        await apiClient.post("/buses", {
          fleet_number: num,
          model,
          fuel_type: fuel,
          capacity: cap,
          energy_pct: energyPct,
          cost_per_km: costPerKm,
          fixed_daily_cost: fixedCost,
          co2_g_per_km: co2,
          status: busStatus,
          assigned_route_id: routeId ? Number(routeId) : null,
          assigned_driver_id: driverId ? Number(driverId) : null,
        });
        setFeedback(`Added bus ${num} cleanly.`);
      } else if (showBusForm === "edit" && editingBusId !== null) {
        await apiClient.patch(`/buses/${editingBusId}`, {
          fleet_number: num,
          model,
          fuel_type: fuel,
          capacity: cap,
          energy_pct: energyPct,
          cost_per_km: costPerKm,
          fixed_daily_cost: fixedCost,
          co2_g_per_km: co2,
          status: busStatus,
          assigned_route_id: routeId ? Number(routeId) : null,
          assigned_driver_id: driverId ? Number(driverId) : null,
        });
        setFeedback(`Updated bus ${num}.`);
      }
      setShowBusForm(null);
      await load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const handleAssignRoute = async (busId: number, nextRoute: string) => {
    setError("");
    setFeedback("");
    try {
      await apiClient.post(`/buses/${busId}/assign-route`, {
        route_id: nextRoute ? Number(nextRoute) : null,
      });
      setFeedback("Updated route assignment.");
      await load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const handleAssignDriver = async (busId: number, nextDriver: string) => {
    setError("");
    setFeedback("");
    try {
      await apiClient.post(`/buses/${busId}/assign-driver`, {
        driver_id: nextDriver ? Number(nextDriver) : null,
      });
      setFeedback("Updated driver assignment.");
      await load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const handleStatusChange = async (busId: number, nextStatus: string) => {
    setError("");
    setFeedback("");
    try {
      await apiClient.patch(`/buses/${busId}`, { status: nextStatus });
      setFeedback(`Updated bus availability to ${statusLabel(nextStatus)}.`);
      await load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const handleMarkMaintenance = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!maintBus) return;
    setError("");
    setFeedback("");
    try {
      await apiClient.post(`/buses/${maintBus.id}/maintenance`, {
        issue_type: maintIssue,
        severity: maintSeverity,
        description: maintDesc,
        cost: maintCost,
      });
      setFeedback(`Marked ${maintBus.fleet_number} Under Maintenance and created service ticket.`);
      setMaintBus(null);
      await load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const handleDeleteBus = async (b: BusVehicle) => {
    setError("");
    setFeedback("");
    if (!window.confirm(`Delete bus ${b.fleet_number}? Active or on-trip buses are protected and blocked.`)) return;
    try {
      await apiClient.delete(`/buses/${b.id}`);
      setFeedback(`Removed bus ${b.fleet_number}.`);
      await load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const openPerformance = async (busId: number) => {
    setError("");
    try {
      const res = await apiClient.get(`/buses/${busId}/performance`);
      setPerfData(res.data);
    } catch (err: any) {
      setError(err.message);
    }
  };

  const openHistory = async (busId: number) => {
    setError("");
    try {
      const res = await apiClient.get(`/buses/${busId}/history`);
      setHistData(res.data);
    } catch (err: any) {
      setError(err.message);
    }
  };

  const filtered = buses.filter((b) => {
    if (statusFilter !== "all" && b.status !== statusFilter) return false;
    if (searchQ.trim()) {
      const q = searchQ.toLowerCase();
      return (
        b.fleet_number.toLowerCase().includes(q) ||
        b.model.toLowerCase().includes(q) ||
        (b.assigned_driver_name || "").toLowerCase().includes(q)
      );
    }
    return true;
  });

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap justify-between items-center gap-3">
        <div>
          <h1 className="text-2xl font-bold">Bus Management</h1>
          <p className="text-xs text-slate-400">
            Add, edit &amp; retire buses, assign drivers/routes, update 6-state availability, log maintenance, and inspect performance &amp; history
          </p>
        </div>
        {canEdit && (
          <button onClick={openAddModal} className="px-3.5 py-2 rounded-lg bg-sky-500 hover:bg-sky-400 text-white text-xs font-semibold">
            + Add Bus
          </button>
        )}
      </div>

      {/* Status Filter Pills + Search */}
      <div className="flex flex-wrap items-center justify-between gap-2 bg-[#121c31] border border-slate-800 rounded-xl p-3">
        <div className="flex flex-wrap gap-1.5 text-[11px]">
          <button
            onClick={() => setStatusFilter("all")}
            className={`px-2.5 py-1 rounded-lg border ${statusFilter === "all" ? "bg-sky-500/20 text-sky-300 border-sky-500/40 font-semibold" : "border-slate-800 text-slate-400"}`}
          >
            All ({buses.length})
          </button>
          {BUS_STATUS_META.map((st) => {
            const cnt = buses.filter((b) => b.status === st.value).length;
            return (
              <button
                key={st.value}
                onClick={() => setStatusFilter(st.value)}
                className={`px-2.5 py-1 rounded-lg border ${statusFilter === st.value ? st.badge + " font-semibold" : "border-slate-800 text-slate-400"}`}
              >
                {st.label} ({cnt})
              </button>
            );
          })}
        </div>
        <input
          value={searchQ}
          onChange={(e) => setSearchQ(e.target.value)}
          placeholder="Search fleet #, model, driver..."
          className="bg-[#0a101d] border border-slate-800 rounded-lg px-3 py-1.5 text-xs w-56"
        />
      </div>

      {feedback && <div className="text-xs bg-emerald-500/15 border border-emerald-500/40 text-emerald-300 px-3 py-2 rounded-lg">{feedback}</div>}
      {error && <div className="text-xs bg-rose-500/15 border border-rose-500/40 text-rose-300 px-3 py-2 rounded-lg">{error}</div>}

      <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 overflow-x-auto">
        <table className="w-full text-xs text-left">
          <thead className="text-slate-400 uppercase border-b border-slate-800">
            <tr>
              <th className="py-2 pr-2">Fleet #</th>
              <th className="py-2 pr-2">Model &amp; Fuel</th>
              <th className="py-2 pr-2">Cap / Load</th>
              <th className="py-2 pr-2">Energy %</th>
              <th className="py-2 pr-2">Assigned Route</th>
              <th className="py-2 pr-2">Assigned Driver</th>
              <th className="py-2 pr-2">Availability Status</th>
              <th className="py-2">Actions</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((b) => {
              const r = b.assigned_route_id ? routeMap.get(b.assigned_route_id) : undefined;
              return (
                <tr key={b.id} className="border-b border-slate-800/60">
                  <td className="py-2.5 pr-2 font-bold text-slate-100">{b.fleet_number}</td>
                  <td className="py-2.5 pr-2">
                    <div>{b.model}</div>
                    <div className="text-[11px] text-slate-400">{b.fuel_type} • {(b.odometer_km || 0).toFixed(0)} km</div>
                  </td>
                  <td className="py-2.5 pr-2">
                    {b.current_load}/{b.capacity}
                  </td>
                  <td className="py-2.5 pr-2">{b.energy_pct}%</td>
                  <td className="py-2.5 pr-2">
                    <select
                      disabled={!canEdit}
                      value={b.assigned_route_id ? String(b.assigned_route_id) : ""}
                      onChange={(e) => handleAssignRoute(b.id, e.target.value)}
                      className="bg-[#0a101d] border border-slate-800 rounded px-2 py-1"
                    >
                      <option value="">Depot (Unassigned)</option>
                      {routes.map((rt) => (
                        <option key={rt.id} value={String(rt.id)}>
                          {rt.code}
                        </option>
                      ))}
                    </select>
                    {r && <div className="text-[10px] text-slate-400 mt-0.5 truncate max-w-[120px]">{r.name}</div>}
                  </td>
                  <td className="py-2.5 pr-2">
                    <select
                      disabled={!canEdit}
                      value={b.assigned_driver_id ? String(b.assigned_driver_id) : ""}
                      onChange={(e) => handleAssignDriver(b.id, e.target.value)}
                      className="bg-[#0a101d] border border-slate-800 rounded px-2 py-1 max-w-[155px]"
                    >
                      <option value="">Unassigned</option>
                      {drivers.map((d) => (
                        <option key={d.id} value={String(d.id)}>
                          {d.employee_code} • {d.full_name}
                        </option>
                      ))}
                    </select>
                  </td>
                  <td className="py-2.5 pr-2">
                    <select
                      disabled={!canEdit}
                      value={b.status}
                      onChange={(e) => handleStatusChange(b.id, e.target.value)}
                      className={`border rounded px-2 py-1 text-[11px] font-medium ${statusBadge(b.status)}`}
                    >
                      {BUS_STATUS_META.map((st) => (
                        <option key={st.value} value={st.value} className="bg-[#0a101d] text-slate-100">
                          {st.label}
                        </option>
                      ))}
                    </select>
                  </td>
                  <td className="py-2.5 flex flex-wrap gap-1">
                    {canEdit && (
                      <button onClick={() => openEditModal(b)} className="px-2 py-1 rounded border border-slate-700 hover:border-sky-400 text-sky-300">
                        Edit
                      </button>
                    )}
                    {canEdit && (
                      <button
                        onClick={() => setMaintBus(b)}
                        className="px-2 py-1 rounded border border-amber-500/40 text-amber-300"
                      >
                        Maint
                      </button>
                    )}
                    <button onClick={() => openPerformance(b.id)} className="px-2 py-1 rounded border border-violet-500/40 text-violet-300">
                      Perf
                    </button>
                    <button onClick={() => openHistory(b.id)} className="px-2 py-1 rounded border border-teal-500/40 text-teal-300">
                      History
                    </button>
                    {isAdmin && (
                      <button onClick={() => handleDeleteBus(b)} className="px-2 py-1 rounded border border-rose-500/40 text-rose-400">
                        Delete
                      </button>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {/* Add / Edit Bus Modal */}
      {showBusForm && (
        <div className="fixed inset-0 z-50 bg-slate-950/75 flex items-center justify-center p-4">
          <form onSubmit={saveBusForm} className="w-full max-w-lg bg-[#121c31] border border-slate-800 rounded-2xl p-5 space-y-3 text-xs">
            <div className="flex justify-between items-center">
              <h3 className="font-bold text-sm">{showBusForm === "add" ? "Add New Bus" : `Edit Bus ${num}`}</h3>
              <button type="button" onClick={() => setShowBusForm(null)}>✕</button>
            </div>
            <div className="grid grid-cols-2 gap-2.5">
              <div>
                <label className="text-[11px] text-slate-400">Fleet Number</label>
                <input value={num} onChange={(e) => setNum(e.target.value)} required className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
              </div>
              <div>
                <label className="text-[11px] text-slate-400">Vehicle Model</label>
                <input value={model} onChange={(e) => setModel(e.target.value)} required className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
              </div>
            </div>
            <div className="grid grid-cols-3 gap-2.5">
              <div>
                <label className="text-[11px] text-slate-400">Fuel Type</label>
                <select value={fuel} onChange={(e) => setFuel(e.target.value)} className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2">
                  {["Electric", "Hybrid", "CNG", "Diesel"].map((f) => <option key={f} value={f}>{f}</option>)}
                </select>
              </div>
              <div>
                <label className="text-[11px] text-slate-400">Capacity</label>
                <input type="number" min={15} max={180} value={cap} onChange={(e) => setCap(Number(e.target.value))} className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
              </div>
              <div>
                <label className="text-[11px] text-slate-400">Battery / Fuel %</label>
                <input type="number" min={0} max={100} value={energyPct} onChange={(e) => setEnergyPct(Number(e.target.value))} className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
              </div>
            </div>
            <div className="grid grid-cols-3 gap-2.5">
              <div>
                <label className="text-[11px] text-slate-400">Cost / km ($)</label>
                <input type="number" step="0.01" min={0.1} value={costPerKm} onChange={(e) => setCostPerKm(Number(e.target.value))} className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
              </div>
              <div>
                <label className="text-[11px] text-slate-400">Fixed Daily Cost ($)</label>
                <input type="number" min={10} value={fixedCost} onChange={(e) => setFixedCost(Number(e.target.value))} className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
              </div>
              <div>
                <label className="text-[11px] text-slate-400">Availability Status</label>
                <select value={busStatus} onChange={(e) => setBusStatus(e.target.value as BusStatus)} className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2">
                  {BUS_STATUS_META.map((st) => <option key={st.value} value={st.value}>{st.label}</option>)}
                </select>
              </div>
            </div>
            <div className="grid grid-cols-2 gap-2.5">
              <div>
                <label className="text-[11px] text-slate-400">Assigned Route</label>
                <select value={routeId} onChange={(e) => setRouteId(e.target.value)} className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2">
                  <option value="">Depot (Unassigned)</option>
                  {routes.map((r) => <option key={r.id} value={String(r.id)}>{r.code} - {r.name}</option>)}
                </select>
              </div>
              <div>
                <label className="text-[11px] text-slate-400">Assigned Driver</label>
                <select value={driverId} onChange={(e) => setDriverId(e.target.value)} className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2">
                  <option value="">Unassigned</option>
                  {drivers.map((d) => <option key={d.id} value={String(d.id)}>{d.employee_code} • {d.full_name}</option>)}
                </select>
              </div>
            </div>
            <button type="submit" className="w-full py-2.5 rounded-lg bg-sky-500 text-white font-semibold">
              {showBusForm === "add" ? "Create Bus" : "Save Bus Changes"}
            </button>
          </form>
        </div>
      )}

      {/* Mark Under Maintenance Modal */}
      {maintBus && (
        <div className="fixed inset-0 z-50 bg-slate-950/75 flex items-center justify-center p-4">
          <form onSubmit={handleMarkMaintenance} className="w-full max-w-md bg-[#121c31] border border-slate-800 rounded-2xl p-5 space-y-3 text-xs">
            <div className="flex justify-between items-center">
              <h3 className="font-bold text-sm">Mark {maintBus.fleet_number} Under Maintenance</h3>
              <button type="button" onClick={() => setMaintBus(null)}>✕</button>
            </div>
            <input value={maintIssue} onChange={(e) => setMaintIssue(e.target.value)} required placeholder="Issue type" className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
            <div className="grid grid-cols-2 gap-2">
              <select value={maintSeverity} onChange={(e) => setMaintSeverity(e.target.value as any)} className="bg-[#0a101d] border border-slate-800 rounded-lg p-2">
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
              </select>
              <input type="number" min={0} value={maintCost} onChange={(e) => setMaintCost(Number(e.target.value))} placeholder="Est. cost ($)" className="bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
            </div>
            <textarea rows={3} required value={maintDesc} onChange={(e) => setMaintDesc(e.target.value)} placeholder="Service details..." className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
            <button type="submit" className="w-full py-2.5 rounded-lg bg-amber-500 text-slate-950 font-bold">
              Confirm Under Maintenance
            </button>
          </form>
        </div>
      )}

      {/* View Bus Performance Modal */}
      {perfData && (
        <div className="fixed inset-0 z-50 bg-slate-950/75 flex items-center justify-center p-4">
          <div className="w-full max-w-xl bg-[#121c31] border border-slate-800 rounded-2xl p-5 space-y-4 text-xs">
            <div className="flex justify-between items-center">
              <div>
                <h3 className="font-bold text-base">{perfData.fleet_number} Performance Analytics</h3>
                <p className="text-slate-400">{perfData.model} ({perfData.fuel_type}) • Status: {statusLabel(perfData.status)}</p>
              </div>
              <button onClick={() => setPerfData(null)} className="text-slate-400 hover:text-white">✕</button>
            </div>
            <div className="grid grid-cols-3 gap-2.5">
              {[
                ["On-Time Rate", `${perfData.on_time_rate_pct}%`, `${perfData.trips_completed}/${perfData.trips_total} completed`],
                ["Current Load", `${perfData.current_load}/${perfData.capacity}`, `${perfData.occupancy_pct}% occupancy`],
                ["Battery / Fuel", `${perfData.energy_pct}%`, `Odometer: ${perfData.odometer_km.toFixed(0)} km`],
                ["Fuel Consumed", `${perfData.total_energy_consumed} ${perfData.energy_unit}`, `Cost: $${perfData.total_fuel_cost}`],
                ["CO2 Emitted", `${perfData.total_co2_kg} kg`, `${perfData.total_distance_logged_km} km logged`],
                ["Maintenance", `${perfData.maintenance_open_count} open`, `Total cost: $${perfData.maintenance_total_cost}`],
              ].map(([t, v, s]) => (
                <div key={String(t)} className="bg-[#0a101d] border border-slate-800 rounded-xl p-3">
                  <div className="text-[11px] text-slate-400">{t}</div>
                  <div className="text-lg font-bold text-sky-300 mt-0.5">{v}</div>
                  <div className="text-[10px] text-slate-500">{s}</div>
                </div>
              ))}
            </div>
            <div className="bg-[#0a101d] border border-slate-800 rounded-xl p-3 flex justify-between">
              <span>Route: <b>{perfData.assigned_route ? `${perfData.assigned_route.code} (${perfData.assigned_route.name})` : "Unassigned"}</b></span>
              <span>Driver: <b>{perfData.assigned_driver ? `${perfData.assigned_driver.employee_code} (${perfData.assigned_driver.full_name})` : "Unassigned"}</b></span>
            </div>
          </div>
        </div>
      )}

      {/* View Bus History Modal */}
      {histData && (
        <div className="fixed inset-0 z-50 bg-slate-950/75 flex items-center justify-center p-4">
          <div className="w-full max-w-2xl max-h-[82vh] overflow-y-auto bg-[#121c31] border border-slate-800 rounded-2xl p-5 space-y-4 text-xs">
            <div className="flex justify-between items-center">
              <h3 className="font-bold text-base">{histData.fleet_number} Operational History</h3>
              <button onClick={() => setHistData(null)} className="text-slate-400 hover:text-white">✕</button>
            </div>
            <div>
              <h4 className="font-semibold text-sky-300 mb-1.5">Recent Trips ({histData.trips.length})</h4>
              {histData.trips.length === 0 ? <p className="text-slate-500">No trips recorded.</p> : (
                <div className="space-y-1">
                  {histData.trips.slice(0, 6).map((t: any) => (
                    <div key={t.id} className="bg-[#0a101d] border border-slate-800 rounded-lg px-3 py-1.5 flex justify-between">
                      <span>Trip #{t.id} • Route {t.route_code} ({t.departure_time} → {t.arrival_time})</span>
                      <span className="text-slate-300">{t.status} • {t.predicted_demand} pax</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
            <div>
              <h4 className="font-semibold text-amber-300 mb-1.5">Maintenance History ({histData.maintenance_records.length})</h4>
              {histData.maintenance_records.length === 0 ? <p className="text-slate-500">No maintenance tickets.</p> : (
                <div className="space-y-1">
                  {histData.maintenance_records.slice(0, 6).map((m: any) => (
                    <div key={m.id} className="bg-[#0a101d] border border-slate-800 rounded-lg px-3 py-1.5 flex justify-between">
                      <span>{m.issue_type} ({m.severity}) — {m.description}</span>
                      <span className="text-slate-300">{m.status} • ${m.cost}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
            <div>
              <h4 className="font-semibold text-rose-300 mb-1.5">Incidents &amp; Audit Events ({histData.incidents.length + histData.audit_logs.length})</h4>
              <div className="space-y-1">
                {histData.incidents.slice(0, 4).map((i: any) => (
                  <div key={`inc-${i.id}`} className="bg-[#0a101d] border border-rose-500/20 rounded-lg px-3 py-1.5 flex justify-between">
                    <span>[{i.incident_type}] {i.description}</span>
                    <span className="text-slate-400">{i.is_active ? "Active" : "Resolved"}</span>
                  </div>
                ))}
                {histData.audit_logs.slice(0, 5).map((a: any) => (
                  <div key={`aud-${a.id}`} className="bg-[#0a101d] border border-slate-800 rounded-lg px-3 py-1.5 flex justify-between">
                    <span><b>{a.action}</b>: {a.details}</span>
                    <span className="text-slate-500">{new Date(a.created_at).toLocaleString()}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

/* 2. DRIVER MANAGEMENT (Approvals + Full Directory) */
export const DriverManagementView: React.FC = () => {
  const { hasRole } = useAuth();
  const [drivers, setDrivers] = useState<any[]>([]);
  const [filter, setFilter] = useState("all");
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");
  const isAdmin = hasRole("admin");
  const canEdit = hasRole("admin", "dispatcher");

  const load = async () => {
    const endpoint = isAdmin ? "/admin/drivers" : "/drivers";
    const res = await apiClient.get(endpoint);
    setDrivers(res.data);
  };
  useEffect(() => { load().catch((e) => setError(e.message)); }, []);

  const decide = async (id: number, decision: "approve" | "reject") => {
    setError("");
    setMsg("");
    try {
      const reason = decision === "reject" ? window.prompt("Rejection reason:", "Verification mismatch") || undefined : undefined;
      await apiClient.post(`/admin/drivers/${id}/decision`, { decision, rejection_reason: reason });
      setMsg(`Driver #${id} ${decision}d.`);
      await load();
    } catch (err: any) { setError(err.message); }
  };

  const shown = filter === "all" ? drivers : drivers.filter((d) => d.approval_status === filter);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap justify-between items-center gap-2">
        <div>
          <h1 className="text-2xl font-bold">Driver Management &amp; Approvals</h1>
          <p className="text-xs text-slate-400">Approve/reject new driver registrations, inspect masked Aadhaar &amp; licence verification, and manage duty statuses</p>
        </div>
        <select value={filter} onChange={(e) => setFilter(e.target.value)} className="bg-[#121c31] border border-slate-800 rounded-lg px-3 py-1.5 text-xs">
          <option value="all">All Drivers ({drivers.length})</option>
          <option value="pending_approval">Pending Approval ({drivers.filter((d) => d.approval_status === "pending_approval").length})</option>
          <option value="approved">Approved</option>
          <option value="rejected">Rejected</option>
        </select>
      </div>
      {error && <div className="text-xs bg-rose-500/15 border border-rose-500/40 text-rose-300 px-3 py-2 rounded-lg">{error}</div>}
      {msg && <div className="text-xs bg-emerald-500/15 border border-emerald-500/40 text-emerald-300 px-3 py-2 rounded-lg">{msg}</div>}
      <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 overflow-x-auto">
        <table className="w-full text-xs text-left">
          <thead className="text-slate-400 uppercase border-b border-slate-800">
            <tr><th className="py-2">Emp ID</th><th className="py-2">Driver &amp; Phone</th><th className="py-2">Masked ID</th><th className="py-2">Licence</th><th className="py-2">Bus / Route</th><th className="py-2">Duty</th><th className="py-2">Approval</th><th className="py-2">Actions</th></tr>
          </thead>
          <tbody>
            {shown.map((d) => (
              <tr key={d.id} className="border-b border-slate-800/60">
                <td className="py-2 font-bold">{d.employee_code}</td>
                <td className="py-2"><div>{d.full_name}</div><div className="text-slate-400">{d.phone}</div></td>
                <td className="py-2"><div>{d.aadhaar_masked || "-"}</div><div className="text-[11px] text-amber-300">{d.aadhaar_verification_status}</div></td>
                <td className="py-2"><div>{d.license_number}</div><div className="text-[11px] text-slate-400">{d.license_verification_status}</div></td>
                <td className="py-2">{d.assigned_bus_number || "-"} / {d.assigned_route_code || "-"}</td>
                <td className="py-2">{d.status} ({d.hours_worked_today}/{d.max_daily_hours}h)</td>
                <td className="py-2"><span className={`px-2 py-0.5 rounded-full font-semibold ${d.approval_status === "approved" ? "bg-emerald-500/20 text-emerald-300" : d.approval_status === "rejected" ? "bg-rose-500/20 text-rose-300" : "bg-amber-500/20 text-amber-300"}`}>{d.approval_status}</span></td>
                <td className="py-2 flex gap-1.5">
                  {isAdmin && d.approval_status !== "approved" && <button onClick={() => decide(d.id, "approve")} className="px-2 py-1 rounded bg-emerald-500 text-slate-950 font-bold">Approve</button>}
                  {isAdmin && d.approval_status !== "rejected" && <button onClick={() => decide(d.id, "reject")} className="px-2 py-1 rounded border border-rose-500/40 text-rose-300">Reject</button>}
                  {canEdit && d.approval_status === "approved" && (
                    <button onClick={async () => { await apiClient.patch(`/drivers/${d.id}`, { status: d.status === "off_duty" ? "available" : "off_duty" }); await load(); }} className="px-2 py-1 rounded border border-slate-700">Toggle Duty</button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};

/* 3. PASSENGER MANAGEMENT */
export const PassengerManagementView: React.FC = () => {
  const [passengers, setPassengers] = useState<any[]>([]);
  useEffect(() => { apiClient.get("/passengers").then((r) => setPassengers(r.data)); }, []);
  return (
    <div className="space-y-4">
      <div><h1 className="text-2xl font-bold">Passenger Management</h1><p className="text-xs text-slate-400">Registered commuter accounts, smart-card passes, optional IDs &amp; balances</p></div>
      <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 overflow-x-auto">
        <table className="w-full text-xs text-left">
          <thead className="text-slate-400 uppercase border-b border-slate-800">
            <tr><th className="py-2">Card #</th><th className="py-2">Full Name</th><th className="py-2">Mobile &amp; Email</th><th className="py-2">Pass</th><th className="py-2">Optional ID</th><th className="py-2">Commute</th><th className="py-2">Trips</th><th className="py-2">Wallet</th></tr>
          </thead>
          <tbody>
            {passengers.map((p) => (
              <tr key={p.id} className="border-b border-slate-800/60">
                <td className="py-2 font-bold">{p.card_number}</td>
                <td className="py-2">{p.full_name}</td>
                <td className="py-2"><div>{p.phone}</div><div className="text-slate-400">{p.email}</div></td>
                <td className="py-2 capitalize">{p.pass_type}</td>
                <td className="py-2">{p.optional_id_type} ({p.optional_id_masked})</td>
                <td className="py-2">{p.home_stop} → {p.work_stop}</td>
                <td className="py-2">{p.total_trips}</td>
                <td className="py-2 text-emerald-400 font-semibold">${p.wallet_balance.toFixed(2)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};

/* 4. ROUTE MANAGEMENT (Interactive Leaflet Map + Full CRUD + Assign Buses + Performance) */
export const RouteManagementView: React.FC = () => {
  const { hasRole } = useAuth();
  const [routes, setRoutes] = useState<TransitRoute[]>([]);
  const [stops, setStops] = useState<TransitStop[]>([]);
  const [buses, setBuses] = useState<BusVehicle[]>([]);
  const [incidents, setIncidents] = useState<SimulationIncident[]>([]);
  const [mapFilter, setMapFilter] = useState<string>("all");
  const [feedback, setFeedback] = useState("");
  const [error, setError] = useState("");

  // Create / Edit modal
  const [formMode, setFormMode] = useState<"add" | "edit" | null>(null);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [code, setCode] = useState("R7");
  const [name, setName] = useState("Metro Express Link");
  const [color, setColor] = useState("#38bdf8");
  const [dist, setDist] = useState<string>("");
  const [cycle, setCycle] = useState(38);
  const [peakHw, setPeakHw] = useState(10);
  const [offpeakHw, setOffpeakHw] = useState(20);
  const [fare, setFare] = useState(2.5);
  const [isActive, setIsActive] = useState(true);
  const [selectedStops, setSelectedStops] = useState<number[]>([]);

  // Assign Buses modal
  const [assignRoute, setAssignRoute] = useState<TransitRoute | null>(null);
  const [assignBusIds, setAssignBusIds] = useState<number[]>([]);

  // Performance & Distance / Map modal
  const [perfModal, setPerfModal] = useState<{ mode: "map" | "perf"; data: any } | null>(null);

  const canEdit = hasRole("admin", "dispatcher");
  const stopMap = new Map(stops.map((s) => [s.id, s]));

  const load = async () => {
    const [r, s, b, sim] = await Promise.all([
      apiClient.get<TransitRoute[]>("/routes"),
      apiClient.get<TransitStop[]>("/stops"),
      apiClient.get<BusVehicle[]>("/buses"),
      apiClient.get<any>("/simulation/state"),
    ]);
    setRoutes(r.data);
    setStops(s.data);
    setBuses(b.data);
    setIncidents(sim.data?.incidents || []);
  };
  useEffect(() => {
    load().catch((e) => setError(e.message));
  }, []);

  const openAdd = () => {
    setEditingId(null);
    setCode(`R${routes.length + 1}`);
    setName("New Transit Corridor");
    setColor("#38bdf8");
    setDist("");
    setCycle(38);
    setPeakHw(10);
    setOffpeakHw(20);
    setFare(2.5);
    setIsActive(true);
    setSelectedStops(stops.slice(0, 3).map((s) => s.id));
    setFormMode("add");
  };

  const openEdit = (r: TransitRoute) => {
    setEditingId(r.id);
    setCode(r.code);
    setName(r.name);
    setColor(r.color);
    setDist(String(r.distance_km));
    setCycle(r.base_cycle_min);
    setPeakHw(r.peak_headway_min);
    setOffpeakHw(r.offpeak_headway_min);
    setFare(r.fare_amount);
    setIsActive(r.is_active);
    setSelectedStops([...(r.stop_sequence_json || [])]);
    setFormMode("edit");
  };

  const saveRoute = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setFeedback("");
    if (selectedStops.length < 2) {
      setError("A route must contain at least Source and Destination stops (2+ stops).");
      return;
    }
    const payload: any = {
      code,
      name,
      color,
      base_cycle_min: cycle,
      peak_headway_min: peakHw,
      offpeak_headway_min: offpeakHw,
      fare_amount: fare,
      is_active: isActive,
      stop_sequence_json: selectedStops,
    };
    if (dist.trim()) payload.distance_km = Number(dist);
    try {
      if (formMode === "add") {
        await apiClient.post("/routes", payload);
        setFeedback(`Created route ${code}.`);
      } else if (formMode === "edit" && editingId !== null) {
        await apiClient.patch(`/routes/${editingId}`, payload);
        setFeedback(`Updated route ${code}.`);
      }
      setFormMode(null);
      await load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const moveStop = (idx: number, dir: -1 | 1) => {
    const nextIdx = idx + dir;
    if (nextIdx < 0 || nextIdx >= selectedStops.length) return;
    const copy = [...selectedStops];
    const [item] = copy.splice(idx, 1);
    copy.splice(nextIdx, 0, item);
    setSelectedStops(copy);
  };

  const openAssignModal = (r: TransitRoute) => {
    setAssignRoute(r);
    setAssignBusIds(buses.filter((b) => b.assigned_route_id === r.id).map((b) => b.id));
  };

  const saveAssignBuses = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!assignRoute) return;
    setError("");
    setFeedback("");
    try {
      await apiClient.post(`/routes/${assignRoute.id}/assign-buses`, { bus_ids: assignBusIds });
      setFeedback(`Updated buses assigned to route ${assignRoute.code}.`);
      setAssignRoute(null);
      await load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const openRouteDetail = async (rId: number, mode: "map" | "perf") => {
    setError("");
    try {
      const res = await apiClient.get(`/routes/${rId}/performance`);
      setPerfModal({ mode, data: res.data });
    } catch (err: any) {
      setError(err.message);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap justify-between items-center gap-3">
        <div>
          <h1 className="text-2xl font-bold">Route Management</h1>
          <p className="text-xs text-slate-400">
            Configure transit corridors, source/destination &amp; intermediate stops, assign buses, and inspect live Leaflet/OSM route maps &amp; performance
          </p>
        </div>
        {canEdit && (
          <button onClick={openAdd} className="px-3.5 py-2 rounded-lg bg-sky-500 hover:bg-sky-400 text-white text-xs font-semibold">
            + Create Route
          </button>
        )}
      </div>

      {feedback && <div className="text-xs bg-emerald-500/15 border border-emerald-500/40 text-emerald-300 px-3 py-2 rounded-lg">{feedback}</div>}
      {error && <div className="text-xs bg-rose-500/15 border border-rose-500/40 text-rose-300 px-3 py-2 rounded-lg">{error}</div>}

      {/* Interactive Route & Live Bus Location Map (Leaflet + OpenStreetMap) */}
      <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 space-y-2.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="text-xs font-semibold text-slate-200">Interactive Network Route, Stops &amp; Live Bus Map (Leaflet / OpenStreetMap)</div>
          <div className="flex flex-wrap gap-1.5 text-[11px]">
            <button
              onClick={() => setMapFilter("all")}
              className={`px-2.5 py-1 rounded-lg border ${mapFilter === "all" ? "bg-sky-500/20 text-sky-300 border-sky-500/40" : "border-slate-800 text-slate-400"}`}
            >
              All Routes
            </button>
            {routes.map((r) => (
              <button
                key={r.id}
                onClick={() => setMapFilter(String(r.id))}
                className={`px-2.5 py-1 rounded-lg border ${mapFilter === String(r.id) ? "bg-sky-500/20 text-sky-300 border-sky-500/40 font-semibold" : "border-slate-800 text-slate-400"}`}
              >
                <span style={{ color: r.color }}>●</span> {r.code}
              </button>
            ))}
          </div>
        </div>
        <TransitMap stops={stops} routes={routes} buses={buses} incidents={incidents} routeFilter={mapFilter} heightClass="h-[320px]" />
      </div>

      <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 overflow-x-auto">
        <table className="w-full text-xs text-left">
          <thead className="text-slate-400 uppercase border-b border-slate-800">
            <tr>
              <th className="py-2 pr-2">Route ID / Code</th>
              <th className="py-2 pr-2">Route Name</th>
              <th className="py-2 pr-2">Source → Destination</th>
              <th className="py-2 pr-2">Intermediate Stops</th>
              <th className="py-2 pr-2">Distance</th>
              <th className="py-2 pr-2">Est. Time</th>
              <th className="py-2 pr-2">Buses Assigned</th>
              <th className="py-2 pr-2">Status</th>
              <th className="py-2">Actions</th>
            </tr>
          </thead>
          <tbody>
            {routes.map((r) => {
              const inter = r.intermediate_stops || [];
              return (
                <tr key={r.id} className="border-b border-slate-800/60">
                  <td className="py-2.5 pr-2">
                    <span className="font-bold" style={{ color: r.color }}>{r.code}</span>
                    <div className="text-[10px] text-slate-500">ID #{r.id}</div>
                  </td>
                  <td className="py-2.5 pr-2 font-medium text-slate-100">{r.name}</td>
                  <td className="py-2.5 pr-2">
                    <div>{r.source ? `${r.source.code} (${r.source.name})` : "-"}</div>
                    <div className="text-slate-400">→ {r.destination ? `${r.destination.code} (${r.destination.name})` : "-"}</div>
                  </td>
                  <td className="py-2.5 pr-2 max-w-[190px]">
                    {inter.length === 0 ? (
                      <span className="text-slate-500">Direct</span>
                    ) : (
                      <div className="text-[11px] text-slate-300">
                        {inter.length} stop{inter.length > 1 ? "s" : ""}: {inter.map((s) => s.code).join(", ")}
                      </div>
                    )}
                  </td>
                  <td className="py-2.5 pr-2">{r.distance_km} km</td>
                  <td className="py-2.5 pr-2">
                    <div>{r.estimated_travel_time_min ?? Math.round(r.base_cycle_min / 2)} min</div>
                    <div className="text-[10px] text-slate-400">Cycle: {r.base_cycle_min}m</div>
                  </td>
                  <td className="py-2.5 pr-2">
                    <div className="font-semibold text-sky-300">{r.buses_assigned_count ?? 0} assigned</div>
                    {(r.assigned_bus_numbers || []).length > 0 && (
                      <div className="text-[10px] text-slate-400 truncate max-w-[130px]">{r.assigned_bus_numbers?.join(", ")}</div>
                    )}
                  </td>
                  <td className="py-2.5 pr-2">
                    <button
                      disabled={!canEdit}
                      onClick={async () => {
                        await apiClient.patch(`/routes/${r.id}`, { is_active: !r.is_active });
                        await load();
                      }}
                      className={`px-2.5 py-1 rounded-full font-semibold ${r.is_active ? "bg-emerald-500/20 text-emerald-300" : "bg-slate-700 text-slate-300"}`}
                    >
                      {r.is_active ? "Active" : "Inactive"}
                    </button>
                  </td>
                  <td className="py-2.5 flex flex-wrap gap-1">
                    {canEdit && (
                      <button onClick={() => openEdit(r)} className="px-2 py-1 rounded border border-slate-700 hover:border-sky-400 text-sky-300">
                        Edit
                      </button>
                    )}
                    {canEdit && (
                      <button onClick={() => openAssignModal(r)} className="px-2 py-1 rounded border border-emerald-500/40 text-emerald-300">
                        Buses
                      </button>
                    )}
                    <button onClick={() => openRouteDetail(r.id, "map")} className="px-2 py-1 rounded border border-teal-500/40 text-teal-300">
                      Map &amp; Dist
                    </button>
                    <button onClick={() => openRouteDetail(r.id, "perf")} className="px-2 py-1 rounded border border-violet-500/40 text-violet-300">
                      Perf
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {/* Create / Edit Route Modal */}
      {formMode && (
        <div className="fixed inset-0 z-50 bg-slate-950/75 flex items-center justify-center p-4">
          <form onSubmit={saveRoute} className="w-full max-w-2xl max-h-[88vh] overflow-y-auto bg-[#121c31] border border-slate-800 rounded-2xl p-5 space-y-3 text-xs">
            <div className="flex justify-between items-center">
              <h3 className="font-bold text-sm">{formMode === "add" ? "Create Route" : `Edit Route ${code}`}</h3>
              <button type="button" onClick={() => setFormMode(null)}>✕</button>
            </div>
            <div className="grid grid-cols-3 gap-2">
              <div>
                <label className="text-[11px] text-slate-400">Route Code</label>
                <input value={code} onChange={(e) => setCode(e.target.value)} required className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
              </div>
              <div>
                <label className="text-[11px] text-slate-400">Color</label>
                <input type="color" value={color} onChange={(e) => setColor(e.target.value)} className="w-full mt-1 h-9 bg-[#0a101d] border border-slate-800 rounded-lg p-1" />
              </div>
              <div>
                <label className="text-[11px] text-slate-400">Distance km (blank=auto)</label>
                <input type="number" step="0.1" value={dist} onChange={(e) => setDist(e.target.value)} placeholder="Auto" className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
              </div>
            </div>
            <div>
              <label className="text-[11px] text-slate-400">Route Name</label>
              <input value={name} onChange={(e) => setName(e.target.value)} required className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
            </div>
            <div className="grid grid-cols-4 gap-2">
              <div>
                <label className="text-[11px] text-slate-400">Cycle (min)</label>
                <input type="number" min={10} value={cycle} onChange={(e) => setCycle(Number(e.target.value))} className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
              </div>
              <div>
                <label className="text-[11px] text-slate-400">Peak HW (m)</label>
                <input type="number" min={3} value={peakHw} onChange={(e) => setPeakHw(Number(e.target.value))} className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
              </div>
              <div>
                <label className="text-[11px] text-slate-400">Offpeak HW (m)</label>
                <input type="number" min={5} value={offpeakHw} onChange={(e) => setOffpeakHw(Number(e.target.value))} className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
              </div>
              <div>
                <label className="text-[11px] text-slate-400">Fare ($)</label>
                <input type="number" step="0.1" min={0.5} value={fare} onChange={(e) => setFare(Number(e.target.value))} className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
              </div>
            </div>

            {/* Ordered Stop Sequence Builder */}
            <div className="grid md:grid-cols-2 gap-3">
              <div>
                <div className="text-[11px] text-slate-400 mb-1">Available Stops (Click to Append)</div>
                <div className="max-h-44 overflow-y-auto border border-slate-800 rounded-lg p-2 space-y-1">
                  {stops.map((s) => {
                    const already = selectedStops.includes(s.id);
                    return (
                      <button
                        type="button"
                        key={s.id}
                        onClick={() => !already && setSelectedStops((p) => [...p, s.id])}
                        disabled={already}
                        className="w-full text-left px-2 py-1 rounded bg-[#0a101d] border border-slate-800 hover:border-sky-500 disabled:opacity-40 flex justify-between"
                      >
                        <span>{s.code} — {s.name}</span>
                        <span className="text-sky-400">{already ? "Added" : "+ Add"}</span>
                      </button>
                    );
                  })}
                </div>
              </div>
              <div>
                <div className="text-[11px] text-slate-400 mb-1">Route Stop Sequence (First = Source, Last = Destination)</div>
                <div className="max-h-44 overflow-y-auto border border-slate-800 rounded-lg p-2 space-y-1">
                  {selectedStops.map((sid, idx) => {
                    const st = stopMap.get(sid);
                    const tag = idx === 0 ? "SRC" : idx === selectedStops.length - 1 ? "DST" : `INT ${idx}`;
                    return (
                      <div key={`${sid}-${idx}`} className="flex items-center justify-between bg-[#0a101d] border border-slate-800 rounded px-2 py-1">
                        <span>
                          <span className="text-[10px] font-bold text-sky-300 mr-1.5">[{tag}]</span>
                          {st ? `${st.code} — ${st.name}` : `#${sid}`}
                        </span>
                        <div className="flex gap-1">
                          <button type="button" onClick={() => moveStop(idx, -1)} className="px-1 border border-slate-700 rounded">↑</button>
                          <button type="button" onClick={() => moveStop(idx, 1)} className="px-1 border border-slate-700 rounded">↓</button>
                          <button type="button" onClick={() => setSelectedStops((p) => p.filter((_, i) => i !== idx))} className="px-1 text-rose-400">✕</button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            </div>

            <label className="flex items-center gap-2 text-xs">
              <input type="checkbox" checked={isActive} onChange={(e) => setIsActive(e.target.checked)} />
              <span>Route Active</span>
            </label>
            <button type="submit" className="w-full py-2.5 rounded-lg bg-sky-500 text-white font-semibold">
              {formMode === "add" ? "Create Route" : "Save Route Changes"}
            </button>
          </form>
        </div>
      )}

      {/* Assign Buses to Route Modal */}
      {assignRoute && (
        <div className="fixed inset-0 z-50 bg-slate-950/75 flex items-center justify-center p-4">
          <form onSubmit={saveAssignBuses} className="w-full max-w-lg bg-[#121c31] border border-slate-800 rounded-2xl p-5 space-y-3 text-xs">
            <div className="flex justify-between items-center">
              <h3 className="font-bold text-sm">Assign Buses to {assignRoute.code} ({assignRoute.name})</h3>
              <button type="button" onClick={() => setAssignRoute(null)}>✕</button>
            </div>
            <div className="max-h-64 overflow-y-auto space-y-1.5 border border-slate-800 rounded-xl p-3">
              {buses.map((b) => {
                const blocked = b.status === "under_maintenance" || b.status === "breakdown";
                const checked = assignBusIds.includes(b.id);
                return (
                  <label key={b.id} className={`flex items-center justify-between p-2 rounded-lg bg-[#0a101d] border border-slate-800 ${blocked ? "opacity-50" : ""}`}>
                    <div className="flex items-center gap-2">
                      <input
                        type="checkbox"
                        disabled={blocked}
                        checked={checked}
                        onChange={(e) =>
                          setAssignBusIds((prev) =>
                            e.target.checked ? [...prev, b.id] : prev.filter((id) => id !== b.id)
                          )
                        }
                      />
                      <span className="font-bold">{b.fleet_number}</span>
                      <span className="text-slate-400">({b.model}, {b.capacity} seats)</span>
                    </div>
                    <span className="text-[11px] text-slate-400">
                      {b.status}{b.assigned_route_id && b.assigned_route_id !== assignRoute.id ? ` • On Route #${b.assigned_route_id}` : ""}
                    </span>
                  </label>
                );
              })}
            </div>
            <button type="submit" className="w-full py-2.5 rounded-lg bg-emerald-500 text-slate-950 font-bold">
              Save Bus Assignment ({assignBusIds.length} selected)
            </button>
          </form>
        </div>
      )}

      {/* View Route Map, Distance Breakdown & Performance Modal */}
      {perfModal && (
        <div className="fixed inset-0 z-50 bg-slate-950/75 flex items-center justify-center p-4">
          <div className="w-full max-w-3xl max-h-[88vh] overflow-y-auto bg-[#121c31] border border-slate-800 rounded-2xl p-5 space-y-4 text-xs">
            <div className="flex justify-between items-center">
              <div>
                <h3 className="font-bold text-base">
                  {perfModal.data.route.code} — {perfModal.data.route.name}
                </h3>
                <p className="text-slate-400">
                  {perfModal.data.route.source?.code} → {perfModal.data.route.destination?.code} • Total Distance: {perfModal.data.route.distance_km} km • Est. Travel: {perfModal.data.route.estimated_travel_time_min} min
                </p>
              </div>
              <button onClick={() => setPerfModal(null)} className="text-slate-400 hover:text-white">✕</button>
            </div>

            <TransitMap
              stops={stops}
              routes={routes}
              buses={buses}
              incidents={incidents}
              routeFilter={String(perfModal.data.route.id)}
              heightClass="h-[260px]"
            />

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
              {[
                ["On-Time Rate", `${perfModal.data.on_time_rate_pct}%`, `${perfModal.data.trips_completed}/${perfModal.data.trips_total} trips done`],
                ["Live Occupancy", `${perfModal.data.occupancy_pct}%`, `${perfModal.data.current_load}/${perfModal.data.total_capacity} pax`],
                ["Daily Demand", `${perfModal.data.estimated_daily_demand}`, `Est. Rev: $${perfModal.data.estimated_daily_revenue}`],
                ["Avg Stop Wait", `${perfModal.data.avg_stop_waiting_time_min} min`, `${perfModal.data.active_incidents_count} active incidents`],
              ].map(([t, v, s]) => (
                <div key={String(t)} className="bg-[#0a101d] border border-slate-800 rounded-xl p-3">
                  <div className="text-[11px] text-slate-400">{t}</div>
                  <div className="text-lg font-bold text-sky-300 mt-0.5">{v}</div>
                  <div className="text-[10px] text-slate-500">{s}</div>
                </div>
              ))}
            </div>

            <div className="grid md:grid-cols-2 gap-3">
              <div>
                <h4 className="font-semibold text-teal-300 mb-1.5">Segment-by-Segment Distance ({perfModal.data.route.distance_km} km total)</h4>
                <div className="space-y-1">
                  {perfModal.data.segments.map((seg: any, i: number) => (
                    <div key={i} className="bg-[#0a101d] border border-slate-800 rounded-lg px-3 py-1.5 flex justify-between">
                      <span>{seg.from_code} ({seg.from_name}) → {seg.to_code} ({seg.to_name})</span>
                      <span className="font-semibold text-teal-300">{seg.distance_km} km</span>
                    </div>
                  ))}
                </div>
              </div>
              <div>
                <h4 className="font-semibold text-violet-300 mb-1.5">Assigned Buses ({perfModal.data.assigned_buses.length})</h4>
                {perfModal.data.assigned_buses.length === 0 ? (
                  <p className="text-slate-500">No buses assigned to this route.</p>
                ) : (
                  <div className="space-y-1">
                    {perfModal.data.assigned_buses.map((b: any) => (
                      <div key={b.id} className="bg-[#0a101d] border border-slate-800 rounded-lg px-3 py-1.5 flex justify-between">
                        <span><b>{b.fleet_number}</b> ({b.status})</span>
                        <span className="text-slate-300">{b.current_load}/{b.capacity} pax • {b.energy_pct}% • +{b.delay_min}m</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

/* 5. BUS STOPS MANAGEMENT (Interactive Leaflet Map + Full CRUD + Demand/Wait/Nearby Routes) */
export const StopsManagementView: React.FC = () => {
  const { hasRole } = useAuth();
  const [stops, setStops] = useState<TransitStop[]>([]);
  const [routes, setRoutes] = useState<TransitRoute[]>([]);
  const [buses, setBuses] = useState<BusVehicle[]>([]);
  const [selectedStopId, setSelectedStopId] = useState<number | null>(null);
  const [pickedPoint, setPickedPoint] = useState<[number, number] | null>(null);
  const [feedback, setFeedback] = useState("");
  const [error, setError] = useState("");

  // Add / Edit modal
  const [formMode, setFormMode] = useState<"add" | "edit" | null>(null);
  const [editingStopId, setEditingStopId] = useState<number | null>(null);
  const [code, setCode] = useState("S15");
  const [name, setName] = useState("East Metro Hub");
  const [lat, setLat] = useState(17.425);
  const [lon, setLon] = useState(78.445);
  const [zone, setZone] = useState("East");
  const [hubType, setHubType] = useState<"hub" | "major" | "standard">("standard");
  const [demandRate, setDemandRate] = useState(1.2);
  const [shelterCap, setShelterCap] = useState(50);

  const canEdit = hasRole("admin", "dispatcher");

  const load = async () => {
    const [s, r, b] = await Promise.all([
      apiClient.get<TransitStop[]>("/stops"),
      apiClient.get<TransitRoute[]>("/routes"),
      apiClient.get<BusVehicle[]>("/buses"),
    ]);
    setStops(s.data);
    setRoutes(r.data);
    setBuses(b.data);
  };
  useEffect(() => {
    load().catch((e) => setError(e.message));
  }, []);

  const openAddStop = () => {
    setEditingStopId(null);
    setCode(`S${stops.length + 1}`);
    setName("New Hyderabad Stop");
    setLat(pickedPoint ? pickedPoint[0] : 17.425);
    setLon(pickedPoint ? pickedPoint[1] : 78.445);
    setZone("Central");
    setHubType("standard");
    setDemandRate(1.1);
    setShelterCap(45);
    setFormMode("add");
  };

  const openEditStop = (s: TransitStop) => {
    setEditingStopId(s.id);
    setCode(s.code);
    setName(s.name);
    setLat(s.lat);
    setLon(s.lon);
    setZone(s.zone);
    setHubType((s.hub_type as any) || "standard");
    setDemandRate(s.base_demand_rate ?? 1.0);
    setShelterCap(s.shelter_capacity);
    setFormMode("edit");
  };

  const saveStop = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setFeedback("");
    try {
      if (formMode === "add") {
        await apiClient.post("/stops", {
          code,
          name,
          lat,
          lon,
          zone,
          hub_type: hubType,
          base_demand_rate: demandRate,
          shelter_capacity: shelterCap,
        });
        setFeedback(`Added bus stop ${code} (${name}).`);
        setPickedPoint(null);
      } else if (formMode === "edit" && editingStopId !== null) {
        await apiClient.patch(`/stops/${editingStopId}`, {
          name,
          lat,
          lon,
          zone,
          hub_type: hubType,
          base_demand_rate: demandRate,
          shelter_capacity: shelterCap,
        });
        setFeedback(`Updated bus stop ${code}.`);
      }
      setFormMode(null);
      await load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const removeStop = async (s: TransitStop) => {
    setError("");
    setFeedback("");
    if (!window.confirm(`Remove bus stop ${s.code} (${s.name})? Routes requiring at least 2 stops will block deletion.`)) return;
    try {
      await apiClient.delete(`/stops/${s.id}`);
      setFeedback(`Removed bus stop ${s.code}.`);
      await load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap justify-between items-center gap-3">
        <div>
          <h1 className="text-2xl font-bold">Bus Stops Management</h1>
          <p className="text-xs text-slate-400">
            Manage stops, coordinates, passenger demand, estimated wait times, nearby routes &amp; click OpenStreetMap to place new stops
          </p>
        </div>
        {canEdit && (
          <button onClick={openAddStop} className="px-3.5 py-2 rounded-lg bg-sky-500 hover:bg-sky-400 text-white text-xs font-semibold">
            + Add Bus Stop
          </button>
        )}
      </div>

      {feedback && <div className="text-xs bg-emerald-500/15 border border-emerald-500/40 text-emerald-300 px-3 py-2 rounded-lg">{feedback}</div>}
      {error && <div className="text-xs bg-rose-500/15 border border-rose-500/40 text-rose-300 px-3 py-2 rounded-lg">{error}</div>}

      <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 space-y-2">
        <div className="flex flex-wrap justify-between items-center text-xs">
          <span className="font-semibold text-slate-200">Interactive Stops, Nearby Routes &amp; Live Bus Locations (Leaflet / OSM)</span>
          <span className="text-[11px] text-slate-400">
            {pickedPoint ? `Picked coordinates: ${pickedPoint[0]}, ${pickedPoint[1]} (click "+ Add Bus Stop" to use)` : "Click anywhere on map to pick new stop coordinates"}
          </span>
        </div>
        <TransitMap
          stops={stops}
          routes={routes}
          buses={buses}
          routeFilter="all"
          selectedStopId={selectedStopId}
          pickedPoint={pickedPoint}
          onMapClick={(plat, plon) => {
            setPickedPoint([plat, plon]);
            setLat(plat);
            setLon(plon);
          }}
          heightClass="h-[300px]"
        />
      </div>

      <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 overflow-x-auto">
        <table className="w-full text-xs text-left">
          <thead className="text-slate-400 uppercase border-b border-slate-800">
            <tr>
              <th className="py-2 pr-2">Stop ID / Code</th>
              <th className="py-2 pr-2">Stop Name</th>
              <th className="py-2 pr-2">Lat / Lon</th>
              <th className="py-2 pr-2">Passenger Demand</th>
              <th className="py-2 pr-2">Est. Wait Time</th>
              <th className="py-2 pr-2">Nearby Routes</th>
              <th className="py-2">Actions</th>
            </tr>
          </thead>
          <tbody>
            {stops.map((s) => (
              <tr key={s.id} className="border-b border-slate-800/60">
                <td className="py-2.5 pr-2">
                  <span className="font-bold text-sky-300">{s.code}</span>
                  <div className="text-[10px] text-slate-500">ID #{s.id}</div>
                </td>
                <td className="py-2.5 pr-2">
                  <div className="font-medium text-slate-100">{s.name}</div>
                  <div className="text-[10px] text-slate-400 capitalize">{s.zone} • {s.hub_type}</div>
                </td>
                <td className="py-2.5 pr-2 text-slate-300">
                  {s.lat.toFixed(4)}, {s.lon.toFixed(4)}
                </td>
                <td className="py-2.5 pr-2">
                  <div><b>{s.passenger_demand ?? s.waiting_passengers}</b> / {s.shelter_capacity} waiting</div>
                  <div className="text-[10px] text-slate-400">Rate: {s.base_demand_rate}x</div>
                </td>
                <td className="py-2.5 pr-2 font-semibold text-amber-300">
                  {s.estimated_waiting_time_min ?? 6.0} min
                </td>
                <td className="py-2.5 pr-2">
                  <div className="flex flex-wrap gap-1">
                    {(s.nearby_routes || []).length === 0 ? (
                      <span className="text-slate-500">None</span>
                    ) : (
                      (s.nearby_routes || []).map((nr) => (
                        <span
                          key={nr.id}
                          title={`${nr.name} (${nr.serves_stop ? "Serves stop" : `${nr.distance_km} km away`})`}
                          className="px-1.5 py-0.5 rounded bg-[#0a101d] border border-slate-700 text-[10px]"
                          style={{ color: nr.color }}
                        >
                          {nr.code}{nr.serves_stop ? "" : ` (${nr.distance_km}km)`}
                        </span>
                      ))
                    )}
                  </div>
                </td>
                <td className="py-2.5 flex flex-wrap gap-1">
                  <button onClick={() => setSelectedStopId(s.id)} className="px-2 py-1 rounded border border-teal-500/40 text-teal-300">
                    Locate
                  </button>
                  {canEdit && (
                    <button onClick={() => openEditStop(s)} className="px-2 py-1 rounded border border-slate-700 text-sky-300">
                      Edit
                    </button>
                  )}
                  {canEdit && (
                    <button onClick={() => removeStop(s)} className="px-2 py-1 rounded border border-rose-500/40 text-rose-400">
                      Remove
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {formMode && (
        <div className="fixed inset-0 z-50 bg-slate-950/75 flex items-center justify-center p-4">
          <form onSubmit={saveStop} className="w-full max-w-md bg-[#121c31] border border-slate-800 rounded-2xl p-5 space-y-3 text-xs">
            <div className="flex justify-between items-center">
              <h3 className="font-bold text-sm">{formMode === "add" ? "Add Bus Stop" : `Edit Bus Stop ${code}`}</h3>
              <button type="button" onClick={() => setFormMode(null)}>✕</button>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <input value={code} onChange={(e) => setCode(e.target.value)} disabled={formMode === "edit"} required placeholder="Stop Code (S15)" className="bg-[#0a101d] border border-slate-800 rounded-lg p-2 disabled:opacity-50" />
              <input value={zone} onChange={(e) => setZone(e.target.value)} required placeholder="Zone" className="bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
            </div>
            <input value={name} onChange={(e) => setName(e.target.value)} required placeholder="Stop Name" className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="text-[11px] text-slate-400">Latitude</label>
                <input type="number" step="0.000001" value={lat} onChange={(e) => setLat(Number(e.target.value))} className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
              </div>
              <div>
                <label className="text-[11px] text-slate-400">Longitude</label>
                <input type="number" step="0.000001" value={lon} onChange={(e) => setLon(Number(e.target.value))} className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
              </div>
            </div>
            <div className="grid grid-cols-3 gap-2">
              <select value={hubType} onChange={(e) => setHubType(e.target.value as any)} className="bg-[#0a101d] border border-slate-800 rounded-lg p-2">
                <option value="standard">Standard</option>
                <option value="major">Major</option>
                <option value="hub">Hub</option>
              </select>
              <input type="number" step="0.1" min={0.1} max={10} value={demandRate} onChange={(e) => setDemandRate(Number(e.target.value))} placeholder="Demand x" className="bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
              <input type="number" min={10} max={500} value={shelterCap} onChange={(e) => setShelterCap(Number(e.target.value))} placeholder="Capacity" className="bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
            </div>
            <button type="submit" className="w-full py-2.5 rounded-lg bg-sky-500 text-white font-semibold">
              {formMode === "add" ? "Save New Stop" : "Update Stop"}
            </button>
          </form>
        </div>
      )}
    </div>
  );
};

/* 6. MAINTENANCE MANAGEMENT */
export const MaintenanceManagementView: React.FC = () => {
  const { hasRole } = useAuth();
  const [maint, setMaint] = useState<MaintenanceRecord[]>([]);
  const [buses, setBuses] = useState<BusVehicle[]>([]);
  const [showAdd, setShowAdd] = useState(false);
  const [busId, setBusId] = useState(1);
  const [issue, setIssue] = useState("brake_service");
  const [sev, setSev] = useState("medium");
  const [desc, setDesc] = useState("Scheduled preventive maintenance check");
  const [cost, setCost] = useState(180);
  const canEdit = hasRole("admin", "dispatcher");

  const load = async () => {
    const [m, b] = await Promise.all([apiClient.get<MaintenanceRecord[]>("/maintenance"), apiClient.get<BusVehicle[]>("/buses")]);
    setMaint(m.data);
    setBuses(b.data);
    if (b.data.length) setBusId(b.data[0].id);
  };
  useEffect(() => { load(); }, []);

  return (
    <div className="space-y-4">
      <div className="flex justify-between items-center">
        <div><h1 className="text-2xl font-bold">Maintenance Management</h1><p className="text-xs text-slate-400">Track vehicle inspections, driver fault reports &amp; service resolutions</p></div>
        {canEdit && <button onClick={() => setShowAdd(true)} className="px-3.5 py-2 rounded-lg bg-amber-500 text-slate-950 text-xs font-bold">+ Log Ticket</button>}
      </div>
      <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 overflow-x-auto">
        <table className="w-full text-xs text-left">
          <thead className="text-slate-400 uppercase border-b border-slate-800">
            <tr><th className="py-2">Bus</th><th className="py-2">Issue</th><th className="py-2">Severity</th><th className="py-2">Description</th><th className="py-2">Cost</th><th className="py-2">Status</th><th className="py-2">Action</th></tr>
          </thead>
          <tbody>
            {maint.map((m) => (
              <tr key={m.id} className="border-b border-slate-800/60">
                <td className="py-2 font-bold">{m.fleet_number}</td>
                <td className="py-2">{m.issue_type}</td>
                <td className="py-2">{m.severity}</td>
                <td className="py-2">{m.description}</td>
                <td className="py-2">${m.cost.toFixed(0)}</td>
                <td className="py-2">{m.status}</td>
                <td className="py-2">
                  {m.status !== "resolved" && <button disabled={!canEdit} onClick={async () => { await apiClient.patch(`/maintenance/${m.id}`, { status: "resolved" }); await load(); }} className="px-2 py-1 rounded border border-emerald-500/40 text-emerald-300 disabled:opacity-40">Resolve</button>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {showAdd && (
        <div className="fixed inset-0 z-50 bg-slate-950/75 flex items-center justify-center p-4">
          <form onSubmit={async (e) => { e.preventDefault(); await apiClient.post("/maintenance", { bus_id: busId, issue_type: issue, severity: sev, description: desc, cost }); setShowAdd(false); await load(); }} className="w-full max-w-md bg-[#121c31] border border-slate-800 rounded-2xl p-5 space-y-3 text-xs">
            <div className="flex justify-between"><h3 className="font-bold text-sm">Log Maintenance Ticket</h3><button type="button" onClick={() => setShowAdd(false)}>✕</button></div>
            <select value={busId} onChange={(e) => setBusId(Number(e.target.value))} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2">
              {buses.map((b) => <option key={b.id} value={b.id}>{b.fleet_number}</option>)}
            </select>
            <input value={issue} onChange={(e) => setIssue(e.target.value)} required className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
            <div className="grid grid-cols-2 gap-2">
              <select value={sev} onChange={(e) => setSev(e.target.value)} className="bg-[#0a101d] border border-slate-800 rounded-lg p-2"><option value="low">low</option><option value="medium">medium</option><option value="high">high</option></select>
              <input type="number" value={cost} onChange={(e) => setCost(Number(e.target.value))} className="bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
            </div>
            <input value={desc} onChange={(e) => setDesc(e.target.value)} required className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
            <button type="submit" className="w-full py-2 rounded-lg bg-amber-500 text-slate-950 font-bold">Submit Ticket</button>
          </form>
        </div>
      )}
    </div>
  );
};
