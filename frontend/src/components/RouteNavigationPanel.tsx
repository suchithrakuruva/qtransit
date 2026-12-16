import React, { useEffect, useState } from "react";
import { AlertTriangle, ArrowRightLeft, Compass, GitBranch, Navigation, Route as RouteIcon, Sparkles } from "lucide-react";
import apiClient from "../api/client";
import type { BusVehicle, SimulationIncident, TransitRoute, TransitStop } from "../types";
import { HighlightedNavPath, TransitMap } from "./TransitMap";

interface RouteCandidate {
  id: string;
  route_type: string;
  label: string;
  route_codes: string[];
  color: string;
  distance_km: number;
  estimated_duration_min: number;
  transfer_count: number;
  stop_count: number;
  delay_factor: number;
  live_buses_on_route: number;
  stops: Array<{ id: number; code: string; name: string; lat: number; lon: number }>;
  coordinates: [number, number][];
  transfer_note?: string | null;
}

interface AStarResult {
  found: boolean;
  algorithm: string;
  metric: string;
  is_experimental: boolean;
  nodes_explored: number;
  total_distance_km: number;
  estimated_duration_min: number;
  transfer_count: number;
  steps: Array<{
    stop_id: number;
    stop_code: string;
    stop_name: string;
    lat: number;
    lon: number;
    via_route_code?: string | null;
    segment_distance_km: number;
    segment_duration_min: number;
  }>;
  path_coordinates: [number, number][];
}

interface NavigationResponse {
  source_stop: { id: number; code: string; name: string; lat: number; lon: number };
  dest_stop: { id: number; code: string; name: string; lat: number; lon: number };
  routing_source: string;
  routing_source_label: string;
  shortest_path_disclaimer: string;
  graph_stats: { total_nodes: number; total_directed_edges: number; active_corridors: number };
  primary_route: RouteCandidate | null;
  alternative_routes: RouteCandidate[];
  astar_result: AStarResult | null;
}

interface RouteNavigationPanelProps {
  stops?: TransitStop[];
  routes?: TransitRoute[];
  buses?: BusVehicle[];
  incidents?: SimulationIncident[];
  routeFilter?: string;
  selectedBusId?: number | null;
  heightClass?: string;
}

export const RouteNavigationPanel: React.FC<RouteNavigationPanelProps> = ({
  stops: propStops,
  routes: propRoutes,
  buses: propBuses,
  incidents = [],
  routeFilter = "all",
  selectedBusId = null,
  heightClass = "h-[450px]",
}) => {
  const [stops, setStops] = useState<TransitStop[]>(propStops || []);
  const [routes, setRoutes] = useState<TransitRoute[]>(propRoutes || []);
  const [buses, setBuses] = useState<BusVehicle[]>(propBuses || []);

  const [sourceStopId, setSourceStopId] = useState<number>(0);
  const [destStopId, setDestStopId] = useState<number>(0);
  const [includeAstar, setIncludeAstar] = useState<boolean>(true);
  const [astarMetric, setAstarMetric] = useState<"distance" | "estimated_time">("distance");
  const [showAstarOverlay, setShowAstarOverlay] = useState<boolean>(true);
  const [selectedCandidateId, setSelectedCandidateId] = useState<string | null>(null);
  const [navData, setNavData] = useState<NavigationResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (propStops && propRoutes && propBuses) {
      setStops(propStops);
      setRoutes(propRoutes);
      setBuses(propBuses);
      if (!sourceStopId && propStops.length >= 4) {
        setSourceStopId(propStops[0].id);
        setDestStopId(propStops[3].id);
      }
      return;
    }
    apiClient.get("/simulation/state").then((res) => {
      const s: TransitStop[] = res.data.stops || [];
      setStops(s);
      setRoutes(res.data.routes || []);
      setBuses(res.data.buses || []);
      if (!sourceStopId && s.length >= 4) {
        setSourceStopId(s[0].id);
        setDestStopId(s[3].id);
      }
    }).catch((e) => setError(e.message));
  }, [propStops, propRoutes, propBuses]);

  const computeRoute = async (srcId = sourceStopId, dstId = destStopId, astar = includeAstar, metric = astarMetric) => {
    if (!srcId || !dstId || srcId === dstId) {
      setError("Please select two distinct Source and Destination stops.");
      return;
    }
    setLoading(true);
    setError("");
    try {
      const res = await apiClient.get<NavigationResponse>("/navigation/routes", {
        params: {
          source_stop_id: srcId,
          dest_stop_id: dstId,
          include_astar: astar,
          astar_metric: metric,
        },
      });
      setNavData(res.data);
      setSelectedCandidateId(res.data.primary_route?.id ?? null);
    } catch (err: any) {
      setError(err.message || "Unable to compute navigation routes");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (sourceStopId && destStopId && sourceStopId !== destStopId && !navData) {
      computeRoute(sourceStopId, destStopId);
    }
  }, [sourceStopId, destStopId]);

  const allCandidates: RouteCandidate[] = navData
    ? [
        ...(navData.primary_route ? [navData.primary_route] : []),
        ...(navData.alternative_routes || []),
      ]
    : [];

  const highlightedPaths: HighlightedNavPath[] = [];
  allCandidates.forEach((c, idx) => {
    const isChosen = selectedCandidateId ? selectedCandidateId === c.id : idx === 0;
    highlightedPaths.push({
      id: c.id,
      label: isChosen ? `Primary Selection: ${c.label}` : `Alternative: ${c.label}`,
      color: isChosen ? "#22c55e" : "#f59e0b",
      coordinates: c.coordinates,
      dashed: !isChosen,
      weight: isChosen ? 7 : 4,
      distance_km: c.distance_km,
      estimated_duration_min: c.estimated_duration_min,
    });
  });

  if (showAstarOverlay && navData?.astar_result?.found) {
    highlightedPaths.push({
      id: "astar-experimental",
      label: `Experimental A* Path (${navData.astar_result.metric})`,
      color: "#ec4899",
      coordinates: navData.astar_result.path_coordinates,
      dashed: true,
      weight: 5,
      distance_km: navData.astar_result.total_distance_km,
      estimated_duration_min: navData.astar_result.estimated_duration_min,
    });
  }

  return (
    <div className="space-y-4">
      {/* Navigation Controls */}
      <div className="bg-[#121c31] border border-slate-800 rounded-2xl p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-bold flex items-center gap-2">
              <Navigation className="w-4 h-4 text-emerald-400" />
              Maps &amp; Route Navigation (Leaflet + OpenStreetMap)
            </h2>
            <p className="text-xs text-slate-400">
              Select Source &amp; Destination stops to compare direct corridors, transfer alternatives, and optional A* graph paths
            </p>
          </div>
          <span className="px-2.5 py-1 rounded-full bg-sky-500/15 border border-sky-500/30 text-sky-300 text-[11px] font-semibold">
            {navData?.routing_source === "hyderabad_sample_route_graph"
              ? "Hyderabad Sample Route Graph"
              : "Sample Stop-Graph Routing"}
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-12 gap-2.5 items-end text-xs">
          <div className="md:col-span-4">
            <label className="block text-slate-400 mb-1">Source Stop (Origin)</label>
            <select
              value={sourceStopId}
              onChange={(e) => setSourceStopId(Number(e.target.value))}
              className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5"
            >
              {stops.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.code} — {s.name}
                </option>
              ))}
            </select>
          </div>

          <div className="md:col-span-1 flex justify-center">
            <button
              type="button"
              title="Swap Origin & Destination"
              onClick={() => {
                const prevSrc = sourceStopId;
                setSourceStopId(destStopId);
                setDestStopId(prevSrc);
                if (destStopId && prevSrc) computeRoute(destStopId, prevSrc);
              }}
              className="p-2.5 rounded-lg border border-slate-700 hover:border-sky-400 text-slate-300"
            >
              <ArrowRightLeft className="w-4 h-4" />
            </button>
          </div>

          <div className="md:col-span-4">
            <label className="block text-slate-400 mb-1">Destination Stop</label>
            <select
              value={destStopId}
              onChange={(e) => setDestStopId(Number(e.target.value))}
              className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5"
            >
              {stops.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.code} — {s.name}
                </option>
              ))}
            </select>
          </div>

          <div className="md:col-span-3">
            <button
              type="button"
              disabled={loading}
              onClick={() => computeRoute()}
              className="w-full py-2.5 px-4 rounded-xl bg-emerald-500 hover:bg-emerald-600 text-slate-950 font-bold"
            >
              {loading ? "Routing..." : "Navigate Route"}
            </button>
          </div>
        </div>

        {/* Optional Experimental A* Controls */}
        <div className="flex flex-wrap items-center justify-between gap-3 pt-1 border-t border-slate-800/80 text-xs">
          <div className="flex flex-wrap items-center gap-3">
            <label className="flex items-center gap-2 text-slate-300 cursor-pointer">
              <input
                type="checkbox"
                checked={includeAstar}
                onChange={(e) => setIncludeAstar(e.target.checked)}
                className="accent-pink-500"
              />
              <span>Enable Optional A* (Experimental Stop-Graph Search)</span>
            </label>
            {includeAstar && (
              <select
                value={astarMetric}
                onChange={(e) => setAstarMetric(e.target.value as "distance" | "estimated_time")}
                className="bg-[#0a101d] border border-slate-800 rounded-lg px-2.5 py-1 text-xs"
              >
                <option value="distance">A* Heuristic: Shortest Graph Distance (km)</option>
                <option value="estimated_time">A* Heuristic: Graph Est. Time (min)</option>
              </select>
            )}
          </div>
          {navData?.graph_stats && (
            <div className="text-[11px] text-slate-400">
              Graph: <strong>{navData.graph_stats.total_nodes}</strong> stops •{" "}
              <strong>{navData.graph_stats.total_directed_edges}</strong> directed edges •{" "}
              <strong>{navData.graph_stats.active_corridors}</strong> corridors
            </div>
          )}
        </div>

        {error && (
          <div className="text-xs bg-rose-500/15 border border-rose-500/40 text-rose-300 px-3 py-2 rounded-lg">
            {error}
          </div>
        )}
      </div>

      {/* Mandatory Data Source & Shortest-Path Warning Banner */}
      <div className="bg-amber-500/10 border border-amber-500/30 rounded-xl px-3.5 py-2.5 text-xs text-amber-200 flex items-start gap-2.5">
        <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
        <div className="space-y-0.5">
          <div>
            <strong>Educational &amp; Sample Routing Notice:</strong>{" "}
            {navData?.shortest_path_disclaimer ??
              "A shortest stop-graph path is NOT guaranteed to be the fastest real-world route due to bus headways, transfer waits, and live traffic delays."}
          </div>
          <div className="text-[11px] text-amber-300/80">
            {navData?.routing_source_label ??
              "Using clearly labelled Hyderabad sample route graph (external road routing service not connected)."}
          </div>
        </div>
      </div>

      {/* Interactive Leaflet Map */}
      <div className="bg-[#121c31] border border-slate-800 rounded-2xl p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
          <div className="flex flex-wrap items-center gap-3">
            <span className="flex items-center gap-1.5">
              <span className="w-3 h-3 rounded-full bg-emerald-400 inline-block" /> Origin Stop
            </span>
            <span className="flex items-center gap-1.5">
              <span className="w-3 h-3 rounded-full bg-orange-400 inline-block" /> Destination Stop
            </span>
            <span className="flex items-center gap-1.5">
              <span className="w-4 h-1 bg-emerald-500 inline-block" /> Selected Route
            </span>
            <span className="flex items-center gap-1.5">
              <span className="w-4 h-1 bg-amber-500 inline-block border-b border-dashed" /> Alternative Routes
            </span>
            {navData?.astar_result?.found && (
              <span className="flex items-center gap-1.5">
                <span className="w-4 h-1 bg-pink-500 inline-block" /> Experimental A* Graph Path
              </span>
            )}
          </div>
          {navData?.astar_result?.found && (
            <button
              type="button"
              onClick={() => setShowAstarOverlay(!showAstarOverlay)}
              className={`px-2.5 py-1 rounded-lg border text-[11px] font-semibold ${
                showAstarOverlay ? "border-pink-500 text-pink-300 bg-pink-500/10" : "border-slate-700 text-slate-400"
              }`}
            >
              {showAstarOverlay ? "Hide A* Overlay" : "Show A* Overlay"}
            </button>
          )}
        </div>

        <TransitMap
          stops={stops}
          routes={routes}
          buses={buses}
          incidents={incidents}
          routeFilter={routeFilter}
          selectedBusId={selectedBusId}
          sourceStopId={sourceStopId || null}
          destStopId={destStopId || null}
          highlightedPaths={highlightedPaths}
          heightClass={heightClass}
        />
      </div>

      {/* Primary, Alternative & A* Route Comparison */}
      {navData && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <div className="bg-[#121c31] border border-slate-800 rounded-2xl p-4 space-y-3">
            <h3 className="text-sm font-bold flex items-center gap-2">
              <RouteIcon className="w-4 h-4 text-emerald-400" />
              Recommended &amp; Alternative Routes ({allCandidates.length})
            </h3>
            {allCandidates.length === 0 ? (
              <p className="text-xs text-slate-400">
                No single-corridor or 1-transfer route available between these stops in the sample network.
              </p>
            ) : (
              <div className="space-y-2.5">
                {allCandidates.map((c, idx) => {
                  const isSel = selectedCandidateId ? selectedCandidateId === c.id : idx === 0;
                  return (
                    <div
                      key={c.id}
                      onClick={() => setSelectedCandidateId(c.id)}
                      className={`cursor-pointer p-3 rounded-xl border text-xs space-y-1.5 transition ${
                        isSel
                          ? "bg-emerald-500/10 border-emerald-500/50"
                          : "bg-[#0a101d] border-slate-800 hover:border-slate-600"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div className="font-bold text-slate-100">{c.label}</div>
                        <span
                          className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                            idx === 0
                              ? "bg-emerald-500/20 text-emerald-300"
                              : "bg-amber-500/20 text-amber-300"
                          }`}
                        >
                          {idx === 0 ? "Primary Option" : "Alternative"}
                        </span>
                      </div>
                      <div className="flex flex-wrap gap-3 text-slate-300">
                        <span>Distance: <strong>{c.distance_km} km</strong></span>
                        <span>Est. Duration: <strong>{c.estimated_duration_min} min</strong></span>
                        <span>Stops: <strong>{c.stop_count}</strong></span>
                        <span>Transfers: <strong>{c.transfer_count}</strong></span>
                        <span>Live Buses: <strong>{c.live_buses_on_route}</strong></span>
                      </div>
                      {c.transfer_note && <div className="text-amber-300 text-[11px]">{c.transfer_note}</div>}
                      <div className="text-[11px] text-slate-400">
                        Path: {c.stops.map((st) => st.code).join(" → ")}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          <div className="bg-[#121c31] border border-slate-800 rounded-2xl p-4 space-y-3">
            <h3 className="text-sm font-bold flex items-center gap-2">
              <Sparkles className="w-4 h-4 text-pink-400" />
              Experimental A* Stop-Graph Search
            </h3>
            {!includeAstar || !navData.astar_result ? (
              <p className="text-xs text-slate-400">
                Enable &ldquo;Optional A*&rdquo; above to inspect the educational graph-search shortest path across stop edges.
              </p>
            ) : !navData.astar_result.found ? (
              <p className="text-xs text-rose-300">A* could not find a connected path between these stops.</p>
            ) : (
              <div className="space-y-2.5 text-xs">
                <div className="p-3 rounded-xl bg-pink-500/10 border border-pink-500/30 space-y-1.5">
                  <div className="flex items-center justify-between">
                    <strong className="text-pink-300">{navData.astar_result.algorithm}</strong>
                    <span className="px-2 py-0.5 rounded-full bg-pink-500/20 text-pink-200 text-[10px] font-semibold">
                      Experimental
                    </span>
                  </div>
                  <div className="flex flex-wrap gap-3 text-slate-200">
                    <span>Graph Distance: <strong>{navData.astar_result.total_distance_km} km</strong></span>
                    <span>Graph Est. Time: <strong>{navData.astar_result.estimated_duration_min} min</strong></span>
                    <span>Nodes Explored: <strong>{navData.astar_result.nodes_explored}</strong></span>
                    <span>Transfers: <strong>{navData.astar_result.transfer_count}</strong></span>
                  </div>
                </div>
                <div className="max-h-52 overflow-y-auto space-y-1.5 pr-1">
                  {navData.astar_result.steps.map((step, i) => (
                    <div
                      key={`${step.stop_id}-${i}`}
                      className="flex items-center justify-between px-2.5 py-1.5 rounded-lg bg-[#0a101d] border border-slate-800"
                    >
                      <div className="flex items-center gap-2">
                        <GitBranch className="w-3.5 h-3.5 text-pink-400 shrink-0" />
                        <span>
                          <strong>{step.stop_code}</strong> {step.stop_name}
                        </span>
                      </div>
                      <div className="text-[11px] text-slate-400 whitespace-nowrap">
                        {i === 0
                          ? "Origin"
                          : `${step.via_route_code || ""} • ${step.segment_distance_km} km (${step.segment_duration_min}m)`}
                      </div>
                    </div>
                  ))}
                </div>
                <div className="text-[11px] text-slate-400 flex items-start gap-1.5">
                  <Compass className="w-3.5 h-3.5 text-amber-400 shrink-0 mt-0.5" />
                  <span>
                    Compare the A* shortest graph path against corridor options on the left—shortest distance may require bus transfers or cross congested corridors.
                  </span>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
