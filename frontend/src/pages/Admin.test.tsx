import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { callsTo, json, mockApi, renderApp, USER, ADMIN } from "../test-utils";

const person = (over: Record<string, unknown> = {}) => ({
  id: "p1",
  username: "anna",
  display_name: "Anna B.",
  role: "user",
  is_active: true,
  must_change_password: false,
  created_at: "2025-01-01T10:00:00Z",
  last_login_at: new Date(Date.now() - 2 * 3600_000).toISOString(),
  document_count: 3,
  ...over,
});
const ME = person({ id: ADMIN.id, username: "boss", display_name: "Boss", role: "admin", document_count: 1 });

function setup(users: unknown[], extra: Parameters<typeof mockApi>[0] = {}) {
  return mockApi({
    "GET /auth/me": () => json(ADMIN),
    "GET /notifications": () => json({ items: [], unread_count: 0 }),
    "GET /admin/users": () => json(users),
    ...extra,
  });
}
// the sidebar may show the same name, so wait until a match that sits inside a person's list item exists
const row = (name: RegExp) =>
  waitFor(() => {
    const li = screen.queryAllByText(name).map((e) => e.closest("li")).find(Boolean);
    if (!li) throw new Error(`no row for ${name}`);
    return li;
  });

describe("access", () => {
  it("sends ordinary members back to the inbox", async () => {
    mockApi({
      "GET /auth/me": () => json(USER),
      "GET /notifications": () => json({ items: [], unread_count: 0 }),
      "GET /documents": () => json({ items: [], total: 0 }),
    });
    renderApp("/admin");
    expect(await screen.findByRole("heading", { name: "Inbox" })).toBeInTheDocument();
  });
});

describe("people", () => {
  it("lists everyone with role, letters and when they last signed in", async () => {
    setup([ME, person(), person({ id: "p2", username: "tom", display_name: "Tom", is_active: false, must_change_password: true, last_login_at: null, document_count: 1 })]);
    renderApp("/admin");
    const anna = await row(/Anna B\./);
    expect(within(anna).getByText(/@anna · 3 letters · signed in 2 h ago/)).toBeInTheDocument();
    expect(within(anna).getByText("Member")).toBeInTheDocument();
    const tom = await row(/^Tom/);
    expect(within(tom).getByText("Inactive")).toBeInTheDocument();
    expect(within(tom).getByText("Temporary password")).toBeInTheDocument();
    expect(within(tom).getByText(/1 letter · never signed in/)).toBeInTheDocument();
  });

  it("cannot be used to lock yourself out", async () => {
    setup([ME, person()]);
    renderApp("/admin");
    const mine = await row(/Boss/);
    expect(within(mine).getByText("(you)")).toBeInTheDocument();
    for (const name of ["Make member", "Deactivate", "Delete"]) expect(within(mine).getByRole("button", { name })).toBeDisabled();
    expect(within(mine).getByRole("button", { name: "Reset password" })).toBeEnabled();
  });

  it("creates a person and shows the generated temporary password once", async () => {
    let created = false;
    const fetchMock = setup([ME], {
      "GET /admin/users": () => json(created ? [ME, person({ username: "maria", display_name: "Maria" })] : [ME]),
      "POST /admin/users": () => ((created = true), json({ ...person({ username: "maria", display_name: "Maria" }), temporary_password: "Xy7-generated-secret" }, { status: 201 })),
    });
    renderApp("/admin");
    await userEvent.click(await screen.findByRole("button", { name: "Add a person" }));
    await userEvent.type(screen.getByLabelText("Username"), "maria");
    await userEvent.type(screen.getByLabelText("Display name"), "Maria");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByTestId("temporary-password")).toHaveTextContent("Xy7-generated-secret");
    const body = await callsTo(fetchMock, "POST /admin/users")[0]![0].clone().json();
    expect(body).toEqual({ username: "maria", display_name: "Maria", role: "user", password: null });
    expect(await screen.findByText(/Maria/, { selector: "p.truncate, p.truncate *" })).toBeInTheDocument(); // the new person appears in the list
    await userEvent.click(screen.getByRole("button", { name: "I have passed it on" }));
    expect(screen.queryByTestId("temporary-password")).not.toBeInTheDocument(); // gone for good
  });

  it("copies the temporary password to the clipboard", async () => {
    const user = userEvent.setup();
    setup([ME], { "POST /admin/users": () => json({ ...person(), temporary_password: "copy-me-please-1" }, { status: 201 }) });
    renderApp("/admin");
    await user.click(await screen.findByRole("button", { name: "Add a person" }));
    await user.type(screen.getByLabelText("Username"), "anna");
    await user.click(screen.getByRole("button", { name: "Create account" }));
    await user.click(await screen.findByRole("button", { name: "Copy" }));
    expect(await navigator.clipboard.readText()).toBe("copy-me-please-1");
    expect(screen.getByRole("button", { name: "Copied" })).toBeInTheDocument();
  });

  it("does not show a password back when the administrator chose it themselves", async () => {
    const fetchMock = setup([ME], { "POST /admin/users": () => json({ ...person(), temporary_password: null }, { status: 201 }) });
    renderApp("/admin");
    await userEvent.click(await screen.findByRole("button", { name: "Add a person" }));
    await userEvent.type(screen.getByLabelText("Username"), "anna");
    await userEvent.type(screen.getByLabelText("Initial password"), "chosen by me 123");
    await userEvent.selectOptions(screen.getByLabelText("Role"), "admin");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    await waitFor(() => expect(callsTo(fetchMock, "POST /admin/users")).toHaveLength(1));
    expect((await callsTo(fetchMock, "POST /admin/users")[0]![0].clone().json())).toMatchObject({ role: "admin", password: "chosen by me 123" });
    expect(screen.queryByTestId("temporary-password")).not.toBeInTheDocument();
  });

  it("explains why an account could not be created", async () => {
    setup([ME], { "POST /admin/users": () => json({ detail: "username is already taken" }, { status: 409 }) });
    renderApp("/admin");
    await userEvent.click(await screen.findByRole("button", { name: "Add a person" }));
    await userEvent.type(screen.getByLabelText("Username"), "boss");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("username is already taken");
  });

  it("changes a role and deactivates or reactivates an account", async () => {
    const fetchMock = setup([ME, person(), person({ id: "p2", username: "tom", display_name: "Tom", is_active: false })], {
      "PATCH /admin/users/p1": () => json(person({ role: "admin" })),
      "PATCH /admin/users/p2": () => json(person({ id: "p2" })),
    });
    renderApp("/admin");
    await userEvent.click(within(await row(/Anna B\./)).getByRole("button", { name: "Make administrator" }));
    await waitFor(() => expect(callsTo(fetchMock, "PATCH /admin/users/p1")).toHaveLength(1));
    expect(await callsTo(fetchMock, "PATCH /admin/users/p1")[0]![0].clone().json()).toEqual({ role: "admin" });
    await userEvent.click(within(await row(/^Tom/)).getByRole("button", { name: "Reactivate" }));
    await waitFor(() => expect(callsTo(fetchMock, "PATCH /admin/users/p2")).toHaveLength(1));
    expect(await callsTo(fetchMock, "PATCH /admin/users/p2")[0]![0].clone().json()).toEqual({ is_active: true });
  });

  it("shows the server's reason when a change is refused", async () => {
    setup([ME, person()], { "PATCH /admin/users/p1": () => json({ detail: "this is the last active administrator" }, { status: 409 }) });
    renderApp("/admin");
    await userEvent.click(within(await row(/Anna B\./)).getByRole("button", { name: "Deactivate" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("last active administrator");
  });

  it("resets a password and shows the new temporary one", async () => {
    const fetchMock = setup([ME, person()], { "POST /admin/users/p1/reset-password": () => json({ temporary_password: "fresh-temp-pass-9" }) });
    renderApp("/admin");
    await userEvent.click(within(await row(/Anna B\./)).getByRole("button", { name: "Reset password" }));
    expect(await screen.findByTestId("temporary-password")).toHaveTextContent("fresh-temp-pass-9");
    expect(screen.getByText(/Temporary password for Anna B\./)).toBeInTheDocument();
    expect(callsTo(fetchMock, "POST /admin/users/p1/reset-password")).toHaveLength(1);
  });

  it("makes deleting an account deliberate: it names the consequences and needs the username typed", async () => {
    const fetchMock = setup([ME, person()], { "DELETE /admin/users/p1": () => new Response(null, { status: 204 }) });
    renderApp("/admin");
    const anna = await row(/Anna B\./);
    await userEvent.click(within(anna).getByRole("button", { name: "Delete" }));
    expect(within(anna).getByText(/all 3 of their letters/)).toBeInTheDocument();
    const confirm = within(anna).getByRole("button", { name: "Delete everything" });
    expect(confirm).toBeDisabled();
    await userEvent.type(within(anna).getByLabelText("Username to confirm"), "ann");
    expect(confirm).toBeDisabled();
    await userEvent.type(within(anna).getByLabelText("Username to confirm"), "a");
    expect(confirm).toBeEnabled();
    await userEvent.click(confirm);
    await waitFor(() => expect(callsTo(fetchMock, "DELETE /admin/users/p1")).toHaveLength(1));
    expect(new URL(callsTo(fetchMock, "DELETE /admin/users/p1")[0]![0].url).searchParams.get("confirm")).toBe("anna");
  });

  it("lets the administrator back out of a delete", async () => {
    const fetchMock = setup([ME, person()]);
    renderApp("/admin");
    const anna = await row(/Anna B\./);
    await userEvent.click(within(anna).getByRole("button", { name: "Delete" }));
    await userEvent.click(within(anna).getByRole("button", { name: "Cancel" }));
    expect(within(anna).getByRole("button", { name: "Delete" })).toBeInTheDocument();
    expect(callsTo(fetchMock, "DELETE /admin/users/p1")).toHaveLength(0);
  });
});

describe("activity and system", () => {
  it("lists sign-ins and account changes in plain words", async () => {
    setup([ME], {
      "GET /admin/audit": () =>
        json([
          { id: "a1", at: new Date().toISOString(), actor_user_id: null, action: "login_failed", target: "anna", detail: "ip=10.0.0.1" },
          { id: "a2", at: new Date(Date.now() - 3600_000).toISOString(), actor_user_id: "x", action: "user_created", target: "maria", detail: "role=user" },
        ]),
    });
    renderApp("/admin");
    await userEvent.click(await screen.findByRole("tab", { name: "Activity" }));
    expect(await screen.findByText("Failed sign-in")).toBeInTheDocument();
    expect(screen.getByText("Account created")).toBeInTheDocument();
    expect(screen.getByText(/@anna ip=10\.0\.0\.1/)).toBeInTheDocument();
  });

  it("warns loudly when reminders are due but not being delivered", async () => {
    setup([ME], { "GET /admin/status": () => json({ reminders_overdue: 2, oldest_overdue_since: new Date(Date.now() - 5 * 3600_000).toISOString() }) });
    renderApp("/admin");
    await userEvent.click(await screen.findByRole("tab", { name: "System" }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("2 reminders are due but not delivered");
    expect(alert).toHaveTextContent("5 h ago");
    expect(alert).toHaveTextContent("worker may have stopped");
  });

  it("says plainly when all is well", async () => {
    setup([ME], { "GET /admin/status": () => json({ reminders_overdue: 0, oldest_overdue_since: null }) });
    renderApp("/admin");
    await userEvent.click(await screen.findByRole("tab", { name: "System" }));
    expect(await screen.findByText("Reminders are on schedule.")).toBeInTheDocument();
  });
});
