import React, { useEffect, useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import {
  Activity,
  AlertTriangle,
  Atom,
  BarChart3,
  Bell,
  BrainCircuit,
  Bus,
  CalendarClock,
  FileBarChart2,
  Fuel,
  LayoutDashboard,
  LogOut,
  MapPin,
  Menu,
  Navigation,
  RefreshCw,
  Route as RouteIcon,
  Settings,
  ShieldCheck,
  Sliders,
  UserCheck,
  Users,
  Wrench,
  X,
} from "lucide-react";
import apiClient from "../api/client";
import { NotificationBellDrawer } from "../components/NotificationCenter";
import { useAuth } from "../context/AuthContext";
import { ThemeToggleButton } from "../context/ThemeContext";

export const Layout: React.FC = () => {
  const { user, logout, hasRole } = useAuth();
  const navigate = useNavigate();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [topStats, setTopStats] = useState<{
    clock: string;
    unreadAlerts: number;
    pendingDrivers: number;
    activeBuses: number;
  }>({ clock: "08:00", unreadAlerts: 0, pendingDrivers: 0, activeBuses: 0 });

  const loadTopbar = async () => {
    try {
      const res = await apiClient.get("/admin/overview");
      setTopStats({
        clock: res.data.clock?.formatted_time || "08:00",
        unreadAlerts: res.data.kpis?.unread_alerts_count || 0,
        pendingDrivers: res.data.kpis?.pending_driver_registrations || 0,
        activeBuses: res.data.kpis?.active_buses || 0,
      });
    } catch (_) {}
  };

  useEffect(() => {
    loadTopbar();
    const id = setInterval(loadTopbar, 15000);
    return () => clearInterval(id);
  }, []);

  const navGroups = [
    {
      group: "Control Center",
      items: [
        { to: "/ops", label: "Overview", icon: LayoutDashboard },
        { to: "/live-monitoring", label: "Live Monitoring", icon: Activity },
        { to: "/navigation", label: "Maps and Navigation", icon: Navigation },
        { to: "/alerts", label: "Alerts and Notifications", icon: Bell, badge: topStats.unreadAlerts },
      ],
    },
    {
      group: "Network & People",
      items: [
        { to: "/buses", label: "Bus Management", icon: Bus },
        { to: "/drivers-mgmt", label: "Driver Management", icon: ShieldCheck, badge: topStats.pendingDrivers },
        { to: "/passengers-mgmt", label: "Passenger Management", icon: UserCheck },
        { to: "/routes-mgmt", label: "Route Management", icon: RouteIcon },
        { to: "/stops-mgmt", label: "Bus Stops Management", icon: MapPin },
      ],
    },
    {
      group: "AI & Quantum Ops",
      items: [
        { to: "/schedules", label: "Smart Scheduling", icon: CalendarClock },
        { to: "/forecast", label: "Demand Prediction", icon: BrainCircuit },
        { to: "/bus-allocation", label: "Bus Allocation", icon: Sliders },
        { to: "/dynamic-rescheduling", label: "Dynamic Rescheduling", icon: RefreshCw },
        { to: "/optimizer", label: "Quantum Optimization Lab", icon: Atom },
      ],
    },
    {
      group: "Analytics & System",
      items: [
        { to: "/crowd-estimation", label: "Crowd Estimation", icon: Users },
        { to: "/fuel-analytics", label: "Fuel and Cost Analytics", icon: Fuel },
        { to: "/maintenance-mgmt", label: "Maintenance Management", icon: Wrench },
        { to: "/reports", label: "Reports and Performance", icon: FileBarChart2 },
        { to: "/settings", label: "System Settings", icon: Settings, adminOnly: true },
      ],
    },
  ];

  return (
    <div className="min-h-screen flex bg-[#070b14] text-slate-100">
      {/* Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 w-64 bg-[#0e1526] border-r border-slate-800 flex flex-col justify-between p-3.5 transition-transform md:static md:translate-x-0 ${
          mobileOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex flex-col min-h-0 flex-1">
          <div className="flex items-center justify-between pb-3.5 border-b border-slate-800">
            <div className="flex items-center gap-2.5">
              <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-sky-500 to-violet-600 grid place-items-center font-extrabold text-white">
                Q
              </div>
              <div>
                <div className="font-bold text-sm tracking-tight">QTransit Admin</div>
                <div className="text-[11px] text-slate-400">UC-053 Control Center</div>
              </div>
            </div>
            <button onClick={() => setMobileOpen(false)} className="md:hidden text-slate-400">
              <X className="w-5 h-5" />
            </button>
          </div>

          <nav className="mt-3 flex-1 overflow-y-auto pr-1 space-y-4">
            {navGroups.map((grp) => (
              <div key={grp.group}>
                <div className="px-2.5 mb-1 text-[10px] font-bold uppercase tracking-wider text-slate-500">
                  {grp.group}
                </div>
                <div className="space-y-0.5">
                  {grp.items
                    .filter((it: any) => !it.adminOnly || hasRole("admin"))
                    .map((item: any) => {
                      const Icon = item.icon;
                      return (
                        <NavLink
                          key={item.to}
                          to={item.to}
                          onClick={() => setMobileOpen(false)}
                          className={({ isActive }) =>
                            `flex items-center justify-between px-2.5 py-2 rounded-lg text-xs font-medium transition ${
                              isActive
                                ? "bg-sky-500/15 text-sky-400 border border-sky-500/30"
                                : "text-slate-400 hover:text-slate-100 hover:bg-slate-800/60"
                            }`
                          }
                        >
                          <span className="flex items-center gap-2.5 min-w-0">
                            <Icon className="w-3.5 h-3.5 shrink-0" />
                            <span className="truncate">{item.label}</span>
                          </span>
                          {item.badge > 0 && (
                            <span className="ml-1 px-1.5 py-0.5 rounded-full bg-rose-500/20 text-rose-300 text-[10px] font-bold">
                              {item.badge}
                            </span>
                          )}
                        </NavLink>
                      );
                    })}
                </div>
              </div>
            ))}
          </nav>
        </div>

        <div className="pt-3 border-t border-slate-800 space-y-2.5">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-full bg-gradient-to-br from-sky-400 to-emerald-400 text-slate-950 font-bold grid place-items-center text-xs">
              {user?.username?.slice(0, 1).toUpperCase()}
            </div>
            <div className="min-w-0">
              <div className="text-xs font-semibold truncate">{user?.full_name}</div>
              <span className="inline-block text-[10px] font-bold uppercase px-1.5 py-0.5 rounded-full bg-sky-500/15 text-sky-400">
                {user?.role}
              </span>
            </div>
          </div>
          <button
            onClick={logout}
            className="w-full flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold border border-rose-500/30 text-rose-400 hover:bg-rose-500/10"
          >
            <LogOut className="w-3.5 h-3.5" />
            Sign Out
          </button>
        </div>
      </aside>

      {/* Main Content + Top Navigation Bar */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="sticky top-0 z-20 flex items-center justify-between gap-3 px-4 md:px-6 py-3 bg-[#0e1526]/95 backdrop-blur border-b border-slate-800">
          <div className="flex items-center gap-3">
            <button onClick={() => setMobileOpen(true)} className="md:hidden text-slate-200">
              <Menu className="w-5 h-5" />
            </button>
            <div className="hidden sm:flex items-center gap-2 text-xs text-slate-400">
              <BarChart3 className="w-4 h-4 text-sky-400" />
              <span>Hyderabad Smart-City Transit Ops</span>
              <span className="px-2 py-0.5 rounded-full bg-amber-500/15 border border-amber-500/30 text-amber-300 text-[10px] font-bold">
                DEMO / SIMULATED DATA
              </span>
            </div>
          </div>

          <div className="flex items-center gap-2.5 text-xs">
            <ThemeToggleButton />
            <div className="px-2.5 py-1 rounded-full bg-[#0a101d] border border-slate-800">
              Active Buses: <strong className="text-emerald-400">{topStats.activeBuses}</strong>
            </div>
            <div className="px-2.5 py-1 rounded-full bg-[#0a101d] border border-slate-800">
              Sim Clock: <strong className="text-sky-400">{topStats.clock}</strong>
            </div>
            <NotificationBellDrawer onChanged={loadTopbar} />
            <button
              onClick={() => navigate("/alerts")}
              className="flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-[#0a101d] border border-slate-800 hover:border-amber-400"
            >
              <AlertTriangle className={`w-3.5 h-3.5 ${topStats.unreadAlerts > 0 ? "text-rose-400" : "text-slate-400"}`} />
              <span>Alerts: <strong>{topStats.unreadAlerts}</strong></span>
            </button>
          </div>
        </header>

        <main className="flex-1 p-4 md:p-6 max-w-[1600px] w-full mx-auto">
          <Outlet />
        </main>
      </div>
    </div>
  );
};
