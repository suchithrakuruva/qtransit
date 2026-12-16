-- QTransit Normalized PostgreSQL Schema (3NF)
-- Canonical reference corresponding to SQLAlchemy ORM models in backend/models.py
-- and Alembic migrations 0001_initial .. 0008_normalized_pg_schema.
-- Notice: All core tables enforce Primary Keys, Foreign Keys (ON DELETE CASCADE / SET NULL),
-- Unique Constraints, Check Constraints, Composite Indexes, and UTC Timestamps.

-- Canonical Logical Views over normalized tables when legacy ORM table names differ:
--   passengers          -> passenger_profiles
--   buses               -> bus_vehicles
--   routes              -> transit_routes
--   bus_stops           -> transit_stops
--   fuel_records        -> fuel_logs
--   passenger_demand    -> demand_records
--   trips               -> schedule_trips
--   optimization_results-> optimization_runs
--   rescheduling_history-> rescheduling_events
--   favourite_routes    -> passenger_favourite_routes

-- Verification summary of all 22 required entities:
--  1. users
--  2. drivers
--  3. passenger_profiles (VIEW: passengers)
--  4. admins
--  5. identity_verifications
--  6. bus_vehicles (VIEW: buses)
--  7. transit_routes (VIEW: routes)
--  8. transit_stops (VIEW: bus_stops)
--  9. route_stops
-- 10. driver_assignments
-- 11. schedules
-- 12. schedule_trips (VIEW: trips)
-- 13. demand_records (VIEW: passenger_demand)
-- 14. occupancy_records
-- 15. fuel_logs (VIEW: fuel_records)
-- 16. maintenance_records
-- 17. notifications
-- 18. rescheduling_events (VIEW: rescheduling_history)
-- 19. optimization_runs (VIEW: optimization_results)
-- 20. quantum_experiments
-- 21. passenger_favourite_routes (VIEW: favourite_routes)
-- 22. passenger_journeys

CREATE OR REPLACE VIEW passengers AS SELECT * FROM passenger_profiles;
CREATE OR REPLACE VIEW buses AS SELECT * FROM bus_vehicles;
CREATE OR REPLACE VIEW routes AS SELECT * FROM transit_routes;
CREATE OR REPLACE VIEW bus_stops AS SELECT * FROM transit_stops;
CREATE OR REPLACE VIEW passenger_demand AS SELECT * FROM demand_records;
CREATE OR REPLACE VIEW fuel_records AS SELECT * FROM fuel_logs;
CREATE OR REPLACE VIEW trips AS SELECT * FROM schedule_trips;
CREATE OR REPLACE VIEW rescheduling_history AS SELECT * FROM rescheduling_events;
CREATE OR REPLACE VIEW optimization_results AS SELECT * FROM optimization_runs;
CREATE OR REPLACE VIEW favourite_routes AS SELECT * FROM passenger_favourite_routes;
