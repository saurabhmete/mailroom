import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { doc, extraction } from "../test-fixtures";
import { callsTo, json, mockApi, renderApp, USER } from "../test-utils";

const confirmed = (translations: Record<string, string> = {}) =>
  doc({ status: "confirmed", reviewed: extraction, summary_translations: translations });

function setup(language: string, letter: () => unknown = () => confirmed()) {
  return mockApi({
    "GET /auth/me": () => json({ ...USER, language }),
    "GET /notifications": () => json({ items: [], unread_count: 0 }),
    "GET /documents/d1": () => json(letter()),
    "POST /documents/d1/summary-translation": () => json(confirmed(), { status: 202 }),
  });
}

it("shows nothing extra for English readers", async () => {
  setup("en");
  renderApp("/documents/d1");
  await screen.findByText(extraction.summary_en);
  expect(screen.queryByRole("button", { name: /Translate the summary/ })).not.toBeInTheDocument();
});

it("shows a stored translation under the English summary", async () => {
  setup("hi", () => confirmed({ hi: "एक पत्र।" }));
  renderApp("/documents/d1");
  expect(await screen.findByText("एक पत्र।")).toHaveAttribute("lang", "hi");
  expect(screen.getByText("Summary in Hindi")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Translate the summary/ })).not.toBeInTheDocument();
});

it("asks for the translation in the reader's language, then waits and shows it when it arrives", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  try {
    let arrived = false;
    const fetchMock = setup("mr", () => confirmed(arrived ? { mr: "एक पत्र." } : {}));
    renderApp("/documents/d1");
    await userEvent.click(await screen.findByRole("button", { name: "Translate the summary into Marathi" }));
    await waitFor(() => expect(callsTo(fetchMock, "POST /documents/d1/summary-translation")).toHaveLength(1));
    expect(await callsTo(fetchMock, "POST /documents/d1/summary-translation")[0]![0].clone().json()).toEqual({ language: "mr" });
    expect(await screen.findByRole("status")).toHaveTextContent("Translating the summary into Marathi");
    arrived = true;
    await act(() => vi.advanceTimersByTimeAsync(3200)); // the worker finished; the next look at the letter finds it
    expect(await screen.findByText("एक पत्र.")).toBeInTheDocument();
  } finally {
    vi.useRealTimers();
  }
});

it("says so when the server refuses", async () => {
  mockApi({
    "GET /auth/me": () => json({ ...USER, language: "de" }),
    "GET /notifications": () => json({ items: [], unread_count: 0 }),
    "GET /documents/d1": () => json(confirmed()),
    "POST /documents/d1/summary-translation": () => json({ detail: "this server is not set up to send real letters to a provider, so it cannot translate" }, { status: 409 }),
  });
  renderApp("/documents/d1");
  await userEvent.click(await screen.findByRole("button", { name: "Translate the summary into German" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("not set up to send real letters");
});
