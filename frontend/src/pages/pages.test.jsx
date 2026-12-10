import { describe, expect, it, vi } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "../App";
import { tokenStore } from "../api/client";
import { fail, mockApi, ok, USERS } from "../test/mockApi";
import { renderWithProviders } from "../test/render";
import { notification, studentDashboard } from "../test/fixtures";

const page = { count: 2, page: 1, page_size: 25, next: null, previous: null };
const base = (extra = {}) => ({
  "POST /auth/refresh/": ok({ access: "tok" }), "GET /auth/profile/": ok(USERS.student), "GET /notifications/unread-count/": ok({ unread: 2 }),
  "GET /analytics/student/": ok(studentDashboard), ...extra,
});
const show = (route) => renderWithProviders(<App />, { route });

describe("layout", () => {
  it("highlights the current page, shows the unread badge and opens the mobile menu", async () => {
    window.__setWide(false);
    mockApi(base());
    show("/student");
    await screen.findByRole("heading", { name: "My attendance" }, { timeout: 15000 });
    expect(screen.getByRole("link", { name: "Dashboard" })).toHaveAttribute("aria-current", "page");
    expect(await screen.findByRole("link", { name: "Notifications, 2 unread" })).toBeInTheDocument();
    const toggle = screen.getByRole("button", { name: "Open menu" });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    await userEvent.click(toggle);
    expect(screen.getByRole("button", { name: "Close menu" })).toHaveAttribute("aria-expanded", "true");
    expect(document.getElementById("sidebar")).toHaveClass("open");
    await userEvent.keyboard("{Escape}");
    expect(document.getElementById("sidebar")).not.toHaveClass("open");
  });

  it("offers a skip link and only the signed-in role's navigation", async () => {
    mockApi(base());
    show("/student");
    await screen.findByRole("heading", { name: "My attendance" }, { timeout: 15000 });
    expect(screen.getByRole("link", { name: "Skip to main content" })).toHaveAttribute("href", "#main");
    const nav = screen.getByRole("navigation", { name: "Student menu" });
    expect(within(nav).getAllByRole("link").map((a) => a.getAttribute("href"))).toEqual(expect.arrayContaining(["/student", "/student/notifications", "/student/profile"]));
    expect(within(nav).queryByRole("link", { name: /Users|Audit/ })).not.toBeInTheDocument();
  });
});

describe("student dashboard", () => {
  it("shows real figures, a low-attendance warning and the course breakdown", async () => {
    mockApi(base());
    show("/student");
    expect(await screen.findByText(/below the threshold in CSC101/)).toBeInTheDocument();
    expect(screen.getByText("50.0%", { selector: ".stat-value" })).toBeInTheDocument();
    const table = screen.getByRole("table", { name: "Attendance by course" });
    expect(within(table).getByText("Below 75%")).toBeInTheDocument();
    expect(screen.getByText(/System \(at close\)/)).toBeInTheDocument();
  });

  it("tells the student when attendance is open", async () => {
    mockApi(base({ "GET /analytics/student/": ok({ ...studentDashboard, open_sessions: [{ session: "s1", course_code: "CSC101", title: "", scheduled_end: "2026-11-13T10:00:00Z" }], low_attendance_courses: [] }) }));
    show("/student");
    expect(await screen.findByText(/Attendance is open for CSC101/)).toBeInTheDocument();
  });

  it("shows an empty state for a student with no courses", async () => {
    mockApi(base({ "GET /analytics/student/": ok({ ...studentDashboard, courses: [], recent_activity: [], low_attendance_courses: [], trend: [], distribution: [], attendance: { ...studentDashboard.attendance, total: 0, rate: null, attended: 0, absent: 0, sessions: 0 } }) }));
    show("/student");
    expect(await screen.findByText("You are not enrolled in any course yet")).toBeInTheDocument();
    expect(screen.getByText("No attendance recorded yet.")).toBeInTheDocument();
  });

  it("shows an error with a working retry", async () => {
    let attempts = 0;
    mockApi(base({ "GET /analytics/student/": () => (++attempts === 1 ? fail(500, "error", "The server had a problem. Please try again shortly.") : ok(studentDashboard)) }));
    show("/student");
    expect(await screen.findByRole("alert")).toHaveTextContent(/server had a problem/i);
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText(/below the threshold in CSC101/)).toBeInTheDocument();
  });

  it("filters by course through the API, not in the browser", async () => {
    const { calls } = mockApi(base());
    show("/student");
    await screen.findByText(/below the threshold/);
    await userEvent.selectOptions(screen.getByLabelText("Course"), "c1");
    await waitFor(() => expect(calls.filter((c) => c.path === "/analytics/student/").at(-1).params).toEqual({ course: "c1" }));
  });
});

describe("notification centre", () => {
  const list = (items) => ({ "GET /notifications/": ok(items, page) });

  it("lists notifications, marks one as read and refreshes the bell", async () => {
    const { calls } = mockApi(base({ ...list([notification(), notification({ id: "n2", title: "Session opened", read: true })]), "POST /notifications/n1/read/": ok(notification({ read: true })) }));
    const bell = vi.fn();
    window.addEventListener("kuqr:notifications-changed", bell);
    show("/student/notifications");
    expect(await screen.findByText("Attendance recorded")).toBeInTheDocument();
    expect(screen.getByText("Session opened")).toBeInTheDocument();
    expect(screen.getAllByText("New")).toHaveLength(1);
    await userEvent.click(screen.getByRole("button", { name: "Mark as read" }));
    await waitFor(() => expect(calls.some((c) => c.method === "POST" && c.path === "/notifications/n1/read/")).toBe(true));
    expect(bell).toHaveBeenCalled();
    window.removeEventListener("kuqr:notifications-changed", bell);
  });

  it("requests only unread items on the Unread tab", async () => {
    const { calls } = mockApi(base(list([notification()])));
    show("/student/notifications");
    await screen.findByText("Attendance recorded");
    await userEvent.click(screen.getByRole("tab", { name: "Unread" }));
    await waitFor(() => expect(calls.filter((c) => c.path === "/notifications/").at(-1).params.unread).toBe("true"));
  });

  it("marks everything as read and reports the result", async () => {
    mockApi(base({ ...list([notification()]), "POST /notifications/read-all/": ok({ updated: 3 }) }));
    show("/student/notifications");
    await screen.findByText("Attendance recorded");
    await userEvent.click(screen.getByRole("button", { name: "Mark all as read" }));
    expect(await screen.findByText("Marked 3 as read.")).toBeInTheDocument();
  });

  it("shows a friendly empty state", async () => {
    mockApi(base(list([])));
    show("/student/notifications");
    expect(await screen.findByText("No notifications yet")).toBeInTheDocument();
  });

  it("asks for browser notification permission only when the user chooses to, and says it is optional", async () => {
    const requestPermission = vi.fn().mockResolvedValue("granted");
    vi.stubGlobal("Notification", Object.assign(vi.fn(), { permission: "default", requestPermission }));
    mockApi(base(list([])));
    show("/student/notifications");
    await screen.findByText("No notifications yet");
    expect(requestPermission).not.toHaveBeenCalled();
    expect(screen.getByText(/never depends on these/i)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Enable browser notifications" }));
    expect(requestPermission).toHaveBeenCalledTimes(1);
    expect(await screen.findByText("Browser notifications enabled.")).toBeInTheDocument();
    expect(localStorage.getItem("kuqr.browserNotifications")).toBe("1");
    vi.unstubAllGlobals();
  });

  it("explains blocked notifications", async () => {
    vi.stubGlobal("Notification", Object.assign(vi.fn(), { permission: "denied", requestPermission: vi.fn() }));
    mockApi(base(list([])));
    show("/student/notifications");
    expect(await screen.findByText(/blocked in your browser settings/i)).toBeInTheDocument();
    vi.unstubAllGlobals();
  });
});

describe("profile settings", () => {
  it("saves name and phone", async () => {
    const { calls } = mockApi(base({ "PATCH /auth/profile/": ok({ ...USERS.student, full_name: "Stella S" }) }));
    show("/student/profile");
    const name = await screen.findByLabelText("Full name");
    await userEvent.clear(name);
    await userEvent.type(name, "Stella S");
    await userEvent.type(screen.getByLabelText("Telephone"), "+256700000000");
    await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
    expect(await screen.findByText("Profile updated.")).toBeInTheDocument();
    expect(calls.find((c) => c.method === "PATCH").body).toEqual({ full_name: "Stella S", phone: "+256700000000" });
  });

  it("requires a name and shows server-side field errors on the right field", async () => {
    mockApi(base({ "PATCH /auth/profile/": fail(400, "invalid", "x", { phone: ["Enter a valid phone number."] }) }));
    show("/student/profile");
    const name = await screen.findByLabelText("Full name");
    await userEvent.clear(name);
    await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
    expect(await screen.findByText("Enter your name.")).toBeInTheDocument();
    await userEvent.type(name, "Stella");
    await userEvent.type(screen.getByLabelText("Telephone"), "abc");
    await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
    expect(await screen.findByText("Enter a valid phone number.")).toBeInTheDocument();
  });

  it("changes the password, adopts the new session token, and rejects a wrong current password", async () => {
    let wrong = true;
    const { calls } = mockApi(base({ "POST /auth/change-password/": () => (wrong ? fail(400, "invalid", "x", { old_password: ["Current password is incorrect."] }) : ok({ access: "rotated" })) }));
    show("/student/profile");
    await userEvent.type(await screen.findByLabelText("Current password"), "old-password-1");
    await userEvent.type(screen.getByLabelText("New password"), "Brand-New-Passw0rd!");
    await userEvent.type(screen.getByLabelText("Confirm new password"), "Brand-New-Passw0rd!");
    await userEvent.click(screen.getByRole("button", { name: "Change password" }));
    expect(await screen.findByText("Current password is incorrect.")).toBeInTheDocument();
    wrong = false;
    await userEvent.click(screen.getByRole("button", { name: "Change password" }));
    expect(await screen.findByText(/Password changed/)).toBeInTheDocument();
    expect(tokenStore.get()).toBe("rotated");
    expect(calls.filter((c) => c.path === "/auth/change-password/").at(-1).body).toEqual({ old_password: "old-password-1", new_password: "Brand-New-Passw0rd!" });
  });

  it("checks the confirmation locally", async () => {
    const { calls } = mockApi(base());
    show("/student/profile");
    await userEvent.type(await screen.findByLabelText("Current password"), "old-password-1");
    await userEvent.type(screen.getByLabelText("New password"), "Brand-New-Passw0rd!");
    await userEvent.type(screen.getByLabelText("Confirm new password"), "Different-Passw0rd!");
    await userEvent.click(screen.getByRole("button", { name: "Change password" }));
    expect(await screen.findByText("The passwords do not match.")).toBeInTheDocument();
    expect(calls.some((c) => c.path === "/auth/change-password/")).toBe(false);
  });

  it("lets an administrator update username, email, bio and profile photo", async () => {
    let current = { ...USERS.admin, username: "", bio: "", avatar: "" };
    const { calls } = mockApi({
      ...base(),
      "GET /auth/profile/": () => ok(current),
      "PATCH /auth/profile/": (req) => {
        current = { ...current, ...req.body };
        return ok(current);
      },
      "POST /auth/profile/avatar/": () => {
        current = { ...current, avatar: "data:image/jpeg;base64,abc" };
        return ok(current);
      },
      "DELETE /auth/profile/avatar/": () => {
        current = { ...current, avatar: "" };
        return ok(current);
      },
    });
    show("/admin/profile");
    const username = await screen.findByLabelText("Username");
    await userEvent.type(username, "admin.dree");
    const bio = screen.getByLabelText("Bio");
    await userEvent.type(bio, "System administrator");
    await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
    expect(await screen.findByText("Profile updated.")).toBeInTheDocument();
    expect(calls.find((c) => c.method === "PATCH").body).toMatchObject({
      username: "admin.dree",
      bio: "System administrator",
    });

    const file = new File(["img"], "photo.png", { type: "image/png" });
    await userEvent.upload(screen.getByLabelText("Upload profile photo"), file);
    expect(await screen.findByText("Profile photo updated.")).toBeInTheDocument();
    await userEvent.click(await screen.findByRole("button", { name: "Remove" }));
    expect(await screen.findByText("Profile photo removed.")).toBeInTheDocument();
  });
});
