import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { callsTo, json, mockApi, renderApp, USER } from "../test-utils";

const META = { max_pages: 10, max_upload_bytes: 1, provider_allows_real_letters: false };

function setup(extra: Parameters<typeof mockApi>[0] = {}) {
  return mockApi({ "GET /auth/me": () => json(USER), "GET /meta": () => json(META), ...extra });
}

it("shows who you are and how the server is set up", async () => {
  setup();
  renderApp("/settings");
  expect(await screen.findByLabelText("Display name")).toHaveValue("Maria K.");
  expect(screen.getByText("@maria")).toBeInTheDocument();
  expect(await screen.findByText(/Only test letters are accepted right now/)).toBeInTheDocument();
});

it("describes a server that accepts real letters", async () => {
  mockApi({ "GET /auth/me": () => json(USER), "GET /meta": () => json({ ...META, provider_allows_real_letters: true }) });
  renderApp("/settings");
  expect(await screen.findByText(/Real letters are accepted/)).toBeInTheDocument();
});

it("saves a new display name, trimmed, and only once it has actually changed", async () => {
  const fetchMock = setup({ "PATCH /auth/me": () => json({ ...USER, display_name: "Maria Kowalski" }) });
  renderApp("/settings");
  const save = await screen.findByRole("button", { name: "Save name" });
  expect(save).toBeDisabled();
  const field = screen.getByLabelText("Display name");
  await userEvent.clear(field);
  await userEvent.type(field, "  Maria Kowalski ");
  await userEvent.click(save);
  await waitFor(() => expect(callsTo(fetchMock, "PATCH /auth/me")).toHaveLength(1));
  expect(await callsTo(fetchMock, "PATCH /auth/me")[0]![0].clone().json()).toEqual({ display_name: "Maria Kowalski" });
  await waitFor(() => expect(screen.getByRole("button", { name: "Save name" })).toBeDisabled());
  expect(screen.getByLabelText("Display name")).toHaveValue("Maria Kowalski");
});

it("shows the server's reason when the name is refused", async () => {
  setup({ "PATCH /auth/me": () => json({ detail: "the name cannot be empty" }, { status: 422 }) });
  renderApp("/settings");
  const field = await screen.findByLabelText("Display name");
  await userEvent.type(field, " x");
  await userEvent.click(screen.getByRole("button", { name: "Save name" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("the name cannot be empty");
});

it("asks before signing out everywhere, then ends all sessions and returns to sign-in", async () => {
  const fetchMock = setup({ "POST /auth/logout-all": () => new Response(null, { status: 204 }) });
  renderApp("/settings");
  await userEvent.click(await screen.findByRole("button", { name: "Sign out on all devices" }));
  expect(callsTo(fetchMock, "POST /auth/logout-all")).toHaveLength(0); // nothing yet
  expect(screen.getByText(/ends every sign-in of your account/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Sign out everywhere" }));
  expect(await screen.findByRole("button", { name: "Sign in" })).toBeInTheDocument();
  expect(callsTo(fetchMock, "POST /auth/logout-all")).toHaveLength(1);
});

it("can back out of signing out everywhere", async () => {
  const fetchMock = setup();
  renderApp("/settings");
  await userEvent.click(await screen.findByRole("button", { name: "Sign out on all devices" }));
  await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
  expect(screen.getByRole("button", { name: "Sign out on all devices" })).toBeInTheDocument();
  expect(callsTo(fetchMock, "POST /auth/logout-all")).toHaveLength(0);
});

it("saves the language summaries are translated into", async () => {
  const fetchMock = mockApi({
    "GET /auth/me": () => json(USER),
    "GET /notifications": () => json({ items: [], unread_count: 0 }),
    "GET /meta": () => json({ max_pages: 10, max_upload_bytes: 1000, provider_allows_real_letters: false }),
    "PATCH /auth/me": () => json({ ...USER, language: "hi" }),
  });
  renderApp("/settings");
  await userEvent.selectOptions(await screen.findByLabelText("Translate letter summaries into"), "hi");
  await waitFor(() => expect(callsTo(fetchMock, "PATCH /auth/me")).toHaveLength(1));
  expect(await callsTo(fetchMock, "PATCH /auth/me")[0]![0].clone().json()).toEqual({ language: "hi" });
  expect(await screen.findByLabelText("Translate letter summaries into")).toHaveValue("hi");
});
