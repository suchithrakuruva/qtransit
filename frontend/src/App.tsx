import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { RouteNavigationPanel } from "./components/RouteNavigationPanel";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { ThemeProvider } from "./context/ThemeContext";
import {
  AlertsView,
  BusAllocationView,
  CrowdEstimationView,
  DynamicReschedulingView,
  FuelAnalyticsView,
  ReportsView,
  SystemSettingsView,
} from "./pages/admin/AdminAnalyticsViews";
import {
  BusManagementView,
  DriverManagementView,
  MaintenanceManagementView,
  PassengerManagementView,
  RouteManagementView,
  StopsManagementView,
} from "./pages/admin/AdminMgmtViews";
import { AdminOverviewPage } from "./pages/admin/AdminOverviewPage";
import { DriverDashboardPage } from "./pages/DriverDashboardPage";
import { DriverRegisterPage } from "./pages/DriverRegisterPage";
import { ForecastPage } from "./pages/ForecastPage";
import { LandingPage } from "./pages/LandingPage";
import { OperationsPage } from "./pages/OperationsPage";
import { OptimizerPage } from "./pages/OptimizerPage";
import { PassengerDashboardPage } from "./pages/PassengerDashboardPage";
import { PassengerRegisterPage } from "./pages/PassengerRegisterPage";
import { AdminLoginPage, DriverLoginPage, PassengerLoginPage } from "./pages/RoleLoginPages";
import { SchedulesPage } from "./pages/SchedulesPage";
import type { User } from "./types";

const RoleRoute: React.FC<{ allowedRoles: User["role"][]; children: React.ReactNode }> = ({
  allowedRoles,
  children,
}) => {
  const { user, loading } = useAuth();
  if (loading) return <div className="min-h-screen grid place-items-center text-slate-400">Loading QTransit...</div>;
  if (!user) return <Navigate to="/" replace />;
  if (!allowedRoles.includes(user.role)) {
    if (user.role === "driver") return <Navigate to="/driver" replace />;
    if (user.role === "passenger") return <Navigate to="/passenger" replace />;
    return <Navigate to="/ops" replace />;
  }
  return <>{children}</>;
};

export const App: React.FC = () => {
  return (
    <ThemeProvider>
      <AuthProvider>
        <BrowserRouter>
        <Routes>
          {/* Public Landing & Role-Specific Portals */}
          <Route path="/" element={<LandingPage />} />
          <Route path="/login/driver" element={<DriverLoginPage />} />
          <Route path="/login/passenger" element={<PassengerLoginPage />} />
          <Route path="/login/admin" element={<AdminLoginPage />} />
          <Route path="/register/driver" element={<DriverRegisterPage />} />
          <Route path="/register/passenger" element={<PassengerRegisterPage />} />

          {/* Dedicated Driver Dashboard */}
          <Route
            path="/driver"
            element={
              <RoleRoute allowedRoles={["driver"]}>
                <DriverDashboardPage />
              </RoleRoute>
            }
          />

          {/* Dedicated Passenger Dashboard */}
          <Route
            path="/passenger"
            element={
              <RoleRoute allowedRoles={["passenger", "viewer"]}>
                <PassengerDashboardPage />
              </RoleRoute>
            }
          />

          {/* Transport Admin & Operations Dashboard (18 Sections) */}
          <Route
            path="/"
            element={
              <RoleRoute allowedRoles={["admin", "dispatcher", "analyst", "viewer"]}>
                <Layout />
              </RoleRoute>
            }
          >
            <Route path="ops" element={<AdminOverviewPage />} />
            <Route path="buses" element={<BusManagementView />} />
            <Route path="drivers-mgmt" element={<DriverManagementView />} />
            <Route path="passengers-mgmt" element={<PassengerManagementView />} />
            <Route path="routes-mgmt" element={<RouteManagementView />} />
            <Route path="stops-mgmt" element={<StopsManagementView />} />
            <Route path="schedules" element={<SchedulesPage />} />
            <Route path="forecast" element={<ForecastPage />} />
            <Route path="bus-allocation" element={<BusAllocationView />} />
            <Route path="live-monitoring" element={<OperationsPage />} />
            <Route path="navigation" element={<RouteNavigationPanel />} />
            <Route path="dynamic-rescheduling" element={<DynamicReschedulingView />} />
            <Route path="crowd-estimation" element={<CrowdEstimationView />} />
            <Route path="fuel-analytics" element={<FuelAnalyticsView />} />
            <Route path="maintenance-mgmt" element={<MaintenanceManagementView />} />
            <Route path="optimizer" element={<OptimizerPage />} />
            <Route path="reports" element={<ReportsView />} />
            <Route path="alerts" element={<AlertsView />} />
            <Route
              path="settings"
              element={
                <RoleRoute allowedRoles={["admin"]}>
                  <SystemSettingsView />
                </RoleRoute>
              }
            />
          </Route>

          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
      </AuthProvider>
    </ThemeProvider>
  );
};

export default App;
