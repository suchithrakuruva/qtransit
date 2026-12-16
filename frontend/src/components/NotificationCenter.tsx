import React, { useEffect, useState } from "react";
import { Bell, CheckCheck, X } from "lucide-react";
import apiClient from "../api/client";

export interface NotificationItem {
  id: number;
  target_role: string;
  driver_id?: number | null;
  category: string;
  route_id?: number | null;
  title: string;
  message: string;
  severity: "info" | "warning" | "critical" | string;
  is_read: boolean;
  created_at: string;
}

export interface NotificationFeedResponse {
  items: NotificationItem[];
  unread_count: number;
  total_count: number;
  by_category: Record<string, number>;
}

const CATEGORY_LABELS: Record<string, string> = {
  bus_breakdown: "Bus Breakdown",
  driver_unavailable: "Driver Unavailable",
  route_disruption: "Route Disruption",
  overcrowded_bus: "Overcrowded Bus",
  schedule_conflict: "Schedule Conflict",
  maintenance_required: "Maintenance Required",
  assigned_bus: "Assigned Bus",
  new_schedule: "New Schedule",
  changed_route: "Changed Route",
  trip_delay: "Trip Delay",
  maintenance_alert: "Maintenance Alert",
  bus_delay: "Bus Delay",
  changed_departure: "Changed Departure",
  upcoming_arrival: "Upcoming Arrival",
  bus_cancellation: "Bus Cancellation",
  general: "General",
};

export function formatNotificationCategory(cat?: string): string {
  if (!cat) return "System";
  return CATEGORY_LABELS[cat] || cat.replace(/_/g, " ").replace(/\b\w/g, (m) => m.toUpperCase());
}

export const NotificationBellDrawer: React.FC<{
  accentClass?: string;
  onChanged?: () => void;
}> = ({ accentClass = "text-sky-400", onChanged }) => {
  const [open, setOpen] = useState(false);
  const [feed, setFeed] = useState<NotificationFeedResponse | null>(null);
  const [catFilter, setCatFilter] = useState<string>("all");

  const load = async () => {
    try {
      const res = await apiClient.get<NotificationFeedResponse>("/notifications");
      setFeed(res.data);
    } catch (_) {}
  };

  useEffect(() => {
    load();
    const timer = window.setInterval(load, 15000);
    return () => window.clearInterval(timer);
  }, []);

  const markRead = async (id: number) => {
    await apiClient.post(`/notifications/${id}/read`);
    await load();
    onChanged?.();
  };

  const markAllRead = async () => {
    await apiClient.post("/notifications/read-all");
    await load();
    onChanged?.();
  };

  const unread = feed?.unread_count ?? 0;
  const items = (feed?.items || []).filter((n) => catFilter === "all" || n.category === catFilter);
  const categories = Array.from(new Set((feed?.items || []).map((n) => n.category)));

  return (
    <div className="relative">
      <button
        type="button"
        onClick={() => {
          setOpen(!open);
          if (!open) load();
        }}
        className="relative flex items-center gap-1.5 px-2.5 py-1.5 rounded-full bg-[#0a101d] border border-slate-800 hover:border-sky-400 text-xs"
        title="Open In-App Notification Centre"
      >
        <Bell className={`w-3.5 h-3.5 ${unread > 0 ? accentClass : "text-slate-400"}`} />
        <span>Notifications</span>
        <span
          className={`px-1.5 py-0.5 rounded-full text-[10px] font-bold ${
            unread > 0 ? "bg-rose-500 text-white" : "bg-slate-800 text-slate-400"
          }`}
        >
          {unread}
        </span>
      </button>

      {open && (
        <div className="fixed right-4 top-16 z-50 w-[92vw] max-w-md bg-[#121c31] border border-slate-700 rounded-2xl shadow-2xl p-4 space-y-3 text-xs">
          <div className="flex items-center justify-between border-b border-slate-800 pb-2.5">
            <div>
              <h3 className="font-bold text-sm text-white">Notification Centre</h3>
              <p className="text-[11px] text-slate-400">
                {unread} unread • Backend-event alerts
              </p>
            </div>
            <div className="flex items-center gap-2">
              {unread > 0 && (
                <button
                  type="button"
                  onClick={markAllRead}
                  className="flex items-center gap-1 px-2 py-1 rounded-lg border border-sky-500/40 text-sky-300 hover:bg-sky-500/10"
                >
                  <CheckCheck className="w-3.5 h-3.5" /> Read All
                </button>
              )}
              <button type="button" onClick={() => setOpen(false)} className="text-slate-400 hover:text-white">
                <X className="w-4 h-4" />
              </button>
            </div>
          </div>

          {categories.length > 1 && (
            <div className="flex flex-wrap gap-1">
              <button
                type="button"
                onClick={() => setCatFilter("all")}
                className={`px-2 py-0.5 rounded-full text-[10px] font-semibold border ${
                  catFilter === "all" ? "border-sky-400 bg-sky-500/15 text-sky-300" : "border-slate-800 text-slate-400"
                }`}
              >
                All ({feed?.items.length ?? 0})
              </button>
              {categories.map((c) => (
                <button
                  key={c}
                  type="button"
                  onClick={() => setCatFilter(c)}
                  className={`px-2 py-0.5 rounded-full text-[10px] font-semibold border ${
                    catFilter === c ? "border-sky-400 bg-sky-500/15 text-sky-300" : "border-slate-800 text-slate-400"
                  }`}
                >
                  {formatNotificationCategory(c)}
                </button>
              ))}
            </div>
          )}

          <div className="max-h-80 overflow-y-auto space-y-2 pr-1">
            {items.length === 0 ? (
              <p className="text-slate-400 py-4 text-center">No notifications in this view.</p>
            ) : (
              items.map((n) => (
                <div
                  key={n.id}
                  className={`p-3 rounded-xl bg-[#0a101d] border border-slate-800 space-y-1 ${
                    n.is_read
                      ? "opacity-65"
                      : n.severity === "critical"
                      ? "border-l-4 border-l-rose-500"
                      : n.severity === "warning"
                      ? "border-l-4 border-l-amber-400"
                      : "border-l-4 border-l-sky-400"
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="space-y-0.5">
                      <span className="inline-block px-1.5 py-0.5 rounded bg-slate-800 text-slate-300 text-[10px] font-semibold">
                        {formatNotificationCategory(n.category)}
                      </span>
                      <div className={`font-semibold ${n.severity === "critical" ? "text-rose-300" : n.severity === "warning" ? "text-amber-300" : "text-slate-100"}`}>
                        {n.title}
                      </div>
                    </div>
                    {!n.is_read && (
                      <button
                        type="button"
                        onClick={() => markRead(n.id)}
                        className="text-[11px] text-sky-400 hover:underline shrink-0"
                      >
                        Mark Read
                      </button>
                    )}
                  </div>
                  <p className="text-slate-400">{n.message}</p>
                  <div className="text-[10px] text-slate-500">{new Date(n.created_at).toLocaleString()}</div>
                </div>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
};
