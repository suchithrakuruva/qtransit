import React, { useEffect, useState } from "react";
import {
  AlertTriangle,
  Bus,
  Clock,
  Compass,
  History,
  LogOut,
  MapPin,
  RefreshCw,
  Search,
  Star,
} from "lucide-react";
import apiClient from "../api/client";
import { formatNotificationCategory, NotificationBellDrawer } from "../components/NotificationCenter";
import { RouteNavigationPanel } from "../components/RouteNavigationPanel";
import { useAuth } from "../context/AuthContext";
import { ThemeToggleButton } from "../context/ThemeContext";

export const PassengerDashboardPage: React.FC = () => {
  const { user, logout } = useAuth();
  const [data, setData] = useState<any>(null);
  const [activeTab, setActiveTab] = useState<"explore" | "routes" | "map" | "alerts">("explore");

  // Search inputs
  const [busNumberQuery, setBusNumberQuery] = useState("");
  const [fromStopId, setFromStopId] = useState<string>("");
  const [toStopId, setToStopId] = useState<string>("");
  const [travelDate, setTravelDate] = useState(new Date().toISOString().slice(0, 10));
  const [preferredTime, setPreferredTime] = useState("08:00");
  const [searchResults, setSearchResults] = useState<{ matches: any[]; alternative_buses: any[] } | null>(null);
  const [searching, setSearching] = useState(false);

  // Route search & stop upcoming
  const [routeSearch, setRouteSearch] = useState("");
  const [expandedRouteId, setExpandedRouteId] = useState<number | null>(null);
  const [selectedStopUpcoming, setSelectedStopUpcoming] = useState<any>(null);

  // Map selection
  const [routeFilter, setRouteFilter] = useState("all");
  const [selectedBusInfo, setSelectedBusInfo] = useState<{ busId: number; busNumber: string; routeId: number; routeName: string } | null>(null);

  const [error, setError] = useState("");

  const loadDashboard = async () => {
    const res = await apiClient.get("/passenger/dashboard");
    setData(res.data);
    if (!fromStopId && res.data.stops?.length >= 2) {
      setFromStopId(String(res.data.stops[0].id));
      setToStopId(String(res.data.stops[1].id));
    }
  };

  useEffect(() => {
    loadDashboard().catch((e) => setError(e.message));
  }, []);

  const runSearch = async (overrides?: {
    bus_number?: string;
    from_stop_id?: string;
    to_stop_id?: string;
    travel_date?: string;
    preferred_time?: string;
  }) => {
    setSearching(true);
    setError("");
    try {
      const bn = overrides?.bus_number !== undefined ? overrides.bus_number : busNumberQuery;
      const fs = overrides?.from_stop_id !== undefined ? overrides.from_stop_id : fromStopId;
      const ts = overrides?.to_stop_id !== undefined ? overrides.to_stop_id : toStopId;
      const td = overrides?.travel_date !== undefined ? overrides.travel_date : travelDate;
      const pt = overrides?.preferred_time !== undefined ? overrides.preferred_time : preferredTime;

      const params: Record<string, string> = { travel_date: td, preferred_time: pt };
      if (bn.trim()) params.bus_number = bn.trim();
      if (fs && !bn.trim()) params.from_stop_id = fs;
      if (ts && !bn.trim()) params.to_stop_id = ts;

      const res = await apiClient.get("/passenger/search", { params });
      setSearchResults(res.data);
      await loadDashboard();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setSearching(false);
    }
  };

  const inspectStop = async (stopId: number) => {
    try {
      const res = await apiClient.get(`/passenger/stops/${stopId}/upcoming`);
      setSelectedStopUpcoming(res.data);
    } catch (err: any) {
      setError(err.message);
    }
  };

  const toggleFavourite = async (routeId: number, isFav: boolean) => {
    try {
      if (isFav) {
        await apiClient.delete(`/passenger/favourites/${routeId}`);
      } else {
        await apiClient.post(`/passenger/favourites/${routeId}`);
      }
      await loadDashboard();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const selectBusOnMap = (busId: number, busNumber: string, routeId: number, routeName: string) => {
    setSelectedBusInfo({ busId, busNumber, routeId, routeName });
    setRouteFilter(String(routeId));
    setActiveTab("map");
  };

  if (!data) {
    return <div className="min-h-screen grid place-items-center bg-[#070b14] text-slate-400">Loading Passenger Hub...</div>;
  }

  const {
    profile,
    routes,
    favourite_routes,
    recent_searches,
    previous_journeys,
    service_alerts,
    active_trips,
    stops,
    active_buses,
  } = data;

  const filteredRoutes = routes.filter((r: any) => {
    const q = routeSearch.trim().toLowerCase();
    if (!q) return true;
    return (
      r.code.toLowerCase().includes(q) ||
      r.name.toLowerCase().includes(q) ||
      (r.stops || []).some((s: any) => s.name.toLowerCase().includes(q))
    );
  });

  const crowdBadge = (level: string) =>
    level === "Full"
      ? "bg-rose-600/25 text-rose-200 border border-rose-500/40"
      : level === "High"
      ? "bg-orange-500/20 text-orange-300"
      : level === "Moderate"
      ? "bg-amber-500/20 text-amber-300"
      : "bg-emerald-500/20 text-emerald-300";

  return (
    <div className="min-h-screen bg-[#070b14] text-slate-100 pb-10">
      <div className="max-w-5xl mx-auto p-4 space-y-4">
        {/* Welcome Header */}
        <header className="bg-gradient-to-r from-[#121c31] to-[#0f2233] border border-slate-800 rounded-2xl p-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            {profile.profile_photo_url ? (
              <img src={profile.profile_photo_url} alt={profile.full_name} className="w-11 h-11 rounded-full object-cover border border-emerald-400" />
            ) : (
              <div className="w-11 h-11 rounded-full bg-emerald-500 text-slate-950 font-extrabold text-lg grid place-items-center">
                {profile.full_name.slice(0, 1).toUpperCase()}
              </div>
            )}
            <div>
              <h1 className="text-lg md:text-xl font-bold">Welcome back, {profile.full_name}</h1>
              <p className="text-xs text-slate-300">
                Pass: <span className="capitalize font-semibold text-emerald-300">{profile.pass_type}</span> ({profile.card_number}) • Wallet:{" "}
                <strong className="text-emerald-400">${profile.wallet_balance.toFixed(2)}</strong> • {profile.total_trips} rides
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <span className="hidden md:inline-block px-2 py-0.5 rounded-full bg-amber-500/15 border border-amber-500/30 text-amber-300 text-[10px] font-bold">
              DEMO / SIMULATED DATA
            </span>
            <ThemeToggleButton />
            <NotificationBellDrawer accentClass="text-emerald-400" onChanged={loadDashboard} />
            <button onClick={loadDashboard} className="p-2 rounded-lg border border-slate-700 hover:border-emerald-400 text-slate-300" title="Refresh">
              <RefreshCw className="w-4 h-4" />
            </button>
            <button onClick={logout} className="flex items-center gap-1.5 px-3 py-2 rounded-lg border border-rose-500/40 text-rose-300 text-xs font-semibold">
              <LogOut className="w-3.5 h-3.5" /> Sign Out ({user?.username})
            </button>
          </div>
        </header>

        {/* Service Alert Banner (if any active disruption) */}
        {service_alerts.length > 0 && (
          <div className="bg-amber-500/10 border border-amber-500/35 rounded-xl p-3 flex items-start justify-between gap-3 text-xs">
            <div className="flex items-start gap-2.5">
              <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
              <div>
                <strong className="text-amber-300">{service_alerts[0].title} ({service_alerts[0].route_code}):</strong>{" "}
                <span className="text-slate-200">{service_alerts[0].message}</span>
              </div>
            </div>
            <button onClick={() => setActiveTab("alerts")} className="text-amber-300 font-semibold shrink-0 underline">
              All Alerts ({service_alerts.length})
            </button>
          </div>
        )}

        {error && <div className="text-xs bg-rose-500/15 border border-rose-500/40 text-rose-300 px-3 py-2 rounded-lg">{error}</div>}

        {/* Mobile-Friendly Navigation Tabs */}
        <nav className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs font-semibold">
          {[
            ["explore", "Search & Nearby", Search],
            ["routes", `Routes & Favs (${favourite_routes.length})`, Star],
            ["map", "Live Bus Map", Compass],
            ["alerts", `Notifications (${data.unread_notifications_count ?? service_alerts.length}) & Trips`, History],
          ].map(([key, label, Icon]: any) => (
            <button
              key={key}
              onClick={() => setActiveTab(key)}
              className={`flex items-center justify-center gap-1.5 py-2.5 px-3 rounded-xl border transition ${
                activeTab === key
                  ? "bg-emerald-500/15 border-emerald-500/40 text-emerald-300"
                  : "bg-[#121c31] border-slate-800 text-slate-400 hover:text-slate-200"
              }`}
            >
              <Icon className="w-4 h-4" />
              <span>{label}</span>
            </button>
          ))}
        </nav>

        {/* TAB 1: SEARCH BUSES & NEARBY STOPS / BUSES */}
        {activeTab === "explore" && (
          <div className="space-y-4">
            {/* Bus Search Form */}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                runSearch();
              }}
              className="bg-[#121c31] border border-slate-800 rounded-2xl p-4 space-y-3 text-xs"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-sm font-bold flex items-center gap-2">
                  <Search className="w-4 h-4 text-emerald-400" /> Find Your Bus
                </h2>
                <span className="text-[11px] text-slate-400">Search by From/To stop or Bus Number</span>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-2.5">
                <div>
                  <label className="block text-slate-400 mb-1">From Location</label>
                  <select value={fromStopId} onChange={(e) => setFromStopId(e.target.value)} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5">
                    {stops.map((s: any) => (
                      <option key={s.id} value={String(s.id)}>{s.code} — {s.name}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-slate-400 mb-1">To Location</label>
                  <select value={toStopId} onChange={(e) => setToStopId(e.target.value)} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5">
                    {stops.map((s: any) => (
                      <option key={s.id} value={String(s.id)}>{s.code} — {s.name}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-slate-400 mb-1">Travel Date</label>
                  <input type="date" value={travelDate} onChange={(e) => setTravelDate(e.target.value)} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5" />
                </div>
                <div>
                  <label className="block text-slate-400 mb-1">Preferred Departure</label>
                  <input type="time" value={preferredTime} onChange={(e) => setPreferredTime(e.target.value)} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5" />
                </div>
                <div>
                  <label className="block text-slate-400 mb-1">Or Bus Number</label>
                  <input value={busNumberQuery} onChange={(e) => setBusNumberQuery(e.target.value)} placeholder="e.g. QT-101" className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5" />
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="text-slate-400">Recent:</span>
                  {recent_searches.map((rs: any) => (
                    <button
                      key={rs.id}
                      type="button"
                      onClick={() => {
                        if (rs.query_type === "bus_number" && rs.bus_number) {
                          setBusNumberQuery(rs.bus_number);
                          runSearch({ bus_number: rs.bus_number });
                        } else if (rs.from_stop_id && rs.to_stop_id) {
                          setBusNumberQuery("");
                          setFromStopId(String(rs.from_stop_id));
                          setToStopId(String(rs.to_stop_id));
                          runSearch({
                            bus_number: "",
                            from_stop_id: String(rs.from_stop_id),
                            to_stop_id: String(rs.to_stop_id),
                            preferred_time: rs.preferred_time || "08:00",
                          });
                        }
                      }}
                      className="px-2.5 py-1 rounded-full bg-[#0a101d] border border-slate-800 hover:border-emerald-400 text-[11px] text-slate-300"
                    >
                      {rs.query_type === "bus_number" ? `Bus ${rs.bus_number}` : `${rs.from_stop_name} → ${rs.to_stop_name}`}
                    </button>
                  ))}
                </div>
                <button type="submit" disabled={searching} className="px-5 py-2.5 rounded-xl bg-emerald-500 hover:bg-emerald-600 text-slate-950 font-bold">
                  {searching ? "Searching..." : "Search Buses"}
                </button>
              </div>
            </form>

            {/* Search Results */}
            {searchResults && (
              <div className="space-y-3">
                <div className="bg-[#121c31] border border-slate-800 rounded-2xl p-4 space-y-3">
                  <h3 className="text-sm font-bold">
                    Matching Buses ({searchResults.matches.length})
                  </h3>
                  {searchResults.matches.length === 0 ? (
                    <p className="text-xs text-slate-400">
                      No direct single-route matches for that time window. Check alternative buses below or adjust your departure time.
                    </p>
                  ) : (
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                      {searchResults.matches.slice(0, 8).map((m: any) => (
                        <div key={m.trip_id} className="bg-[#0a101d] border border-slate-800 rounded-xl p-3.5 text-xs space-y-2">
                          <div className="flex items-center justify-between">
                            <div>
                              <span className="font-bold text-sm text-white">{m.bus_number}</span>{" "}
                              <span className="font-semibold" style={{ color: m.route_color }}>• {m.route_code}</span>
                            </div>
                            <span className={`px-2 py-0.5 rounded-full font-semibold ${
                              m.service_status.includes("Delayed") ? "bg-rose-500/20 text-rose-300" : "bg-emerald-500/20 text-emerald-300"
                            }`}>
                              {m.service_status}
                            </span>
                          </div>
                          <div className="text-slate-300 truncate">{m.route_name}</div>
                          <div className="grid grid-cols-2 gap-1.5 text-slate-400">
                            <div>Departs: <strong className="text-slate-100">{m.departure_time}</strong></div>
                            <div>Arrives Est: <strong className="text-slate-100">{m.arrival_estimate}</strong></div>
                            <div>Duration: <strong className="text-slate-100">{m.estimated_journey_duration_min} min</strong> ({m.number_of_stops} stops)</div>
                            <div>Seats Free: <strong className="text-emerald-400">{m.available_capacity}</strong> / {m.capacity}</div>
                          </div>
                          <div className="flex items-center justify-between pt-1">
                            <span className={`px-2 py-0.5 rounded-full ${crowdBadge(m.crowd_level)}`}>
                              Occupancy: {m.current_occupancy}/{m.capacity} ({m.crowd_level} Crowd)
                            </span>
                            <button
                              onClick={() => selectBusOnMap(m.bus_id, m.bus_number, m.route_id, m.route_name)}
                              className="px-3 py-1.5 rounded-lg bg-sky-500 hover:bg-sky-600 text-white font-semibold"
                            >
                              Show Route on Map
                            </button>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {searchResults.alternative_buses.length > 0 && (
                  <div className="bg-[#121c31] border border-slate-800 rounded-2xl p-4 space-y-2.5">
                    <h3 className="text-sm font-bold text-sky-300">Alternative Buses Serving Your Stops</h3>
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                      {searchResults.alternative_buses.slice(0, 4).map((a: any) => (
                        <div key={a.trip_id} className="bg-[#0a101d] border border-slate-800 rounded-xl p-3 text-xs flex items-center justify-between gap-2">
                          <div>
                            <strong>{a.bus_number} ({a.route_code})</strong> • {a.departure_time} → {a.arrival_estimate}
                            <div className="text-slate-400">{a.available_capacity} seats free • {a.service_status}</div>
                          </div>
                          <button
                            onClick={() => selectBusOnMap(a.bus_id, a.bus_number, a.route_id, a.route_name)}
                            className="px-2.5 py-1.5 rounded-lg border border-sky-500/40 text-sky-300 font-semibold shrink-0"
                          >
                            View Map
                          </button>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}

            {/* Nearby Stops + Upcoming Buses at Selected Stop & Nearby Buses */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <div className="bg-[#121c31] border border-slate-800 rounded-2xl p-4 space-y-3">
                <h2 className="text-sm font-bold flex items-center gap-2">
                  <MapPin className="w-4 h-4 text-sky-400" /> Nearby Bus Stops (Tap for Upcoming Buses)
                </h2>
                <div className="space-y-2 max-h-72 overflow-y-auto">
                  {stops.map((s: any) => (
                    <button
                      key={s.id}
                      onClick={() => inspectStop(s.id)}
                      className={`w-full text-left p-2.5 rounded-xl bg-[#0a101d] border text-xs flex items-center justify-between transition ${
                        selectedStopUpcoming?.stop?.id === s.id ? "border-sky-400" : "border-slate-800 hover:border-slate-600"
                      }`}
                    >
                      <div>
                        <div className="font-bold">{s.code} — {s.name}</div>
                        <div className="text-slate-400">{s.zone} • {s.routes_count} routes • {s.waiting_passengers} waiting</div>
                      </div>
                      <span className="text-sky-400 font-semibold">{s.distance_km} km</span>
                    </button>
                  ))}
                </div>

                {selectedStopUpcoming && (
                  <div className="bg-[#0a101d] border border-sky-500/40 rounded-xl p-3 space-y-2 text-xs">
                    <div className="font-bold text-sky-300">
                      Upcoming Buses at {selectedStopUpcoming.stop.code} — {selectedStopUpcoming.stop.name}
                    </div>
                    {selectedStopUpcoming.upcoming_buses.length === 0 ? (
                      <div className="text-slate-400">No active buses currently approaching this stop.</div>
                    ) : (
                      selectedStopUpcoming.upcoming_buses.map((u: any) => (
                        <div key={u.bus_id} className="flex items-center justify-between border-t border-slate-800 pt-1.5">
                          <div>
                            <strong>{u.bus_number}</strong> (<span style={{ color: u.route_color }}>{u.route_code}</span>) • {u.crowd_level} crowd ({u.available_capacity} free)
                          </div>
                          <button
                            onClick={() => selectBusOnMap(u.bus_id, u.bus_number, u.route_id, u.route_name)}
                            className="text-emerald-400 font-bold underline"
                          >
                            {u.eta_minutes}m ({u.estimated_arrival_time})
                          </button>
                        </div>
                      ))
                    )}
                  </div>
                )}
              </div>

              <div className="bg-[#121c31] border border-slate-800 rounded-2xl p-4 space-y-3">
                <h2 className="text-sm font-bold flex items-center gap-2">
                  <Bus className="w-4 h-4 text-emerald-400" /> Nearby Available Buses
                </h2>
                <div className="space-y-2 max-h-96 overflow-y-auto">
                  {active_buses.map((b: any) => (
                    <div key={b.id} className="p-3 rounded-xl bg-[#0a101d] border border-slate-800 text-xs flex items-center justify-between gap-2">
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <strong>{b.bus_number}</strong>
                          <span className="font-semibold" style={{ color: b.route_color }}>{b.route_code}</span>
                          <span className={`px-1.5 py-0.5 rounded-full text-[10px] ${crowdBadge(b.crowd_level)}`}>
                            {b.crowd_level} ({b.occupancy_pct}%)
                          </span>
                        </div>
                        <div className="text-slate-400 truncate">{b.route_name}</div>
                        <div className="text-slate-400">
                          {b.available_capacity} seats free • {b.distance_km} km away • {b.service_status}
                        </div>
                      </div>
                      <button
                        onClick={() => selectBusOnMap(b.id, b.bus_number, b.assigned_route_id, b.route_name)}
                        className="px-2.5 py-1.5 rounded-lg bg-sky-500/20 text-sky-300 font-semibold shrink-0"
                      >
                        Track
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        )}

        {/* TAB 2: SEARCH ROUTES & FAVOURITE ROUTES */}
        {activeTab === "routes" && (
          <div className="space-y-4">
            <div className="bg-[#121c31] border border-slate-800 rounded-2xl p-4 flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-sm font-bold">Browse &amp; Save Favourite Routes</h2>
              <input
                value={routeSearch}
                onChange={(e) => setRouteSearch(e.target.value)}
                placeholder="Search routes by code, name, or stop..."
                className="w-full sm:w-72 bg-[#0a101d] border border-slate-800 rounded-lg px-3 py-2 text-xs"
              />
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {filteredRoutes.map((r: any) => (
                <div key={r.id} className="bg-[#121c31] border border-slate-800 rounded-2xl p-4 text-xs space-y-2.5">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-extrabold text-sm" style={{ color: r.color }}>{r.code}</span>
                        <span className={`px-2 py-0.5 rounded-full ${crowdBadge(r.crowd_level)}`}>{r.crowd_level} Crowd ({r.crowd_pct}%)</span>
                      </div>
                      <div className="font-semibold text-slate-200 mt-0.5">{r.name}</div>
                    </div>
                    <button
                      onClick={() => toggleFavourite(r.id, r.is_favourite)}
                      className={`p-1.5 rounded-lg border ${r.is_favourite ? "border-amber-400 text-amber-400 bg-amber-500/10" : "border-slate-700 text-slate-400"}`}
                      title={r.is_favourite ? "Remove Favourite" : "Save Favourite"}
                    >
                      <Star className="w-4 h-4" fill={r.is_favourite ? "currentColor" : "none"} />
                    </button>
                  </div>

                  <div className="grid grid-cols-3 gap-2 text-slate-400 bg-[#0a101d] rounded-lg p-2.5">
                    <div>Dist: <strong className="text-slate-100">{r.distance_km} km</strong></div>
                    <div>Duration: <strong className="text-slate-100">{r.expected_duration_min} min</strong></div>
                    <div>Next Bus: <strong className="text-emerald-400">~{r.next_eta_min}m</strong></div>
                    <div>Fare: <strong className="text-slate-100">${r.fare_amount.toFixed(2)}</strong></div>
                    <div>Peak HW: <strong className="text-slate-100">{r.peak_headway_min}m</strong></div>
                    <div>Active: <strong className="text-sky-400">{r.active_buses} buses</strong></div>
                  </div>

                  <div className="flex items-center justify-between pt-1">
                    <button
                      onClick={() => setExpandedRouteId(expandedRouteId === r.id ? null : r.id)}
                      className="text-sky-400 font-semibold underline"
                    >
                      {expandedRouteId === r.id ? "Hide Stops" : `View All ${r.stops.length} Stops`}
                    </button>
                    <button
                      onClick={() => {
                        setRouteFilter(String(r.id));
                        setSelectedBusInfo(null);
                        setActiveTab("map");
                      }}
                      className="px-3 py-1.5 rounded-lg bg-sky-500 text-white font-semibold"
                    >
                      View Route on Map
                    </button>
                  </div>

                  {expandedRouteId === r.id && (
                    <div className="pt-2 border-t border-slate-800 flex flex-wrap gap-1.5">
                      {r.stops.map((st: any, idx: number) => (
                        <span key={st.id} className="px-2 py-1 rounded bg-[#0a101d] border border-slate-800 text-[11px]">
                          {idx + 1}. {st.code} {st.name}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}

        {/* TAB 3: INTERACTIVE LIVE BUS MAP & ROUTE NAVIGATION */}
        {activeTab === "map" && (
          <div className="space-y-4">
            <div className="bg-[#121c31] border border-slate-800 rounded-2xl p-4 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-sm font-bold">
                  {selectedBusInfo
                    ? `Tracking ${selectedBusInfo.busNumber} — ${selectedBusInfo.routeName}`
                    : "Live City Bus & Route Navigation Map (OpenStreetMap)"}
                </h2>
                <p className="text-xs text-slate-400">
                  Track live buses, filter corridors, select source/destination stops, and compare alternative routes
                </p>
              </div>
              <div className="flex gap-2">
                {selectedBusInfo && (
                  <button
                    onClick={() => {
                      setSelectedBusInfo(null);
                      setRouteFilter("all");
                    }}
                    className="px-2.5 py-1.5 rounded-lg border border-slate-700 text-xs"
                  >
                    Show All Routes
                  </button>
                )}
                <select value={routeFilter} onChange={(e) => setRouteFilter(e.target.value)} className="bg-[#0a101d] border border-slate-800 rounded-lg px-2.5 py-1.5 text-xs">
                  <option value="all">All Routes</option>
                  {routes.map((r: any) => (
                    <option key={r.id} value={String(r.id)}>{r.code} — {r.name.split(":")[0]}</option>
                  ))}
                </select>
              </div>
            </div>
            <RouteNavigationPanel
              stops={stops}
              routes={routes.map((r: any) => ({ ...r, base_cycle_min: (r.expected_duration_min || 30) * 2, is_active: true }))}
              buses={active_buses.map((b: any) => ({ ...b, model: "", energy_pct: 90, status: "active", direction: 1 }))}
              incidents={[]}
              routeFilter={routeFilter}
              selectedBusId={selectedBusInfo?.busId || null}
            />
          </div>
        )}

        {/* TAB 4: SERVICE ALERTS, LIVE DRIVER TRIPS & PREVIOUS JOURNEYS */}
        {activeTab === "alerts" && (
          <div className="space-y-4">
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <div className="bg-[#121c31] border border-slate-800 rounded-2xl p-4 space-y-2.5">
                <div className="flex items-center justify-between gap-2">
                  <h2 className="text-sm font-bold flex items-center gap-2">
                    <AlertTriangle className="w-4 h-4 text-amber-400" />
                    Passenger Notification Centre ({data.unread_notifications_count ?? 0} unread)
                  </h2>
                  {(data.unread_notifications_count ?? 0) > 0 && (
                    <button
                      onClick={async () => { await apiClient.post("/notifications/read-all"); await loadDashboard(); }}
                      className="text-[11px] text-emerald-400 hover:underline font-semibold"
                    >
                      Mark All Read
                    </button>
                  )}
                </div>
                {(!data.notifications || data.notifications.length === 0) && service_alerts.length === 0 ? (
                  <p className="text-xs text-slate-400">All routes running normally.</p>
                ) : (
                  <div className="space-y-2 max-h-80 overflow-y-auto">
                    {(data.notifications || []).map((n: any) => (
                      <div
                        key={`pn-${n.id}`}
                        className={`p-3 rounded-xl bg-[#0a101d] border border-slate-800 text-xs space-y-1 ${
                          n.is_read ? "opacity-60" : n.severity === "critical" ? "border-l-4 border-l-rose-500" : "border-l-4 border-l-emerald-400"
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <div>
                            <span className="inline-block px-1.5 py-0.5 rounded bg-slate-800 text-slate-300 text-[10px] mr-1.5">
                              {formatNotificationCategory(n.category)}
                            </span>
                            <strong className={n.severity === "critical" ? "text-rose-300" : "text-amber-300"}>{n.title}</strong>
                          </div>
                          {!n.is_read && (
                            <button
                              onClick={async () => { await apiClient.post(`/notifications/${n.id}/read`); await loadDashboard(); }}
                              className="text-[11px] text-emerald-400 hover:underline shrink-0"
                            >
                              Mark Read
                            </button>
                          )}
                        </div>
                        <p className="text-slate-300">{n.message}</p>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="bg-[#121c31] border border-slate-800 rounded-2xl p-4 space-y-2.5">
                <h2 className="text-sm font-bold flex items-center gap-2">
                  <Clock className="w-4 h-4 text-emerald-400" /> Live In-Progress Buses ({active_trips.length})
                </h2>
                {active_trips.length === 0 ? (
                  <p className="text-xs text-slate-400">No live trips currently in transit.</p>
                ) : (
                  active_trips.map((t: any) => (
                    <div key={t.id} className="p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-xs flex items-center justify-between">
                      <div>
                        <strong style={{ color: t.route_color }}>{t.route_code}</strong> • Bus {t.bus_number}
                        <div className="text-slate-300">{t.departure_time} → {t.arrival_time} ({t.direction})</div>
                      </div>
                      <button
                        onClick={() => selectBusOnMap(t.bus_id, t.bus_number, t.route_id, t.route_code)}
                        className="px-2.5 py-1 rounded-lg bg-emerald-500 text-slate-950 font-bold"
                      >
                        Track Live
                      </button>
                    </div>
                  ))
                )}
              </div>
            </div>

            <div className="bg-[#121c31] border border-slate-800 rounded-2xl p-4 space-y-3 overflow-x-auto">
              <h2 className="text-sm font-bold flex items-center gap-2">
                <History className="w-4 h-4 text-sky-400" /> Previous Journeys
              </h2>
              <table className="w-full text-xs text-left">
                <thead className="text-slate-400 uppercase border-b border-slate-800">
                  <tr>
                    <th className="py-2">Date</th>
                    <th className="py-2">Route</th>
                    <th className="py-2">Bus</th>
                    <th className="py-2">From → To</th>
                    <th className="py-2">Time</th>
                    <th className="py-2">Fare</th>
                    <th className="py-2">Status</th>
                  </tr>
                </thead>
                <tbody>
                  {previous_journeys.map((j: any) => (
                    <tr key={j.id} className="border-b border-slate-800/60">
                      <td className="py-2">{j.journey_date}</td>
                      <td className="py-2 font-bold text-sky-400">{j.route_code}</td>
                      <td className="py-2">{j.bus_number}</td>
                      <td className="py-2">{j.from_stop_name} → {j.to_stop_name}</td>
                      <td className="py-2">{j.departure_time} → {j.arrival_time}</td>
                      <td className="py-2">${j.fare_paid.toFixed(2)}</td>
                      <td className="py-2 text-emerald-400 capitalize">{j.status}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
