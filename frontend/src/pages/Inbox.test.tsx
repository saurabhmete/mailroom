import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { callsTo, json, mockApi, renderApp, USER } from "../test-utils";

const letter = (over: Record<string, unknown> = {}) => ({
  id: "d1",
  status: "needs_review",
  is_synthetic: false,
  doc_type: "utility_statement",
  sender: "Hausverwaltung Müller",
  letter_date: "2025-03-15",
  page_count: 2,
  error: null,
  created_at: new Date(Date.now() - 3 * 3600_000).toISOString(),
  updated_at: new Date().toISOString(),
  ...over,
});

const listOf = (items: unknown[], total = items.length) => json({ items, total });

/** Answers GET /documents according to the query string, like the real endpoint. */
function inboxApi(all: ReturnType<typeof letter>[], total = all.length) {
  return mockApi({
    "GET /auth/me": () => json(USER),
    "GET /documents": (req) => {
      const q = new URL(req.url).searchParams;
      const wanted = q.getAll("status");
      const limit = Number(q.get("limit") ?? 20);
      const offset = Number(q.get("offset") ?? 0);
      const matching = wanted.length ? all.filter((l) => wanted.includes(l.status)) : all;
      return listOf(matching.slice(offset, offset + limit), wanted.length ? matching.length : total);
    },
  });
}

it("lists letters with sender, type, date, pages and status", async () => {
  inboxApi([letter()]);
  renderApp("/");
  const row = (await screen.findByRole("link", { name: /Hausverwaltung Müller/ })).closest("a")!;
  expect(row).toHaveAttribute("href", "/documents/d1");
  expect(within(row).getByText("Needs review")).toBeInTheDocument();
  expect(within(row).getByText(/Utility statement · 15 Mar 2025/)).toBeInTheDocument();
  expect(within(row).getByText(/^2 pages/)).toBeInTheDocument();
  expect(within(row).getByText("3 h ago")).toBeInTheDocument();
  expect(row.querySelector("img")).toHaveAttribute("src", "/documents/d1/pages/1/thumbnail");
});

it("shows a friendly empty state with a way to add the first letter", async () => {
  inboxApi([]);
  renderApp("/");
  expect(await screen.findByText("No letters yet.")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Add your first letter" })).toHaveAttribute("href", "/add");
});

it("filters by status: 'In progress' asks for both waiting and reading letters", async () => {
  const fetchMock = inboxApi([letter(), letter({ id: "d2", status: "processing", sender: null, doc_type: null })]);
  renderApp("/");
  await screen.findByText("Hausverwaltung Müller");
  await userEvent.click(screen.getByRole("tab", { name: "In progress" }));
  expect(await screen.findByText("Reading your letter…")).toBeInTheDocument();
  expect(screen.queryByText("Hausverwaltung Müller")).not.toBeInTheDocument();
  const urls = callsTo(fetchMock, "GET /documents").map(([r]) => new URL(r.url).searchParams.getAll("status"));
  expect(urls).toContainEqual(["uploaded", "processing"]);
});

it("says so when a filter has no matches", async () => {
  inboxApi([letter()]);
  renderApp("/");
  await screen.findByText("Hausverwaltung Müller");
  await userEvent.click(screen.getByRole("tab", { name: "Failed" }));
  expect(await screen.findByText("No letters match this filter.")).toBeInTheDocument();
});

it("badges the 'Needs review' tab with how many are waiting", async () => {
  inboxApi([letter(), letter({ id: "d2" }), letter({ id: "d3" })]);
  renderApp("/");
  const tab = await screen.findByRole("tab", { name: /Needs review/ });
  expect(await within(tab).findByText("3")).toBeInTheDocument();
});

it("shows why a letter failed, right in the list", async () => {
  inboxApi([letter({ status: "failed", sender: null, error: "provider 'gemini' is not cleared for real letters" })]);
  renderApp("/");
  expect(await screen.findByText(/only accepts test letters/)).toBeInTheDocument();
  expect(within(screen.getByRole("list")).getByText("Failed")).toBeInTheDocument(); // the pill; "Failed" is also a tab
});

it("marks test data", async () => {
  inboxApi([letter({ is_synthetic: true })]);
  renderApp("/");
  expect(await screen.findByText(/test data/)).toBeInTheDocument();
});

it("loads further pages on demand", async () => {
  const many = Array.from({ length: 25 }, (_, i) => letter({ id: `d${i}`, sender: `Sender ${i}` }));
  const fetchMock = inboxApi(many);
  renderApp("/");
  await screen.findByText("Sender 0");
  expect(screen.queryByText("Sender 24")).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Load more" }));
  expect(await screen.findByText("Sender 24")).toBeInTheDocument();
  const offsets = callsTo(fetchMock, "GET /documents").map(([r]) => new URL(r.url).searchParams.get("offset"));
  expect(offsets).toContain("20");
  expect(screen.queryByRole("button", { name: "Load more" })).not.toBeInTheDocument();
});

it("offers a retry when the list cannot be loaded", async () => {
  mockApi({ "GET /auth/me": () => json(USER), "GET /documents": () => json({ detail: "boom" }, { status: 500 }) });
  renderApp("/");
  expect(await screen.findByRole("alert")).toHaveTextContent("Could not load your letters");
  expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
});

it("flags a letter that has been waiting far too long", async () => {
  const old = new Date(Date.now() - 3 * 3600_000).toISOString();
  inboxApi([letter({ status: "processing", sender: null, updated_at: old }), letter({ id: "d2", status: "processing", sender: null })]);
  renderApp("/");
  expect(await screen.findAllByText("Reading your letter…")).toHaveLength(2);
  expect(screen.getAllByText(/Taking much longer than usual/)).toHaveLength(1); // only the old one
});
