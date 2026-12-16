import React, { useEffect, useState } from "react";
import apiClient from "../api/client";
import { useAuth } from "../context/AuthContext";
import type { User } from "../types";

export const AdminPage: React.FC = () => {
  const { hasRole } = useAuth();
  const [users, setUsers] = useState<User[]>([]);
  const [driverApps, setDriverApps] = useState<any[]>([]);
  const [driverFilter, setDriverFilter] = useState("pending_approval");
  const [passengers, setPassengers] = useState<any[]>([]);
  const [adminAlerts, setAdminAlerts] = useState<any[]>([]);
  const [logs, setLogs] = useState<any[]>([]);
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");
  const isAdmin = hasRole("admin");

  const loadData = async () => {
    try {
      const [l, p, alerts] = await Promise.all([
        apiClient.get("/audit-logs?limit=60"),
        apiClient.get("/passengers"),
        hasRole("admin", "dispatcher") ? apiClient.get("/admin/notifications") : Promise.resolve({ data: [] }),
      ]);
      setLogs(l.data);
      setPassengers(p.data);
      setAdminAlerts(alerts.data || []);
      if (isAdmin) {
        const [u, d] = await Promise.all([
          apiClient.get<User[]>("/users"),
          apiClient.get("/admin/drivers", { params: driverFilter ? { approval_status: driverFilter } : {} }),
        ]);
        setUsers(u.data);
        setDriverApps(d.data);
      }
    } catch (err: any) {
      setError(err.message);
    }
  };

  useEffect(() => {
    loadData();
  }, [driverFilter]);

  const decideDriver = async (driverId: number, decision: "approve" | "reject") => {
    setError("");
    setMsg("");
    try {
      const reason = decision === "reject" ? window.prompt("Optional rejection reason:", "Verification documents incomplete") || undefined : undefined;
      await apiClient.post(`/admin/drivers/${driverId}/decision`, {
        decision,
        rejection_reason: reason,
      });
      setMsg(`Driver #${driverId} ${decision === "approve" ? "approved" : "rejected"}.`);
      await loadData();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const updateRole = async (u: User, role: string) => {
    await apiClient.patch(`/users/${u.id}`, { role, is_active: u.is_active });
    await loadData();
  };

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Admin Driver Approvals, RBAC &amp; Audit Trail</h1>
        <p className="text-xs text-slate-400">
          Review pending driver registrations, manage user roles, and monitor immutable operational audit logs
        </p>
      </div>

      {error && <div className="text-xs bg-rose-500/15 border border-rose-500/40 text-rose-300 px-3 py-2 rounded-lg">{error}</div>}
      {msg && <div className="text-xs bg-emerald-500/15 border border-emerald-500/40 text-emerald-300 px-3 py-2 rounded-lg">{msg}</div>}

      {adminAlerts.length > 0 && (
        <div className="bg-[#121c31] border border-rose-500/40 rounded-xl p-4 space-y-2">
          <h2 className="font-semibold text-sm text-rose-300">Live Driver Breakdown, Delay &amp; Emergency Alerts</h2>
          <div className="space-y-2 max-h-48 overflow-y-auto">
            {adminAlerts.map((a) => (
              <div key={a.id} className="bg-[#0a101d] border border-slate-800 rounded-lg p-2.5 text-xs flex justify-between gap-2">
                <div>
                  <strong className={a.severity === "critical" ? "text-rose-400" : "text-amber-300"}>{a.title}</strong>
                  <div className="text-slate-300 mt-0.5">{a.message}</div>
                </div>
                <span className="text-slate-500 shrink-0">{new Date(a.created_at).toLocaleTimeString()}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Driver Approval Queue */}
      {isAdmin && (
        <div className="bg-[#121c31] border border-amber-500/30 rounded-xl p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="font-semibold text-sm text-amber-300">Driver Registration Approval Queue</h2>
              <p className="text-xs text-slate-400">
                Displays masked Aadhaar reference &amp; simulated verification status — approve to enable driver mobile OTP login
              </p>
            </div>
            <select
              value={driverFilter}
              onChange={(e) => setDriverFilter(e.target.value)}
              className="bg-[#0a101d] border border-slate-800 rounded-lg px-2.5 py-1.5 text-xs"
            >
              <option value="pending_approval">Pending Approval</option>
              <option value="approved">Approved</option>
              <option value="rejected">Rejected</option>
              <option value="">All Drivers</option>
            </select>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="text-slate-400 uppercase border-b border-slate-800">
                <tr>
                  <th className="py-2 px-2">Emp ID</th>
                  <th className="py-2 px-2">Driver &amp; Mobile</th>
                  <th className="py-2 px-2">Masked Aadhaar</th>
                  <th className="py-2 px-2">Licence &amp; Status</th>
                  <th className="py-2 px-2">Bus / Route / Depot</th>
                  <th className="py-2 px-2">Approval</th>
                  <th className="py-2 px-2">Action</th>
                </tr>
              </thead>
              <tbody>
                {driverApps.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="py-4 text-center text-slate-400">No driver registrations in this filter.</td>
                  </tr>
                ) : (
                  driverApps.map((d) => (
                    <tr key={d.id} className="border-b border-slate-800/60">
                      <td className="py-2 px-2 font-bold">{d.employee_code}</td>
                      <td className="py-2 px-2">
                        <div className="font-semibold">{d.full_name}</div>
                        <div className="text-slate-400">{d.phone} {d.mobile_otp_verified ? "✓ OTP" : ""}</div>
                      </td>
                      <td className="py-2 px-2">
                        <div>{d.aadhaar_masked || "-"}</div>
                        <div className="text-[11px] text-amber-300">{d.aadhaar_verification_status}</div>
                      </td>
                      <td className="py-2 px-2">
                        <div>{d.license_number}</div>
                        <div className="text-[11px] text-slate-400">{d.license_verification_status} • Exp {d.license_expiry_date}</div>
                      </td>
                      <td className="py-2 px-2">
                        <div>{d.assigned_bus_number || "-"} ({d.bus_type || "-"}) • {d.assigned_route_code || "-"}</div>
                        <div className="text-[11px] text-slate-400">{d.depot_division}</div>
                      </td>
                      <td className="py-2 px-2">
                        <span className={`px-2 py-0.5 rounded-full font-semibold ${
                          d.approval_status === "approved"
                            ? "bg-emerald-500/20 text-emerald-300"
                            : d.approval_status === "rejected"
                            ? "bg-rose-500/20 text-rose-300"
                            : "bg-amber-500/20 text-amber-300"
                        }`}>
                          {d.approval_status}
                        </span>
                      </td>
                      <td className="py-2 px-2 flex gap-1.5">
                        {d.approval_status !== "approved" && (
                          <button onClick={() => decideDriver(d.id, "approve")} className="px-2.5 py-1 rounded bg-emerald-500 text-slate-950 font-bold">
                            Approve
                          </button>
                        )}
                        {d.approval_status !== "rejected" && (
                          <button onClick={() => decideDriver(d.id, "reject")} className="px-2.5 py-1 rounded border border-rose-500/40 text-rose-300">
                            Reject
                          </button>
                        )}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {isAdmin && (
          <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 overflow-x-auto">
            <h2 className="font-semibold text-sm mb-3">User Profiles &amp; Roles</h2>
            <table className="w-full text-xs text-left">
              <thead className="text-slate-400 uppercase border-b border-slate-800">
                <tr>
                  <th className="py-2">User</th>
                  <th className="py-2">Email</th>
                  <th className="py-2">Role</th>
                </tr>
              </thead>
              <tbody>
                {users.map((u) => (
                  <tr key={u.id} className="border-b border-slate-800/60">
                    <td className="py-2 font-semibold">{u.username}</td>
                    <td className="py-2 text-slate-400">{u.email}</td>
                    <td className="py-2">
                      <select
                        value={u.role}
                        onChange={(e) => updateRole(u, e.target.value)}
                        className="bg-[#0a101d] border border-slate-800 rounded px-2 py-1"
                      >
                        {["admin", "dispatcher", "analyst", "driver", "passenger", "viewer"].map((r) => (
                          <option key={r} value={r}>{r}</option>
                        ))}
                      </select>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 overflow-x-auto">
          <h2 className="font-semibold text-sm mb-3">Registered Passenger Smart-Cards</h2>
          <table className="w-full text-xs text-left">
            <thead className="text-slate-400 uppercase border-b border-slate-800">
              <tr>
                <th className="py-2">Card</th>
                <th className="py-2">Passenger</th>
                <th className="py-2">Pass</th>
                <th className="py-2">Commute</th>
                <th className="py-2">Wallet</th>
              </tr>
            </thead>
            <tbody>
              {passengers.map((p) => (
                <tr key={p.id} className="border-b border-slate-800/60">
                  <td className="py-2 font-bold">{p.card_number}</td>
                  <td className="py-2">{p.full_name}</td>
                  <td className="py-2 capitalize">{p.pass_type}</td>
                  <td className="py-2">{p.home_stop} → {p.work_stop}</td>
                  <td className="py-2 text-emerald-400">${p.wallet_balance.toFixed(2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 overflow-x-auto max-h-96 overflow-y-auto">
        <h2 className="font-semibold text-sm mb-3">System Audit Logs</h2>
        <table className="w-full text-xs text-left">
          <thead className="text-slate-400 uppercase border-b border-slate-800">
            <tr>
              <th className="py-2">Time</th>
              <th className="py-2">User</th>
              <th className="py-2">Action</th>
              <th className="py-2">Resource</th>
              <th className="py-2">Details</th>
            </tr>
          </thead>
          <tbody>
            {logs.map((l) => (
              <tr key={l.id} className="border-b border-slate-800/60">
                <td className="py-2 text-slate-400">{new Date(l.created_at).toLocaleTimeString()}</td>
                <td className="py-2 font-semibold">{l.username}</td>
                <td className="py-2 text-sky-400">{l.action}</td>
                <td className="py-2">{l.resource}</td>
                <td className="py-2">{l.details}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
