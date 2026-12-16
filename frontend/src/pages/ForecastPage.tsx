import React, { useEffect, useState } from "react";
import {
  Area,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import apiClient from "../api/client";
import { useAuth } from "../context/AuthContext";
import type { DemandForecastResponse, TransitRoute, TransitStop } from "../types";

const MONTHS = [
  "January", "February", "March", "April", "May", "June",
  "July", "August", "September", "October", "November", "December",
];

export const ForecastPage: React.FC = () => {
  const { hasRole } = useAuth();
  const [forecast, setForecast] = useState<DemandForecastResponse | null>(null);
  const [routes, setRoutes] = useState<TransitRoute[]>([]);
  const [stops, setStops] = useState<TransitStop[]>([]);
  const [routeId, setRouteId] = useState<string>("");
  const [stopId, setStopId] = useState<string>("");
  const [dow, setDow] = useState(1);
  const [monthOfYear, setMonthOfYear] = useState(12);
  const [weather, setWeather] = useState(1.0);
  const [eventFactor, setEventFactor] = useState(1.0);
  const [specialEvent, setSpecialEvent] = useState(false);
  const [tempC, setTempC] = useState(22);
  const [isHoliday, setIsHoliday] = useState(false);
  const [stopTimeFilter, setStopTimeFilter] = useState<string>("08:00");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");

  const canTrain = hasRole("admin", "analyst", "dispatcher");

  const runPredict = async () => {
    setError("");
    try {
      const res = await apiClient.post<DemandForecastResponse>("/ml/predict", {
        route_id: routeId ? Number(routeId) : null,
        stop_id: stopId ? Number(stopId) : null,
        day_of_week: dow,
        month_of_year: monthOfYear,
        weather_factor: weather,
        event_factor: eventFactor,
        special_event: specialEvent,
        temperature_c: tempC,
        is_holiday: isHoliday,
      });
      setForecast(res.data);
    } catch (err: any) {
      setError(err.message);
    }
  };

  useEffect(() => {
    Promise.all([
      apiClient.get<TransitRoute[]>("/routes"),
      apiClient.get<TransitStop[]>("/stops"),
    ]).then(([r, s]) => {
      setRoutes(r.data);
      setStops(s.data);
    });
    runPredict();
  }, []);

  const retrainModel = async () => {
    setBusy(true);
    setMsg("");
    setError("");
    try {
      const res = await apiClient.post("/ml/train");
      setMsg(
        `Trained & saved XGBoost pipeline on ${res.data.training_samples} rows (MAE = ${res.data.mae}, RMSE = ${res.data.rmse}, R² = ${res.data.r2_score}).`
      );
      await runPredict();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const loadSavedModel = async () => {
    setBusy(true);
    setMsg("");
    setError("");
    try {
      const res = await apiClient.post("/ml/load");
      setMsg(
        res.data.loaded_from_artifact
          ? `Loaded persisted XGBoost artifact from disk (MAE = ${res.data.metrics.mae}, RMSE = ${res.data.metrics.rmse}).`
          : `No saved artifact existed yet; trained and persisted new XGBoost model.`
      );
      await runPredict();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  if (!forecast) return <div className="text-sm text-slate-400">Training &amp; evaluating XGBoost demand model...</div>;

  const ci = 1.96 * (forecast.metrics.residual_std || 10) * Math.max(1, forecast.routes.length * 0.45);
  const chartData = forecast.network_hourly_predicted.map((pred, hr) => ({
    hour: `${String(hr).padStart(2, "0")}:00`,
    predicted: pred,
    historical: forecast.network_hourly_historical[hr] || 0,
    upper: Math.round(pred + ci),
    lower: Math.max(0, Math.round(pred - ci)),
  }));

  const stopRows = (forecast.stop_predictions || []).filter(
    (sp) => stopTimeFilter === "all" || sp.time === stopTimeFilter
  );

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">XGBoost AI Passenger Demand Prediction</h1>
          <p className="text-xs text-slate-400">
            Scikit-learn preprocessing + XGBoost regressor across bus stops, routes, temporal cycles, previous demand, time of year &amp; special events
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            disabled={!canTrain || busy}
            onClick={loadSavedModel}
            className="px-3.5 py-2 rounded-lg border border-slate-700 hover:border-sky-400 disabled:opacity-45 text-slate-200 text-xs font-semibold"
          >
            Load Saved Model
          </button>
          <button
            disabled={!canTrain || busy}
            onClick={retrainModel}
            className="px-3.5 py-2 rounded-lg bg-sky-500 hover:bg-sky-600 disabled:opacity-45 text-white text-xs font-semibold"
          >
            {busy ? "Working..." : "Train & Save XGBoost Model"}
          </button>
        </div>
      </div>

      {/* Explicit Synthetic Training Data Attribution */}
      <div className="bg-amber-500/10 border border-amber-500/35 rounded-xl px-4 py-2.5 text-xs text-amber-200 flex flex-wrap items-center justify-between gap-2">
        <div>
          <strong className="text-amber-300">Dataset Notice ({forecast.metrics.training_data_source || "synthetic_sample"}):</strong>{" "}
          {forecast.metrics.data_disclaimer ||
            "Trained on a clearly labelled synthetic sample dataset (not trained on actual APSRTC historical records)."}
        </div>
        <span className="px-2 py-0.5 rounded bg-slate-900/80 border border-slate-700 text-[11px] text-slate-300">
          {forecast.metrics.loaded_from_artifact ? "Loaded from .joblib artifact" : "Freshly trained & saved"}
        </span>
      </div>

      {msg && <div className="text-xs bg-emerald-500/15 border border-emerald-500/40 text-emerald-300 px-3 py-2 rounded-lg">{msg}</div>}
      {error && <div className="text-xs bg-rose-500/15 border border-rose-500/40 text-rose-300 px-3 py-2 rounded-lg">{error}</div>}

      {/* Evaluation & Peak vs Non-Peak KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
        <div className="bg-[#121c31] border border-slate-800 rounded-xl p-3.5">
          <div className="text-[11px] uppercase text-slate-400 font-semibold">Evaluation MAE</div>
          <div className="text-2xl font-bold text-emerald-400">{forecast.metrics.mae} pax</div>
          <div className="text-[11px] text-slate-400">
            Peak: {forecast.metrics.peak_mae ?? "-"} • Off-Peak: {forecast.metrics.non_peak_mae ?? "-"}
          </div>
        </div>
        <div className="bg-[#121c31] border border-slate-800 rounded-xl p-3.5">
          <div className="text-[11px] uppercase text-slate-400 font-semibold">Evaluation RMSE</div>
          <div className="text-2xl font-bold text-sky-400">{forecast.metrics.rmse} pax</div>
          <div className="text-[11px] text-slate-400">
            R²: {forecast.metrics.r2_score} • MAPE: {forecast.metrics.mape_pct}%
          </div>
        </div>
        <div className="bg-[#121c31] border border-slate-800 rounded-xl p-3.5">
          <div className="text-[11px] uppercase text-slate-400 font-semibold">Dataset &amp; Features</div>
          <div className="text-2xl font-bold text-violet-400">{forecast.metrics.training_samples.toLocaleString()}</div>
          <div className="text-[11px] text-slate-400">
            {forecast.metrics.feature_count} features (80/20 split)
          </div>
        </div>
        <div className="bg-[#121c31] border border-slate-800 rounded-xl p-3.5">
          <div className="text-[11px] uppercase text-slate-400 font-semibold">Peak vs Non-Peak</div>
          <div className="text-2xl font-bold text-rose-400">{forecast.peak_vs_nonpeak?.peak_hourly_avg ?? "-"} /hr</div>
          <div className="text-[11px] text-slate-400">
            Off-Peak: {forecast.peak_vs_nonpeak?.non_peak_hourly_avg ?? "-"} /hr ({forecast.peak_vs_nonpeak?.peak_to_offpeak_ratio ?? "-"}x)
          </div>
        </div>
        <div className="bg-[#121c31] border border-slate-800 rounded-xl p-3.5">
          <div className="text-[11px] uppercase text-slate-400 font-semibold">24h Scenario Total</div>
          <div className="text-2xl font-bold text-amber-400">{forecast.total_predicted_daily_passengers.toLocaleString()}</div>
          <div className="text-[11px] text-slate-400">
            {dow >= 5 ? "Weekend Schedule" : "Weekday Schedule"}
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            runPredict();
          }}
          className="bg-[#121c31] border border-slate-800 rounded-xl p-4 space-y-2.5 text-xs"
        >
          <h2 className="font-semibold text-sm">Forecast Features &amp; Scenario Controls</h2>
          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="block text-slate-400 mb-1">Route Scope</label>
              <select value={routeId} onChange={(e) => setRouteId(e.target.value)} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2">
                <option value="">All Routes</option>
                {routes.map((r) => (
                  <option key={r.id} value={String(r.id)}>{r.code} — {r.name}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-slate-400 mb-1">Bus Stop</label>
              <select value={stopId} onChange={(e) => setStopId(e.target.value)} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2">
                <option value="">All Stops</option>
                {stops.map((s) => (
                  <option key={s.id} value={String(s.id)}>{s.code} — {s.name}</option>
                ))}
              </select>
            </div>
          </div>
          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="block text-slate-400 mb-1">Day ({dow >= 5 ? "Weekend" : "Weekday"})</label>
              <select value={dow} onChange={(e) => setDow(Number(e.target.value))} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2">
                {["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"].map((d, i) => (
                  <option key={d} value={i}>{d}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-slate-400 mb-1">Time of Year</label>
              <select value={monthOfYear} onChange={(e) => setMonthOfYear(Number(e.target.value))} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2">
                {MONTHS.map((m, i) => (
                  <option key={m} value={i + 1}>{m}</option>
                ))}
              </select>
            </div>
          </div>
          <div>
            <div className="flex justify-between text-slate-400"><span>Weather Factor</span><strong>{weather.toFixed(2)}x</strong></div>
            <input type="range" min="0.7" max="1.8" step="0.05" value={weather} onChange={(e) => setWeather(Number(e.target.value))} className="w-full accent-sky-500" />
          </div>
          <div>
            <div className="flex justify-between text-slate-400"><span>Event Surge</span><strong>{eventFactor.toFixed(2)}x</strong></div>
            <input type="range" min="0.8" max="2.2" step="0.05" value={eventFactor} onChange={(e) => setEventFactor(Number(e.target.value))} className="w-full accent-sky-500" />
          </div>
          <div>
            <div className="flex justify-between text-slate-400"><span>Temperature (°C)</span><strong>{tempC}°C</strong></div>
            <input type="range" min="-5" max="42" step="1" value={tempC} onChange={(e) => setTempC(Number(e.target.value))} className="w-full accent-sky-500" />
          </div>
          <div className="flex flex-wrap gap-4 pt-1">
            <label className="flex items-center gap-2 cursor-pointer">
              <input type="checkbox" checked={specialEvent} onChange={(e) => setSpecialEvent(e.target.checked)} />
              <span>Special Event Indicator</span>
            </label>
            <label className="flex items-center gap-2 cursor-pointer">
              <input type="checkbox" checked={isHoliday} onChange={(e) => setIsHoliday(e.target.checked)} />
              <span>Public Holiday</span>
            </label>
          </div>
          <button type="submit" className="w-full py-2.5 rounded-lg bg-sky-500 hover:bg-sky-600 text-white font-semibold">
            Run XGBoost Prediction
          </button>
        </form>

        <div className="lg:col-span-2 bg-[#121c31] border border-slate-800 rounded-xl p-4 space-y-3">
          <h2 className="font-semibold text-sm">24-Hour XGBoost Prediction vs Historical Mean</h2>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="hour" stroke="#94a3b8" fontSize={11} />
                <YAxis stroke="#94a3b8" fontSize={11} />
                <Tooltip contentStyle={{ backgroundColor: "#0e1526", borderColor: "#1e293b" }} />
                <Legend />
                <Area type="monotone" dataKey="upper" name="95% Upper" stroke="none" fill="#38bdf8" fillOpacity={0.14} />
                <Line type="monotone" dataKey="predicted" name="XGBoost Predicted" stroke="#38bdf8" strokeWidth={2.5} dot={false} />
                <Line type="monotone" dataKey="historical" name="Historical Mean" stroke="#94a3b8" strokeDasharray="4 4" strokeWidth={2} dot={false} />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Time Slots (Peak vs Non-Peak) + Feature Importance */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 space-y-2">
          <div className="flex justify-between items-center">
            <h3 className="font-semibold text-sm">Demand by Time Slot (Peak vs Non-Peak Hours)</h3>
            <span className="text-[11px] text-slate-400">Peak = 07-10 &amp; 17-20</span>
          </div>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={forecast.time_slot_summary || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="slot_name" stroke="#94a3b8" fontSize={11} />
                <YAxis stroke="#94a3b8" fontSize={11} />
                <Tooltip contentStyle={{ backgroundColor: "#0e1526", borderColor: "#1e293b" }} />
                <Bar dataKey="hourly_avg" name="Avg Pax / Hour" radius={[6, 6, 0, 0]}>
                  {(forecast.time_slot_summary || []).map((entry, idx) => (
                    <Cell key={idx} fill={entry.period_type === "Peak" ? "#f43f5e" : "#38bdf8"} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4">
          <h3 className="font-semibold text-sm mb-2">XGBoost Top Feature Importances</h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={forecast.metrics.feature_importances || []} layout="vertical">
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis type="number" stroke="#94a3b8" fontSize={11} />
                <YAxis dataKey="feature" type="category" width={135} stroke="#94a3b8" fontSize={10} />
                <Tooltip contentStyle={{ backgroundColor: "#0e1526", borderColor: "#1e293b" }} />
                <Bar dataKey="importance" fill="#8b5cf6" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Individual Stop Predictions + Per-Route Daily Forecast Tables */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 overflow-x-auto space-y-2.5">
          <div className="flex flex-wrap justify-between items-center gap-2">
            <h3 className="font-semibold text-sm">Individual Bus Stop Predictions</h3>
            <div className="flex gap-1 text-[11px]">
              {["08:00", "12:00", "18:00", "21:00", "all"].map((t) => (
                <button
                  key={t}
                  onClick={() => setStopTimeFilter(t)}
                  className={`px-2 py-0.5 rounded border ${
                    stopTimeFilter === t ? "bg-sky-500/20 text-sky-300 border-sky-500/40" : "border-slate-800 text-slate-400"
                  }`}
                >
                  {t === "all" ? "All Slots" : t}
                </button>
              ))}
            </div>
          </div>
          <table className="w-full text-xs text-left">
            <thead className="text-slate-400 uppercase border-b border-slate-800">
              <tr>
                <th className="py-2">Bus Stop</th>
                <th className="py-2">Route</th>
                <th className="py-2">Time</th>
                <th className="py-2">Predicted Passengers</th>
                <th className="py-2">Period</th>
              </tr>
            </thead>
            <tbody>
              {stopRows.slice(0, 20).map((sp, i) => (
                <tr key={`${sp.stop_id}-${sp.time}-${i}`} className="border-b border-slate-800/60">
                  <td className="py-2 font-medium">{sp.stop_name} <span className="text-slate-400">({sp.stop_code})</span></td>
                  <td className="py-2 text-slate-300">{sp.route_code}</td>
                  <td className="py-2">{sp.time}</td>
                  <td className="py-2 font-bold text-sky-300">{sp.predicted_passengers}</td>
                  <td className="py-2">
                    <span className={`px-2 py-0.5 rounded-full text-[10px] ${sp.period_type === "Peak" ? "bg-rose-500/20 text-rose-300" : "bg-sky-500/15 text-sky-300"}`}>
                      {sp.period_type}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 overflow-x-auto">
          <h3 className="font-semibold text-sm mb-2">Per-Route Daily, Peak &amp; Off-Peak Forecast</h3>
          <table className="w-full text-xs text-left">
            <thead className="text-slate-400 uppercase border-b border-slate-800">
              <tr>
                <th className="py-2">Route</th>
                <th className="py-2">Daily Pax</th>
                <th className="py-2">Peak Hr</th>
                <th className="py-2">Peak Avg</th>
                <th className="py-2">Off-Peak Avg</th>
              </tr>
            </thead>
            <tbody>
              {forecast.routes.map((r) => (
                <tr key={r.route_id} className="border-b border-slate-800/60">
                  <td className="py-2 font-semibold">{r.route_code} — {r.route_name.split(":")[0]}</td>
                  <td className="py-2">{r.daily_total.toLocaleString()}</td>
                  <td className="py-2">{String(r.peak_hour).padStart(2, "0")}:00 ({r.peak_demand})</td>
                  <td className="py-2 text-rose-300 font-semibold">{r.peak_hours_avg ?? "-"} /hr</td>
                  <td className="py-2 text-sky-300">{r.offpeak_hours_avg ?? "-"} /hr</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
