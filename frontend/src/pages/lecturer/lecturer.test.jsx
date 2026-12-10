import { afterEach, describe, expect, it, vi } from "vitest";
import axios from "axios";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "../../App";
import { fail, mockApi, ok, USERS } from "../../test/mockApi";
import { renderWithProviders } from "../../test/render";
import RemoteSelect from "../../components/RemoteSelect";
import { render } from "@testing-library/react";

afterEach(() => {
  vi.useRealTimers();
});

const page = (count = 1) => ({ count, page: 1, page_size: 25, next: null, previous: null });
const base = (extra = {}) => ({
  "POST /auth/refresh/": ok({ access: "tok" }), "GET /auth/profile/": ok(USERS.lecturer), "GET /notifications/unread-count/": ok({ unread: 0 }), ...extra,
});
const show = (route) => renderWithProviders(<App />, { route });
const lastParams = (calls, path) => calls.filter((c) => c.path === path).at(-1)?.params;

const sess = (o = {}) => ({ id: "s1", course: "c1", course_code: "CSC101", course_title: "Intro to Computing", lecturer: "l1", lecturer_name: "Leo Lecturer", title: "Lecture 5", scheduled_start: "2026-11-13T08:00:00Z", scheduled_end: "2026-11-13T09:00:00Z", status: "OPEN", opened_at: "2026-11-13T08:00:00Z", closed_at: null, late_after_minutes: null, ...o });
const course = { id: "c1", code: "CSC101", title: "Intro to Computing", semester_label: "2026/2027 S1", year_of_study: 1, credit_units: 3, assigned_lecturers: [{ lecturer: "l1", name: "Leo Lecturer", is_primary: true }] };
const live = (o = {}) => ({ session: "s1", status: "OPEN", enrolled: 6, present: 2, late: 1, excused: 0, manual: 1, pending_review: 0, absent: 2, attendance_percentage: 66.7, recent: [{ record: "r1", registration_number: "DEMO/001", name: "Demo Student 1", status: "PRESENT", method: "QR", recorded_at: "2026-11-13T08:05:00Z" }], ...o });
const qr = (n = 1) => ok({ payload: `KUQR1.t${n}`, image: `data:image/png;base64,AAA${n}`, expires_at: new Date(Date.now() + 30000).toISOString(), refresh_in_seconds: 25, ttl_seconds: 30 });
const row = (o = {}) => ({ id: "s1", course: "c1", course_code: "CSC101", title: "Lecture 5", status: "SCHEDULED", scheduled_start: "2026-11-13T08:00:00Z", scheduled_end: "2026-11-13T09:00:00Z", enrolled: 6, attended: 0, rate: null, ...o });
const dashboard = (o = {}) => ({
  generated_at: "x", filters: {}, attendance: { total: 12, present: 5, late: 1, manual_entry: 1, excused: 1, absent: 3, pending_review: 1, attended: 7, rate: 70, sessions: 4 },
  distribution: [{ status: "present", label: "Present", count: 5 }, { status: "absent", label: "Absent", count: 3 }], total_enrolled_students: 6,
  courses: [{ id: "c1", code: "CSC101", title: "Intro to Computing", semester: "2026/2027 S1", enrolled: 6, sessions_closed: 4, attended: 7, rate: 70, threshold: 75, below_threshold: true }],
  today_classes: [row()], active_sessions: [], recent_sessions: [row({ id: "s0", status: "CLOSED", attended: 4, rate: 66.7 })],
  trend: [{ session: "s0", course: "c1", course_code: "CSC101", date: "2026-11-10T08:00:00Z", title: "", total: 6, attended: 4, rate: 66.7 }],
  follow_up: { min_sessions: 3, total: 1, students: [{ student: "st1", registration_number: "DEMO/003", name: "Demo Student 3", course: "c1", course_code: "CSC101", total: 4, attended: 1, rate: 25, threshold: 75, below_threshold: true }] }, ...o,
});

describe("lecturer dashboard", () => {
  it("shows figures, today's classes with the right action, and students needing follow-up", async () => {
    const { calls } = mockApi(base({ "GET /analytics/lecturer/": ok(dashboard()) }));
    show("/lecturer");
    expect(await screen.findByRole("heading", { name: "Today's classes" }, { timeout: 20000 })).toBeInTheDocument();
    expect(screen.getByText("70.0%", { selector: ".stat-value" })).toBeInTheDocument();
    const link = screen.getByRole("link", { name: "Open session" });
    expect(link).toHaveAttribute("href", "/lecturer/sessions/s1/live");
    expect(screen.getByText("Demo Student 3")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "CSC101" })).toHaveAttribute("href", "/lecturer/courses/c1");
    await userEvent.selectOptions(screen.getByLabelText("Course"), "c1");
    await waitFor(() => expect(lastParams(calls, "/analytics/lecturer/")).toEqual({ course: "c1" }));
  });

  it("highlights attendance that is open right now", async () => {
    mockApi(base({ "GET /analytics/lecturer/": ok(dashboard({ active_sessions: [row({ status: "OPEN", attended: 3 })], today_classes: [row({ status: "OPEN", attended: 3 })] })) }));
    show("/lecturer");
    expect(await screen.findByText("Attendance is open now")).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "Show QR and monitor" })[0]).toHaveAttribute("href", "/lecturer/sessions/s1/live");
  });

  it("handles a lecturer with no courses", async () => {
    mockApi(base({ "GET /analytics/lecturer/": ok(dashboard({ courses: [], today_classes: [], recent_sessions: [], trend: [], total_enrolled_students: 0, follow_up: { min_sessions: 3, total: 0, students: [] } })) }));
    show("/lecturer");
    expect(await screen.findByText("You have no assigned courses")).toBeInTheDocument();
    expect(screen.getByText("No classes scheduled today")).toBeInTheDocument();
    expect(screen.getByText("No students below the threshold")).toBeInTheDocument();
  });
});

describe("courses", () => {
  it("lists assigned courses with attendance and opens the detail page", async () => {
    mockApi(base({ "GET /courses/": ok([course], page()), "GET /analytics/lecturer/": ok(dashboard()) }));
    show("/lecturer/courses");
    expect(await screen.findByText("Low")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open" })).toHaveAttribute("href", "/lecturer/courses/c1");
  });

  it("shows a course's roster, sessions and report downloads", async () => {
    const blob = { status: 200, data: new Blob(["%PDF"]), headers: { "content-disposition": 'attachment; filename="course.pdf"' } };
    const { calls } = mockApi(base({
      "GET /courses/c1/": ok(course), "GET /analytics/lecturer/": ok(dashboard()),
      "GET /enrolments/": ok([{ id: "e1", student: "st1", student_registration_number: "DEMO/001", student_name: "Demo Student 1", course: "c1", status: "ACTIVE" }], page()),
      "GET /attendance/sessions/": ok([sess({ status: "SCHEDULED" })], page()), "GET /reports/courses/": blob,
    }));
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    show("/lecturer/courses/c1");
    expect(await screen.findByRole("heading", { name: "CSC101 — Intro to Computing" })).toBeInTheDocument();
    expect(await screen.findByText("Demo Student 1")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Schedule a session/ })).toHaveAttribute("href", "/lecturer/sessions?course=c1&new=1");
    await userEvent.click(screen.getByRole("button", { name: "PDF report" }));
    expect(await screen.findByText("Downloaded course.pdf")).toBeInTheDocument();
    expect(lastParams(calls, "/reports/courses/")).toMatchObject({ course: "c1", output: "pdf", detail: "true" });
  });

  it("shows a clear error when the course cannot be loaded", async () => {
    mockApi(base({ "GET /courses/c9/": fail(404, "not_found", "Not found."), "GET /enrolments/": ok([], page(0)), "GET /attendance/sessions/": ok([], page(0)), "GET /analytics/lecturer/": ok(dashboard()) }));
    show("/lecturer/courses/c9");
    expect(await screen.findByRole("alert")).toHaveTextContent(/Not found/);
  });
});

describe("sessions", () => {
  const list = (rows) => ({ "GET /courses/": ok([course], page()), "GET /attendance/sessions/": ok(rows, page(rows.length)) });

  it("offers the right actions for each session status", async () => {
    mockApi(base(list([sess({ id: "a", status: "SCHEDULED" }), sess({ id: "b", status: "OPEN" }), sess({ id: "c", status: "CLOSED" }), sess({ id: "d", status: "CANCELLED" })])));
    show("/lecturer/sessions");
    await screen.findByRole("table", { name: "Sessions" });
    expect(screen.getAllByRole("button", { name: "Open and show QR" })).toHaveLength(1);
    expect(screen.getAllByRole("link", { name: "Show QR and monitor" })).toHaveLength(1);
    expect(screen.getAllByRole("link", { name: "View" })).toHaveLength(1);
    expect(screen.getAllByRole("button", { name: /^Edit / })).toHaveLength(1);
    expect(screen.getAllByRole("button", { name: /^Cancel / })).toHaveLength(1); // only scheduled sessions can be edited or cancelled
  });

  it("filters through the API", async () => {
    const { calls } = mockApi(base(list([sess()])));
    show("/lecturer/sessions?course=c1");
    await screen.findByRole("table", { name: "Sessions" });
    expect(lastParams(calls, "/attendance/sessions/").course).toBe("c1");
    await userEvent.selectOptions(screen.getByLabelText("Status"), "CLOSED");
    await userEvent.type(screen.getByLabelText("From"), "2026-11-01");
    await waitFor(() => { const p = lastParams(calls, "/attendance/sessions/"); expect(p.status).toBe("CLOSED"); expect(p.from_).toMatch(/^2026-1[01]/); });
  });

  it("schedules a session: validates locally, then sends ISO times", async () => {
    const { calls } = mockApi(base({ ...list([]), "POST /attendance/sessions/": ok(sess({ status: "SCHEDULED" })) }));
    show("/lecturer/sessions?new=1");
    const dialog = await screen.findByRole("dialog", { name: "Schedule a session" });
    expect(within(dialog).getByLabelText("Course")).toHaveValue("c1");
    const start = within(dialog).getByLabelText("Starts");
    const end = within(dialog).getByLabelText("Ends");
    await userEvent.clear(start); await userEvent.type(start, "2026-11-20T10:00");
    await userEvent.clear(end); await userEvent.type(end, "2026-11-20T09:00");
    await userEvent.click(within(dialog).getByRole("button", { name: "Schedule" }));
    expect(await within(dialog).findByText("The end must be after the start.")).toBeInTheDocument();
    expect(calls.some((c) => c.method === "POST" && c.path === "/attendance/sessions/")).toBe(false);
    await userEvent.clear(end); await userEvent.type(end, "2026-11-20T11:00");
    await userEvent.type(within(dialog).getByLabelText("Title (optional)"), "Lecture 6");
    await userEvent.click(within(dialog).getByRole("button", { name: "Schedule" }));
    expect(await screen.findByText("Session scheduled.")).toBeInTheDocument();
    const body = calls.find((c) => c.method === "POST" && c.path === "/attendance/sessions/").body;
    expect(body).toMatchObject({ course: "c1", title: "Lecture 6", late_after_minutes: null });
    expect(body.scheduled_start).toBe(new Date("2026-11-20T10:00").toISOString());
    expect(body.scheduled_end).toBe(new Date("2026-11-20T11:00").toISOString());
  });

  it("shows the server's reason when scheduling is refused and keeps the form open", async () => {
    mockApi(base({ ...list([]), "POST /attendance/sessions/": fail(400, "invalid", "x", { non_field_errors: ["This overlaps another session of the same course."] }) }));
    show("/lecturer/sessions?new=1");
    const dialog = await screen.findByRole("dialog", { name: "Schedule a session" });
    await userEvent.click(within(dialog).getByRole("button", { name: "Schedule" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(/overlaps another session/);
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });

  it("edits a scheduled session", async () => {
    const { calls } = mockApi(base({ ...list([sess({ status: "SCHEDULED" })]), "PATCH /attendance/sessions/s1/": ok(sess()) }));
    show("/lecturer/sessions");
    await userEvent.click(await screen.findByRole("button", { name: /^Edit CSC101/ }));
    const dialog = screen.getByRole("dialog", { name: "Edit session" });
    expect(within(dialog).queryByLabelText("Course")).not.toBeInTheDocument(); // the course of a session cannot change
    await userEvent.clear(within(dialog).getByLabelText("Late after (minutes)"));
    await userEvent.type(within(dialog).getByLabelText("Late after (minutes)"), "10");
    await userEvent.click(within(dialog).getByRole("button", { name: "Save changes" }));
    expect(await screen.findByText("Session updated.")).toBeInTheDocument();
    expect(calls.find((c) => c.method === "PATCH").body.late_after_minutes).toBe(10);
  });

  it("cancels a session only after confirmation", async () => {
    const { calls } = mockApi(base({ ...list([sess({ status: "SCHEDULED" })]), "POST /attendance/sessions/s1/cancel/": ok(sess({ status: "CANCELLED" })) }));
    show("/lecturer/sessions");
    await userEvent.click(await screen.findByRole("button", { name: /^Cancel CSC101/ }));
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(calls.some((c) => c.path.endsWith("/cancel/"))).toBe(false);
    await userEvent.click(screen.getByRole("button", { name: /^Cancel CSC101/ }));
    await userEvent.click(screen.getByRole("button", { name: "Cancel session" }));
    expect(await screen.findByText("Session cancelled.")).toBeInTheDocument();
  });

  it("opens a scheduled session and goes straight to the QR page", async () => {
    let status = "SCHEDULED";
    mockApi(base({ ...list([sess({ status: "SCHEDULED" })]), "POST /attendance/sessions/s1/open/": () => { status = "OPEN"; return ok(sess()); },
      "GET /attendance/sessions/s1/": () => ok(sess({ status })), "GET /attendance/sessions/s1/live/": ok(live()), "POST /attendance/sessions/s1/qr/": () => qr() }));
    show("/lecturer/sessions");
    await userEvent.click(await screen.findByRole("button", { name: "Open and show QR" }));
    expect(await screen.findByRole("img", { name: /Attendance QR code/ })).toHaveAttribute("src", "data:image/png;base64,AAA1");
  });

  it("explains a refusal to open (another session already open)", async () => {
    mockApi(base({ ...list([sess({ status: "SCHEDULED" })]), "POST /attendance/sessions/s1/open/": fail(409, "session_conflict", "Another session for this course is already open. Close it first.") }));
    show("/lecturer/sessions");
    await userEvent.click(await screen.findByRole("button", { name: "Open and show QR" }));
    expect(await screen.findByText(/already open. Close it first/)).toBeInTheDocument();
  });
});

describe("live session page", () => {
  const live_ = (extra = {}, status = "OPEN") => base({ "GET /attendance/sessions/s1/": ok(sess({ status })), "GET /attendance/sessions/s1/live/": ok(live({ status })), "POST /attendance/sessions/s1/qr/": () => qr(), ...extra });

  it("shows the QR code, countdown and live counts", async () => {
    const { calls } = mockApi(live_());
    show("/lecturer/sessions/s1/live");
    const img = await screen.findByRole("img", { name: /Attendance QR code/ });
    expect(img).toHaveAttribute("src", "data:image/png;base64,AAA1");
    expect(screen.getByText(/New code in/)).toHaveTextContent(/each code is valid for 30s/);
    expect(await screen.findByText(/of 6 checked in/)).toBeInTheDocument();
    expect(screen.getByText("Demo Student 1")).toBeInTheDocument();
    expect(screen.getByText(/does not prove they are in the room/i)).toBeInTheDocument();
    expect(calls.filter((c) => c.path === "/attendance/sessions/s1/qr/")).toHaveLength(1);
  });

  it("opens a scheduled session from the page and then shows the code", async () => {
    let status = "SCHEDULED";
    mockApi(live_({ "GET /attendance/sessions/s1/": () => ok(sess({ status })), "POST /attendance/sessions/s1/open/": () => { status = "OPEN"; return ok(sess()); } }, "SCHEDULED"));
    show("/lecturer/sessions/s1/live");
    await userEvent.click(await screen.findByRole("button", { name: "Open attendance" }));
    expect(await screen.findByRole("img", { name: /Attendance QR code/ })).toBeInTheDocument();
    expect(await screen.findByText("Attendance is open.")).toBeInTheDocument();
  });

  it("does not request codes for a closed session and offers the report and review links", async () => {
    const { calls } = mockApi(live_({ "GET /reports/sessions/": { status: 200, data: new Blob(["%PDF"]), headers: { "content-disposition": 'attachment; filename="session.pdf"' } } }, "CLOSED"));
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    show("/lecturer/sessions/s1/live");
    expect(await screen.findByText(/Attendance is closed/)).toBeInTheDocument();
    expect(screen.queryByRole("img", { name: /QR code/ })).not.toBeInTheDocument();
    expect(calls.some((c) => c.path.endsWith("/qr/"))).toBe(false);
    expect(await screen.findByRole("link", { name: "Review and correct records" })).toHaveAttribute("href", "/lecturer/attendance?session=s1");
    await userEvent.click(screen.getByRole("button", { name: "Session report (PDF)" }));
    expect(await screen.findByText("Downloaded session.pdf")).toBeInTheDocument();
    expect(lastParams(calls, "/reports/sessions/")).toMatchObject({ session: "s1", output: "pdf" });
  });

  it("shows projector mode and leaves it with Escape", async () => {
    mockApi(live_());
    show("/lecturer/sessions/s1/live");
    await userEvent.click(await screen.findByRole("button", { name: "Projector mode" }));
    const dialog = screen.getByRole("dialog", { name: "QR code for projector" });
    expect(within(dialog).getByRole("img", { name: /Attendance QR code/ })).toBeInTheDocument();
    expect(within(dialog).getByText(/scan to record attendance/)).toBeInTheDocument();
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("dialog", { name: "QR code for projector" })).not.toBeInTheDocument();
  });

  it("tells the lecturer when the session is no longer open", async () => {
    mockApi(live_({ "POST /attendance/sessions/s1/qr/": fail(409, "session_conflict", "QR codes are only available while the session is open.") }));
    show("/lecturer/sessions/s1/live");
    expect(await screen.findByText(/only available while the session is open/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Refresh" })).toBeInTheDocument();
  });

  it("warns about a connection problem while keeping the last code on screen", async () => {
    let n = 0;
    mockApi(live_({ "POST /attendance/sessions/s1/qr/": () => { if (++n === 1) return qr(); throw new axios.AxiosError("Network Error", "ERR_NETWORK"); } }));
    vi.useFakeTimers({ toFake: ["setTimeout", "setInterval", "Date"], shouldAdvanceTime: true });
    show("/lecturer/sessions/s1/live");
    await screen.findByRole("img", { name: /Attendance QR code/ });
    await vi.advanceTimersByTimeAsync(26000);
    expect(await screen.findByText(/Connection problem/)).toBeInTheDocument();
    expect(screen.getByRole("img", { name: /Attendance QR code/ })).toBeInTheDocument();
  });

  it("closes attendance only after confirmation and reports the outcome", async () => {
    let status = "OPEN";
    const { calls } = mockApi(live_({ "GET /attendance/sessions/s1/": () => ok(sess({ status })),
      "POST /attendance/sessions/s1/close/": () => { status = "CLOSED"; return ok({ ...sess({ status: "CLOSED" }), summary: { enrolled: 6, checked_in: 4, marked_absent: 2 } }); } }));
    show("/lecturer/sessions/s1/live");
    await userEvent.click(await screen.findByRole("button", { name: "Close attendance" }));
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Cancel" }));
    expect(calls.some((c) => c.path.endsWith("/close/"))).toBe(false);
    await userEvent.click(screen.getByRole("button", { name: "Close attendance" }));
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Close attendance" }));
    expect(await screen.findByText(/4 of 6 students checked in; 2 marked absent/)).toBeInTheDocument();
    expect(await screen.findByText(/Attendance is closed/)).toBeInTheDocument();
  });

  it("records attendance manually with a reason", async () => {
    const { calls } = mockApi(live_({
      "GET /enrolments/": ok([{ id: "e1", student: "st9", student_registration_number: "DEMO/009", student_name: "Nia No-Phone", course: "c1", status: "ACTIVE" }], page()),
      "POST /attendance/records/manual/": ok({ id: "r9" }),
    }));
    show("/lecturer/sessions/s1/live");
    await userEvent.click(await screen.findByRole("button", { name: "Record manually" }));
    const dialog = screen.getByRole("dialog", { name: "Record attendance manually" });
    await userEvent.click(within(dialog).getByRole("button", { name: "Record attendance" }));
    expect(await within(dialog).findByText("Choose a student first.")).toBeInTheDocument();
    await userEvent.type(within(dialog).getByLabelText("Student"), "nia");
    await userEvent.click(await within(dialog).findByRole("button", { name: "DEMO/009 — Nia No-Phone" }));
    await userEvent.click(within(dialog).getByRole("button", { name: "Record attendance" }));
    expect(await within(dialog).findByText("Give a reason.")).toBeInTheDocument();
    fireEvent.change(within(dialog).getByLabelText("Reason"), { target: { value: "Phone battery dead" } });
    await userEvent.click(within(dialog).getByRole("button", { name: "Record attendance" }));
    expect(await screen.findByText(/recorded manually for DEMO\/009/)).toBeInTheDocument();
    expect(calls.find((c) => c.path === "/attendance/records/manual/").body).toEqual({ session: "s1", student: "st9", status: "MANUAL_ENTRY", reason: "Phone battery dead" });
    expect(lastParams(calls, "/enrolments/")).toMatchObject({ course: "c1", status: "ACTIVE", search: "nia" });
  });

  it("explains a manual entry that conflicts with an existing record", async () => {
    mockApi(live_({
      "GET /enrolments/": ok([{ id: "e1", student: "st1", student_registration_number: "DEMO/001", student_name: "Demo Student 1", course: "c1", status: "ACTIVE" }], page()),
      "POST /attendance/records/manual/": fail(409, "record_exists", "x", { detail: "A record already exists for this student in this session. Use a correction to change it." }),
    }));
    show("/lecturer/sessions/s1/live");
    await userEvent.click(await screen.findByRole("button", { name: "Record manually" }));
    const dialog = screen.getByRole("dialog");
    await userEvent.type(within(dialog).getByLabelText("Student"), "demo");
    await userEvent.click(await within(dialog).findByRole("button", { name: /DEMO\/001/ }));
    fireEvent.change(within(dialog).getByLabelText("Reason"), { target: { value: "Camera failure" } });
    await userEvent.click(within(dialog).getByRole("button", { name: "Record attendance" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(/Use a correction/);
  });
});

describe("attendance records for lecturers", () => {
  const rec = (o = {}) => ({ id: "r1", session: "s1", session_title: "Lecture 5", session_date: "2026-11-10T08:00:00Z", course: "c1", course_code: "CSC101", student: "st1", student_registration_number: "DEMO/001", student_name: "Demo Student 1", status: "ABSENT", method: "SYSTEM", validation_outcome: "SYSTEM", recorded_at: "2026-11-10T09:00:00Z", operator_name: null, reason: "", pending_correction: false, ...o });
  const mocks = (extra = {}) => base({ "GET /courses/": ok([course], page()), "GET /attendance/records/": ok([rec(), rec({ id: "r2", status: "PRESENT", method: "QR", pending_correction: true })], page(2)), ...extra });

  it("lists records, filters by session from the link and searches by student", async () => {
    const { calls } = mockApi(mocks());
    show("/lecturer/attendance?session=s1");
    await screen.findByRole("table", { name: "Attendance records" });
    expect(screen.getByText(/Showing one session/)).toBeInTheDocument();
    expect(lastParams(calls, "/attendance/records/").session).toBe("s1");
    expect(screen.getByText("Request pending")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Student"), "demo");
    await waitFor(() => expect(lastParams(calls, "/attendance/records/").search).toBe("demo"), { timeout: 2000 });
  });

  it("corrects a record with a reason, excluding the current status", async () => {
    const { calls } = mockApi(mocks({ "POST /attendance/records/r1/correct/": ok({ id: "r1" }) }));
    show("/lecturer/attendance");
    await userEvent.click((await screen.findAllByRole("button", { name: /^Correct Demo Student 1/ }))[0]);
    const dialog = screen.getByRole("dialog", { name: "Correct attendance" });
    expect(within(within(dialog).getByLabelText("Change to")).getAllByRole("option").map((o) => o.textContent)).not.toContain("Absent");
    await userEvent.click(within(dialog).getByRole("button", { name: "Save correction" }));
    expect(await within(dialog).findByText("Give a reason.")).toBeInTheDocument();
    await userEvent.selectOptions(within(dialog).getByLabelText("Change to"), "PRESENT");
    await userEvent.type(within(dialog).getByLabelText("Reason"), "Verified on the paper register");
    await userEvent.click(within(dialog).getByRole("button", { name: "Save correction" }));
    expect(await screen.findByText(/Attendance corrected/)).toBeInTheDocument();
    expect(calls.find((c) => c.path === "/attendance/records/r1/correct/").body).toEqual({ status: "PRESENT", reason: "Verified on the paper register" });
  });

  it("explains when the correction window has passed", async () => {
    mockApi(mocks({ "POST /attendance/records/r1/correct/": fail(400, "invalid", "x", { detail: "The 14-day correction window for this session has passed. Ask a super administrator." }) }));
    show("/lecturer/attendance");
    await userEvent.click((await screen.findAllByRole("button", { name: /^Correct Demo Student 1/ }))[0]);
    await userEvent.type(screen.getByLabelText("Reason"), "Late correction");
    await userEvent.click(screen.getByRole("button", { name: "Save correction" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/correction window/);
  });

  it("shows who changed a record and why", async () => {
    mockApi(mocks({ "GET /attendance/records/r1/": ok({ ...rec({ status: "PRESENT", operator_name: "Leo Lecturer", reason: "Verified" }), revisions: [{ id: "v1", previous_status: "ABSENT", new_status: "PRESENT", actor_name: "Leo Lecturer", reason: "Verified on the paper register", created_at: "2026-11-11T08:00:00Z" }] }) }));
    show("/lecturer/attendance");
    await userEvent.click((await screen.findAllByRole("button", { name: /^Details for Demo Student 1/ }))[0]);
    const dialog = await screen.findByRole("dialog", { name: "Attendance record" });
    expect(await within(dialog).findByText("Verified on the paper register")).toBeInTheDocument();
    expect(within(dialog).getAllByText(/Leo Lecturer/).length).toBeGreaterThan(0);
  });
});

describe("correction requests for lecturers", () => {
  const request = (o = {}) => ({ id: "q1", record: "r1", course_code: "CSC101", session_date: "2026-11-10T08:00:00Z", student_registration_number: "DEMO/003", student_name: "Demo Student 3", current_status: "ABSENT", requested_status: "PRESENT", reason: "My phone camera failed", status: "PENDING", reviewed_by_name: null, review_note: "", reviewed_at: null, created_at: "2026-11-11T08:00:00Z", ...o });

  it("starts with pending requests and approves one", async () => {
    const { calls } = mockApi(base({ "GET /attendance/corrections/": ok([request(), request({ id: "q2", status: "APPROVED", reviewed_by_name: "Leo", reviewed_at: "2026-11-12T08:00:00Z" })], page(2)), "POST /attendance/corrections/q1/review/": ok(request({ status: "APPROVED" })) }));
    show("/lecturer/corrections");
    await screen.findAllByText("Demo Student 3");
    expect(lastParams(calls, "/attendance/corrections/").status).toBe("PENDING");
    expect(screen.getAllByRole("button", { name: "Review" })).toHaveLength(1);
    await userEvent.click(screen.getByRole("button", { name: "Review" }));
    const dialog = screen.getByRole("dialog", { name: "Review correction request" });
    expect(within(dialog).getByText("My phone camera failed")).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole("button", { name: "Submit decision" }));
    expect(await screen.findByText("Request approved and attendance updated.")).toBeInTheDocument();
    expect(calls.find((c) => c.path.endsWith("/review/")).body).toEqual({ decision: "APPROVE", note: "" });
  });

  it("requires a reason to reject", async () => {
    const { calls } = mockApi(base({ "GET /attendance/corrections/": ok([request()], page()), "POST /attendance/corrections/q1/review/": ok(request({ status: "REJECTED" })) }));
    show("/lecturer/corrections");
    await userEvent.click(await screen.findByRole("button", { name: "Review" }));
    const dialog = screen.getByRole("dialog");
    await userEvent.click(within(dialog).getByLabelText(/Reject and leave/));
    await userEvent.click(within(dialog).getByRole("button", { name: "Submit decision" }));
    expect(await within(dialog).findByText(/Give a reason for rejecting/)).toBeInTheDocument();
    expect(calls.some((c) => c.path.endsWith("/review/"))).toBe(false);
    await userEvent.type(within(dialog).getByLabelText("Reason for rejecting"), "No evidence of attendance");
    await userEvent.click(within(dialog).getByRole("button", { name: "Submit decision" }));
    expect(await screen.findByText("Request rejected.")).toBeInTheDocument();
    expect(calls.find((c) => c.path.endsWith("/review/")).body).toEqual({ decision: "REJECT", note: "No evidence of attendance" });
  });

  it("shows the server's refusal (cannot review your own request)", async () => {
    mockApi(base({ "GET /attendance/corrections/": ok([request()], page()), "POST /attendance/corrections/q1/review/": fail(403, "permission_denied", "You cannot review your own correction request.") }));
    show("/lecturer/corrections");
    await userEvent.click(await screen.findByRole("button", { name: "Review" }));
    await userEvent.click(screen.getByRole("button", { name: "Submit decision" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/cannot review your own/);
  });

  it("shows an empty state when nothing is waiting", async () => {
    mockApi(base({ "GET /attendance/corrections/": ok([], page(0)) }));
    show("/lecturer/corrections");
    expect(await screen.findByText("No requests waiting for review")).toBeInTheDocument();
  });
});

describe("reports page", () => {
  const catalog = { reports: [
    { type: "courses", title: "Course attendance report", description: "Attendance for one course.", parameters: ["course", "date_from", "date_to", "department", "detail", "programme", "semester"], outputs: ["pdf", "xlsx", "json"] },
    { type: "students", title: "Student attendance report", description: "One student.", parameters: ["course", "date_from", "date_to", "student", "department", "programme", "semester"], outputs: ["pdf", "xlsx", "json"] },
    { type: "absenteeism", title: "Absenteeism report", description: "Many absences.", parameters: ["course", "date_from", "date_to", "min_absences", "department", "programme", "semester"], outputs: ["pdf", "xlsx", "json"] },
  ] };
  const preview = { type: "courses", title: "Course Attendance Report", period: "All recorded sessions", reference: "ABC123", info: [["Course", "CSC101 — Intro"]], summary: [["Attendance percentage", "70.0%"]], notes: ["Only closed sessions are counted."],
    tables: [{ title: "Attendance by session", columns: ["Date", "Rate"], rows: [["07 Nov 2026", "66.7%"]], note: "" }], signatures: [] };
  const mocks = (extra = {}) => base({ "GET /reports/": ok(catalog), "GET /courses/": ok([course], page()), "GET /reports/courses/": ok(preview), ...extra });

  it("shows only the reports offered to the user and the fields that matter for the chosen one", async () => {
    mockApi(mocks());
    show("/lecturer/reports");
    const select = await screen.findByLabelText("Report");
    expect(within(select).getAllByRole("option").map((o) => o.textContent)).toEqual(["Select a report", "Course attendance report", "Student attendance report", "Absenteeism report"]);
    await userEvent.selectOptions(select, "courses");
    expect(screen.getByLabelText("Course")).toBeInTheDocument();
    expect(screen.getByLabelText("Include every record")).toBeInTheDocument();
    expect(screen.queryByLabelText("Department")).not.toBeInTheDocument(); // not relevant to this report
  });

  it("asks for required choices before calling the server", async () => {
    const { calls } = mockApi(mocks());
    show("/lecturer/reports");
    await userEvent.selectOptions(await screen.findByLabelText("Report"), "courses");
    await userEvent.click(screen.getByRole("button", { name: "Preview" }));
    expect(await screen.findByText("Choose course first.")).toBeInTheDocument();
    expect(calls.some((c) => c.path === "/reports/courses/")).toBe(false);
  });

  it("previews a report on screen, then downloads it with the same parameters", async () => {
    const { calls } = mockApi(mocks({ "GET /reports/courses/": (c) => (c.params.output === "json" ? ok(preview) : { status: 200, data: new Blob(["%PDF"]), headers: { "content-disposition": 'attachment; filename="attendance-courses.pdf"' } }) }));
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    show("/lecturer/reports");
    await userEvent.selectOptions(await screen.findByLabelText("Report"), "courses");
    await userEvent.selectOptions(await screen.findByLabelText("Course"), "c1");
    await userEvent.type(screen.getByLabelText("From"), "2026-11-01");
    await userEvent.click(screen.getByLabelText("Include every record"));
    await userEvent.click(screen.getByRole("button", { name: "Preview" }));
    expect(await screen.findByRole("heading", { name: "Course Attendance Report" })).toBeInTheDocument();
    expect(screen.getByText("70.0%")).toBeInTheDocument();
    expect(screen.getByRole("table", { name: "Attendance by session" })).toBeInTheDocument();
    expect(lastParams(calls, "/reports/courses/")).toEqual({ course: "c1", date_from: "2026-11-01", detail: "true", output: "json" });
    await userEvent.click(screen.getByRole("button", { name: "Download PDF" }));
    expect(await screen.findByText("Downloaded attendance-courses.pdf")).toBeInTheDocument();
    expect(lastParams(calls, "/reports/courses/")).toMatchObject({ course: "c1", output: "pdf" });
  });

  it("lets a lecturer find one of their students by name", async () => {
    const { calls } = mockApi(mocks({ "GET /enrolments/": ok([{ id: "e1", student: "st1", student_registration_number: "DEMO/001", student_name: "Demo Student 1" }], page()), "GET /reports/students/": ok({ ...preview, type: "students" }) }));
    show("/lecturer/reports");
    await userEvent.selectOptions(await screen.findByLabelText("Report"), "students");
    await userEvent.type(screen.getByLabelText("Student"), "demo");
    await userEvent.click(await screen.findByRole("button", { name: "DEMO/001 — Demo Student 1" }));
    await userEvent.click(screen.getByRole("button", { name: "Preview" }));
    await waitFor(() => expect(lastParams(calls, "/reports/students/")).toMatchObject({ student: "st1", output: "json" }));
    expect(lastParams(calls, "/enrolments/").search).toBe("demo"); // lecturers search their own enrolled students
  });

  it("shows a refusal from the server in the form", async () => {
    mockApi(mocks({ "GET /reports/courses/": fail(404, "not_found", "Course not found.") }));
    show("/lecturer/reports");
    await userEvent.selectOptions(await screen.findByLabelText("Report"), "courses");
    await userEvent.selectOptions(await screen.findByLabelText("Course"), "c1");
    await userEvent.click(screen.getByRole("button", { name: "Preview" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Course not found.");
  });

  it("starts empty again when another report is chosen", async () => {
    mockApi(mocks());
    show("/lecturer/reports");
    const select = await screen.findByLabelText("Report");
    await userEvent.selectOptions(select, "absenteeism");
    expect(screen.getByLabelText("Minimum absences")).toHaveValue(3);
    await userEvent.clear(screen.getByLabelText("Minimum absences"));
    await userEvent.type(screen.getByLabelText("Minimum absences"), "5");
    await userEvent.selectOptions(select, "courses");
    await userEvent.selectOptions(select, "absenteeism");
    expect(screen.getByLabelText("Minimum absences")).toHaveValue(3);
  });
});

describe("RemoteSelect", () => {
  it("searches as you type, selects, and clears", async () => {
    const load = vi.fn().mockResolvedValue([{ value: "1", label: "Ada Lovelace" }, { value: "2", label: "Alan Turing" }]);
    function Host() {
      const [v, setV] = (require_react()).useState(null);
      return <RemoteSelect label="Person" value={v} onChange={setV} load={load} />;
    }
    const React = await import("react");
    const require_react = () => React;
    render(<Host />);
    await userEvent.type(screen.getByRole("combobox"), "al");
    expect(await screen.findByRole("button", { name: "Alan Turing" })).toBeInTheDocument();
    expect(load).toHaveBeenCalledWith("al");
    await userEvent.click(screen.getByRole("button", { name: "Alan Turing" }));
    expect(screen.getByText("Alan Turing")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Clear Person" }));
    expect(screen.getByRole("combobox")).toBeInTheDocument();
  });
});
