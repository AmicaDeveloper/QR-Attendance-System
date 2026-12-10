import { beforeEach, describe, expect, it, vi } from "vitest";
import axios from "axios";
import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "../../App";
import { fail, mockApi, ok, USERS } from "../../test/mockApi";
import { renderWithProviders } from "../../test/render";
import { studentDashboard } from "../../test/fixtures";

const h = vi.hoisted(() => ({ start: null, emit: null, stop: null, instances: 0, support: null }));
vi.mock("html5-qrcode", () => ({
  Html5Qrcode: class {
    constructor() { h.instances += 1; }
    start(...a) { return h.start(...a); }
    stop() { return h.stop(); }
    clear() {}
  },
}));
vi.mock("../../utils/camera", async (importOriginal) => {
  const real = await importOriginal();
  return { ...real, cameraSupport: () => (h.support ? h.support() : real.cameraSupport()) };
});

const page = (count = 1) => ({ count, page: 1, page_size: 25, next: null, previous: null });
const base = (extra = {}) => ({
  "POST /auth/refresh/": ok({ access: "tok" }), "GET /auth/profile/": ok(USERS.student), "GET /notifications/unread-count/": ok({ unread: 0 }),
  "GET /analytics/student/": ok(studentDashboard), ...extra,
});
const show = (route) => renderWithProviders(<App />, { route });
const header = (call, name) => call.headers?.get?.(name) ?? call.headers?.[name];

const success = (over = {}) => ok({ message: "Attendance recorded.", record: { id: "r1", status: "PRESENT", recorded_at: "2026-11-13T08:00:00Z", course: "CSC101", course_title: "Intro to Computing", session: "s1", ...over } });

async function startScanner() {
  await userEvent.click(await screen.findByRole("button", { name: "Start camera" }));
  await waitFor(() => expect(h.emit).toBeTypeOf("function"));
}
const scan = (text) => act(async () => { h.emit(text); });

beforeEach(() => {
  h.emit = null; h.instances = 0; h.support = null;
  h.start = vi.fn((cfg, opts, onDecode) => { h.emit = onDecode; return Promise.resolve(); });
  h.stop = vi.fn().mockResolvedValue(undefined);
  Object.defineProperty(navigator, "mediaDevices", { value: { getUserMedia: vi.fn() }, configurable: true });
  Object.defineProperty(navigator, "onLine", { value: true, configurable: true });
});

describe("QR scanner page", () => {
  it("does not touch the camera until the student presses Start, and explains privacy", async () => {
    mockApi(base());
    show("/student/scan");
    await screen.findByRole("button", { name: "Start camera" });
    expect(h.start).not.toHaveBeenCalled();
    expect(screen.getByText(/camera image stays on your phone/i)).toBeInTheDocument();
    expect(screen.getByText(/not proof of physical presence/i)).toBeInTheDocument();
  });

  it("sends only the scanned token with an idempotency key, then confirms immediately on screen", async () => {
    const { calls } = mockApi(base({ "POST /attendance/check-in/": success() }));
    show("/student/scan");
    await startScanner();
    await scan("KUQR1.abcDEF123");
    expect(await screen.findByRole("heading", { name: "Attendance recorded." })).toBeInTheDocument();
    expect(screen.getByText("Intro to Computing", { exact: false })).toBeInTheDocument();
    const call = calls.find((c) => c.path === "/attendance/check-in/");
    expect(call.body).toEqual({ token: "KUQR1.abcDEF123" });
    expect(header(call, "Idempotency-Key")).toMatch(/\S{8,}/);
    expect(h.stop).toHaveBeenCalled(); // the camera is released after a successful scan
    expect(screen.getByRole("link", { name: "Back to dashboard" })).toHaveAttribute("href", "/student");
  });

  it("says when attendance was recorded as late", async () => {
    mockApi(base({ "POST /attendance/check-in/": ok({ message: "Attendance recorded as late.", record: { id: "r1", status: "LATE", recorded_at: "2026-11-13T08:30:00Z", course: "CSC101", course_title: "Intro", session: "s1" } }) }));
    show("/student/scan");
    await startScanner();
    await scan("KUQR1.late");
    expect(await screen.findByRole("heading", { name: "Attendance recorded as late." })).toBeInTheDocument();
    expect(screen.getAllByText("Late").length).toBeGreaterThan(0);
  });

  it("ignores QR codes that are not attendance codes without calling the server and keeps scanning", async () => {
    const { calls } = mockApi(base());
    show("/student/scan");
    await startScanner();
    await scan("https://example.com/menu");
    expect(await screen.findByText(/not an attendance code/i)).toBeInTheDocument();
    expect(calls.some((c) => c.path === "/attendance/check-in/")).toBe(false);
    expect(screen.getByRole("button", { name: "Stop camera" })).toBeInTheDocument();
  });

  it.each([
    ["invalid_qr", 400, "This QR code is not valid. Scan the code currently shown by your lecturer."],
    ["expired_qr", 400, "This QR code has expired. Scan the code currently on screen."],
    ["session_closed", 409, "Attendance for this session is closed."],
    ["not_enrolled", 403, "You are not enrolled in this course."],
  ])("explains a rejected scan (%s) and offers to scan again", async (code, status, message) => {
    mockApi(base({ "POST /attendance/check-in/": fail(status, code, message) }));
    show("/student/scan");
    await startScanner();
    await scan("KUQR1.bad");
    expect(await screen.findByRole("alert")).toHaveTextContent(message);
    expect(screen.getByRole("button", { name: "Scan again" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Try again" })).not.toBeInTheDocument();
  });

  it("tells a student who already checked in when it was recorded, without alarm", async () => {
    mockApi(base({ "POST /attendance/check-in/": fail(409, "duplicate_attendance", "Your attendance for this session is already recorded.", { recorded_at: "2026-11-13T08:00:00Z", status: "PRESENT" }) }));
    show("/student/scan");
    await startScanner();
    await scan("KUQR1.dup");
    expect(await screen.findByText(/already recorded/i)).toBeInTheDocument();
    expect(screen.getByText(/Recorded 13 Nov 2026/)).toBeInTheDocument();
    expect(document.querySelector(".alert.info")).toBeInTheDocument(); // shown as information, not as an error
    expect(document.querySelector(".alert.error")).not.toBeInTheDocument();
  });

  it("keeps a scan after a network failure and retries with the SAME idempotency key", async () => {
    let attempts = 0;
    const { calls } = mockApi(base({
      "POST /attendance/check-in/": () => { if (++attempts === 1) throw new axios.AxiosError("Network Error", "ERR_NETWORK"); return success(); },
    }));
    show("/student/scan");
    await startScanner();
    await scan("KUQR1.flaky");
    expect(await screen.findByRole("alert")).toHaveTextContent(/cannot be counted twice/i);
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("heading", { name: "Attendance recorded." })).toBeInTheDocument();
    const posts = calls.filter((c) => c.path === "/attendance/check-in/");
    expect(posts).toHaveLength(2);
    expect(posts[1].body).toEqual(posts[0].body);
    expect(header(posts[1], "Idempotency-Key")).toBe(header(posts[0], "Idempotency-Key"));
  });

  it("uses a new idempotency key for a new scan", async () => {
    const { calls } = mockApi(base({ "POST /attendance/check-in/": fail(400, "invalid_qr", "This QR code is not valid.") }));
    show("/student/scan");
    await startScanner();
    await scan("KUQR1.first");
    await screen.findByRole("button", { name: "Scan again" });
    await userEvent.click(screen.getByRole("button", { name: "Scan again" }));
    await waitFor(() => expect(h.start).toHaveBeenCalledTimes(2));
    await scan("KUQR1.second");
    await waitFor(() => expect(calls.filter((c) => c.path === "/attendance/check-in/")).toHaveLength(2));
    const [a, b] = calls.filter((c) => c.path === "/attendance/check-in/");
    expect(header(a, "Idempotency-Key")).not.toBe(header(b, "Idempotency-Key"));
  });

  it("explains rate limiting", async () => {
    mockApi(base({ "POST /attendance/check-in/": fail(429, "throttled", "x") }));
    show("/student/scan");
    await startScanner();
    await scan("KUQR1.spam");
    expect(await screen.findByRole("alert")).toHaveTextContent(/too many requests/i);
  });

  it.each([
    ["NotAllowedError: Permission denied", /blocked/i],
    ["NotFoundError: Requested device not found", /no camera was found/i],
    ["NotReadableError: Could not start video source", /used by another app/i],
  ])("gives specific guidance when the camera fails (%s)", async (message, expected) => {
    h.start = vi.fn().mockRejectedValue(message);
    mockApi(base());
    show("/student/scan");
    await userEvent.click(await screen.findByRole("button", { name: "Start camera" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(expected);
    expect(screen.getByRole("button", { name: "Start camera" })).toBeInTheDocument(); // can try again
    expect(screen.getByText(/record your attendance manually/i)).toBeInTheDocument(); // fair fallback stays visible
  });

  it("explains a missing secure connection or unsupported browser before asking for the camera", async () => {
    mockApi(base());
    h.support = () => ({ ok: false, reason: "insecure" });
    show("/student/scan");
    await userEvent.click(await screen.findByRole("button", { name: "Start camera" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/https/i);
    expect(h.start).not.toHaveBeenCalled();
  });

  it("warns when offline and prevents starting", async () => {
    Object.defineProperty(navigator, "onLine", { value: false, configurable: true });
    mockApi(base());
    show("/student/scan");
    expect(await screen.findByText(/You are offline/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Start camera" })).toBeDisabled();
  });

  it("accepts the code as pasted text for students who cannot use the camera", async () => {
    const { calls } = mockApi(base({ "POST /attendance/check-in/": success() }));
    show("/student/scan");
    await screen.findByRole("button", { name: "Start camera" });
    await userEvent.click(screen.getByText(/Enter the code text instead/));
    await userEvent.type(screen.getByLabelText("Code text"), "not-a-code");
    await userEvent.click(screen.getByRole("button", { name: "Submit code" }));
    expect(calls.some((c) => c.path === "/attendance/check-in/")).toBe(false);
    await userEvent.clear(screen.getByLabelText("Code text"));
    await userEvent.type(screen.getByLabelText("Code text"), "KUQR1.pasted123");
    await userEvent.click(screen.getByRole("button", { name: "Submit code" }));
    expect(await screen.findByRole("heading", { name: "Attendance recorded." })).toBeInTheDocument();
    expect(calls.find((c) => c.path === "/attendance/check-in/").body).toEqual({ token: "KUQR1.pasted123" });
  });

  it("releases the camera when the student leaves the page", async () => {
    mockApi(base());
    const view = show("/student/scan");
    await startScanner();
    view.unmount();
    await waitFor(() => expect(h.stop).toHaveBeenCalled());
  });

  it("the dashboard links to the scanner when attendance is open", async () => {
    mockApi(base({ "GET /analytics/student/": ok({ ...studentDashboard, low_attendance_courses: [], open_sessions: [{ session: "s1", course_code: "CSC101", title: "", scheduled_end: "2026-11-13T10:00:00Z" }] }) }));
    show("/student");
    await screen.findByRole("heading", { name: "My attendance" }, { timeout: 15000 });
    expect(await screen.findByRole("link", { name: /Scan the QR code shown in class/ }, { timeout: 15000 })).toHaveAttribute("href", "/student/scan");
  });
});

const rec = (o = {}) => ({ id: "r1", session: "s1", session_title: "Lecture 1", session_date: "2026-11-10T08:00:00Z", course: "c1", course_code: "CSC101", status: "ABSENT", method: "SYSTEM", validation_outcome: "SYSTEM", recorded_at: "2026-11-10T09:00:00Z", reason: "", pending_correction: false, ...o });
const course = { id: "c1", code: "CSC101", title: "Intro to Computing", semester_label: "2026/2027 S1", credit_units: 3, assigned_lecturers: [{ lecturer: "l1", name: "Leo Lecturer", is_primary: true }] };

describe("attendance history and corrections", () => {
  const historyMocks = (extra = {}) => base({ "GET /courses/": ok([course], page()), "GET /attendance/records/": ok([rec(), rec({ id: "r2", status: "PRESENT", method: "QR" }), rec({ id: "r3", status: "LATE", method: "QR", pending_correction: true })], page(3)), ...extra });

  it("lists records and offers corrections only where they make sense", async () => {
    mockApi(historyMocks());
    show("/student/history");
    const table = await screen.findByRole("table", { name: "Attendance records" });
    expect(within(table).getAllByRole("row")).toHaveLength(4);
    expect(screen.getAllByRole("button", { name: /Request correction for CSC101/ })).toHaveLength(1); // not for PRESENT or an already-pending one
    expect(screen.getByText("Correction pending")).toBeInTheDocument();
  });

  it("filters through the API with ISO day boundaries and starts from a course in the link", async () => {
    const { calls } = mockApi(historyMocks());
    show("/student/history?course=c1");
    await screen.findByRole("table", { name: "Attendance records" });
    expect(calls.filter((c) => c.path === "/attendance/records/")[0].params.course).toBe("c1");
    await userEvent.selectOptions(screen.getByLabelText("Status"), "ABSENT");
    await userEvent.type(screen.getByLabelText("From"), "2026-11-01");
    await userEvent.type(screen.getByLabelText("To"), "2026-11-12");
    await waitFor(() => {
      const last = calls.filter((c) => c.path === "/attendance/records/").at(-1).params;
      expect(last.status).toBe("ABSENT");
      expect(last.date_from).toMatch(/^2026-1[01]-\d\dT/);
      expect(last.date_to).toMatch(/^2026-11-1[12]T/);
    });
  });

  it("validates and submits a correction request, then refreshes the list", async () => {
    const { calls } = mockApi(historyMocks({ "POST /attendance/corrections/": ok({ id: "q1" }) }));
    show("/student/history");
    await userEvent.click(await screen.findByRole("button", { name: /Request correction for CSC101/ }));
    const dialog = screen.getByRole("dialog", { name: "Request a correction" });
    await userEvent.type(within(dialog).getByLabelText("Why?"), "too short");
    await userEvent.click(within(dialog).getByRole("button", { name: "Send request" }));
    expect(await within(dialog).findByText("Please give at least 10 characters.")).toBeInTheDocument();
    expect(calls.some((c) => c.path === "/attendance/corrections/")).toBe(false);
    await userEvent.type(within(dialog).getByLabelText("Why?"), " - my phone had no data");
    await userEvent.click(within(dialog).getByRole("button", { name: "Send request" }));
    expect(await screen.findByText(/Correction request sent/)).toBeInTheDocument();
    expect(calls.find((c) => c.path === "/attendance/corrections/").body).toEqual({ record: "r1", requested_status: "PRESENT", reason: "too short - my phone had no data" });
    await waitFor(() => expect(calls.filter((c) => c.path === "/attendance/records/").length).toBeGreaterThan(1));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("does not offer the current status as the requested status", async () => {
    mockApi(historyMocks({ "GET /attendance/records/": ok([rec({ status: "LATE", method: "QR" })], page()) }));
    show("/student/history");
    await userEvent.click(await screen.findByRole("button", { name: /Request correction/ }));
    const options = within(screen.getByLabelText("What should it be?")).getAllByRole("option").map((o) => o.textContent);
    expect(options).toEqual(["Present", "Excused"]);
  });

  it("shows the server's reason when a request is refused", async () => {
    mockApi(historyMocks({ "POST /attendance/corrections/": fail(400, "invalid", "x", { detail: "The 14-day correction window for this session has passed. Ask a super administrator." }) }));
    show("/student/history");
    await userEvent.click(await screen.findByRole("button", { name: /Request correction for CSC101/ }));
    await userEvent.type(screen.getByLabelText("Why?"), "I was there, honestly");
    await userEvent.click(screen.getByRole("button", { name: "Send request" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/correction window/);
    expect(screen.getByRole("dialog")).toBeInTheDocument(); // stays open so the text is not lost
  });

  it("shows the history of changes to a record without revealing who made them", async () => {
    mockApi(historyMocks({ "GET /attendance/records/r1/": ok({ ...rec(), revisions: [{ id: "v1", previous_status: "ABSENT", new_status: "PRESENT", reason: "Verified on the paper register", created_at: "2026-11-11T08:00:00Z" }] }) }));
    show("/student/history");
    await userEvent.click((await screen.findAllByRole("button", { name: /Details for CSC101/ }))[0]);
    const dialog = await screen.findByRole("dialog", { name: "Attendance record" });
    expect(await within(dialog).findByText("Verified on the paper register")).toBeInTheDocument();
    expect(within(dialog).queryByText(/Leo|Lecturer/)).not.toBeInTheDocument();
  });

  it("shows an empty state and an error with retry", async () => {
    let n = 0;
    mockApi(historyMocks({ "GET /attendance/records/": () => (++n === 1 ? fail(500, "error", "The server had a problem.") : ok([], page(0))) }));
    show("/student/history");
    expect(await screen.findByRole("alert")).toHaveTextContent(/server had a problem/i);
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("No attendance records match")).toBeInTheDocument();
  });

  it("uses cards on a phone", async () => {
    window.__setWide(false);
    mockApi(historyMocks());
    show("/student/history");
    expect((await screen.findAllByRole("listitem")).length).toBeGreaterThanOrEqual(3);
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });
});

describe("correction requests page", () => {
  const request = (o = {}) => ({ id: "q1", record: "r1", course_code: "CSC101", session_date: "2026-11-10T08:00:00Z", current_status: "ABSENT", requested_status: "PRESENT", reason: "My phone had no data", status: "PENDING", review_note: "", reviewed_at: null, created_at: "2026-11-11T08:00:00Z", ...o });

  it("lists requests with their decisions", async () => {
    mockApi(base({ "GET /attendance/corrections/": ok([request(), request({ id: "q2", status: "REJECTED", review_note: "No evidence", reviewed_at: "2026-11-12T08:00:00Z" })], page(2)) }));
    show("/student/corrections");
    expect((await screen.findAllByText("My phone had no data")).length).toBe(2);
    expect(screen.getByText("No evidence")).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: /Withdraw/ })).toHaveLength(1); // only the pending one
    expect(screen.getByRole("link", { name: "attendance history" })).toHaveAttribute("href", "/student/history");
  });

  it("withdraws a pending request only after confirmation", async () => {
    const { calls } = mockApi(base({ "GET /attendance/corrections/": ok([request()], page()), "POST /attendance/corrections/q1/withdraw/": ok(request({ status: "WITHDRAWN" })) }));
    show("/student/corrections");
    await userEvent.click(await screen.findByRole("button", { name: /Withdraw/ }));
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(calls.some((c) => c.path.endsWith("/withdraw/"))).toBe(false);
    await userEvent.click(screen.getByRole("button", { name: /Withdraw/ }));
    await userEvent.click(screen.getByRole("button", { name: "Withdraw request" }));
    expect(await screen.findByText("Request withdrawn.")).toBeInTheDocument();
    expect(calls.some((c) => c.path === "/attendance/corrections/q1/withdraw/")).toBe(true);
  });

  it("filters by status and handles an empty list", async () => {
    const { calls } = mockApi(base({ "GET /attendance/corrections/": ok([], page(0)) }));
    show("/student/corrections");
    expect(await screen.findByText("No correction requests")).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Status"), "APPROVED");
    await waitFor(() => expect(calls.filter((c) => c.path === "/attendance/corrections/").at(-1).params.status).toBe("APPROVED"));
  });

  it("explains when a request was already decided", async () => {
    mockApi(base({ "GET /attendance/corrections/": ok([request()], page()), "POST /attendance/corrections/q1/withdraw/": fail(400, "invalid", "x", { detail: "This request has already been approved." }) }));
    show("/student/corrections");
    await userEvent.click(await screen.findByRole("button", { name: /Withdraw/ }));
    await userEvent.click(screen.getByRole("button", { name: "Withdraw request" }));
    expect(await screen.findByText(/already been approved/)).toBeInTheDocument();
  });
});

describe("my courses and statistics", () => {
  it("lists enrolled courses with lecturers and attendance, linking to history", async () => {
    mockApi(base({ "GET /courses/": ok([course, { ...course, id: "c2", code: "CSC102", title: "Programming", assigned_lecturers: [] }], page(2)) }));
    show("/student/courses");
    expect(await screen.findByText("Leo Lecturer")).toBeInTheDocument();
    expect(screen.getByText("Not assigned yet")).toBeInTheDocument();
    const links = screen.getAllByRole("link", { name: "History" });
    expect(links).toHaveLength(2);
    expect(links[0]).toHaveAttribute("href", "/student/history?course=c1");
    expect(await screen.findByText("Low")).toBeInTheDocument(); // the 50% course is below its threshold
  });

  it("shows an empty state when not enrolled", async () => {
    mockApi(base({ "GET /courses/": ok([], page(0)) }));
    show("/student/courses");
    expect(await screen.findByText("You are not enrolled in any course yet")).toBeInTheDocument();
  });

  it("shows statistics and applies filters through the API", async () => {
    const { calls } = mockApi(base());
    show("/student/statistics");
    expect(await screen.findByText("50.0%", { selector: ".stat-value" })).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("From"), "2026-11-01");
    await waitFor(() => expect(calls.filter((c) => c.path === "/analytics/student/").at(-1).params.date_from).toBe("2026-11-01"));
  });

  it("downloads the PDF and Excel report with the current filters", async () => {
    const blob = () => ({ status: 200, data: new Blob(["%PDF-1.4"]), headers: { "content-disposition": 'attachment; filename="attendance-students-20261113.pdf"' } });
    const { calls } = mockApi(base({ "GET /reports/students/": blob }));
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    show("/student/statistics");
    await screen.findByText("50.0%", { selector: ".stat-value" });
    await userEvent.type(screen.getByLabelText("From"), "2026-11-01");
    await userEvent.click(screen.getByRole("button", { name: "Download PDF" }));
    expect(await screen.findByText("Downloaded attendance-students-20261113.pdf")).toBeInTheDocument();
    const dl = calls.filter((c) => c.path === "/reports/students/").at(-1);
    expect(dl.params).toMatchObject({ output: "pdf", date_from: "2026-11-01" });
    expect(click).toHaveBeenCalled();
    expect(URL.createObjectURL).toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Download Excel" }));
    await waitFor(() => expect(calls.filter((c) => c.path === "/reports/students/").at(-1).params.output).toBe("xlsx"));
  });

  it("reports a failed download without losing the page", async () => {
    mockApi(base({ "GET /reports/students/": fail(429, "throttled", "x") }));
    show("/student/statistics");
    await screen.findByText("50.0%", { selector: ".stat-value" });
    await userEvent.click(screen.getByRole("button", { name: "Download PDF" }));
    expect(await screen.findByText(/too many requests/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Download PDF" })).toBeEnabled();
  });
});
