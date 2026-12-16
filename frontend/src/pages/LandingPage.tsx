import React from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { Bus, ShieldCheck, UserCheck, ArrowRight, Atom, BrainCircuit, MapPin } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { ThemeToggleButton } from "../context/ThemeContext";

export const LandingPage: React.FC = () => {
  const { user, loading } = useAuth();
  const navigate = useNavigate();

  if (!loading && user) {
    if (user.role === "driver") return <Navigate to="/driver" replace />;
    if (user.role === "passenger") return <Navigate to="/passenger" replace />;
    return <Navigate to="/ops" replace />;
  }

  return (
    <div className="min-h-screen bg-[#070b14] text-slate-100 flex flex-col">
      {/* Top Navbar */}
      <header className="border-b border-slate-800/80 bg-gradient-to-r from-[#0e1526] via-[#0e1b33] to-[#0b2330] backdrop-blur">
        <div className="max-w-6xl mx-auto px-5 py-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-sky-500 via-blue-600 to-teal-500 grid place-items-center font-extrabold text-white text-lg shadow-lg">
              Q
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="font-bold text-lg tracking-tight">QTransit</span>
                <span className="text-[11px] font-semibold px-2 py-0.5 rounded-full bg-teal-500/15 text-teal-400 border border-teal-500/30">
                  Smart-City Transit Platform
                </span>
              </div>
              <p className="text-xs text-slate-400">Quantum-Assisted Public Transport &amp; Bus Scheduling</p>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <ThemeToggleButton />
            <button
              onClick={() => navigate("/register/driver")}
              className="px-3.5 py-2 rounded-lg border border-teal-500/40 text-teal-300 hover:bg-teal-500/10 text-xs font-semibold transition"
            >
              New Bus Driver Registration →
            </button>
          </div>
        </div>
      </header>

      {/* Hero + Three Role Login Portals */}
      <main className="flex-1 max-w-6xl mx-auto px-5 py-10 w-full space-y-10">
        <section className="text-center max-w-3xl mx-auto space-y-4">
          <div className="inline-flex items-center gap-2 px-3.5 py-1 rounded-full bg-gradient-to-r from-sky-500/15 to-teal-500/15 border border-teal-500/30 text-teal-300 text-xs font-semibold">
            <Atom className="w-3.5 h-3.5" />
            Mobility &amp; Smart Cities • XGBoost + OR-Tools CP-SAT + Qiskit QAOA
          </div>
          <h1 className="text-3xl md:text-5xl font-extrabold tracking-tight leading-tight">
            Intelligent Transit Operations for{" "}
            <span className="text-transparent bg-clip-text bg-gradient-to-r from-sky-400 via-blue-400 to-teal-400">
              Admins, Drivers &amp; Passengers
            </span>
          </h1>
          <p className="text-sm md:text-base text-slate-400">
            Unified smart-city mobility control powered by AI ridership forecasting, classical &amp; quantum
            optimization, real-time Leaflet OpenStreetMap simulation, and role-isolated operational portals.
          </p>

          {/* Quick Role Switcher Bar */}
          <div className="inline-flex flex-wrap items-center justify-center gap-2 pt-2">
            <button
              onClick={() => navigate("/login/driver")}
              className="px-4 py-1.5 rounded-full bg-amber-500/15 border border-amber-500/40 text-amber-300 text-xs font-bold tracking-wide hover:bg-amber-500/25 transition"
            >
              BUS DRIVER
            </button>
            <span className="text-slate-600 font-bold">|</span>
            <button
              onClick={() => navigate("/login/passenger")}
              className="px-4 py-1.5 rounded-full bg-teal-500/15 border border-teal-500/40 text-teal-300 text-xs font-bold tracking-wide hover:bg-teal-500/25 transition"
            >
              PASSENGER
            </button>
            <span className="text-slate-600 font-bold">|</span>
            <button
              onClick={() => navigate("/login/admin")}
              className="px-4 py-1.5 rounded-full bg-sky-500/15 border border-sky-500/40 text-sky-300 text-xs font-bold tracking-wide hover:bg-sky-500/25 transition"
            >
              TRANSPORT ADMIN
            </button>
          </div>
        </section>

        {/* Three Separate Login Options */}
        <section className="grid grid-cols-1 md:grid-cols-3 gap-6">
          {/* 1. Bus Driver Login */}
          <div className="bg-gradient-to-b from-[#121c31] to-[#0e1526] border border-slate-800 hover:border-amber-500/60 hover:-translate-y-0.5 rounded-2xl p-6 flex flex-col justify-between transition duration-200 shadow-xl">
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <div className="w-12 h-12 rounded-xl bg-amber-500/15 border border-amber-500/30 text-amber-400 grid place-items-center">
                  <Bus className="w-6 h-6" />
                </div>
                <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded-full bg-amber-500/15 text-amber-300">
                  BUS DRIVER
                </span>
              </div>
              <h2 className="text-xl font-bold">Bus Driver Login</h2>
              <p className="text-xs text-slate-400 leading-relaxed">
                Passwordless mobile OTP sign-in for approved fleet operators. View assigned bus &amp; route,
                manage shift trips, and report delays or breakdowns.
              </p>
            </div>
            <div className="pt-6 space-y-2.5">
              <button
                onClick={() => navigate("/login/driver")}
                className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-xl bg-amber-500 hover:bg-amber-600 text-slate-950 font-bold text-sm transition"
              >
                Bus Driver Login <ArrowRight className="w-4 h-4" />
              </button>
              <button
                onClick={() => navigate("/register/driver")}
                className="w-full py-2 px-4 rounded-xl border border-slate-700 hover:border-amber-400 text-xs font-semibold text-slate-300 transition"
              >
                New Driver? Register Here
              </button>
            </div>
          </div>

          {/* 2. Passenger Login */}
          <div className="bg-gradient-to-b from-[#121c31] to-[#0e1526] border border-slate-800 hover:border-teal-500/60 hover:-translate-y-0.5 rounded-2xl p-6 flex flex-col justify-between transition duration-200 shadow-xl">
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <div className="w-12 h-12 rounded-xl bg-teal-500/15 border border-teal-500/30 text-teal-400 grid place-items-center">
                  <UserCheck className="w-6 h-6" />
                </div>
                <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded-full bg-teal-500/15 text-teal-300">
                  PASSENGER
                </span>
              </div>
              <h2 className="text-xl font-bold">Passenger Login</h2>
              <p className="text-xs text-slate-400 leading-relaxed">
                Track live buses on OpenStreetMap, navigate corridors with alternative routes, check crowd
                occupancy &amp; ETAs, and receive service alerts.
              </p>
            </div>
            <div className="pt-6 space-y-2.5">
              <button
                onClick={() => navigate("/login/passenger")}
                className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-xl bg-teal-500 hover:bg-teal-600 text-slate-950 font-bold text-sm transition"
              >
                Passenger Login <ArrowRight className="w-4 h-4" />
              </button>
              <button
                onClick={() => navigate("/register/passenger")}
                className="w-full py-2 px-4 rounded-xl border border-slate-700 hover:border-teal-400 text-xs font-semibold text-slate-300 transition"
              >
                New Passenger? Register Here
              </button>
            </div>
          </div>

          {/* 3. Transport Admin Login */}
          <div className="bg-gradient-to-b from-[#121c31] to-[#0e1526] border border-slate-800 hover:border-sky-500/60 hover:-translate-y-0.5 rounded-2xl p-6 flex flex-col justify-between transition duration-200 shadow-xl">
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <div className="w-12 h-12 rounded-xl bg-sky-500/15 border border-sky-500/30 text-sky-400 grid place-items-center">
                  <ShieldCheck className="w-6 h-6" />
                </div>
                <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded-full bg-sky-500/15 text-sky-300">
                  TRANSPORT ADMIN
                </span>
              </div>
              <h2 className="text-xl font-bold">Transport Admin Login</h2>
              <p className="text-xs text-slate-400 leading-relaxed">
                Command center for Transport Admins, Dispatchers &amp; Analysts: approve drivers, run Qiskit
                QAOA &amp; OR-Tools CP-SAT optimization, and monitor live fleet telemetry.
              </p>
            </div>
            <div className="pt-6 space-y-2.5">
              <button
                onClick={() => navigate("/login/admin")}
                className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-xl bg-gradient-to-r from-sky-500 to-blue-600 hover:from-sky-600 hover:to-blue-700 text-white font-bold text-sm transition"
              >
                Transport Admin Login <ArrowRight className="w-4 h-4" />
              </button>
              <div className="text-center text-[11px] text-slate-400">
                Strict Role-Isolated Control Centre
              </div>
            </div>
          </div>
        </section>

        {/* Platform Capabilities Strip */}
        <section className="grid grid-cols-1 md:grid-cols-3 gap-4 pt-2">
          <div className="bg-[#0e1526] border border-slate-800/80 rounded-xl p-4 flex items-start gap-3">
            <BrainCircuit className="w-5 h-5 text-sky-400 shrink-0 mt-0.5" />
            <div>
              <div className="font-semibold text-sm">XGBoost Ridership Forecasting</div>
              <div className="text-xs text-slate-400 mt-0.5">
                Predicts stop-level and route demand across peak and off-peak slots with MAE/RMSE tracking.
              </div>
            </div>
          </div>
          <div className="bg-[#0e1526] border border-slate-800/80 rounded-xl p-4 flex items-start gap-3">
            <Atom className="w-5 h-5 text-teal-400 shrink-0 mt-0.5" />
            <div>
              <div className="font-semibold text-sm">Qiskit QAOA + OR-Tools CP-SAT</div>
              <div className="text-xs text-slate-400 mt-0.5">
                Benchmarks QUBO quantum optimization against exact classical constraint scheduling.
              </div>
            </div>
          </div>
          <div className="bg-[#0e1526] border border-slate-800/80 rounded-xl p-4 flex items-start gap-3">
            <MapPin className="w-5 h-5 text-blue-400 shrink-0 mt-0.5" />
            <div>
              <div className="font-semibold text-sm">Live WebSocket &amp; Leaflet GPS</div>
              <div className="text-xs text-slate-400 mt-0.5">
                Real-time Hyderabad sample simulation, stop ETAs, alternative routes, and event notifications.
              </div>
            </div>
          </div>
        </section>
      </main>
    </div>
  );
};
