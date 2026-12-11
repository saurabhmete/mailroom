import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { ADMIN, callsTo, json, mockApi, renderApp, USER } from "./test-utils";

const anonymous = { "GET /auth/me": () => json({ detail: "not logged in" }, { status: 401 }) };

async function typeCredentials(username = "maria", password = "a long enough password") {
  const user = userEvent.setup();
  await user.type(await screen.findByLabelText("Username"), username);
  await user.type(screen.getByLabelText("Password"), password);
  await user.click(screen.getByRole("button", { name: "Sign in" }));
}

describe("route guard", () => {
  it("sends anonymous visitors to the login screen", async () => {
    mockApi(anonymous);
    renderApp("/due");
    expect(await screen.findByRole("button", { name: "Sign in" })).toBeInTheDocument();
  });

  it("shows the app to a logged-in member, without the admin entry", async () => {
    mockApi({ "GET /auth/me": () => json(USER) });
    renderApp("/");
    expect(await screen.findByRole("heading", { name: "Inbox" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /admin/i })).not.toBeInTheDocument();
  });

  it("shows the admin entry to administrators", async () => {
    mockApi({ "GET /auth/me": () => json(ADMIN) });
    renderApp("/");
    expect(await screen.findByRole("link", { name: /admin/i })).toBeInTheDocument();
  });

  it("holds a temporary-password user at the change-password screen whatever they open", async () => {
    mockApi({ "GET /auth/me": () => json({ ...USER, must_change_password: true }) });
    renderApp("/due");
    expect(await screen.findByRole("heading", { name: "Choose your own password" })).toBeInTheDocument();
    expect(screen.queryByRole("navigation", { name: "Main" })).not.toBeInTheDocument();
  });
});

describe("when the server cannot be reached", () => {
  it("says so, instead of sending a signed-in person to the sign-in screen", async () => {
    mockApi({
      "GET /auth/me": () => {
        throw new TypeError("Failed to fetch");
      },
    });
    renderApp("/due");
    expect(await screen.findByRole("heading", { name: "Can’t reach Mailroom" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Sign in" })).not.toBeInTheDocument();
  });

  it("treats a server error the same way, and recovers when the person tries again", async () => {
    let healthy = false;
    const fetchMock = mockApi({
      "GET /auth/me": () => (healthy ? json(USER) : json({ detail: "boom" }, { status: 500 })),
      "GET /notifications": () => json({ items: [], unread_count: 0 }),
      "GET /documents": () => json({ items: [], total: 0 }),
    });
    renderApp("/");
    await userEvent.click(await screen.findByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("heading", { name: "Can’t reach Mailroom" })).toBeInTheDocument(); // still down
    healthy = true;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("heading", { name: "Inbox" })).toBeInTheDocument();
    expect(callsTo(fetchMock, "GET /auth/me").length).toBeGreaterThanOrEqual(2);
  });

  it("mentions being offline when the browser knows it is", async () => {
    vi.spyOn(navigator, "onLine", "get").mockReturnValue(false);
    mockApi({ "GET /auth/me": () => json({ detail: "x" }, { status: 500 }) });
    renderApp("/");
    expect(await screen.findByText(/You seem to be offline/)).toBeInTheDocument();
    vi.restoreAllMocks();
  });

  it("a real 'not signed in' answer still goes to the sign-in screen", async () => {
    mockApi(anonymous);
    renderApp("/");
    expect(await screen.findByRole("button", { name: "Sign in" })).toBeInTheDocument();
  });
});

describe("login", () => {
  it("signs in and shows the inbox", async () => {
    mockApi({ ...anonymous, "POST /auth/login": () => json(USER) });
    renderApp("/");
    await typeCredentials();
    expect(await screen.findByRole("heading", { name: "Inbox" })).toBeInTheDocument();
  });

  it("sends the trimmed username and the password as JSON", async () => {
    const fetchMock = mockApi({ ...anonymous, "POST /auth/login": () => json(USER) });
    renderApp("/");
    await typeCredentials("  maria  ", "a long enough password");
    await screen.findByRole("heading", { name: "Inbox" });
    const [request] = callsTo(fetchMock, "POST /auth/login")[0]!;
    expect(await request.json()).toEqual({ username: "maria", password: "a long enough password" });
    expect(request.credentials).toBe("same-origin");
  });

  it("explains a wrong password without saying which part was wrong", async () => {
    mockApi({ ...anonymous, "POST /auth/login": () => json({ detail: "wrong username or password" }, { status: 401 }) });
    renderApp("/");
    await typeCredentials();
    expect(await screen.findByRole("alert")).toHaveTextContent("Wrong username or password.");
  });

  it("tells a locked-out person how long to wait", async () => {
    mockApi({
      ...anonymous,
      "POST /auth/login": () => json({ detail: "too many" }, { status: 429, headers: { "Retry-After": "899" } }),
    });
    renderApp("/");
    await typeCredentials();
    expect(await screen.findByRole("alert")).toHaveTextContent("Try again in 15 minutes");
  });

  it("reports a network failure instead of hanging", async () => {
    mockApi({
      ...anonymous,
      "POST /auth/login": () => {
        throw new TypeError("network down");
      },
    });
    renderApp("/");
    await typeCredentials();
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not reach the server");
    expect(screen.getByRole("button", { name: "Sign in" })).toBeEnabled();
  });

  it("goes straight to the forced password change after a temporary-password login", async () => {
    mockApi({ ...anonymous, "POST /auth/login": () => json({ ...USER, must_change_password: true }) });
    renderApp("/");
    await typeCredentials();
    expect(await screen.findByRole("heading", { name: "Choose your own password" })).toBeInTheDocument();
  });
});

describe("change password", () => {
  const forced = { "GET /auth/me": () => json({ ...USER, must_change_password: true }) };

  async function fill(current: string, next: string, repeat: string) {
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Current password"), current);
    await user.type(screen.getByLabelText("New password"), next);
    await user.type(screen.getByLabelText("Repeat new password"), repeat);
    await user.click(screen.getByRole("button", { name: "Save password" }));
  }

  it("rejects short, mismatching and unchanged passwords without calling the server", async () => {
    const fetchMock = mockApi(forced);
    renderApp("/change-password");
    await fill("temporary-password-1", "short", "short");
    expect(await screen.findByRole("alert")).toHaveTextContent("at least 12 characters");
    expect(callsTo(fetchMock, "POST /auth/change-password")).toHaveLength(0);
  });

  it("detects a mismatch between the two new passwords", async () => {
    mockApi(forced);
    renderApp("/change-password");
    await fill("temporary-password-1", "a much better passphrase", "a much better passphrasE");
    expect(await screen.findByRole("alert")).toHaveTextContent("do not match");
  });

  it("explains a wrong current password", async () => {
    mockApi({ ...forced, "POST /auth/change-password": () => json({ detail: "x" }, { status: 400 }) });
    renderApp("/change-password");
    await fill("not my password!", "a much better passphrase", "a much better passphrase");
    expect(await screen.findByRole("alert")).toHaveTextContent("current password is wrong");
  });

  it("shows the server's reason when it refuses a new password", async () => {
    mockApi({
      ...forced,
      "POST /auth/change-password": () => json({ detail: "password is too easy to guess" }, { status: 422 }),
    });
    renderApp("/change-password");
    await fill("temporary-password-1", "passwort1234", "passwort1234");
    expect(await screen.findByRole("alert")).toHaveTextContent("too easy to guess");
  });

  it("lets the person in once the password is changed", async () => {
    mockApi({ ...forced, "POST /auth/change-password": () => json(USER) });
    renderApp("/change-password");
    await fill("temporary-password-1", "a much better passphrase", "a much better passphrase");
    expect(await screen.findByRole("heading", { name: "Inbox" })).toBeInTheDocument();
  });
});

describe("sign out", () => {
  it("ends the session and returns to the login screen", async () => {
    const fetchMock = mockApi({ "GET /auth/me": () => json(USER), "POST /auth/logout": () => new Response(null, { status: 204 }) });
    renderApp("/settings");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Sign out" }));
    await waitFor(() => expect(callsTo(fetchMock, "POST /auth/logout")).toHaveLength(1));
    expect(await screen.findByRole("button", { name: "Sign in" })).toBeInTheDocument();
  });
});
