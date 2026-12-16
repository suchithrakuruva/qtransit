import React, { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import apiClient from "../api/client";
import { useAuth } from "../context/AuthContext";
import type { OptimizationRun } from "../types";

export const OptimizerPage: React.FC = () => {
  const { hasRole } = useAuth();
  const [labTab, setLabTab] = useState<"qubo_lab" | "network_opt">("qubo_lab");

  // --- QUBO & QAOA Bus-to-Route Lab State ---
  const [numBuses, setNumBuses] = useState(3);
  const [numRoutes, setNumRoutes] = useState(2);
  const [labReps, setLabReps] = useState(2);
  const [labOptimizer, setLabOptimizer] = useState<"COBYLA" | "SLSQP">("COBYLA");
  const [labMaxIter, setLabMaxIter] = useState(35);
  const [labCostW, setLabCostW] = useState(0.25);
  const [labWaitW, setLabWaitW] = useState(0.25);
  const [labUnderW, setLabUnderW] = useState(0.25);
  const [labOverW, setLabOverW] = useState(0.25);
  const [simFailure, setSimFailure] = useState(false);
  const [labResult, setLabResult] = useState<any | null>(null);
  const [labBusy, setLabBusy] = useState(false);

  // --- Full-Network Hybrid Optimizer State ---
  const [runs, setRuns] = useState<OptimizationRun[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [algorithm, setAlgorithm] = useState("hybrid_quantum_classical");
  const [maxBuses, setMaxBuses] = useState(15);
  const [dayOfWeek, setDayOfWeek] = useState(1);
  const [wCost, setWCost] = useState(0.3);
  const [wWait, setWWait] = useState(0.35);
  const [wOverload, setWOverload] = useState(0.25);
  const [wCo2, setWCo2] = useState(0.1);
  const [qaoaReps, setQaoaReps] = useState(2);
  const [qaoaMaxIter, setQaoaMaxIter] = useState(35);
  const [applyNow, setApplyNow] = useState(true);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");

  const canRun = hasRole("admin", "dispatcher", "analyst");
  const canApply = hasRole("admin", "dispatcher");

  const runQuantumLab = async (opts?: { overrideFailure?: boolean }) => {
    setLabBusy(true);
    setError("");
    setMsg("");
    try {
      const res = await apiClient.post("/quantum/lab", {
        num_buses: numBuses,
        num_routes: numRoutes,
        qaoa_reps: labReps,
        classical_optimizer: labOptimizer,
        maxiter: labMaxIter,
        weight_cost: labCostW,
        weight_wait: labWaitW,
        weight_underutil: labUnderW,
        weight_overcrowd: labOverW,
        simulate_failure: opts?.overrideFailure ?? simFailure,
      });
      setLabResult(res.data);
      if (res.data.quantum_status === "completed") {
        setMsg(`Qiskit QAOA Lab completed (${res.data.circuit_info.num_qubits} qubits, p=${res.data.circuit_info.circuit_depth_p}) vs OR-Tools CP-SAT.`);
      }
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLabBusy(false);
    }
  };

  const loadRuns = async () => {
    const res = await apiClient.get<OptimizationRun[]>("/optimize/runs");
    setRuns(res.data);
    if (!selectedId && res.data.length) {
      const applied = res.data.find((r) => r.is_applied);
      setSelectedId((applied || res.data[0]).id);
    }
  };

  useEffect(() => {
    loadRuns().catch((e) => setError(e.message));
    if (canRun) {
      runQuantumLab({ overrideFailure: false });
    }
  }, []);

  const handleRun = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    setMsg("");
    try {
      const res = await apiClient.post<OptimizationRun>("/optimize/run", {
        algorithm,
        max_active_buses: maxBuses,
        day_of_week: dayOfWeek,
        weight_cost: wCost,
        weight_wait: wWait,
        weight_overload: wOverload,
        weight_emissions: wCo2,
        qaoa_reps: qaoaReps,
        qaoa_maxiter: qaoaMaxIter,
        apply_immediately: applyNow && canApply,
      });
      setSelectedId(res.data.id);
      setMsg(`Run #${res.data.id} (${res.data.algorithm}) solved in ${res.data.solve_time_ms} ms.`);
      await loadRuns();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleBenchmarkAll = async () => {
    setBusy(true);
    setError("");
    setMsg("");
    try {
      let lastId: number | null = null;
      for (const alg of ["classical_cpsat_ortools", "quantum_qaoa_qiskit", "hybrid_quantum_classical"]) {
        const res = await apiClient.post<OptimizationRun>("/optimize/run", {
          algorithm: alg,
          max_active_buses: maxBuses,
          day_of_week: dayOfWeek,
          weight_cost: wCost,
          weight_wait: wWait,
          weight_overload: wOverload,
          weight_emissions: wCo2,
          qaoa_reps: qaoaReps,
          qaoa_maxiter: qaoaMaxIter,
          apply_immediately: false,
        });
        lastId = res.data.id;
      }
      if (lastId) setSelectedId(lastId);
      setMsg("Completed Classical CP-SAT vs Qiskit QAOA vs Hybrid comparison benchmark!");
      await loadRuns();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const applyRun = async (runId: number) => {
    try {
      await apiClient.post(`/optimize/${runId}/apply`);
      setMsg(`Applied Optimization Run #${runId} to live fleet & timetable.`);
      await loadRuns();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const selected = runs.find((r) => r.id === selectedId) || runs[0];
  const latestByAlg = new Map<string, OptimizationRun>();
  runs.forEach((r) => {
    if (!latestByAlg.has(r.algorithm)) latestByAlg.set(r.algorithm, r);
  });
  const benchmarkData = Array.from(latestByAlg.values()).map((r) => ({
    name:
      r.algorithm === "classical_cpsat_ortools"
        ? "OR-Tools CP-SAT"
        : r.algorithm === "quantum_qaoa_qiskit"
        ? "Qiskit QAOA"
        : "Hybrid Q+C",
    cost: Math.round(r.total_cost),
    wait: r.avg_wait_min,
    util: r.avg_utilization_pct,
  }));

  const labCompChartData = labResult
    ? [
        {
          metric: "Solution Quality (%)",
          "Classical CP-SAT": labResult.classical.solution_quality_pct,
          "Quantum QAOA": labResult.quantum_status === "completed" ? labResult.quantum.solution_quality_pct : 0,
        },
        {
          metric: "Solve Time (ms)",
          "Classical CP-SAT": labResult.classical.execution_time_ms,
          "Quantum QAOA": labResult.quantum.execution_time_ms || 0,
        },
        {
          metric: "Violations",
          "Classical CP-SAT": labResult.classical.constraint_violations,
          "Quantum QAOA": labResult.quantum_status === "completed" ? labResult.quantum.constraint_violations : 0,
        },
      ]
    : [];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap justify-between items-center gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Quantum Optimization Lab – QUBO &amp; QAOA</h1>
          <p className="text-xs text-slate-400">
            Qiskit Optimization (QuadraticProgram → QUBO → Ising Hamiltonian) + QAOA (StatevectorSampler Simulator) vs Google OR-Tools CP-SAT
          </p>
        </div>
        <div className="flex rounded-xl border border-slate-800 bg-[#121c31] p-1 text-xs">
          <button
            onClick={() => setLabTab("qubo_lab")}
            className={`px-3 py-1.5 rounded-lg font-semibold ${
              labTab === "qubo_lab" ? "bg-violet-500/20 text-violet-300 border border-violet-500/40" : "text-slate-400"
            }`}
          >
            QUBO x(i,j) &amp; QAOA Lab
          </button>
          <button
            onClick={() => setLabTab("network_opt")}
            className={`px-3 py-1.5 rounded-lg font-semibold ${
              labTab === "network_opt" ? "bg-sky-500/20 text-sky-300 border border-sky-500/40" : "text-slate-400"
            }`}
          >
            Full-Network Hybrid Solver
          </button>
        </div>
      </div>

      {error && <div className="text-xs bg-rose-500/15 border border-rose-500/40 text-rose-300 px-3 py-2 rounded-lg">{error}</div>}
      {msg && <div className="text-xs bg-emerald-500/15 border border-emerald-500/40 text-emerald-300 px-3 py-2 rounded-lg">{msg}</div>}

      {/* =================================================================== */}
      {/* TAB 1: EXPERIMENTAL QUBO x(i,j) + QAOA LAB                         */}
      {/* =================================================================== */}
      {labTab === "qubo_lab" && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                runQuantumLab();
              }}
              className="bg-[#121c31] border border-slate-800 rounded-xl p-4 space-y-3 text-xs"
            >
              <div className="flex justify-between items-center">
                <h2 className="font-semibold text-sm text-violet-300">QAOA Experiment Controls</h2>
                <span className="px-2 py-0.5 rounded-full bg-emerald-500/15 text-emerald-300 text-[10px] font-semibold">
                  Free Local Simulator
                </span>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="text-[11px] text-slate-400">Buses (i)</label>
                  <select value={numBuses} onChange={(e) => setNumBuses(Number(e.target.value))} className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2">
                    {[2, 3, 4].map((n) => (
                      <option key={n} value={n}>{n} Buses</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="text-[11px] text-slate-400">Routes (j)</label>
                  <select value={numRoutes} onChange={(e) => setNumRoutes(Number(e.target.value))} className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2">
                    {[2, 3].map((n) => (
                      <option key={n} value={n}>{n} Routes</option>
                    ))}
                  </select>
                </div>
              </div>
              <div className="grid grid-cols-3 gap-2">
                <div>
                  <label className="text-[11px] text-slate-400">Depth (reps p)</label>
                  <input type="number" min={1} max={4} value={labReps} onChange={(e) => setLabReps(Number(e.target.value))} className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
                </div>
                <div>
                  <label className="text-[11px] text-slate-400">Optimizer</label>
                  <select value={labOptimizer} onChange={(e) => setLabOptimizer(e.target.value as any)} className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2">
                    <option value="COBYLA">COBYLA</option>
                    <option value="SLSQP">SLSQP</option>
                  </select>
                </div>
                <div>
                  <label className="text-[11px] text-slate-400">Max Iter</label>
                  <input type="number" min={10} max={100} value={labMaxIter} onChange={(e) => setLabMaxIter(Number(e.target.value))} className="w-full mt-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
                </div>
              </div>

              {[
                ["Operational Cost Weight", labCostW, setLabCostW],
                ["Waiting Time Weight", labWaitW, setLabWaitW],
                ["Underutilization Penalty", labUnderW, setLabUnderW],
                ["Overcrowding Penalty", labOverW, setLabOverW],
              ].map(([lbl, v, setter]: any) => (
                <div key={lbl}>
                  <div className="flex justify-between text-slate-400">
                    <span>{lbl}</span>
                    <b className="text-slate-200">{v.toFixed(2)}</b>
                  </div>
                  <input type="range" min="0" max="1" step="0.05" value={v} onChange={(e) => setter(Number(e.target.value))} className="w-full accent-violet-500" />
                </div>
              ))}

              <label className="flex items-center gap-2 text-slate-400 cursor-pointer">
                <input type="checkbox" checked={simFailure} onChange={(e) => setSimFailure(e.target.checked)} />
                <span>Test Quantum Failure Fallback (No Invented Results)</span>
              </label>

              <button
                type="submit"
                disabled={!canRun || labBusy}
                className="w-full py-2.5 rounded-lg bg-violet-600 hover:bg-violet-500 disabled:opacity-45 text-white font-bold"
              >
                {labBusy ? "Executing Qiskit QAOA Simulator..." : "Execute QUBO + QAOA Experiment"}
              </button>
            </form>

            {/* Right 2 columns: Comparison Table + Charts */}
            <div className="lg:col-span-2 space-y-4">
              {labResult && (
                <>
                  {labResult.quantum_status === "failed" && (
                    <div className="bg-rose-500/15 border border-rose-500/40 rounded-xl p-3 text-xs text-rose-200">
                      <strong className="text-rose-300">Quantum QAOA Execution Failed:</strong> {labResult.quantum_error}
                      <div className="text-emerald-300 mt-1">
                        Classical Google OR-Tools CP-SAT ran independently and remained fully operational (no quantum values invented).
                      </div>
                    </div>
                  )}

                  {/* Step 4: Structured Classical CP-SAT vs Quantum QAOA Table */}
                  <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 overflow-x-auto">
                    <h2 className="font-semibold text-sm mb-2">Step 4: Classical CP-SAT vs Quantum QAOA Comparison</h2>
                    <table className="w-full text-xs text-left">
                      <thead className="text-slate-400 uppercase border-b border-slate-800">
                        <tr>
                          <th className="py-2">Metric</th>
                          <th className="py-2 text-sky-300">Classical CP-SAT</th>
                          <th className="py-2 text-violet-300">Quantum QAOA (StatevectorSampler)</th>
                        </tr>
                      </thead>
                      <tbody>
                        {labResult.comparison_table.map((row: any) => (
                          <tr key={row.metric} className="border-b border-slate-800/60">
                            <td className="py-2 font-semibold">{row.metric}</td>
                            <td className="py-2 text-sky-300 font-bold">{row.classical_cpsat}</td>
                            <td className={`py-2 font-bold ${row.quantum_qaoa.startsWith("FAILED") ? "text-rose-400" : "text-violet-300"}`}>
                              {row.quantum_qaoa}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>

                  {/* Charts: Optimization Progress & Comparison */}
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4">
                      <h3 className="font-semibold text-sm mb-2">QAOA Optimization Progress (Energy)</h3>
                      {labResult.quantum.optimization_progress?.length ? (
                        <div className="h-52">
                          <ResponsiveContainer width="100%" height="100%">
                            <LineChart data={labResult.quantum.optimization_progress}>
                              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                              <XAxis dataKey="step" stroke="#94a3b8" fontSize={11} />
                              <YAxis stroke="#94a3b8" fontSize={11} />
                              <Tooltip contentStyle={{ backgroundColor: "#0e1526", borderColor: "#1e293b" }} />
                              <Legend />
                              <Line type="monotone" dataKey="best_energy" name="Best Energy" stroke="#34d399" strokeWidth={2} dot={false} />
                              <Line type="monotone" dataKey="mean_energy" name="Expectation ⟨H_C⟩" stroke="#a78bfa" strokeWidth={1.5} dot={false} />
                            </LineChart>
                          </ResponsiveContainer>
                        </div>
                      ) : (
                        <div className="h-52 flex items-center justify-center text-xs text-slate-500">
                          No QAOA trace recorded (quantum run failed or skipped).
                        </div>
                      )}
                    </div>

                    <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4">
                      <h3 className="font-semibold text-sm mb-2">Classical vs Quantum Comparison Graph</h3>
                      <div className="h-52">
                        <ResponsiveContainer width="100%" height="100%">
                          <BarChart data={labCompChartData}>
                            <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                            <XAxis dataKey="metric" stroke="#94a3b8" fontSize={10} />
                            <YAxis stroke="#94a3b8" fontSize={11} />
                            <Tooltip contentStyle={{ backgroundColor: "#0e1526", borderColor: "#1e293b" }} />
                            <Legend />
                            <Bar dataKey="Classical CP-SAT" fill="#38bdf8" radius={[4, 4, 0, 0]} />
                            <Bar dataKey="Quantum QAOA" fill="#a78bfa" radius={[4, 4, 0, 0]} />
                          </BarChart>
                        </ResponsiveContainer>
                      </div>
                    </div>
                  </div>
                </>
              )}
            </div>
          </div>

          {/* Step 1-3 Breakdown: QUBO Formulation, QAOA Circuit Info, Best Decoded Solution */}
          {labResult && (
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 text-xs">
              <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 space-y-2">
                <h3 className="font-semibold text-sm text-sky-300">Step 1 &amp; 2: QUBO Formulation &amp; Ising</h3>
                <p className="text-slate-400">{labResult.problem.description}</p>
                <div className="bg-[#0a101d] border border-slate-800 rounded-lg p-2.5 space-y-1">
                  <div><b>Binary Variables ({labResult.qubo_formulation.num_binary_vars}):</b></div>
                  <div className="text-sky-300 break-words">{labResult.problem.decision_variables.join(", ")}</div>
                </div>
                <div className="bg-[#0a101d] border border-slate-800 rounded-lg p-2.5 space-y-1">
                  <div><b>Constraint Penalties:</b></div>
                  <div className="text-slate-300">Bus Uniqueness: <code>{labResult.qubo_formulation.constraint_penalties.bus_uniqueness}</code></div>
                  <div className="text-slate-300">Route Coverage: <code>{labResult.qubo_formulation.constraint_penalties.route_coverage}</code></div>
                  <div className="text-slate-400">Quadratic Couplings: {labResult.qubo_formulation.quadratic_couplings_count} • Ising Offset: {labResult.qubo_formulation.ising_offset}</div>
                </div>
                <div className="max-h-32 overflow-y-auto space-y-1">
                  {labResult.qubo_formulation.ising_paulis_sample.slice(0, 6).map((ip: any, i: number) => (
                    <div key={i} className="flex justify-between bg-[#0a101d] border border-slate-800 px-2 py-1 rounded">
                      <code>{ip.pauli}</code>
                      <span className="text-violet-300">{ip.coeff}</span>
                    </div>
                  ))}
                </div>
              </div>

              <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 space-y-2">
                <h3 className="font-semibold text-sm text-violet-300">Step 3: QAOA Circuit &amp; Hamiltonians</h3>
                <div className="space-y-1.5 bg-[#0a101d] border border-slate-800 rounded-lg p-3">
                  <div>Simulator Backend: <b className="text-emerald-300">{labResult.circuit_info.simulator_backend}</b></div>
                  <div>Classical Optimizer: <b>{labResult.circuit_info.classical_optimizer}</b></div>
                  <div>Qubits: <b>{labResult.circuit_info.num_qubits}</b> • QAOA Layers (p): <b>{labResult.circuit_info.circuit_depth_p}</b></div>
                  <div>Decomposed Circuit Depth: <b>{labResult.circuit_info.transpiled_depth}</b></div>
                  <div>Cost Hamiltonian Paulis: <b>{labResult.circuit_info.cost_hamiltonian_paulis}</b></div>
                  <div>Mixer Hamiltonian: <code className="text-sky-300">{labResult.circuit_info.mixer_hamiltonian}</code></div>
                  <div className="pt-1">
                    <b>Gate Counts:</b>{" "}
                    <code className="text-amber-300">{JSON.stringify(labResult.circuit_info.gate_counts)}</code>
                  </div>
                </div>
                {labResult.quantum.top_samples?.length > 0 && (
                  <div className="space-y-1">
                    <div className="font-semibold text-slate-300">Top QAOA Eigenstate Samples:</div>
                    {labResult.quantum.top_samples.slice(0, 4).map((s: any, i: number) => (
                      <div key={i} className="flex justify-between bg-[#0a101d] border border-slate-800 px-2 py-1 rounded">
                        <code>|{s.bitstring}⟩</code>
                        <span>Obj: {s.objective} • P={(s.probability * 100).toFixed(1)}% • Viol:{s.violations}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4 space-y-2">
                <h3 className="font-semibold text-sm text-emerald-300">Best Bus-to-Route Solution</h3>
                <div className="bg-[#0a101d] border border-slate-800 rounded-lg p-2.5">
                  <div className="font-semibold text-sky-300 mb-1">Classical CP-SAT Bitstring: <code>|{labResult.classical.bitstring}⟩</code></div>
                  <div className="space-y-1">
                    {labResult.classical.assignments.map((a: any, i: number) => (
                      <div key={i} className="flex justify-between text-[11px]">
                        <span>{a.bus} ({a.capacity}p) → <b className="text-sky-300">{a.route}</b></span>
                        <span className="text-slate-400">obj: {a.edge_objective}</span>
                      </div>
                    ))}
                  </div>
                </div>
                <div className="bg-[#0a101d] border border-violet-500/30 rounded-lg p-2.5">
                  <div className="font-semibold text-violet-300 mb-1">
                    Quantum QAOA Bitstring:{" "}
                    <code>{labResult.quantum.bitstring ? `|${labResult.quantum.bitstring}⟩` : "FAILED"}</code>
                  </div>
                  {labResult.quantum_status === "completed" ? (
                    <div className="space-y-1">
                      {labResult.quantum.assignments.map((a: any, i: number) => (
                        <div key={i} className="flex justify-between text-[11px]">
                          <span>{a.bus} ({a.capacity}p) → <b className="text-violet-300">{a.route}</b></span>
                          <span className="text-slate-400">obj: {a.edge_objective}</span>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="text-rose-400 text-[11px]">{labResult.quantum_error}</div>
                  )}
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* =================================================================== */}
      {/* TAB 2: FULL-NETWORK HYBRID SOLVER & BENCHMARK HISTORY              */}
      {/* =================================================================== */}
      {labTab === "network_opt" && (
        <div className="space-y-5">
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            <form onSubmit={handleRun} className="bg-[#121c31] border border-slate-800 rounded-xl p-4 space-y-3 text-xs">
              <div className="flex items-center justify-between">
                <h2 className="font-semibold text-sm">Full-Network Solver Config</h2>
                <span className="px-2 py-0.5 rounded-full bg-violet-500/15 text-violet-300 border border-violet-500/30 font-semibold">
                  Qiskit + CP-SAT
                </span>
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Algorithm</label>
                <select value={algorithm} onChange={(e) => setAlgorithm(e.target.value)} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2">
                  <option value="hybrid_quantum_classical">Hybrid Quantum-Classical (CP-SAT + Qiskit QAOA)</option>
                  <option value="quantum_qaoa_qiskit">Quantum QAOA (Qiskit QUBO + StatevectorSampler)</option>
                  <option value="classical_cpsat_ortools">Classical Exact CP-SAT (Google OR-Tools)</option>
                </select>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block text-slate-400 mb-1">Max Active Buses</label>
                  <input type="number" min={6} max={40} value={maxBuses} onChange={(e) => setMaxBuses(Number(e.target.value))} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
                </div>
                <div>
                  <label className="block text-slate-400 mb-1">Day of Week</label>
                  <select value={dayOfWeek} onChange={(e) => setDayOfWeek(Number(e.target.value))} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2">
                    {["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((d, i) => (
                      <option key={d} value={i}>{d}</option>
                    ))}
                  </select>
                </div>
              </div>

              {[
                ["Cost Weight", wCost, setWCost],
                ["Wait Time Weight", wWait, setWWait],
                ["Overload Penalty", wOverload, setWOverload],
                ["CO₂ Weight", wCo2, setWCo2],
              ].map(([lbl, val, setter]: any) => (
                <div key={lbl}>
                  <div className="flex justify-between text-slate-400">
                    <span>{lbl}</span>
                    <strong className="text-slate-200">{val.toFixed(2)}</strong>
                  </div>
                  <input type="range" min="0" max="1" step="0.05" value={val} onChange={(e) => setter(Number(e.target.value))} className="w-full accent-sky-500" />
                </div>
              ))}

              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block text-slate-400 mb-1">QAOA Reps (p)</label>
                  <input type="number" min={1} max={4} value={qaoaReps} onChange={(e) => setQaoaReps(Number(e.target.value))} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
                </div>
                <div>
                  <label className="block text-slate-400 mb-1">COBYLA MaxIter</label>
                  <input type="number" min={10} max={120} value={qaoaMaxIter} onChange={(e) => setQaoaMaxIter(Number(e.target.value))} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
                </div>
              </div>

              <label className="flex items-center gap-2 text-slate-300 cursor-pointer">
                <input type="checkbox" checked={applyNow} onChange={(e) => setApplyNow(e.target.checked)} />
                <span>Apply schedule to live fleet immediately</span>
              </label>

              <button type="submit" disabled={!canRun || busy} className="w-full py-2.5 rounded-lg bg-sky-500 hover:bg-sky-600 disabled:opacity-45 text-white font-semibold">
                {busy ? "Solving..." : "Run Full-Network Optimization"}
              </button>
              <button type="button" disabled={!canRun || busy} onClick={handleBenchmarkAll} className="w-full py-2 rounded-lg border border-slate-700 hover:border-violet-400 text-violet-300 font-semibold">
                Compare Classical CP-SAT vs Qiskit QAOA vs Hybrid
              </button>
            </form>

            <div className="lg:col-span-2 space-y-4">
              {selected && (
                <>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                    <div className="bg-[#121c31] border border-slate-800 rounded-xl p-3">
                      <div className="text-[11px] uppercase text-slate-400 font-semibold">Daily Cost</div>
                      <div className="text-xl font-bold text-sky-400">${selected.total_cost.toFixed(0)}</div>
                      <div className="text-[11px] text-emerald-400">{selected.comparison_baseline.cost_savings_pct}% savings vs base</div>
                    </div>
                    <div className="bg-[#121c31] border border-slate-800 rounded-xl p-3">
                      <div className="text-[11px] uppercase text-slate-400 font-semibold">Avg Wait Time</div>
                      <div className="text-xl font-bold text-emerald-400">{selected.avg_wait_min.toFixed(1)} min</div>
                      <div className="text-[11px] text-slate-400">{selected.comparison_baseline.wait_reduction_pct}% reduction</div>
                    </div>
                    <div className="bg-[#121c31] border border-slate-800 rounded-xl p-3">
                      <div className="text-[11px] uppercase text-slate-400 font-semibold">Qubits / Vars</div>
                      <div className="text-xl font-bold text-violet-400">{selected.qubo_variables_count}</div>
                      <div className="text-[11px] text-slate-400">Energy: {selected.qubo_energy ?? "-"}</div>
                    </div>
                    <div className="bg-[#121c31] border border-slate-800 rounded-xl p-3">
                      <div className="text-[11px] uppercase text-slate-400 font-semibold">Solve Time</div>
                      <div className="text-xl font-bold text-amber-400">{selected.solve_time_ms} ms</div>
                      <div className="text-[11px] text-slate-400">CO₂: {selected.co2_kg.toFixed(1)} kg</div>
                    </div>
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4">
                      <h3 className="font-semibold text-sm mb-2">QAOA / Solver Energy Convergence</h3>
                      <div className="h-56">
                        <ResponsiveContainer width="100%" height="100%">
                          <LineChart data={selected.convergence_history}>
                            <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                            <XAxis dataKey="step" stroke="#94a3b8" fontSize={11} />
                            <YAxis stroke="#94a3b8" fontSize={11} />
                            <Tooltip contentStyle={{ backgroundColor: "#0e1526", borderColor: "#1e293b" }} />
                            <Legend />
                            <Line type="monotone" dataKey="best_energy" name="Best Energy" stroke="#34d399" strokeWidth={2} dot={false} />
                            <Line type="monotone" dataKey="mean_energy" name="Sample Energy" stroke="#a78bfa" strokeWidth={1.5} dot={false} />
                          </LineChart>
                        </ResponsiveContainer>
                      </div>
                    </div>

                    <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4">
                      <h3 className="font-semibold text-sm mb-2">Classical vs Quantum Benchmark</h3>
                      <div className="h-56">
                        <ResponsiveContainer width="100%" height="100%">
                          <BarChart data={benchmarkData}>
                            <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                            <XAxis dataKey="name" stroke="#94a3b8" fontSize={11} />
                            <YAxis stroke="#94a3b8" fontSize={11} />
                            <Tooltip contentStyle={{ backgroundColor: "#0e1526", borderColor: "#1e293b" }} />
                            <Legend />
                            <Bar dataKey="cost" name="Daily Cost ($)" fill="#38bdf8" radius={[4, 4, 0, 0]} />
                            <Bar dataKey="util" name="Utilization %" fill="#a78bfa" radius={[4, 4, 0, 0]} />
                          </BarChart>
                        </ResponsiveContainer>
                      </div>
                    </div>
                  </div>
                </>
              )}
            </div>
          </div>

          <div className="bg-[#121c31] border border-slate-800 rounded-xl p-4">
            <h2 className="font-semibold text-sm mb-3">Optimization Run History</h2>
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="text-slate-400 uppercase border-b border-slate-800">
                  <tr>
                    <th className="py-2 px-2">Run</th>
                    <th className="py-2 px-2">Algorithm</th>
                    <th className="py-2 px-2">Qubits/Vars</th>
                    <th className="py-2 px-2">Cost</th>
                    <th className="py-2 px-2">Wait</th>
                    <th className="py-2 px-2">Util %</th>
                    <th className="py-2 px-2">Time</th>
                    <th className="py-2 px-2">Status</th>
                    <th className="py-2 px-2">Action</th>
                  </tr>
                </thead>
                <tbody>
                  {runs.map((r) => (
                    <tr key={r.id} className={`border-b border-slate-800/60 ${selected?.id === r.id ? "bg-sky-500/10" : ""}`}>
                      <td className="py-2 px-2 font-bold">#{r.id}</td>
                      <td className="py-2 px-2">{r.algorithm}</td>
                      <td className="py-2 px-2">{r.qubo_variables_count}</td>
                      <td className="py-2 px-2">${r.total_cost.toFixed(0)}</td>
                      <td className="py-2 px-2">{r.avg_wait_min.toFixed(1)}m</td>
                      <td className="py-2 px-2">{r.avg_utilization_pct.toFixed(1)}%</td>
                      <td className="py-2 px-2">{r.solve_time_ms} ms</td>
                      <td className="py-2 px-2">
                        {r.is_applied ? (
                          <span className="px-2 py-0.5 rounded-full bg-sky-500/20 text-sky-300 font-semibold">LIVE</span>
                        ) : (
                          <span className="text-slate-400">Saved</span>
                        )}
                      </td>
                      <td className="py-2 px-2 flex gap-1.5">
                        <button onClick={() => setSelectedId(r.id)} className="px-2 py-1 rounded border border-slate-700 hover:border-sky-400">
                          Inspect
                        </button>
                        <button disabled={!canApply} onClick={() => applyRun(r.id)} className="px-2 py-1 rounded bg-sky-500 hover:bg-sky-600 disabled:opacity-40 text-white">
                          Apply
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
