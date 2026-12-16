import React, { useEffect, useState } from "react";
import { Calendar, Download, Table as TableIcon } from "lucide-react";
import apiClient from "../api/client";
import { useAuth } from "../context/AuthContext";
import type { BusVehicle, Driver, ScheduleTrip, TransitRoute } from "../types";

export const SchedulesPage: React.FC = () => {
  const { hasRole } = useAuth();
  const [runId, setRunId] = useState<number | null>(null);
  const [runStatus, setRunStatus] = useState<string | null>(null);
  const [isPublished, setIsPublished] = useState(false);
  const [scheduleDate, setScheduleDate] = useState("2026-12-10");
  const [availableRuns, setAvailableRuns] = useState<any[]>([]);
  const [trips, setTrips] = useState<ScheduleTrip[]>([]);
  const [previewInfo, setPreviewInfo] = useState<any | null>(null);

  const [routes, setRoutes] = useState<TransitRoute[]>([]);
  const [buses, setBuses] = useState<BusVehicle[]>([]);
  const [drivers, setDrivers] = useState<Driver[]>([]);

  // Generator controls
  const [genRouteId, setGenRouteId] = useState<string>("");
  const [genDate, setGenDate] = useState("2026-12-10");
  const [startHour, setStartHour] = useState(6);
  const [endHour, setEndHour] = useState(22);
  const [minTurnaround, setMinTurnaround] = useState(8);
  const [selectedBusIds, setSelectedBusIds] = useState<number[]>([]);

  // View & table filters
  const [viewMode, setViewMode] = useState<"table" | "calendar">("table");
  const [routeFilter, setRouteFilter] = useState("");
  const [hourFilter, setHourFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");

  const [editing, setEditing] = useState<ScheduleTrip | null>(null);
  const [editBusId, setEditBusId] = useState<number>(0);
  const [editDriverId, setEditDriverId] = useState<number>(0);
  const [editStatus, setEditStatus] = useState("scheduled");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");

  const canGenerate = hasRole("admin", "dispatcher", "analyst");
  const canPublish = hasRole("admin", "dispatcher");
  const canEditTrip = hasRole("admin", "dispatcher", "driver");

  const loadTrips = async (explicitRunId?: number | null) => {
    const params: Record<string, string> = {};
    if (explicitRunId !== undefined && explicitRunId !== null) params.run_id = String(explicitRunId);
    else if (runId !== null && !previewInfo) params.run_id = String(runId);
    if (routeFilter) params.route_id = routeFilter;
    if (hourFilter) params.hour = hourFilter;
    if (statusFilter) params.status_filter = statusFilter;

    const res = await apiClient.get<{
      run_id: number | null;
      schedule_date: string | null;
      run_status: string | null;
      is_published: boolean;
      available_runs: any[];
      trips: ScheduleTrip[];
    }>("/schedules", { params });
    setRunId(res.data.run_id);
    setScheduleDate(res.data.schedule_date || genDate);
    setRunStatus(res.data.run_status);
    setIsPublished(res.data.is_published);
    setAvailableRuns(res.data.available_runs || []);
    setTrips(res.data.trips);
    setPreviewInfo(null);
  };

  useEffect(() => {
    Promise.all([
      apiClient.get<TransitRoute[]>("/routes"),
      apiClient.get<BusVehicle[]>("/buses"),
      apiClient.get<Driver[]>("/drivers"),
    ]).then(([r, b, d]) => {
      setRoutes(r.data);
      setBuses(b.data);
      setDrivers(d.data);
      const healthyIds = b.data
        .filter((x) => ["active", "on_trip", "available"].includes(x.status) && x.energy_pct >= 20)
        .map((x) => x.id);
      setSelectedBusIds(healthyIds);
    });
  }, []);

  useEffect(() => {
    loadTrips().catch((e) => setError(e.message));
  }, [routeFilter, hourFilter, statusFilter]);

  const runScheduler = async (mode: "preview" | "save" | "publish") => {
    setBusy(true);
    setError("");
    setMsg("");
    try {
      const res = await apiClient.post("/schedules/generate", {
        route_id: genRouteId ? Number(genRouteId) : null,
        schedule_date: genDate,
        start_hour: startHour,
        end_hour: endHour,
        available_bus_ids: selectedBusIds.length > 0 ? selectedBusIds : null,
        min_turnaround_min: minTurnaround,
        save_schedule: mode === "save" || mode === "publish",
        publish_schedule: mode === "publish",
      });
      const d = res.data;
      if (mode === "preview") {
        setPreviewInfo(d);
        setTrips(d.trips);
        setRunId(null);
        setRunStatus("preview");
        setIsPublished(false);
        setMsg(
          `Preview generated via OR-Tools CP-SAT (${d.trips_count} trips, ${d.buses_used} buses, ${d.drivers_used} drivers, ${d.solve_time_ms} ms). Click Save Schedule or Publish Schedule to persist.`
        );
      } else {
        setPreviewInfo(null);
        await loadTrips(d.run_id);
        setMsg(
          mode === "publish"
            ? `Schedule Run #${d.run_id} published to database (${d.trips_count} trips) — now live for Drivers and Passengers.`
            : `Schedule Run #${d.run_id} saved as Draft (${d.trips_count} trips). Click Publish Schedule when ready.`
        );
      }
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const publishCurrentDraft = async () => {
    if (!runId) return;
    setBusy(true);
    setError("");
    setMsg("");
    try {
      await apiClient.post(`/schedules/runs/${runId}/publish`);
      setMsg(`Schedule Run #${runId} published cleanly to Driver and Passenger interfaces!`);
      await loadTrips(runId);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleExportCsv = async () => {
    const res = await apiClient.get("/export/schedules.csv", {
      params: runId ? { run_id: runId } : {},
      responseType: "blob",
    });
    const url = URL.createObjectURL(new Blob([res.data]));
    const a = document.createElement("a");
    a.href = url;
    a.download = `qtransit_schedule_run_${runId ?? "latest"}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const openEdit = (t: ScheduleTrip) => {
    if (!t.id) return;
    setEditing(t);
    setEditBusId(t.bus_id || buses[0]?.id || 0);
    setEditDriverId(t.driver_id || drivers[0]?.id || 0);
    setEditStatus(t.status);
  };

  const saveEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editing?.id) return;
    try {
      await apiClient.patch(`/schedules/${editing.id}`, {
        bus_id: editBusId || null,
        driver_id: editDriverId || null,
        status: editStatus,
      });
      setEditing(null);
      await loadTrips(runId);
    } catch (err: any) {
      setError(err.message);
    }
  };

  // Apply table filters client-side when previewing
  const displayedTrips = previewInfo
    ? trips.filter((t) => {
        if (routeFilter && String(t.route_id) !== routeFilter) return false;
        if (hourFilter && String(t.time_slot_hour) !== hourFilter) return false;
        if (statusFilter && t.status !== statusFilter) return false;
        return true;
      })
    : trips;

  const calendarHours = Array.from(
    new Set(displayedTrips.map((t) => t.time_slot_hour))
  ).sort((a, b) => a - b);

  const calendarRoutes = Array.from(
    new Map(displayedTrips.map((t) => [t.route_id, { id: t.route_id, code: t.route_code, color: t.route_color }])).values()
  );

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Intelligent Bus Scheduling (OR-Tools CP-SAT)</h1>
          <p className="text-xs text-slate-400">
            {previewInfo
              ? `Unsaved Preview (${genDate}) • ${displayedTrips.length} trips`
              : `Schedule Run #${runId ?? "-"} • Date: ${scheduleDate || "-"} • Status: ${
                  isPublished ? "Published (Live to Drivers & Passengers)" : runStatus || "Draft"
                } • ${displayedTrips.length} trips`}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          {availableRuns.length > 0 && (
            <select
              value={runId ?? ""}
              onChange={(e) => e.target.value && loadTrips(Number(e.target.value))}
              className="bg-[#121c31] border border-slate-800 rounded-lg px-2.5 py-1.5"
            >
              {availableRuns.map((ar) => (
                <option key={ar.id} value={ar.id}>
                  Run #{ar.id} ({ar.is_applied ? "Published" : ar.status}) {ar.schedule_date || ""}
                </option>
              ))}
            </select>
          )}
          <div className="flex rounded-lg border border-slate-800 overflow-hidden bg-[#121c31]">
            <button
              onClick={() => setViewMode("table")}
              className={`flex items-center gap-1 px-2.5 py-1.5 ${viewMode === "table" ? "bg-sky-500/20 text-sky-300 font-semibold" : "text-slate-400"}`}
            >
              <TableIcon className="w-3.5 h-3.5" /> Table
            </button>
            <button
              onClick={() => setViewMode("calendar")}
              className={`flex items-center gap-1 px-2.5 py-1.5 ${viewMode === "calendar" ? "bg-sky-500/20 text-sky-300 font-semibold" : "text-slate-400"}`}
            >
              <Calendar className="w-3.5 h-3.5" /> Calendar View
            </button>
          </div>
          <button onClick={handleExportCsv} className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-700 hover:border-sky-400">
            <Download className="w-3.5 h-3.5" /> Export CSV
          </button>
        </div>
      </div>

      {/* OR-Tools CP-SAT Schedule Generator Controls */}
      {canGenerate && (
        <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 space-y-3 text-xs">
          <div className="flex flex-wrap justify-between items-center gap-2">
            <div>
              <h2 className="font-semibold text-sm text-sky-300">CP-SAT Constraint-Based Timetable Generator</h2>
              <p className="text-[11px] text-slate-400">
                Enforces departure/arrival intervals, minimum turnaround buffer ({minTurnaround}m), capacity vs demand, maintenance exclusions &amp; driver hours
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                disabled={busy}
                onClick={() => runScheduler("preview")}
                className="px-3.5 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-600 text-slate-100 font-semibold"
              >
                {busy ? "Solving..." : "Generate Schedule"}
              </button>
              <button
                disabled={busy}
                onClick={() => runScheduler("save")}
                className="px-3.5 py-2 rounded-lg bg-sky-500 hover:bg-sky-400 text-white font-semibold"
              >
                Save Schedule
              </button>
              {canPublish && (
                <button
                  disabled={busy}
                  onClick={() => (runId && !previewInfo && !isPublished ? publishCurrentDraft() : runScheduler("publish"))}
                  className="px-3.5 py-2 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-bold"
                >
                  {runId && !previewInfo && !isPublished ? `Publish Saved Run #${runId}` : "Publish Schedule"}
                </button>
              )}
            </div>
          </div>

          <div className="grid grid-cols-2 md:grid-cols-5 gap-2.5">
            <div>
              <label className="text-[11px] text-slate-400">Select Route</label>
              <select value={genRouteId} onChange={(e) => setGenRouteId(e.target.value)} className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2">
                <option value="">All Active Routes</option>
                {routes.map((r) => (
                  <option key={r.id} value={String(r.id)}>{r.code} — {r.name}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="text-[11px] text-slate-400">Select Date</label>
              <input type="date" value={genDate} onChange={(e) => setGenDate(e.target.value)} className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
            </div>
            <div>
              <label className="text-[11px] text-slate-400">Operating Start Hour</label>
              <select value={startHour} onChange={(e) => setStartHour(Number(e.target.value))} className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2">
                {Array.from({ length: 20 }, (_, i) => i + 4).map((h) => (
                  <option key={h} value={h}>{String(h).padStart(2, "0")}:00</option>
                ))}
              </select>
            </div>
            <div>
              <label className="text-[11px] text-slate-400">Operating End Hour</label>
              <select value={endHour} onChange={(e) => setEndHour(Number(e.target.value))} className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2">
                {Array.from({ length: 18 }, (_, i) => i + 6).map((h) => (
                  <option key={h} value={h}>{String(h).padStart(2, "0")}:00</option>
                ))}
              </select>
            </div>
            <div>
              <label className="text-[11px] text-slate-400">Min Turnaround (min)</label>
              <input type="number" min={2} max={45} value={minTurnaround} onChange={(e) => setMinTurnaround(Number(e.target.value))} className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
            </div>
          </div>

          <div>
            <div className="flex justify-between text-[11px] text-slate-400 mb-1.5">
              <span>Select Available Buses ({selectedBusIds.length} selected; maintenance/breakdown excluded by constraint)</span>
              <button
                type="button"
                onClick={() =>
                  setSelectedBusIds(
                    buses.filter((b) => ["active", "on_trip", "available"].includes(b.status) && b.energy_pct >= 20).map((b) => b.id)
                  )
                }
                className="text-sky-400 hover:underline"
              >
                Select All Healthy
              </button>
            </div>
            <div className="flex flex-wrap gap-1.5 max-h-24 overflow-y-auto">
              {buses.map((b) => {
                const blocked = ["under_maintenance", "maintenance", "breakdown", "inactive"].includes(b.status) || b.energy_pct < 20;
                const checked = selectedBusIds.includes(b.id);
                return (
                  <button
                    type="button"
                    key={b.id}
                    disabled={blocked}
                    onClick={() =>
                      setSelectedBusIds((prev) => (prev.includes(b.id) ? prev.filter((id) => id !== b.id) : [...prev, b.id]))
                    }
                    className={`px-2 py-1 rounded-lg border text-[11px] ${
                      blocked
                        ? "border-rose-500/30 text-rose-400/50 opacity-50 cursor-not-allowed"
                        : checked
                        ? "bg-sky-500/20 border-sky-500/40 text-sky-200 font-semibold"
                        : "bg-[#0a101d] border-slate-800 text-slate-400"
                    }`}
                    title={blocked ? `Excluded (${b.status})` : `${b.model} • ${b.capacity} seats`}
                  >
                    {b.fleet_number} ({b.capacity}p)
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      )}

      {msg && <div className="text-xs bg-emerald-500/15 border border-emerald-500/40 text-emerald-300 px-3 py-2 rounded-lg">{msg}</div>}
      {error && <div className="text-xs bg-rose-500/15 border border-rose-500/40 text-rose-300 px-3 py-2 rounded-lg">{error}</div>}

      {/* Filter Bar */}
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <select value={routeFilter} onChange={(e) => setRouteFilter(e.target.value)} className="bg-[#121c31] border border-slate-800 rounded-lg px-2.5 py-1.5">
          <option value="">Filter: All Routes</option>
          {routes.map((r) => (
            <option key={r.id} value={String(r.id)}>{r.code} — {r.name}</option>
          ))}
        </select>
        <select value={hourFilter} onChange={(e) => setHourFilter(e.target.value)} className="bg-[#121c31] border border-slate-800 rounded-lg px-2.5 py-1.5">
          <option value="">Filter: All Hours</option>
          {Array.from({ length: 20 }, (_, i) => i + 4).map((h) => (
            <option key={h} value={String(h)}>{String(h).padStart(2, "0")}:00</option>
          ))}
        </select>
        <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="bg-[#121c31] border border-slate-800 rounded-lg px-2.5 py-1.5">
          <option value="">Filter: All Statuses</option>
          {["scheduled", "in_progress", "completed", "delayed", "cancelled"].map((s) => (
            <option key={s} value={s}>{s}</option>
          ))}
        </select>
      </div>

      {/* TABLE VIEW OR CALENDAR-STYLE VIEW */}
      {viewMode === "table" ? (
        <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 overflow-x-auto max-h-[580px] overflow-y-auto">
          <table className="w-full text-xs text-left">
            <thead className="text-slate-400 uppercase border-b border-slate-800 sticky top-0 bg-[#121c31]">
              <tr>
                <th className="py-2 px-2">Bus Number</th>
                <th className="py-2 px-2">Driver</th>
                <th className="py-2 px-2">Route</th>
                <th className="py-2 px-2">Departure</th>
                <th className="py-2 px-2">Arrival Est.</th>
                <th className="py-2 px-2">Duration</th>
                <th className="py-2 px-2">Demand</th>
                <th className="py-2 px-2">Bus Capacity</th>
                <th className="py-2 px-2">Status</th>
                <th className="py-2 px-2">Action</th>
              </tr>
            </thead>
            <tbody>
              {displayedTrips.slice(0, 250).map((t, i) => (
                <tr key={t.id ?? `prev-${i}`} className="border-b border-slate-800/60 hover:bg-sky-500/5">
                  <td className="py-2 px-2 font-bold">{t.bus_number} <span className="text-slate-500 font-normal">({t.fuel_type})</span></td>
                  <td className="py-2 px-2">{t.driver_name}</td>
                  <td className="py-2 px-2 font-bold" style={{ color: t.route_color }}>
                    {t.route_code} <span className="text-slate-400 font-normal text-[11px]">{t.direction}</span>
                  </td>
                  <td className="py-2 px-2 font-semibold text-sky-300">{t.departure_time}</td>
                  <td className="py-2 px-2">{t.arrival_time}</td>
                  <td className="py-2 px-2">{t.trip_duration_min ?? 24} min</td>
                  <td className="py-2 px-2">{t.predicted_demand} pax</td>
                  <td className="py-2 px-2">{t.assigned_capacity} seats ({t.utilization_pct}%)</td>
                  <td className="py-2 px-2">
                    <span className="px-2 py-0.5 rounded-full bg-sky-500/15 text-sky-300">{t.status}</span>
                  </td>
                  <td className="py-2 px-2">
                    {t.id ? (
                      <button
                        disabled={!canEditTrip}
                        onClick={() => openEdit(t)}
                        className="px-2 py-1 rounded border border-slate-700 hover:border-sky-400 disabled:opacity-40"
                      >
                        Manage
                      </button>
                    ) : (
                      <span className="text-slate-500">Preview</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 overflow-x-auto">
          <h3 className="font-semibold text-sm mb-3">Calendar-Style Hourly Timetable ({scheduleDate})</h3>
          <table className="w-full text-xs text-left border-collapse">
            <thead>
              <tr className="border-b border-slate-800 text-slate-400 uppercase">
                <th className="py-2 px-2 w-20">Hour</th>
                {calendarRoutes.map((cr) => (
                  <th key={cr.id} className="py-2 px-2 min-w-[190px]" style={{ color: cr.color }}>
                    Route {cr.code}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {calendarHours.map((hr) => (
                <tr key={hr} className="border-b border-slate-800/60 align-top">
                  <td className="py-2.5 px-2 font-bold text-slate-300">{String(hr).padStart(2, "0")}:00</td>
                  {calendarRoutes.map((cr) => {
                    const cellTrips = displayedTrips.filter((t) => t.time_slot_hour === hr && t.route_id === cr.id);
                    return (
                      <td key={cr.id} className="py-2 px-2 space-y-1.5">
                        {cellTrips.map((ct, idx) => (
                          <div
                            key={ct.id ?? idx}
                            onClick={() => ct.id && canEditTrip && openEdit(ct)}
                            className="p-2 rounded-lg bg-[#0a101d] border border-slate-800 hover:border-sky-500/50 cursor-pointer"
                            style={{ borderLeftWidth: 3, borderLeftColor: cr.color }}
                          >
                            <div className="flex justify-between font-bold">
                              <span className="text-sky-300">{ct.departure_time} → {ct.arrival_time}</span>
                              <span>{ct.bus_number}</span>
                            </div>
                            <div className="text-[11px] text-slate-300 truncate">{ct.driver_name}</div>
                            <div className="text-[10px] text-slate-400">
                              {ct.trip_duration_min ?? 24}m • {ct.predicted_demand}/{ct.assigned_capacity} pax
                            </div>
                          </div>
                        ))}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {editing && (
        <div className="fixed inset-0 z-50 bg-slate-950/75 flex items-center justify-center p-4">
          <form onSubmit={saveEdit} className="w-full max-w-md bg-[#121c31] border border-slate-800 rounded-2xl p-5 space-y-3 text-xs">
            <div className="flex items-center justify-between">
              <h3 className="font-bold text-sm">Edit Trip #{editing.id} ({editing.route_code} • {editing.departure_time})</h3>
              <button type="button" onClick={() => setEditing(null)}>✕</button>
            </div>
            <div>
              <label className="block text-slate-400 mb-1">Assigned Bus</label>
              <select value={editBusId} onChange={(e) => setEditBusId(Number(e.target.value))} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2">
                {buses.map((b) => (
                  <option key={b.id} value={b.id}>{b.fleet_number} ({b.fuel_type}, cap {b.capacity})</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-slate-400 mb-1">Assigned Driver</label>
              <select value={editDriverId} onChange={(e) => setEditDriverId(Number(e.target.value))} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2">
                {drivers.map((d) => (
                  <option key={d.id} value={d.id}>{d.full_name} ({d.shift_preference})</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-slate-400 mb-1">Trip Status</label>
              <select value={editStatus} onChange={(e) => setEditStatus(e.target.value)} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2">
                {["scheduled", "in_progress", "completed", "delayed", "cancelled"].map((s) => (
                  <option key={s} value={s}>{s}</option>
                ))}
              </select>
            </div>
            <button type="submit" className="w-full py-2.5 rounded-lg bg-sky-500 hover:bg-sky-600 text-white font-semibold">
              Save Dispatch Update
            </button>
          </form>
        </div>
      )}
    </div>
  );
};
