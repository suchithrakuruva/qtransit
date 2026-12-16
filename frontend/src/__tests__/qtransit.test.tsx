import "@testing-library/jest-dom/vitest";
import React from "react";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import apiClient from "../api/client";
import { NotificationBellDrawer } from "../components/NotificationCenter";
import { AuthProvider } from "../context/AuthContext";
import { ThemeProvider } from "../context/ThemeContext";
import { LandingPage } from "../pages/LandingPage";
import { DriverLoginPage, PassengerLoginPage } from "../pages/RoleLoginPages";

vi.mock("../api/client", () => {
  return {
    default: {
      get: vi.fn(),
      post: vi.fn(),
      patch: vi.fn(),
      delete: vi.fn(),
      interceptors: {
        request: { use: vi.fn() },
        response: { use: vi.fn() },
      },
    },
  };
});

const mockedApi = apiClient as unknown as {
  get: ReturnType<typeof vi.fn>;
  post: ReturnType<typeof vi.fn>;
};

describe("QTransit Frontend UI & Integration Tests", () => {
  beforeEach(() => {
    localStorage.clear();
    document.documentElement.classList.remove("theme-light");
    vi.resetAllMocks();
  });

  afterEach(() => {
    cleanup();
  });

  it("renders LandingPage with 3 role portals and toggles Light/Dark dashboard theme", () => {
    render(
      <ThemeProvider>
        <AuthProvider>
          <MemoryRouter>
            <LandingPage />
          </MemoryRouter>
        </AuthProvider>
      </ThemeProvider>
    );

    expect(screen.getAllByText("BUS DRIVER").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("PASSENGER").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("TRANSPORT ADMIN").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByRole("button", { name: /Bus Driver Login/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Passenger Login/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Transport Admin Login/i })).toBeInTheDocument();

    const toggleBtn = screen.getByTitle(/Switch to Light Dashboard Mode/i);
    fireEvent.click(toggleBtn);
    expect(document.documentElement.classList.contains("theme-light")).toBe(true);
    expect(localStorage.getItem("qtransit_theme")).toBe("light");

    fireEvent.click(screen.getByTitle(/Switch to Deep Navy Dark Mode/i));
    expect(document.documentElement.classList.contains("theme-light")).toBe(false);
    expect(localStorage.getItem("qtransit_theme")).toBe("dark");
  });

  it("executes Driver Mobile OTP flow against /api/auth/driver/otp/* endpoints", async () => {
    mockedApi.post.mockResolvedValueOnce({
      data: {
        sent: true,
        message: "Test OTP generated",
        dev_otp_preview: "123456",
      },
    });
    mockedApi.post.mockResolvedValueOnce({
      data: {
        access_token: "drv_jwt_token",
        user: {
          id: 4,
          username: "driver1",
          email: "driver1@qtransit.city",
          full_name: "Carlos Rivera",
          role: "driver",
          is_active: true,
          is_verified: true,
          created_at: new Date().toISOString(),
        },
      },
    });

    render(
      <ThemeProvider>
        <AuthProvider>
          <MemoryRouter>
            <DriverLoginPage />
          </MemoryRouter>
        </AuthProvider>
      </ThemeProvider>
    );

    fireEvent.click(screen.getByRole("button", { name: /^Send OTP$/i }));

    await waitFor(() => {
      expect(mockedApi.post).toHaveBeenCalledWith("/auth/driver/otp/request", {
        mobile_number: "+919876543210",
        purpose: "driver_login",
      });
    });

    const otpInput = await screen.findByPlaceholderText(/6-digit OTP/i);
    fireEvent.change(otpInput, { target: { value: "123456" } });
    fireEvent.click(screen.getByRole("button", { name: /Verify OTP & Open Driver Dashboard/i }));

    await waitFor(() => {
      expect(mockedApi.post).toHaveBeenCalledWith("/auth/driver/otp/verify", {
        mobile_number: "+919876543210",
        otp_code: "123456",
        purpose: "driver_login",
      });
      expect(localStorage.getItem("qtransit_token")).toBe("drv_jwt_token");
    });
  });

  it("renders NotificationBellDrawer unread badge and marks notifications read", async () => {
    mockedApi.get.mockResolvedValue({
      data: {
        unread_count: 1,
        total_count: 1,
        by_category: { bus_delay: 1 },
        items: [
          {
            id: 77,
            target_role: "passenger",
            category: "bus_delay",
            title: "Bus Delay Notice: QT-101 (R1)",
            message: "QT-101 delayed +6 min near Ameerpet",
            severity: "warning",
            is_read: false,
            created_at: new Date().toISOString(),
          },
        ],
      },
    });
    mockedApi.post.mockResolvedValue({ data: { read: true, unread_count: 0 } });

    render(<NotificationBellDrawer />);

    await waitFor(() => {
      expect(screen.getByText("1")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByTitle(/Open In-App Notification Centre/i));
    expect(await screen.findByText(/Bus Delay Notice: QT-101/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /^Mark Read$/i }));
    await waitFor(() => {
      expect(mockedApi.post).toHaveBeenCalledWith("/notifications/77/read");
    });
  });

  it("displays backend error message cleanly on failed Passenger OTP request", async () => {
    mockedApi.post.mockRejectedValueOnce(new Error("Passenger account not found for mobile number."));

    render(
      <ThemeProvider>
        <AuthProvider>
          <MemoryRouter>
            <PassengerLoginPage />
          </MemoryRouter>
        </AuthProvider>
      </ThemeProvider>
    );

    fireEvent.click(screen.getByRole("button", { name: /Send OTP/i }));
    expect(await screen.findByText(/Passenger account not found for mobile number/i)).toBeInTheDocument();
  });
});
