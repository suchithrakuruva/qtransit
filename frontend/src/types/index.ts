export interface User {
  id: number;
  username: string;
  email: string;
  phone?: string | null;
  full_name: string;
  role: "admin" | "dispatcher" | "analyst" | "driver" | "passenger" | "viewer";
  is_active: boolean;
  is_verified: boolean;
  created_at: string;
}

export interface StopSummary {
  id: number;
  code: string;
  name: string;
  lat: number;
  lon: number;
}

export interface NearbyRouteInfo {
  id: number;
  code: string;
  name: string;
  color: string;
  serves_stop: boolean;
  distance_km: number;
}

export interface TransitStop {
  id: number;
  code: string;
  name: string;
  lat: number;
  lon: number;
  zone: string;
  hub_type: string;
  base_demand_rate?: number;
  shelter_capacity: number;
  waiting_passengers: number;
  passenger_demand?: number;
  estimated_waiting_time_min?: number;
  nearby_routes?: NearbyRouteInfo[];
}

export interface TransitRoute {
  id: number;
  code: string;
  name: string;
  color: string;
  distance_km: number;
  base_cycle_min: number;
  estimated_travel_time_min?: number;
  peak_headway_min: number;
  offpeak_headway_min: number;
  fare_amount: number;
  is_active: boolean;
  route_status?: string;
  source?: StopSummary | null;
  destination?: StopSummary | null;
  intermediate_stops?: StopSummary[];
  buses_assigned_count?: number;
  assigned_bus_numbers?: string[];
  stop_sequence_json: number[];
}

export type BusStatus =
  | "active"
  | "inactive"
  | "on_trip"
  | "available"
  | "under_maintenance"
  | "breakdown";

export interface BusVehicle {
  id: number;
  fleet_number: string;
  model: string;
  fuel_type: string;
  capacity: number;
  energy_pct: number;
  cost_per_km?: number;
  fixed_daily_cost?: number;
  co2_g_per_km?: number;
  odometer_km?: number;
  status: BusStatus;
  assigned_route_id: number | null;
  assigned_driver_id?: number | null;
  assigned_driver_name?: string | null;
  assigned_driver_code?: string | null;
  current_load: number;
  lat: number;
  lon: number;
  delay_min: number;
  direction: number;
  route_code?: string | null;
  route_name?: string | null;
  occupancy_pct?: number;
  crowd_level?: string;
  speed_kmh?: number;
  travel_time_min?: number;
  current_stop_code?: string | null;
  current_stop_name?: string | null;
  next_stop_code?: string | null;
  next_stop_name?: string | null;
  upcoming_stops?: Array<{
    stop_id: number;
    stop_code: string;
    stop_name: string;
    eta_min: number;
    estimated_arrival_time: string;
  }>;
  last_boarding?: number;
  last_alighting?: number;
  last_fuel_used?: number;
  fuel_unit?: string;
  gps_source?: string;
  is_simulated_gps?: boolean;
}

export interface Driver {
  id: number;
  employee_code: string;
  full_name: string;
  license_number: string;
  phone: string;
  shift_preference: string;
  max_daily_hours: number;
  hours_worked_today: number;
  status: string;
  assigned_bus_id: number | null;
}

export interface FuelLog {
  id: number;
  bus_id: number;
  fleet_number: string;
  fuel_type: string;
  distance_km: number;
  energy_consumed: number;
  energy_unit: string;
  energy_cost: number;
  co2_kg: number;
  logged_at: string;
}

export interface MaintenanceRecord {
  id: number;
  bus_id: number;
  fleet_number: string;
  issue_type: string;
  severity: string;
  description: string;
  cost: number;
  status: string;
  scheduled_date: string;
  created_at: string;
}

export interface SimulationIncident {
  id: number;
  incident_type: string;
  severity: string;
  route_id: number | null;
  stop_id: number | null;
  bus_id: number | null;
  description: string;
  impact_factor: number;
  created_at: string;
}

export interface SimulationSnapshot {
  clock: {
    sim_minute: number;
    formatted_time: string;
    day_of_week: number;
    day_name: string;
    tick_count: number;
    is_running: boolean;
    speed_multiplier: number;
    weather_factor: number;
    event_factor: number;
    simulation_mode?: string;
    hardware_gps_connected?: boolean;
    data_source_notice?: string;
  };
  kpis: {
    active_buses: number;
    total_fleet: number;
    ev_active: number;
    passengers_aboard: number;
    passengers_waiting: number;
    fleet_utilization_pct: number;
    avg_wait_time_min: number;
    on_time_pct: number;
    total_passengers_served: number;
    total_revenue: number;
    total_operating_cost: number;
    total_co2_kg: number;
    active_incidents_count: number;
  };
  stops: TransitStop[];
  routes: TransitRoute[];
  buses: BusVehicle[];
  incidents: SimulationIncident[];
}

export interface QuantumExperiment {
  framework: string;
  sampler: string;
  optimizer: string;
  qaoa_reps: number;
  num_qubits: number;
  ising_pauli_terms: number;
  ising_offset: number;
  boost_budget: number;
  qaoa_energy: number;
  classical_exact_energy: number;
  optimality_gap_pct: number;
  qaoa_solve_time_ms: number;
  classical_exact_time_ms: number;
  qaoa_boost_decisions: Record<string, number>;
  classical_boost_decisions: Record<string, number>;
  top_quantum_samples: Array<{ bitstring: string; fval: number; probability: number }>;
  qaoa_convergence_trace: Array<{ step: number; best_energy: number; mean_energy: number }>;
}

export interface OptimizationRun {
  id: number;
  algorithm: string;
  total_cost: number;
  avg_wait_min: number;
  avg_utilization_pct: number;
  unmet_demand: number;
  co2_kg: number;
  qubo_variables_count: number;
  qubo_energy: number | null;
  solve_time_ms: number;
  convergence_history: Array<{ step: number; best_energy: number; mean_energy: number }>;
  route_allocations: Array<{
    route_id: number;
    route_code: string;
    route_name: string;
    color: string;
    peak_buses: number;
    before_buses?: string[];
    before_bus_count?: number;
    after_bus_count?: number;
    assigned_buses?: Array<{
      bus_id: number;
      fleet_number: string;
      model: string;
      fuel_type: string;
      capacity: number;
      energy_pct: number;
      cost_per_km: number;
      driver_id: number | null;
      driver_code: string | null;
      driver_name: string | null;
    }>;
    periods: Array<{
      period: string;
      buses_assigned: number;
      headway_min: number;
      predicted_hourly_demand: number;
      hourly_capacity: number;
      utilization_pct: number;
      avg_wait_min: number;
      period_cost: number;
      co2_kg: number;
    }>;
  }>;
  comparison_baseline: {
    baseline_total_cost: number;
    baseline_avg_wait_min: number;
    baseline_utilization_pct: number;
    baseline_co2_kg: number;
    cost_savings_pct: number;
    wait_reduction_pct: number;
    co2_reduction_pct: number;
    cpsat_meta?: Record<string, any>;
    before_vs_after?: {
      before_buses_deployed: number;
      after_buses_deployed: number;
      reserve_buses_freed: number;
      before_total_cost: number;
      after_total_cost: number;
      before_avg_wait_min: number;
      after_avg_wait_min: number;
      before_utilization_pct: number;
      after_utilization_pct: number;
      before_coverage_pct: number;
      after_coverage_pct: number;
      before_unmet_demand: number;
      after_unmet_demand: number;
      before_co2_kg: number;
      after_co2_kg: number;
    };
    reserve_buses?: Array<{
      bus_id: number;
      fleet_number: string;
      model: string;
      fuel_type: string;
      capacity: number;
      energy_pct: number;
    }>;
  };
  quantum_experiment?: QuantumExperiment | null;
  is_applied: boolean;
  status: string;
  created_at: string;
}

export interface DemandForecastResponse {
  metrics: {
    model_type: string;
    training_samples: number;
    train_split_samples: number;
    test_split_samples: number;
    feature_count: number;
    mae: number;
    rmse: number;
    peak_mae?: number;
    peak_rmse?: number;
    non_peak_mae?: number;
    non_peak_rmse?: number;
    r2_score: number;
    mape_pct: number;
    residual_std: number;
    trained_at: string;
    training_data_source?: string;
    is_synthetic_data?: boolean;
    data_disclaimer?: string;
    model_artifact_path?: string;
    loaded_from_artifact?: boolean;
    feature_importances: Array<{ feature: string; importance: number }>;
  };
  scenario: {
    route_id?: number | null;
    stop_id?: number | null;
    day_of_week: number;
    is_weekend?: boolean;
    month_of_year?: number;
    weather_factor: number;
    event_factor: number;
    special_event?: boolean;
    temperature_c: number;
    is_holiday: boolean;
  };
  network_hourly_predicted: number[];
  network_hourly_historical: number[];
  total_predicted_daily_passengers: number;
  routes: Array<{
    route_id: number;
    route_code: string;
    route_name: string;
    color: string;
    daily_total: number;
    peak_hour: number;
    peak_demand: number;
    peak_hours_avg?: number;
    offpeak_hours_avg?: number;
    hourly: Array<{ hour: number; predicted: number; lower_95: number; upper_95: number; period_type?: string }>;
  }>;
  stop_predictions?: Array<{
    stop_id: number;
    stop_code: string;
    stop_name: string;
    route_code: string;
    hour: number;
    time: string;
    predicted_passengers: number;
    period_type: string;
    hub_type: string;
    demand_rate: number;
  }>;
  time_slot_summary?: Array<{
    slot_name: string;
    time_window: string;
    period_type: string;
    total_predicted: number;
    hourly_avg: number;
  }>;
  peak_vs_nonpeak?: {
    peak_hours: number[];
    peak_total: number;
    peak_hourly_avg: number;
    non_peak_total: number;
    non_peak_hourly_avg: number;
    peak_to_offpeak_ratio: number;
  };
}

export interface ScheduleTrip {
  id?: number;
  route_id: number;
  route_code: string;
  route_name?: string;
  route_color: string;
  bus_id: number | null;
  bus_number: string;
  fuel_type: string;
  driver_id: number | null;
  driver_name: string;
  driver_code?: string;
  departure_time: string;
  arrival_time: string;
  trip_duration_min?: number;
  time_slot_hour: number;
  direction: string;
  predicted_demand: number;
  assigned_capacity: number;
  utilization_pct: number;
  headway_min: number;
  operational_cost: number;
  status: string;
}
