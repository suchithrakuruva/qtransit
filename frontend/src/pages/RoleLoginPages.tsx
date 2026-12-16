import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowLeft, Bus, ShieldCheck, UserCheck } from "lucide-react";
import apiClient from "../api/client";
import { useAuth } from "../context/AuthContext";

/* ============================================================================
 * 1. EXISTING DRIVER LOGIN (Mobile Number + OTP ONLY)
 * ========================================================================== */
export const DriverLoginPage: React.FC = () => {
  const { setSessionFromToken } = useAuth();
  const navigate = useNavigate();

  const [mobile, setMobile] = useState("+919876543210");
  const [otpCode, setOtpCode] = useState("");
  const [otpSent, setOtpSent] = useState(false);
  const [devNotice, setDevNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const handleSendOtp = async () => {
    setError("");
    setDevNotice("");
    setBusy(true);
    try {
      const res = await apiClient.post("/auth/driver/otp/request", {
        mobile_number: mobile.trim(),
        purpose: "driver_login",
      });
      setOtpSent(true);
      const preview = res.data.dev_otp_preview
        ? ` [Development Mode Test OTP: ${res.data.dev_otp_preview}]`
        : "";
      setDevNotice(`${res.data.message}${preview}`);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleVerifyOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const res = await apiClient.post("/auth/driver/otp/verify", {
        mobile_number: mobile.trim(),
        otp_code: otpCode.trim(),
        purpose: "driver_login",
      });
      setSessionFromToken(res.data.access_token, res.data.user);
      navigate("/driver");
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#070b14] text-slate-100 flex items-center justify-center p-4">
      <div className="w-full max-w-md bg-[#121c31] border border-slate-800 rounded-2xl p-7 shadow-2xl space-y-5">
        <Link to="/" className="inline-flex items-center gap-1.5 text-xs text-slate-400 hover:text-sky-400">
          <ArrowLeft className="w-3.5 h-3.5" /> Back to Portal Selection
        </Link>

        <div className="flex items-center gap-3">
          <div className="w-11 h-11 rounded-xl bg-amber-500/15 border border-amber-500/30 text-amber-400 grid place-items-center">
            <Bus className="w-5 h-5" />
          </div>
          <div>
            <h1 className="text-xl font-bold">Bus Driver Login</h1>
            <p className="text-xs text-slate-400">Sign in with your registered mobile number &amp; one-time password</p>
          </div>
        </div>

        {error && (
          <div className="text-xs bg-rose-500/15 border border-rose-500/40 text-rose-300 px-3 py-2 rounded-lg">
            {error}
          </div>
        )}
        {devNotice && (
          <div className="text-xs bg-emerald-500/15 border border-emerald-500/40 text-emerald-300 px-3 py-2 rounded-lg">
            {devNotice}
          </div>
        )}

        <div className="text-[11px] bg-amber-500/10 border border-amber-500/30 text-amber-200 px-3 py-2 rounded-lg">
          <strong>DEMO / SIMULATED DATA (Development OTP Mode):</strong> Sample Hyderabad Driver{" "}
          <code>+919876543210</code>. Never expose dev OTP previews in production.
        </div>

        <form onSubmit={handleVerifyOtp} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-slate-400 mb-1">Registered Mobile Number</label>
            <div className="flex gap-2">
              <input
                type="tel"
                required
                value={mobile}
                onChange={(e) => setMobile(e.target.value)}
                placeholder="+919876543210"
                className="flex-1 bg-[#0a101d] border border-slate-800 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-amber-500"
              />
              <button
                type="button"
                disabled={busy}
                onClick={handleSendOtp}
                className="px-3.5 py-2 rounded-lg bg-amber-500 hover:bg-amber-600 text-slate-950 font-bold text-xs"
              >
                Send OTP
              </button>
            </div>
            <p className="text-[11px] text-slate-500 mt-1">
              Demo approved driver mobile: <code>+919876543210</code> (Carlos Rivera)
            </p>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-400 mb-1">6-Digit One-Time Password (OTP)</label>
            <input
              type="text"
              maxLength={6}
              required
              value={otpCode}
              onChange={(e) => setOtpCode(e.target.value)}
              placeholder="Enter 6-digit OTP"
              className="w-full bg-[#0a101d] border border-slate-800 rounded-lg px-3 py-2 text-sm tracking-widest focus:outline-none focus:border-amber-500"
            />
          </div>

          <button
            type="submit"
            disabled={busy || !otpSent}
            className="w-full py-2.5 rounded-lg bg-amber-500 hover:bg-amber-600 disabled:opacity-45 text-slate-950 font-bold text-sm"
          >
            {busy ? "Verifying..." : "Verify OTP & Open Driver Dashboard"}
          </button>
        </form>

        <div className="pt-3 border-t border-slate-800 text-center space-y-2">
          <div className="text-xs text-slate-400">New bus operator joining the fleet?</div>
          <Link
            to="/register/driver"
            className="inline-block w-full py-2 rounded-lg border border-slate-700 hover:border-amber-400 text-xs font-semibold text-amber-300"
          >
            Complete New Driver Registration →
          </Link>
        </div>
      </div>
    </div>
  );
};

/* ============================================================================
 * 2. EXISTING PASSENGER LOGIN (Registered Mobile Number + OTP ONLY)
 * ========================================================================== */
export const PassengerLoginPage: React.FC = () => {
  const { setSessionFromToken } = useAuth();
  const navigate = useNavigate();

  const [mobile, setMobile] = useState("+919876500105");
  const [otpCode, setOtpCode] = useState("");
  const [otpSent, setOtpSent] = useState(false);
  const [devNotice, setDevNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const handleSendOtp = async () => {
    setError("");
    setDevNotice("");
    setBusy(true);
    try {
      const res = await apiClient.post("/auth/passenger/otp/request", {
        mobile_number: mobile.trim(),
        purpose: "passenger_login",
      });
      setOtpSent(true);
      const preview = res.data.dev_otp_preview
        ? ` [Development Mode Test OTP: ${res.data.dev_otp_preview}]`
        : "";
      setDevNotice(`${res.data.message}${preview}`);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleVerifyOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const res = await apiClient.post("/auth/passenger/otp/verify", {
        mobile_number: mobile.trim(),
        otp_code: otpCode.trim(),
        purpose: "passenger_login",
      });
      setSessionFromToken(res.data.access_token, res.data.user);
      navigate("/passenger");
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#070b14] text-slate-100 flex items-center justify-center p-4">
      <div className="w-full max-w-md bg-[#121c31] border border-slate-800 rounded-2xl p-7 shadow-2xl space-y-5">
        <Link to="/" className="inline-flex items-center gap-1.5 text-xs text-slate-400 hover:text-emerald-400">
          <ArrowLeft className="w-3.5 h-3.5" /> Back to Portal Selection
        </Link>

        <div className="flex items-center gap-3">
          <div className="w-11 h-11 rounded-xl bg-emerald-500/15 border border-emerald-500/30 text-emerald-400 grid place-items-center">
            <UserCheck className="w-5 h-5" />
          </div>
          <div>
            <h1 className="text-xl font-bold">Passenger Login</h1>
            <p className="text-xs text-slate-400">Sign in with your registered mobile number &amp; one-time password</p>
          </div>
        </div>

        {error && <div className="text-xs bg-rose-500/15 border border-rose-500/40 text-rose-300 px-3 py-2 rounded-lg">{error}</div>}
        {devNotice && <div className="text-xs bg-emerald-500/15 border border-emerald-500/40 text-emerald-300 px-3 py-2 rounded-lg">{devNotice}</div>}

        <div className="text-[11px] bg-teal-500/10 border border-teal-500/30 text-teal-200 px-3 py-2 rounded-lg">
          <strong>DEMO / SIMULATED DATA (Development OTP Mode):</strong> Sample Hyderabad Passenger{" "}
          <code>+919876500105</code>. Connect an SMS gateway in production.
        </div>

        <form onSubmit={handleVerifyOtp} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-slate-400 mb-1">Registered Mobile Number</label>
            <div className="flex gap-2">
              <input
                type="tel"
                required
                value={mobile}
                onChange={(e) => setMobile(e.target.value)}
                placeholder="+919876500105"
                className="flex-1 bg-[#0a101d] border border-slate-800 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-emerald-500"
              />
              <button
                type="button"
                disabled={busy}
                onClick={handleSendOtp}
                className="px-3.5 py-2 rounded-lg bg-emerald-500 hover:bg-emerald-600 text-slate-950 font-bold text-xs"
              >
                Send OTP
              </button>
            </div>
            <p className="text-[11px] text-slate-500 mt-1">
              Demo registered passenger mobile: <code>+919876500105</code> (Aisha Khan)
            </p>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-400 mb-1">6-Digit One-Time Password (OTP)</label>
            <input
              type="text"
              maxLength={6}
              required
              value={otpCode}
              onChange={(e) => setOtpCode(e.target.value)}
              placeholder="Enter 6-digit OTP"
              className="w-full bg-[#0a101d] border border-slate-800 rounded-lg px-3 py-2 text-sm tracking-widest focus:outline-none focus:border-emerald-500"
            />
          </div>

          <button
            type="submit"
            disabled={busy || !otpSent}
            className="w-full py-2.5 rounded-lg bg-emerald-500 hover:bg-emerald-600 disabled:opacity-45 text-slate-950 font-bold text-sm"
          >
            {busy ? "Verifying..." : "Verify OTP & Open Passenger Hub"}
          </button>
        </form>

        <div className="pt-3 border-t border-slate-800 text-center space-y-2">
          <div className="text-xs text-slate-400">New passenger commuting with QTransit?</div>
          <Link
            to="/register/passenger"
            className="inline-block w-full py-2 rounded-lg border border-slate-700 hover:border-emerald-400 text-xs font-semibold text-emerald-300"
          >
            New Passenger? Register Here →
          </Link>
        </div>
      </div>
    </div>
  );
};

/* ============================================================================
 * 3. TRANSPORT ADMIN / DISPATCHER / ANALYST LOGIN
 * ========================================================================== */
export const AdminLoginPage: React.FC = () => {
  const { login, verifyOtpLogin, logout } = useAuth();
  const navigate = useNavigate();

  const [mode, setMode] = useState<"password" | "otp">("password");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [otpIdent, setOtpIdent] = useState("admin");
  const [otpCode, setOtpCode] = useState("");
  const [otpSent, setOtpSent] = useState(false);
  const [info, setInfo] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const handleSignIn = async (u: string, p: string) => {
    setError("");
    setBusy(true);
    try {
      const loggedUser = await login(u, p);
      if (loggedUser.role === "driver" || loggedUser.role === "passenger") {
        logout();
        setError("Drivers and Passengers cannot sign in through the Transport Admin portal.");
        return;
      }
      navigate("/ops");
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const requestOtp = async () => {
    setError("");
    setInfo("");
    setBusy(true);
    try {
      const res = await apiClient.post("/auth/otp/request", { identifier: otpIdent.trim(), purpose: "login" });
      setOtpSent(true);
      setInfo(`${res.data.message} Demo OTP: ${res.data.demo_otp_preview}`);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const verifyOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const loggedUser = await verifyOtpLogin(otpIdent.trim(), otpCode.trim());
      if (loggedUser.role === "driver" || loggedUser.role === "passenger") {
        logout();
        setError("Access denied for this portal.");
        return;
      }
      navigate("/ops");
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#070b14] text-slate-100 flex items-center justify-center p-4">
      <div className="w-full max-w-md bg-[#121c31] border border-slate-800 rounded-2xl p-7 shadow-2xl space-y-5">
        <Link to="/" className="inline-flex items-center gap-1.5 text-xs text-slate-400 hover:text-sky-400">
          <ArrowLeft className="w-3.5 h-3.5" /> Back to Portal Selection
        </Link>

        <div className="flex items-center gap-3">
          <div className="w-11 h-11 rounded-xl bg-sky-500/15 border border-sky-500/30 text-sky-400 grid place-items-center">
            <ShieldCheck className="w-5 h-5" />
          </div>
          <div>
            <h1 className="text-xl font-bold">Transport Admin Login</h1>
            <p className="text-xs text-slate-400">Operations, Quantum Optimization, ML Forecasting &amp; Driver Approvals</p>
          </div>
        </div>

        <div className="grid grid-cols-2 bg-[#0a101d] p-1 rounded-xl border border-slate-800 text-xs font-semibold">
          <button type="button" onClick={() => setMode("password")} className={`py-2 rounded-lg ${mode === "password" ? "bg-[#121c31] text-sky-400" : "text-slate-400"}`}>
            Password
          </button>
          <button type="button" onClick={() => setMode("otp")} className={`py-2 rounded-lg ${mode === "otp" ? "bg-[#121c31] text-sky-400" : "text-slate-400"}`}>
            OTP Login
          </button>
        </div>

        {error && <div className="text-xs bg-rose-500/15 border border-rose-500/40 text-rose-300 px-3 py-2 rounded-lg">{error}</div>}
        {info && <div className="text-xs bg-emerald-500/15 border border-emerald-500/40 text-emerald-300 px-3 py-2 rounded-lg">{info}</div>}

        {mode === "password" ? (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              handleSignIn(username.trim(), password);
            }}
            className="space-y-4"
          >
            <div>
              <label className="block text-xs font-semibold text-slate-400 mb-1">Admin / Operations Username</label>
              <input type="text" required value={username} onChange={(e) => setUsername(e.target.value)} placeholder="admin" className="w-full bg-[#0a101d] border border-slate-800 rounded-lg px-3 py-2 text-sm" />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-400 mb-1">Password</label>
              <input type="password" required value={password} onChange={(e) => setPassword(e.target.value)} placeholder="••••••••" className="w-full bg-[#0a101d] border border-slate-800 rounded-lg px-3 py-2 text-sm" />
            </div>
            <button type="submit" disabled={busy} className="w-full py-2.5 rounded-lg bg-sky-500 hover:bg-sky-600 text-white font-bold text-sm">
              Sign In to Operations Center
            </button>
            <div className="space-y-1.5 pt-2 border-t border-slate-800">
              <div className="text-[10px] uppercase tracking-wider text-amber-300 font-bold text-center">
                DEMO / SIMULATED DEV MODE (Sample Accounts — Not Production Secrets)
              </div>
              <div className="grid grid-cols-3 gap-1.5 text-xs">
                {[
                  ["Admin", "admin", "Admin@123"],
                  ["Dispatcher", "dispatcher", "Dispatch@123"],
                  ["Analyst", "analyst", "Analyst@123"],
                ].map(([lbl, u, p]) => (
                  <button
                    key={u}
                    type="button"
                    disabled={busy}
                    onClick={() => handleSignIn(u, p)}
                    className="py-1.5 rounded-lg border border-slate-700 hover:border-sky-400 text-slate-300 font-medium"
                  >
                    {lbl}
                  </button>
                ))}
              </div>
            </div>
          </form>
        ) : (
          <form onSubmit={verifyOtp} className="space-y-4">
            <div className="flex gap-2">
              <input type="text" required value={otpIdent} onChange={(e) => setOtpIdent(e.target.value)} className="flex-1 bg-[#0a101d] border border-slate-800 rounded-lg px-3 py-2 text-sm" />
              <button type="button" onClick={requestOtp} className="px-3 py-2 rounded-lg bg-violet-600 text-white text-xs font-semibold">
                Send OTP
              </button>
            </div>
            <input type="text" maxLength={6} required value={otpCode} onChange={(e) => setOtpCode(e.target.value)} placeholder="6-digit OTP" className="w-full bg-[#0a101d] border border-slate-800 rounded-lg px-3 py-2 text-sm tracking-widest" />
            <button type="submit" disabled={busy || !otpSent} className="w-full py-2.5 rounded-lg bg-sky-500 text-white font-bold text-sm">
              Verify OTP &amp; Enter Command
            </button>
          </form>
        )}
      </div>
    </div>
  );
};
