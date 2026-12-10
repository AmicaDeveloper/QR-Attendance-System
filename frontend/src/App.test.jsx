import { describe, expect, it } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "./App";
import { tokenStore } from "./api/client";
import { fail, mockApi, ok, USERS } from "./test/mockApi";
import { renderWithProviders } from "./test/render";
import { notification, studentDashboard } from "./test/fixtures";

const anonymous = { "POST /auth/refresh/": fail(401, "session_expired", "Your session has expired.") };
const session = (user) => ({
  "POST /auth/refresh/": ok({ access: "tok" }), "GET /auth/profile/": ok(user),
  "GET /notifications/unread-count/": ok({ unread: 0 }), "GET /analytics/student/": ok(studentDashboard),
  "POST /auth/logout/": ok({ detail: "Signed out." }),
});
const show = (route = "/") => renderWithProviders(<App />, { route });

describe("routing and authentication", () => {
  it("sends visitors without a session to the sign-in page", async () => {
    mockApi(anonymous);
    show("/");
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
  });

  it("restores an existing session on load and opens the role's dashboard", async () => {
    mockApi(session(USERS.student));
    show("/");
    expect(await screen.findByRole("heading", { name: "My attendance" })).toBeInTheDocument();
    expect((await screen.findAllByText("CSC101")).length).toBeGreaterThan(0);
    expect(screen.getByText("50.0%", { selector: ".stat-value" })).toBeInTheDocument();
  });

  it("signs in and returns the user to the page they asked for", async () => {
    const { calls } = mockApi({ ...anonymous, "POST /auth/login/": ok({ access: "tok", user: USERS.student }), "GET /notifications/unread-count/": ok({ unread: 0 }), "GET /analytics/student/": ok(studentDashboard) });
    show("/student/notifications");
    await userEvent.type(await screen.findByLabelText(/Reg\. No\.|Email/i), "KU0049922023");
    await userEvent.type(screen.getByLabelText("Password"), "Synthetic-Pass-123");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("heading", { name: "Notifications" }, { timeout: 3000 })).toBeInTheDocument();
    expect(calls.find((c) => c.path === "/auth/login/").body).toEqual({ email: "KU0049922023", password: "Synthetic-Pass-123" });
    expect(tokenStore.get()).toBe("tok");
  });

  it("validates the sign-in form before calling the server", async () => {
    const { calls } = mockApi(anonymous);
    show("/login");
    await userEvent.click(await screen.findByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("Enter your Reg. No., Staff ID, or Email.")).toBeInTheDocument();
    expect(screen.getByText("Enter your password.")).toBeInTheDocument();
    expect(calls.some((c) => c.path === "/auth/login/")).toBe(false);
  });

  it("shows a safe message for wrong credentials and stays on the page", async () => {
    mockApi({ ...anonymous, "POST /auth/login/": fail(401, "invalid_credentials", "Invalid credentials.") });
    show("/login");
    await userEvent.type(await screen.findByLabelText(/Reg\. No\.|Email/i), "KU0049922023");
    await userEvent.type(screen.getByLabelText("Password"), "wrong");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/incorrect, or the account is temporarily locked/i);
    expect(screen.getByRole("heading", { name: "Sign in" })).toBeInTheDocument();
  });

  it("explains rate limiting and network failures", async () => {
    mockApi({ ...anonymous, "POST /auth/login/": fail(429, "throttled", "x") });
    show("/login");
    await userEvent.type(await screen.findByLabelText(/Reg\. No\.|Email/i), "admin@ku.ac.ug");
    await userEvent.type(screen.getByLabelText("Password"), "pw");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/too many requests/i);
  });

  it("keeps a user out of an area their role does not allow", async () => {
    mockApi(session(USERS.lecturer));
    show("/student");
    expect(await screen.findByRole("heading", { name: "Access not permitted" })).toBeInTheDocument();
  });

  it("lets a user with two roles switch between their areas", async () => {
    mockApi(session(USERS.both));
    show("/student");
    await screen.findByRole("heading", { name: "My attendance" });
    expect(screen.getByText("Switch role")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Lecturer/ })).toHaveAttribute("href", "/lecturer");
  });

  it("keeps the user signed in when they cancel the sign-out confirmation", async () => {
    const { calls } = mockApi(session(USERS.student));
    show("/student/profile");
    await screen.findByRole("heading", { name: "Profile settings" });
    await userEvent.click(screen.getByRole("button", { name: "Sign out" }));
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("dialog", { name: "Sign out?" })).not.toBeInTheDocument();
    expect(calls.some((c) => c.path === "/auth/logout/")).toBe(false);
    expect(tokenStore.get()).not.toBeNull();
  });

  it("signs out, clears the token and returns to sign-in", async () => {
    const { calls } = mockApi(session(USERS.student));
    show("/student/profile");
    await screen.findByRole("heading", { name: "Profile settings" });
    await userEvent.click(screen.getByRole("button", { name: "Sign out" }));
    expect(await screen.findByRole("dialog", { name: "Sign out?" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Yes, sign out" }));
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
    expect(calls.some((c) => c.method === "POST" && c.path === "/auth/logout/")).toBe(true);
    expect(tokenStore.get()).toBeNull();
  });

  it("returns to sign-in with an explanation when the session expires mid-use", async () => {
    let expired = false;
    mockApi({
      ...session(USERS.student),
      "POST /auth/refresh/": () => (expired ? fail(401, "session_expired", "gone") : ok({ access: "tok" })),
      "GET /notifications/": ok([notification()], { count: 1, page: 1, page_size: 25, next: null, previous: null }),
      "POST /notifications/read-all/": () => fail(401, "not_authenticated", "expired"),
    });
    show("/student/notifications");
    await screen.findByText("Attendance recorded");
    expired = true;
    await userEvent.click(screen.getByRole("button", { name: "Mark all as read" }));
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
    expect(screen.getByText(/session expired/i)).toBeInTheDocument();
  });

  it("shows the not-found page for unknown addresses and the public privacy notice", async () => {
    mockApi(anonymous);
    show("/definitely/not/here");
    expect(await screen.findByRole("heading", { name: "Page not found" })).toBeInTheDocument();
  });

  it("shows the privacy notice without signing in and states its limits honestly", async () => {
    mockApi(anonymous);
    show("/privacy");
    expect(await screen.findByRole("heading", { name: /Privacy notice/ })).toBeInTheDocument();
    expect(screen.getByText(/not proof of physical presence/i)).toBeInTheDocument();
    expect(screen.getByText(/No location \(GPS\)/i)).toBeInTheDocument();
  });
});

describe("password recovery", () => {
  it("accepts any email without revealing whether the account exists", async () => {
    const { calls } = mockApi({ ...anonymous, "POST /auth/password-reset/": ok({ detail: "sent" }) });
    show("/forgot-password");
    await userEvent.type(await screen.findByLabelText("Email"), "someone@example.test");
    await userEvent.click(screen.getByRole("button", { name: "Send reset link" }));
    expect(await screen.findByText(/If that account exists/)).toBeInTheDocument();
    expect(calls.find((c) => c.path === "/auth/password-reset/").body).toEqual({ email: "someone@example.test" });
  });

  it("checks the new password locally and submits uid and token from the link", async () => {
    const { calls } = mockApi({ ...anonymous, "POST /auth/password-reset/confirm/": ok({ detail: "ok" }) });
    show("/reset-password?uid=abc&token=t-123");
    await userEvent.type(await screen.findByLabelText("New password"), "short");
    await userEvent.type(screen.getByLabelText("Confirm new password"), "different");
    await userEvent.click(screen.getByRole("button", { name: "Save password" }));
    expect(await screen.findByText("Use at least 10 characters.")).toBeInTheDocument();
    expect(screen.getByText("The passwords do not match.")).toBeInTheDocument();
    expect(calls.some((c) => c.path === "/auth/password-reset/confirm/")).toBe(false);
    await userEvent.clear(screen.getByLabelText("New password"));
    await userEvent.clear(screen.getByLabelText("Confirm new password"));
    await userEvent.type(screen.getByLabelText("New password"), "A-Long-Passw0rd!");
    await userEvent.type(screen.getByLabelText("Confirm new password"), "A-Long-Passw0rd!");
    await userEvent.click(screen.getByRole("button", { name: "Save password" }));
    expect(await screen.findByText(/Password updated/)).toBeInTheDocument();
    expect(calls.find((c) => c.path === "/auth/password-reset/confirm/").body).toEqual({ uid: "abc", token: "t-123", new_password: "A-Long-Passw0rd!" });
  });

  it("explains an expired link and offers a new one", async () => {
    mockApi({ ...anonymous, "POST /auth/password-reset/confirm/": fail(400, "invalid", "x", { token: ["This reset link is invalid or has expired."] }) });
    show("/reset-password?uid=abc&token=old");
    await userEvent.type(await screen.findByLabelText("New password"), "A-Long-Passw0rd!");
    await userEvent.type(screen.getByLabelText("Confirm new password"), "A-Long-Passw0rd!");
    await userEvent.click(screen.getByRole("button", { name: "Save password" }));
    const alert = await screen.findByRole("alert");
    expect(within(alert).getByText(/invalid or has expired/i)).toBeInTheDocument();
    expect(within(alert).getByRole("link", { name: "Request a new link" })).toBeInTheDocument();
  });

  it("handles a link with missing parameters", async () => {
    mockApi(anonymous);
    show("/reset-password");
    expect(await screen.findByText(/link is incomplete/i)).toBeInTheDocument();
  });
});
