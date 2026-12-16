import React, { useEffect, useState } from "react";
import {
  AlertOctagon,
  AlertTriangle,
  Bell,
  Clock,
  Fuel,
  History,
  LogOut,
  Map as MapIcon,
  Play,
  Square,
  Wrench,
  CalendarDays,
} from "lucide-react";
import apiClient from "../api/client";
import { formatNotificationCategory, NotificationBellDrawer } from "../components/NotificationCenter";
import { TransitMap } from "../components/TransitMap";
import { useAuth } from "../context/AuthContext";
import { ThemeToggleButton } from "../context/ThemeContext";

export const DriverDashboardPage: React.FC = () => {
  const { user, logout } = useAuth();
  const [data, setData] = useState<any>(null);
  const [activeTab, setActiveTab] = useState<"overview" | "route" | "schedule" | "vehicle">("overview");
  const [modalKind, setModalKind] = useState<null | "delay" | "breakdown" | "emergency" | "maintenance">(null);

  // Form states for driver reports
  const [delayMinutes, setDelayMinutes] = useState(12);
  const [delayType, setDelayType] = useState<"traffic_delay" | "route_disruption">("traffic_delay");
  const [delayReason, setDelayReason] = useState("Heavy intersection congestion near Central Union Hub");

  const [breakdownIssue, setBreakdownIssue] = useState("powertrain_or_inverter_fault");
  const [breakdownDesc, setBreakdownDesc] = useState("Propulsion warning light active; safe pull-over requested");

  const [emergType, setEmergType] = useState("medical_or_safety");
  const [emergDesc, setEmergDesc] = useState("Passenger medical assistance needed at upcoming stop");

  const [maintType, setMaintType] = useState("brake_service");
  const [maintDesc, setMaintDesc] = useState("");

  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const loadDashboard = async () => {
    const res = await apiClient.get("/driver/dashboard");
    setData(res.data);
  };

  useEffect(() => {
    loadDashboard().catch((e) => setError(e.message));
  }, []);

  if (!data) {
    return <div className="min-h-screen grid place-items-center bg-[#070b14] text-slate-400">Loading Bus Driver Dashboard...</div>;
  }

  const {
    driver,
    overview,
    assigned_bus,
    assigned_route,
    route_stops,
    fuel_logs,
    maintenance_records,
    trips,
    previous_trips,
    notifications,
  } = data;

  const activeTrip = trips.find((t: any) => t.status === "in_progress");
  const nextScheduledTrip = trips.find((t: any) => t.status === "scheduled" || t.status === "delayed");
  const targetTrip = activeTrip || nextScheduledTrip;

  const handleStartTrip = async (tripId?: number) => {
    const id = tripId || nextScheduledTrip?.id;
    if (!id) {
      setError("No scheduled trip available to start.");
      return;
    }
    setError("");
    setMsg("");
    setBusy(true);
    try {
      await apiClient.post(`/driver/trips/${id}/start`);
      setMsg(`Trip #${id} started! Passengers can now track your active trip live.`);
      await loadDashboard();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleEndTrip = async (tripId?: number) => {
    const id = tripId || activeTrip?.id;
    if (!id) {
      setError("No in-progress trip to complete.");
      return;
    }
    setError("");
    setMsg("");
    setBusy(true);
    try {
      await apiClient.post(`/driver/trips/${id}/end`);
      setMsg(`Trip #${id} marked completed.`);
      await loadDashboard();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const submitDelay = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await apiClient.post("/driver/report-delay", {
        trip_id: targetTrip?.id || null,
        delay_minutes: delayMinutes,
        reason: delayReason,
        report_type: delayType,
      });
      setModalKind(null);
      setMsg(`Reported +${delayMinutes}m ${delayType.replace("_", " ")} to Dispatch.`);
      await loadDashboard();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const submitBreakdown = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const res = await apiClient.post("/driver/report-breakdown", {
        trip_id: targetTrip?.id || null,
        issue_type: breakdownIssue,
        description: breakdownDesc,
      });
      setModalKind(null);
      setMsg(res.data.message);
      await loadDashboard();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const submitEmergency = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await apiClient.post("/driver/report-emergency", {
        trip_id: targetTrip?.id || null,
        emergency_type: emergType,
        description: emergDesc,
      });
      setModalKind(null);
      setMsg("URGENT emergency alert dispatched to Transport Admin.");
      await loadDashboard();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const submitMaintenance = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!assigned_bus) return;
    setBusy(true);
    setError("");
    try {
      await apiClient.post("/driver/maintenance", {
        bus_id: assigned_bus.id,
        issue_type: maintType,
        severity: "medium",
        description: maintDesc,
        cost: 0,
      });
      setModalKind(null);
      setMaintDesc("");
      setMsg("Maintenance check request logged.");
      await loadDashboard();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const markRead = async (id: number) => {
    await apiClient.post(`/driver/notifications/${id}/read`);
    await loadDashboard();
  };

  return (
    <div className="min-h-screen bg-[#070b14] text-slate-100 p-4 md:p-6">
      <div className="max-w-7xl mx-auto space-y-5">
        {/* Top Driver Profile Header */}
        <header className="flex flex-wrap items-center justify-between gap-4 bg-[#121c31] border border-slate-800 rounded-2xl p-4">
          <div className="flex items-center gap-3.5">
            {driver.profile_photo_url ? (
              <img src={driver.profile_photo_url} alt={driver.full_name} className="w-12 h-12 rounded-full object-cover border border-amber-400" />
            ) : (
              <div className="w-12 h-12 rounded-full bg-gradient-to-br from-amber-400 to-orange-500 text-slate-950 font-extrabold text-lg grid place-items-center">
                {driver.full_name.slice(0, 1).toUpperCase()}
              </div>
            )}
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="text-xl font-bold">{driver.full_name}</h1>
                <span className="px-2 py-0.5 rounded-full bg-amber-500/15 text-amber-300 border border-amber-500/30 text-xs font-semibold">
                  ID: {driver.employee_code}
                </span>
                <span className={`px-2 py-0.5 rounded-full text-xs font-semibold ${
                  overview.duty_status === "on_duty"
                    ? "bg-emerald-500/20 text-emerald-300"
                    : "bg-sky-500/20 text-sky-300"
                }`}>
                  Duty: {overview.duty_status}
                </span>
              </div>
              <p className="text-xs text-slate-400 mt-0.5">
                {driver.depot_division} • Mobile: {driver.phone} • Licence: {driver.license_number} (Exp {driver.license_expiry_date || "2030-12-31"}) • ID Ref: {driver.aadhaar_masked || "Verified"}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <span className="hidden md:inline-block px-2 py-0.5 rounded-full bg-amber-500/15 border border-amber-500/30 text-amber-300 text-[10px] font-bold">
              DEMO / SIMULATED DATA
            </span>
            <ThemeToggleButton />
            <NotificationBellDrawer onChanged={loadDashboard} />
            <div className="text-xs px-3 py-1.5 rounded-full bg-[#0a101d] border border-slate-800">
              Clock: <strong className="text-sky-400">{overview.sim_clock_time}</strong>
            </div>
            <button onClick={logout} className="flex items-center gap-1.5 px-3 py-2 rounded-lg border border-rose-500/40 text-rose-300 text-xs font-semibold hover:bg-rose-500/10">
              <LogOut className="w-3.5 h-3.5" /> Sign Out ({user?.username})
            </button>
          </div>
        </header>

        {error && <div className="text-xs bg-rose-500/15 border border-rose-500/40 text-rose-300 px-3 py-2 rounded-lg">{error}</div>}
        {msg && <div className="text-xs bg-emerald-500/15 border border-emerald-500/40 text-emerald-300 px-3 py-2 rounded-lg">{msg}</div>}

        {/* Dashboard Overview Strip */}
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
          <div className="bg-[#121c31] border border-slate-800 rounded-xl p-3.5">
            <div className="text-[11px] uppercase text-slate-400 font-semibold">Assigned Bus</div>
            <div className="text-xl font-bold text-amber-400 mt-1">
              {assigned_bus ? assigned_bus.fleet_number : driver.assigned_bus_number || "Unassigned"}
            </div>
            <div className="text-[11px] text-slate-400">
              {assigned_bus ? `${assigned_bus.model} (${assigned_bus.fuel_type})` : driver.bus_type}
            </div>
          </div>

          <div className="bg-[#121c31] border border-slate-800 rounded-xl p-3.5">
            <div className="text-[11px] uppercase text-slate-400 font-semibold">Assigned Route</div>
            <div className="text-xl font-bold text-sky-400 mt-1">
              {assigned_route ? assigned_route.code : driver.assigned_route_code || "-"}
            </div>
            <div className="text-[11px] text-slate-400 truncate">
              {assigned_route ? `${assigned_route.distance_km} km • ${assigned_route.peak_headway_min}m HW` : "Pending"}
            </div>
          </div>

          <div className="bg-[#121c31] border border-slate-800 rounded-xl p-3.5">
            <div className="text-[11px] uppercase text-slate-400 font-semibold">Today's Duty</div>
            <div className="text-xl font-bold text-violet-400 mt-1">
              {driver.hours_worked_today}h / {driver.max_daily_hours}h
            </div>
            <div className="text-[11px] text-slate-400 capitalize">
              {driver.shift_preference} shift • {overview.total_trips_today} trips
            </div>
          </div>

          <div className="bg-[#121c31] border border-slate-800 rounded-xl p-3.5">
            <div className="text-[11px] uppercase text-slate-400 font-semibold">Current Trip Status</div>
            <div className="text-xl font-bold text-emerald-400 mt-1 capitalize">
              {overview.current_trip_status.replace("_", " ")}
            </div>
            <div className="text-[11px] text-slate-400">
              {overview.current_trip_id ? `Trip #${overview.current_trip_id}` : "No active trip"}
            </div>
          </div>

          <div className="bg-[#121c31] border border-slate-800 rounded-xl p-3.5">
            <div className="text-[11px] uppercase text-slate-400 font-semibold">Next Departure</div>
            <div className="text-xl font-bold text-sky-300 mt-1">{overview.next_departure_time}</div>
            <div className="text-[11px] text-slate-400">Est. {overview.estimated_passengers_today} pax today</div>
          </div>

          <div className="bg-[#121c31] border border-slate-800 rounded-xl p-3.5">
            <div className="text-[11px] uppercase text-slate-400 font-semibold">Crowd &amp; Fuel</div>
            <div className="text-xl font-bold text-amber-300 mt-1">
              {assigned_bus ? `${assigned_bus.crowd_occupancy_pct}%` : "-"} load
            </div>
            <div className="text-[11px] text-slate-400">
              {assigned_bus ? `${assigned_bus.energy_pct}% ${assigned_bus.fuel_type === "Electric" ? "SOC" : "Fuel"}` : "-"}
            </div>
          </div>
        </div>

        {/* 7 Functional Driver Trip Control Buttons */}
        <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4">
          <div className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-3">
            Driver Trip &amp; Incident Controls
          </div>
          <div className="flex flex-wrap gap-2.5 text-xs font-bold">
            <button
              disabled={busy || !nextScheduledTrip || Boolean(activeTrip)}
              onClick={() => handleStartTrip()}
              className="flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-emerald-500 hover:bg-emerald-600 disabled:opacity-40 text-slate-950"
            >
              <Play className="w-4 h-4" /> Start Trip
            </button>
            <button
              disabled={busy || !activeTrip}
              onClick={() => handleEndTrip()}
              className="flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-sky-500 hover:bg-sky-600 disabled:opacity-40 text-white"
            >
              <Square className="w-4 h-4" /> End Trip
            </button>
            <button
              onClick={() => setModalKind("delay")}
              className="flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-amber-500/20 border border-amber-500/40 text-amber-300 hover:bg-amber-500/30"
            >
              <Clock className="w-4 h-4" /> Report Delay
            </button>
            <button
              onClick={() => setModalKind("breakdown")}
              className="flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-rose-500/20 border border-rose-500/40 text-rose-300 hover:bg-rose-500/30"
            >
              <AlertTriangle className="w-4 h-4" /> Report Breakdown
            </button>
            <button
              onClick={() => setModalKind("emergency")}
              className="flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-rose-600 hover:bg-rose-700 text-white"
            >
              <AlertOctagon className="w-4 h-4" /> Report Emergency
            </button>
            <button
              onClick={() => setActiveTab("route")}
              className={`flex items-center gap-1.5 px-4 py-2.5 rounded-xl border ${
                activeTab === "route" ? "border-sky-400 text-sky-400 bg-sky-500/10" : "border-slate-700 text-slate-200"
              }`}
            >
              <MapIcon className="w-4 h-4" /> View Route
            </button>
            <button
              onClick={() => setActiveTab("schedule")}
              className={`flex items-center gap-1.5 px-4 py-2.5 rounded-xl border ${
                activeTab === "schedule" ? "border-sky-400 text-sky-400 bg-sky-500/10" : "border-slate-700 text-slate-200"
              }`}
            >
              <CalendarDays className="w-4 h-4" /> View Schedule
            </button>
          </div>
        </div>

        {/* Navigation Tabs */}
        <div className="flex flex-wrap gap-2 border-b border-slate-800 pb-2 text-xs font-semibold">
          {[
            ["overview", "Overview & Notifications"],
            ["route", `Route Map & Upcoming Stops (${route_stops.length})`],
            ["schedule", `Daily Timetable (${trips.length}) & History`],
            ["vehicle", "Bus, Fuel & Maintenance Status"],
          ].map(([key, label]) => (
            <button
              key={key}
              onClick={() => setActiveTab(key as any)}
              className={`px-3.5 py-2 rounded-lg transition ${
                activeTab === key ? "bg-sky-500/15 text-sky-400 border border-sky-500/30" : "text-slate-400 hover:text-slate-200"
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        {/* TAB 1: OVERVIEW & NOTIFICATIONS */}
        {activeTab === "overview" && (
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            <div className="lg:col-span-2 bg-[#121c31] border border-slate-800 rounded-xl p-4 space-y-3">
              <h2 className="font-semibold text-sm">Upcoming Stops &amp; Estimated Arrival Times</h2>
              <div className="overflow-x-auto">
                <table className="w-full text-xs text-left">
                  <thead className="text-slate-400 uppercase border-b border-slate-800">
                    <tr>
                      <th className="py-2">#</th>
                      <th className="py-2">Stop</th>
                      <th className="py-2">Zone</th>
                      <th className="py-2">Waiting Pax</th>
                      <th className="py-2">ETA</th>
                      <th className="py-2">Est. Arrival</th>
                    </tr>
                  </thead>
                  <tbody>
                    {route_stops.map((st: any) => (
                      <tr key={st.id} className={`border-b border-slate-800/60 ${st.is_next_stop ? "bg-amber-500/10" : ""}`}>
                        <td className="py-2 font-bold">{st.sequence_order}</td>
                        <td className="py-2 font-semibold">
                          {st.code} — {st.name}{" "}
                          {st.is_next_stop && <span className="ml-1 px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-300 text-[10px]">NEXT</span>}
                        </td>
                        <td className="py-2 text-slate-400">{st.zone}</td>
                        <td className="py-2">{st.waiting_passengers}</td>
                        <td className="py-2 text-sky-400 font-semibold">{st.eta_minutes} min</td>
                        <td className="py-2 font-bold">{st.estimated_arrival_time}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 space-y-3">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Bell className="w-4 h-4 text-sky-400" />
                  <h2 className="font-semibold text-sm">
                    Driver Notifications ({data.unread_notifications_count ?? notifications.filter((n: any) => !n.is_read).length} unread)
                  </h2>
                </div>
                {(data.unread_notifications_count ?? 0) > 0 && (
                  <button
                    onClick={async () => { await apiClient.post("/notifications/read-all"); await loadDashboard(); }}
                    className="text-[11px] text-sky-400 hover:underline"
                  >
                    Mark All Read
                  </button>
                )}
              </div>
              <div className="space-y-2 max-h-72 overflow-y-auto">
                {notifications.length === 0 ? (
                  <p className="text-xs text-slate-400">No schedule or assignment notifications.</p>
                ) : (
                  notifications.map((n: any) => (
                    <div key={n.id} className={`p-3 rounded-lg bg-[#0a101d] border border-slate-800 text-xs space-y-1 ${n.is_read ? "opacity-60" : "border-l-4 border-l-sky-400"}`}>
                      <div className="flex items-center justify-between gap-2">
                        <div>
                          <span className="inline-block px-1.5 py-0.5 rounded bg-slate-800 text-slate-300 text-[10px] mr-1.5">
                            {formatNotificationCategory(n.category)}
                          </span>
                          <strong className="text-slate-200">{n.title}</strong>
                        </div>
                        {!n.is_read && (
                          <button onClick={() => markRead(n.id)} className="text-[11px] text-sky-400 hover:underline shrink-0">
                            Mark Read
                          </button>
                        )}
                      </div>
                      <p className="text-slate-400">{n.message}</p>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
        )}

        {/* TAB 2: ROUTE MAP & STOPS */}
        {activeTab === "route" && (
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            <div className="lg:col-span-2 bg-[#121c31] border border-slate-800 rounded-xl p-4 space-y-3">
              <h2 className="font-semibold text-sm">
                Assigned Route Map: {assigned_route?.code} — {assigned_route?.name}
              </h2>
              <TransitMap
                stops={route_stops || []}
                routes={assigned_route ? [{ ...assigned_route, fare_amount: 2.5, is_active: true, stop_sequence_json: route_stops.map((s: any) => s.id) }] : []}
                buses={assigned_bus ? [{ ...assigned_bus, assigned_route_id: assigned_route?.id || null, direction: 1 }] : []}
                incidents={[]}
                routeFilter="all"
              />
            </div>
            <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 space-y-2.5 max-h-[500px] overflow-y-auto">
              <h2 className="font-semibold text-sm">All Route Stops &amp; ETAs</h2>
              {route_stops.map((st: any) => (
                <div key={st.id} className="p-2.5 rounded-lg bg-[#0a101d] border border-slate-800 text-xs flex justify-between items-center">
                  <div>
                    <div className="font-bold">{st.sequence_order}. {st.code} — {st.name}</div>
                    <div className="text-slate-400">{st.zone} ({st.hub_type}) • Waiting: {st.waiting_passengers}</div>
                  </div>
                  <div className="text-right">
                    <div className="font-bold text-sky-400">{st.estimated_arrival_time}</div>
                    <div className="text-[11px] text-slate-400">in {st.eta_minutes}m</div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* TAB 3: COMPLETE DAILY TIMETABLE & HISTORY */}
        {activeTab === "schedule" && (
          <div className="space-y-4">
            <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 overflow-x-auto">
              <h2 className="font-semibold text-sm mb-3">Complete Daily Timetable ({trips.length} Trips)</h2>
              <table className="w-full text-xs text-left">
                <thead className="text-slate-400 uppercase border-b border-slate-800">
                  <tr>
                    <th className="py-2">Trip</th>
                    <th className="py-2">Start Time</th>
                    <th className="py-2">End Time</th>
                    <th className="py-2">Direction</th>
                    <th className="py-2">Est. Pax / Cap</th>
                    <th className="py-2">Crowd Occupancy</th>
                    <th className="py-2">Status</th>
                    <th className="py-2">Controls</th>
                  </tr>
                </thead>
                <tbody>
                  {trips.map((t: any) => (
                    <tr key={t.id} className="border-b border-slate-800/60">
                      <td className="py-2 font-bold">#{t.id}</td>
                      <td className="py-2 font-semibold">{t.departure_time}</td>
                      <td className="py-2">{t.arrival_time}</td>
                      <td className="py-2 capitalize">{t.direction}</td>
                      <td className="py-2">{t.predicted_demand} / {t.assigned_capacity}</td>
                      <td className="py-2 text-amber-300 font-semibold">{t.crowd_occupancy_pct}%</td>
                      <td className="py-2"><span className="px-2 py-0.5 rounded-full bg-sky-500/15 text-sky-300">{t.status}</span></td>
                      <td className="py-2 flex gap-1.5">
                        <button disabled={busy || t.status === "in_progress" || t.status === "completed"} onClick={() => handleStartTrip(t.id)} className="px-2 py-1 rounded bg-emerald-500/20 text-emerald-300 disabled:opacity-35">Start</button>
                        <button disabled={busy || t.status !== "in_progress"} onClick={() => handleEndTrip(t.id)} className="px-2 py-1 rounded bg-sky-500/20 text-sky-300 disabled:opacity-35">End</button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <History className="w-4 h-4 text-violet-400" />
                  <h2 className="font-semibold text-sm">Previous Trips &amp; Performance History</h2>
                </div>
                <div className="flex gap-4 text-xs">
                  <span>Completed: <strong className="text-emerald-400">{overview.completed_trips_count}</strong></span>
                  <span>Delayed: <strong className="text-amber-400">{overview.delayed_trips_count}</strong></span>
                  <span>On-Time Rate: <strong className="text-sky-400">{overview.on_time_rate_pct}%</strong></span>
                </div>
              </div>
              {previous_trips.length === 0 ? (
                <p className="text-xs text-slate-400">Complete or update trips to build your shift performance history.</p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-xs text-left">
                    <thead className="text-slate-400 uppercase border-b border-slate-800">
                      <tr>
                        <th className="py-2">Trip</th>
                        <th className="py-2">Window</th>
                        <th className="py-2">Direction</th>
                        <th className="py-2">Passengers</th>
                        <th className="py-2">Final Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {previous_trips.map((pt: any) => (
                        <tr key={pt.id} className="border-b border-slate-800/60">
                          <td className="py-2 font-bold">#{pt.id}</td>
                          <td className="py-2">{pt.departure_time} → {pt.arrival_time}</td>
                          <td className="py-2">{pt.direction}</td>
                          <td className="py-2">{pt.predicted_demand}</td>
                          <td className="py-2 capitalize">{pt.status}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        )}

        {/* TAB 4: BUS, FUEL & MAINTENANCE */}
        {activeTab === "vehicle" && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 space-y-3">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Fuel className="w-4 h-4 text-emerald-400" />
                  <h2 className="font-semibold text-sm">Assigned Bus &amp; Fuel Telemetry</h2>
                </div>
                <span className="text-xs text-slate-400">Odometer: {assigned_bus?.odometer_km?.toFixed(0) || "-"} km</span>
              </div>
              {assigned_bus && (
                <div className="grid grid-cols-2 gap-2 text-xs bg-[#0a101d] border border-slate-800 rounded-lg p-3">
                  <div><strong>Fleet #:</strong> {assigned_bus.fleet_number}</div>
                  <div><strong>Reg #:</strong> {driver.bus_registration_number || "-"}</div>
                  <div><strong>Model:</strong> {assigned_bus.model}</div>
                  <div><strong>Fuel Type:</strong> {assigned_bus.fuel_type}</div>
                  <div><strong>Capacity:</strong> {assigned_bus.capacity} seats/standing</div>
                  <div><strong>Current Energy:</strong> {assigned_bus.energy_pct}%</div>
                </div>
              )}
              <table className="w-full text-xs text-left">
                <thead className="text-slate-400 uppercase border-b border-slate-800">
                  <tr>
                    <th className="py-2">Distance</th>
                    <th className="py-2">Energy Used</th>
                    <th className="py-2">Cost</th>
                    <th className="py-2">CO₂</th>
                  </tr>
                </thead>
                <tbody>
                  {fuel_logs.map((f: any) => (
                    <tr key={f.id} className="border-b border-slate-800/60">
                      <td className="py-2">{f.distance_km} km</td>
                      <td className="py-2">{f.energy_consumed} {f.energy_unit}</td>
                      <td className="py-2">${f.energy_cost.toFixed(2)}</td>
                      <td className="py-2">{f.co2_kg} kg</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 space-y-3">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Wrench className="w-4 h-4 text-amber-400" />
                  <h2 className="font-semibold text-sm">Maintenance &amp; Service Status</h2>
                </div>
                <button onClick={() => setModalKind("maintenance")} className="px-2.5 py-1 rounded-lg bg-amber-500/20 text-amber-300 text-xs font-semibold">
                  + Log Check
                </button>
              </div>
              {maintenance_records.length === 0 ? (
                <p className="text-xs text-slate-400">No open maintenance tickets for your assigned vehicle.</p>
              ) : (
                <div className="space-y-2">
                  {maintenance_records.map((m: any) => (
                    <div key={m.id} className="p-3 rounded-lg bg-[#0a101d] border border-slate-800 text-xs space-y-1">
                      <div className="flex justify-between">
                        <strong className="uppercase">{m.issue_type}</strong>
                        <span className="px-2 py-0.5 rounded-full bg-sky-500/15 text-sky-300">{m.status}</span>
                      </div>
                      <p className="text-slate-400">{m.description}</p>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}
      </div>

      {/* MODALS FOR DELAY / BREAKDOWN / EMERGENCY / MAINTENANCE */}
      {modalKind && (
        <div className="fixed inset-0 z-50 bg-slate-950/75 flex items-center justify-center p-4">
          <div className="w-full max-w-md bg-[#121c31] border border-slate-800 rounded-2xl p-5 space-y-4 text-xs">
            <div className="flex justify-between items-center">
              <h3 className="font-bold text-sm">
                {modalKind === "delay" && "Report Traffic Delay / Route Disruption"}
                {modalKind === "breakdown" && "Report Bus Breakdown (Triggers Rescheduling)"}
                {modalKind === "emergency" && "Report Urgent Emergency"}
                {modalKind === "maintenance" && "Log Vehicle Maintenance Issue"}
              </h3>
              <button onClick={() => setModalKind(null)}>✕</button>
            </div>

            {modalKind === "delay" && (
              <form onSubmit={submitDelay} className="space-y-3">
                <select value={delayType} onChange={(e) => setDelayType(e.target.value as any)} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5">
                  <option value="traffic_delay">Traffic Delay</option>
                  <option value="route_disruption">Route Disruption / Detour</option>
                </select>
                <div>
                  <label className="block text-slate-400 mb-1">Estimated Delay (minutes)</label>
                  <input type="number" min={2} max={90} value={delayMinutes} onChange={(e) => setDelayMinutes(Number(e.target.value))} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5" />
                </div>
                <textarea required rows={3} value={delayReason} onChange={(e) => setDelayReason(e.target.value)} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5" />
                <button type="submit" disabled={busy} className="w-full py-2.5 rounded-lg bg-amber-500 text-slate-950 font-bold">Submit Delay Report</button>
              </form>
            )}

            {modalKind === "breakdown" && (
              <form onSubmit={submitBreakdown} className="space-y-3">
                <p className="text-amber-300 bg-amber-500/10 border border-amber-500/30 rounded-lg p-2.5">
                  Reporting a breakdown takes the bus offline, alerts the Transport Admin, and automatically runs OR-Tools CP-SAT dynamic rescheduling for remaining buses.
                </p>
                <input value={breakdownIssue} onChange={(e) => setBreakdownIssue(e.target.value)} required className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5" />
                <textarea required rows={3} value={breakdownDesc} onChange={(e) => setBreakdownDesc(e.target.value)} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5" />
                <button type="submit" disabled={busy} className="w-full py-2.5 rounded-lg bg-rose-500 text-white font-bold">Report Breakdown &amp; Trigger Reschedule</button>
              </form>
            )}

            {modalKind === "emergency" && (
              <form onSubmit={submitEmergency} className="space-y-3">
                <select value={emergType} onChange={(e) => setEmergType(e.target.value)} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5">
                  <option value="medical_or_safety">Medical / Passenger Safety</option>
                  <option value="road_accident">Road Accident / Collision</option>
                  <option value="severe_hazard">Severe Weather / Road Hazard</option>
                </select>
                <textarea required rows={3} value={emergDesc} onChange={(e) => setEmergDesc(e.target.value)} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5" />
                <button type="submit" disabled={busy} className="w-full py-2.5 rounded-lg bg-rose-600 text-white font-bold">Dispatch Urgent Emergency Alert</button>
              </form>
            )}

            {modalKind === "maintenance" && (
              <form onSubmit={submitMaintenance} className="space-y-3">
                <select value={maintType} onChange={(e) => setMaintType(e.target.value)} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5">
                  <option value="brake_service">Brake Service</option>
                  <option value="battery_thermal_check">Battery / Energy Fault</option>
                  <option value="hvac">HVAC / Doors</option>
                  <option value="tire_replacement">Tire / Suspension</option>
                </select>
                <textarea required rows={3} value={maintDesc} onChange={(e) => setMaintDesc(e.target.value)} placeholder="Describe maintenance issue..." className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5" />
                <button type="submit" disabled={busy} className="w-full py-2.5 rounded-lg bg-amber-500 text-slate-950 font-bold">Submit Maintenance Request</button>
              </form>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
