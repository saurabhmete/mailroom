import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { doc } from "../test-fixtures";
import { callsTo, json, mockApi, renderApp, USER } from "../test-utils";

const note = (over: Record<string, unknown> = {}) => ({
  id: "n1",
  deadline_id: "dl1",
  document_id: "d1",
  title: "Payment deadline in 3 days",
  body: "Pay the balance. Due 28.02.2025. From: Wohnungsbau Nordstadt eG.",
  priority: "default",
  created_at: new Date(Date.now() - 2 * 3600_000).toISOString(),
  read_at: null,
  ...over,
});

function setup(items: unknown[], unread = items.filter((i) => !(i as { read_at: unknown }).read_at).length, extra: Parameters<typeof mockApi>[0] = {}) {
  return mockApi({
    "GET /auth/me": () => json(USER),
    "GET /notifications": () => json({ items, unread_count: unread }),
    ...extra,
  });
}

it("lists alerts with their text, age and a link to the letter", async () => {
  setup([note()]);
  renderApp("/alerts");
  expect(await screen.findByText("Payment deadline in 3 days")).toBeInTheDocument();
  expect(screen.getByText(/From: Wohnungsbau Nordstadt eG/)).toBeInTheDocument();
  expect(screen.getByText("2 h ago")).toBeInTheDocument();
  expect(screen.getByText("Open the letter →")).toBeInTheDocument();
});

it("tells unread alerts from read ones for screen readers too", async () => {
  setup([note(), note({ id: "n2", title: "Old one", read_at: new Date().toISOString() })]);
  renderApp("/alerts");
  const unread = await screen.findByRole("button", { name: /Unread: Payment deadline/ });
  expect(unread).toBeInTheDocument();
  expect(screen.getByRole("button", { name: /^Old one/ })).toBeInTheDocument();
});

it("opening an unread alert marks it read and goes to its letter", async () => {
  const fetchMock = setup([note()], 1, {
    "POST /notifications/n1/read": () => json(note({ read_at: new Date().toISOString() })),
    "GET /documents/d1": () => json(doc({ status: "failed", extraction: null })),
  });
  renderApp("/alerts");
  await userEvent.click(await screen.findByRole("button", { name: /Payment deadline in 3 days/ }));
  await waitFor(() => expect(callsTo(fetchMock, "POST /notifications/n1/read")).toHaveLength(1));
  expect(await screen.findByRole("heading", { name: "Letter" })).toBeInTheDocument();
});

it("does not mark an already-read alert again, and stays put when it has no letter", async () => {
  const fetchMock = setup([note({ read_at: new Date().toISOString(), document_id: null })]);
  renderApp("/alerts");
  await userEvent.click(await screen.findByRole("button", { name: /Payment deadline/ }));
  expect(callsTo(fetchMock, "POST /notifications/n1/read")).toHaveLength(0);
  expect(screen.getByRole("heading", { name: "Alerts" })).toBeInTheDocument();
  expect(screen.queryByText("Open the letter →")).not.toBeInTheDocument();
});

it("marks everything read in one go, only offered while something is unread", async () => {
  const fetchMock = setup([note(), note({ id: "n2" })], 2, { "POST /notifications/read-all": () => new Response(null, { status: 204 }) });
  renderApp("/alerts");
  await userEvent.click(await screen.findByRole("button", { name: "Mark all read" }));
  await waitFor(() => expect(callsTo(fetchMock, "POST /notifications/read-all")).toHaveLength(1));
});

it("has no 'mark all' button when there is nothing unread", async () => {
  setup([note({ read_at: new Date().toISOString() })]);
  renderApp("/alerts");
  await screen.findByText("Payment deadline in 3 days");
  expect(screen.queryByRole("button", { name: "Mark all read" })).not.toBeInTheDocument();
});

it("shows a friendly empty state", async () => {
  setup([]);
  renderApp("/alerts");
  expect(await screen.findByText("No alerts.")).toBeInTheDocument();
});

describe("the unread badge in the navigation", () => {
  it("shows how many are unread", async () => {
    setup([], 3);
    renderApp("/due");
    const nav = await screen.findByRole("navigation", { name: "Main" });
    expect(await within(nav).findByLabelText("3 unread")).toHaveTextContent("3");
  });

  it("caps large numbers", async () => {
    setup([], 25);
    renderApp("/due");
    expect(await screen.findByLabelText("25 unread")).toHaveTextContent("9+");
  });

  it("is not shown when everything is read", async () => {
    setup([], 0);
    renderApp("/due");
    await screen.findByRole("navigation", { name: "Main" });
    await waitFor(() => expect(screen.queryByLabelText(/unread/)).not.toBeInTheDocument());
  });
});
