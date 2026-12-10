import { describe, expect, it } from "vitest";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "../../App";
import { mockApi, ok, USERS } from "../../test/mockApi";
import { renderWithProviders } from "../../test/render";
import { auditDashboard } from "../../test/fixtures";

const page = (count = 1) => ({ count, page: 1, page_size: 25, next: null, previous: null });

const baseAudit = (extra = {}) => ({
  "POST /auth/refresh/": ok({ access: "tok" }),
  "GET /auth/profile/": ok(USERS.audit),
  "GET /notifications/unread-count/": ok({ unread: 0 }),
  "GET /analytics/audit/": ok(auditDashboard),
  "GET /audit-logs/actions/": ok([
    { action: "ATTENDANCE_CHECK_IN", count: 850 },
    { action: "LOGIN", count: 210 },
  ]),
  "GET /audit-logs/": ok(
    [
      {
        id: "ev1",
        action: "ATTENDANCE_CORRECTED",
        actor_label: "lecturer@example.com",
        target_type: "record",
        target_id: "r100",
        outcome: "SUCCESS",
        ip_address: "192.168.1.10",
        user_agent: "Mozilla/5.0",
        metadata: { old_status: "ABSENT", new_status: "PRESENT", reason: "Medical excuse" },
        created_at: "2026-11-13T10:30:00Z",
      },
    ],
    page()
  ),
  "GET /attendance/revisions/": ok(
    [
      {
        id: "rev1",
        created_at: "2026-11-13T10:30:00Z",
        record: "r100",
        course_code: "BIT1101",
        student_registration_number: "2026/U/001",
        previous_status: "ABSENT",
        new_status: "PRESENT",
        actor_name: "Dr. Jane Doe",
        reason: "Medical certificate verified",
        correction_request: "cr50",
      },
    ],
    page()
  ),
  ...extra,
});

const show = (route) => renderWithProviders(<App />, { route });

describe("privacy / audit reviewer area", () => {
  it("renders the audit dashboard with security metrics and telemetry", async () => {
    mockApi(baseAudit());
    show("/audit");

    expect(await screen.findByRole("heading", { name: "Privacy & Security Audit" }, { timeout: 20000 })).toBeInTheDocument();
    expect(await screen.findByText("1250", { selector: ".stat-value" })).toBeInTheDocument();
    expect(screen.getByText("12", { selector: ".stat-value" })).toBeInTheDocument();
    expect(screen.getByText("1180")).toBeInTheDocument();
    expect(screen.getByText("admin@example.com")).toBeInTheDocument();
  });

  it("lists audit events and displays the event details modal", async () => {
    mockApi(baseAudit());
    show("/audit/logs");

    expect(await screen.findByRole("heading", { name: "System Audit Logs" })).toBeInTheDocument();
    expect(await screen.findByText("ATTENDANCE_CORRECTED")).toBeInTheDocument();
    expect(screen.getByText("lecturer@example.com")).toBeInTheDocument();
    expect(screen.getByText("192.168.1.10")).toBeInTheDocument();

    await userEvent.click(await screen.findByRole("button", { name: /view details/i }));
    const dialog = await screen.findByRole("dialog", { name: "Audit event details" });
    expect(dialog).toBeInTheDocument();
    expect(within(dialog).getByText(/Medical excuse/)).toBeInTheDocument();
  });

  it("displays attendance record revisions with immutable change trail", async () => {
    mockApi(baseAudit());
    show("/audit/revisions");

    expect(await screen.findByRole("heading", { name: "Attendance Record Revisions" })).toBeInTheDocument();
    expect(await screen.findByText("2026/U/001")).toBeInTheDocument();
    expect(screen.getByText("BIT1101")).toBeInTheDocument();
    expect(screen.getByText("Medical certificate verified")).toBeInTheDocument();
    expect(screen.getByText("Dr. Jane Doe")).toBeInTheDocument();
  });
});
