import React from "react";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi, beforeEach } from "vitest";
import * as clientModule from "../api/client";
import { AuthProvider } from "../context/AuthContext";
import { ThemeProvider } from "../context/ThemeContext";
import { EmptyState, ErrorState, OfflineState, PermissionDeniedState } from "../components/StateViews";
import { StatusBadge } from "../components/StatusBadge";
import { BusRegistryPage } from "../pages/BusRegistryPage";
import { EventLogsPage } from "../pages/EventLogsPage";
import { OverviewPage } from "../pages/OverviewPage";

const renderWithProviders = (ui: React.ReactElement) =>
  render(
    <ThemeProvider>
      <AuthProvider>
        <MemoryRouter>{ui}</MemoryRouter>
      </AuthProvider>
    </ThemeProvider>
  );

describe("StatusBadge and StateViews", () => {
  it("renders readable labels for review statuses and directions", () => {
    render(
      <div>
        <StatusBadge value="ENTRY" />
        <StatusBadge value="UNKNOWN_NEEDS_REVIEW" />
        <StatusBadge value="DEMO_SEED" />
      </div>
    );
    expect(screen.getByText("ENTRY")).toBeInTheDocument();
    expect(screen.getByText("Unknown / Review")).toBeInTheDocument();
    expect(screen.getByText("Demo Seed")).toBeInTheDocument();
  });

  it("renders Empty, Error, Offline, and PermissionDenied states with actions", async () => {
    const user = userEvent.setup();
    const onRetry = vi.fn();
    render(
      <div>
        <EmptyState title="No Data" description="Empty description" />
        <ErrorState message="Something failed" onRetry={onRetry} />
        <OfflineState onRetry={onRetry} />
        <PermissionDeniedState />
      </div>
    );
    expect(screen.getByText("No Data")).toBeInTheDocument();
    expect(screen.getByText("Something failed")).toBeInTheDocument();
    expect(screen.getByText("Backend API Offline")).toBeInTheDocument();
    expect(screen.getByText("Permission Restricted (403)")).toBeInTheDocument();

    const retryBtn = screen.getByRole("button", { name: /retry/i });
    await user.click(retryBtn);
    expect(onRetry).toHaveBeenCalledTimes(1);
  });
});

describe("OverviewPage, BusRegistryPage, and EventLogsPage", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders KPI cards and explicit Demo Seed warning on OverviewPage", async () => {
    vi.spyOn(clientModule, "apiRequest").mockImplementation(async (path: string) => {
      if (path === "/api/dashboard/overview") {
        return {
          campus_name: "SISTEC-R Smart Campus",
          today_entries: 4,
          today_exits: 3,
          total_active_buses: 5,
          buses_inside: 2,
          buses_outside: 2,
          buses_unknown: 1,
          pending_review_count: 1,
          open_alerts_count: 1,
          demo_records_present: true,
          demo_events_count: 5,
          real_events_count: 1,
          hourly_chart: [{ label: "08:00", entries: 4, exits: 0 }],
          recent_events: [],
          bus_statuses: [],
          cameras: [],
        };
      }
      if (path === "/api/buses") return [];
      return {};
    });

    renderWithProviders(<OverviewPage />);

    await waitFor(() => {
      expect(screen.getByText("Campus Gate Overview")).toBeInTheDocument();
    });
    expect(screen.getByText("Demo Seed Data Active:")).toBeInTheDocument();
    expect(screen.getByText("4")).toBeInTheDocument();
    expect(screen.getByText("3")).toBeInTheDocument();
  });

  it("shows RBAC read-only restriction for security operator on BusRegistryPage", async () => {
    localStorage.setItem("campus_bus_jwt_token", "fake-token");
    vi.spyOn(clientModule, "apiRequest").mockImplementation(async (path: string) => {
      if (path === "/api/auth/me") {
        return {
          id: 2,
          username: "operator",
          full_name: "Security Operator",
          role: "operator",
          is_active: true,
          created_at: "2026-01-01T00:00:00Z",
        };
      }
      if (path.startsWith("/api/buses")) {
        return [
          {
            id: 1,
            bus_code: "BUS-001",
            registration_number: "MP04 AB 1234",
            normalized_plate: "MP04AB1234",
            route_name: "Route 1",
            driver_name: "Ramesh",
            capacity: 50,
            is_active: true,
            notes: null,
            current_status: "INSIDE",
            last_event_at: null,
            last_camera_name: null,
            created_at: "2026-01-01T00:00:00Z",
            updated_at: "2026-01-01T00:00:00Z",
          },
        ];
      }
      return [];
    });

    renderWithProviders(<BusRegistryPage />);

    await waitFor(() => {
      expect(screen.getByText("BUS-001")).toBeInTheDocument();
    });
    expect(screen.getByText("Permission Restricted (403)")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /register new bus/i })).not.toBeInTheDocument();
  });

  it("displays events, opens review modal preserving original OCR, and triggers CSV export", async () => {
    const user = userEvent.setup();
    localStorage.setItem("campus_bus_jwt_token", "fake-token");

    vi.spyOn(clientModule, "apiRequest").mockImplementation(async (path: string) => {
      if (path === "/api/auth/me") {
        return {
          id: 1,
          username: "admin",
          full_name: "Admin",
          role: "admin",
          is_active: true,
          created_at: "2026-01-01T00:00:00Z",
        };
      }
      if (path.startsWith("/api/events")) {
        return [
          {
            id: 42,
            event_uuid: "uuid-42",
            camera_id: 1,
            camera_code: "CAM-GATE-01",
            camera_name: "Main Gate",
            job_id: 1,
            bus_id: null,
            bus_code: null,
            bus_route: null,
            direction: "ENTRY",
            occurred_at: "2026-11-27T08:15:00Z",
            temp_track_id: 7,
            frame_number: 24,
            original_ocr_text: "MP04 ?? 991",
            original_ocr_normalized: "MP04991",
            original_ocr_confidence: 0.39,
            resolved_plate_text: "MP04 ?? 991",
            match_method: "UNMATCHED",
            review_status: "UNKNOWN_NEEDS_REVIEW",
            data_source: "SYNTHETIC_FIXTURE",
            frame_evidence_url: null,
            plate_evidence_url: null,
            duplicate_suppressed_count: 0,
            notes: null,
            created_at: "2026-11-27T08:15:00Z",
            audit_logs: [],
          },
        ];
      }
      if (path === "/api/buses" || path === "/api/cameras") return [];
      return [];
    });

    const csvSpy = vi.spyOn(clientModule, "apiDownloadCsv").mockResolvedValue(undefined);

    renderWithProviders(<EventLogsPage />);

    await waitFor(() => {
      expect(screen.getAllByText("MP04 ?? 991").length).toBeGreaterThanOrEqual(1);
    });

    await user.click(screen.getByRole("button", { name: /export filtered csv/i }));
    expect(csvSpy).toHaveBeenCalledWith("/api/events/export.csv");

    await user.click(screen.getByRole("button", { name: /review/i }));
    expect(screen.getByText("Original OCR (Immutable)")).toBeInTheDocument();
    expect(screen.getByText(/Track T-7/)).toBeInTheDocument();
  });
});
