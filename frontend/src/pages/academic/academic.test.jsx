import { describe, expect, it } from "vitest";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "../../App";
import { mockApi, ok, USERS } from "../../test/mockApi";
import { renderWithProviders } from "../../test/render";
import { academicDashboard } from "../../test/fixtures";

const page = (count = 1) => ({ count, page: 1, page_size: 25, next: null, previous: null });

const baseAcademic = (extra = {}) => ({
  "POST /auth/refresh/": ok({ access: "tok" }),
  "GET /auth/profile/": ok(USERS.academic),
  "GET /notifications/unread-count/": ok({ unread: 0 }),
  "GET /analytics/academic/": ok(academicDashboard),
  "GET /departments/": ok([{ id: "d1", code: "CIT", name: "Computing and IT", is_active: true }], page()),
  "GET /courses/": ok([{ id: "c1", code: "BIT1101", title: "Information Technology", is_active: true }], page()),
  "GET /semesters/": ok([{ id: "sem1", number: 1, academic_year_label: "2026/2027", is_active: true }], page()),
  "GET /programmes/": ok([{ id: "p1", code: "BSCS", name: "Computer Science", is_active: true }], page()),
  ...extra,
});

const show = (route) => renderWithProviders(<App />, { route });

describe("academic administrator area", () => {
  it("renders the department dashboard with statistics, at-risk follow-up, and lecturer stats", async () => {
    mockApi(baseAcademic());
    show("/academic");

    expect(await screen.findByRole("heading", { name: "Department Academic Dashboard" }, { timeout: 20000 })).toBeInTheDocument();
    expect(await screen.findByText("90.0%", { selector: ".stat-value" })).toBeInTheDocument();
    expect((await screen.findAllByText("1", { selector: ".stat-value" })).length).toBeGreaterThan(0);
    expect(await screen.findByText(/1 correction request\(s\)/)).toBeInTheDocument();
    expect(await screen.findByText("John Doe")).toBeInTheDocument();
    expect(screen.getByText("2026/U/001 · BSCS")).toBeInTheDocument();
    expect(screen.getByText("Dr. Jane Doe")).toBeInTheDocument();
    expect(screen.getByText("STF-001")).toBeInTheDocument();
  });

  it("updates follow-up threshold through the min-sessions dropdown", async () => {
    const { calls } = mockApi(baseAcademic());
    show("/academic");

    await screen.findByRole("heading", { name: "Department Academic Dashboard" });
    const select = screen.getByLabelText("Min sessions for follow-up:");
    await userEvent.selectOptions(select, "5");

    expect(calls.some((c) => c.path === "/analytics/academic/" && c.params?.min_sessions === 5)).toBe(true);
  });

  it("denies access to users lacking academic or super admin roles", async () => {
    mockApi({
      "POST /auth/refresh/": ok({ access: "tok" }),
      "GET /auth/profile/": ok(USERS.student),
      "GET /notifications/unread-count/": ok({ unread: 0 }),
    });
    show("/academic");

    expect(await screen.findByRole("heading", { name: "Access not permitted" })).toBeInTheDocument();
    expect(screen.getByText("Your account does not have access to that page.")).toBeInTheDocument();
  });
});
