import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { deadlineRow, doc, extraction } from "../test-fixtures";
import { callsTo, json, mockApi, renderApp, USER } from "../test-utils";

const base = { "GET /auth/me": () => json(USER) };

it("a letter that needs review opens the review form, not a read-only summary", async () => {
  mockApi({ ...base, "GET /documents/d1": () => json(doc()), "POST /documents/d1/deadline-preview": () => json({ deadlines: [], dropped: [] }) });
  renderApp("/documents/d1");
  expect(await screen.findByRole("heading", { name: "Wohnungsbau Nordstadt eG" })).toBeInTheDocument();
  expect(await screen.findByText(/Check each value against the letter/)).toBeInTheDocument();
  expect(screen.getByLabelText("Sender")).toHaveValue("Wohnungsbau Nordstadt eG");
});

it("shows the pages of a letter that failed, as links to the full photos", async () => {
  mockApi({ ...base, "GET /documents/d1": () => json(doc({ status: "failed", extraction: null, error: "boom" })) });
  renderApp("/documents/d1");
  const page = await screen.findByAltText("Page 2");
  expect(page).toHaveAttribute("src", "/documents/d1/pages/2/thumbnail?size=m");
  expect(page.closest("a")).toHaveAttribute("href", "/documents/d1/pages/2");
});

it("prefers the human-approved version over the model's", async () => {
  const reviewed = { ...extraction, sender: { value: "Corrected GmbH" } };
  mockApi({ ...base, "GET /documents/d1": () => json(doc({ reviewed })), "POST /documents/d1/deadline-preview": () => json({ deadlines: [], dropped: [] }) });
  renderApp("/documents/d1");
  expect(await screen.findByRole("heading", { name: "Corrected GmbH" })).toBeInTheDocument();
  expect(screen.getByLabelText("Sender")).toHaveValue("Corrected GmbH");
});

it("keeps asking while the letter is being read, then shows the result", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  try {
    let calls = 0;
    mockApi({
      ...base,
      "GET /documents/d1": () => json(++calls === 1 ? doc({ status: "processing", extraction: null, updated_at: new Date().toISOString() }) : doc()),
    });
    renderApp("/documents/d1");
    expect(await screen.findByText(/Mailroom is reading your letter/)).toBeInTheDocument();
    await act(() => vi.advanceTimersByTimeAsync(3200));
    expect(await screen.findByRole("heading", { name: "Wohnungsbau Nordstadt eG" })).toBeInTheDocument();
    expect(screen.queryByText(/Mailroom is reading your letter/)).not.toBeInTheDocument();
    const before = calls;
    await act(() => vi.advanceTimersByTimeAsync(10_000));
    expect(calls).toBe(before); // polling stops once there is a result
  } finally {
    vi.useRealTimers();
  }
});

it("explains a failure and lets the person try again", async () => {
  const fetchMock = mockApi({
    ...base,
    "GET /documents/d1": () => json(doc({ status: "failed", extraction: null, error: "provider 'gemini' is not cleared for real letters" })),
    "POST /documents/d1/retry": () => json(doc({ status: "failed" }), { status: 202 }),
  });
  renderApp("/documents/d1");
  expect(await screen.findByText(/could not be read/)).toBeInTheDocument();
  expect(screen.getByText(/only accepts test letters/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));
  await waitFor(() => expect(callsTo(fetchMock, "POST /documents/d1/retry")).toHaveLength(1));
});

it("lists deadlines with readable dates", async () => {
  mockApi({
    ...base,
    "GET /documents/d1": () =>
      json(doc({ status: "confirmed", deadlines: [deadlineRow()] })),
  });
  renderApp("/documents/d1");
  expect(await screen.findByText("Pay the balance.")).toBeInTheDocument();
  expect(screen.getByText("28 Feb 2025")).toBeInTheDocument();
});

it("asks before deleting, and goes back to the inbox afterwards", async () => {
  const fetchMock = mockApi({
    ...base,
    "GET /documents/d1": () => json(doc()),
    "DELETE /documents/d1": () => new Response(null, { status: 204 }),
    "GET /documents": () => json({ items: [], total: 0 }),
  });
  renderApp("/documents/d1");
  await userEvent.click(await screen.findByRole("button", { name: "Delete this letter" }));
  expect(callsTo(fetchMock, "DELETE /documents/d1")).toHaveLength(0); // nothing happens on the first click
  expect(screen.getByText(/This cannot be undone/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Delete for good" }));
  expect(await screen.findByRole("heading", { name: "Inbox" })).toBeInTheDocument();
  expect(callsTo(fetchMock, "DELETE /documents/d1")).toHaveLength(1);
});

it("lets the person back out of a delete", async () => {
  const fetchMock = mockApi({ ...base, "GET /documents/d1": () => json(doc()) });
  renderApp("/documents/d1");
  await userEvent.click(await screen.findByRole("button", { name: "Delete this letter" }));
  await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
  expect(screen.getByRole("button", { name: "Delete this letter" })).toBeInTheDocument();
  expect(callsTo(fetchMock, "DELETE /documents/d1")).toHaveLength(0);
});

it("says so for a letter that does not exist (or belongs to someone else)", async () => {
  mockApi({ ...base, "GET /documents/nope": () => json({ detail: "document not found" }, { status: 404 }) });
  renderApp("/documents/nope");
  expect(await screen.findByText("Letter not found.")).toBeInTheDocument();
});

it("does not spin forever on a letter that has been stuck for hours", async () => {
  const old = new Date(Date.now() - 3 * 3600_000).toISOString();
  mockApi({ ...base, "GET /documents/d1": () => json(doc({ status: "processing", extraction: null, updated_at: old })) });
  renderApp("/documents/d1");
  expect(await screen.findByText(/waiting much longer than usual/)).toBeInTheDocument();
  expect(screen.queryByText(/Mailroom is reading your letter/)).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Delete this letter" })).toBeInTheDocument();
});
