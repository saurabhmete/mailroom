import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { json, mockApi, renderApp, USER } from "../test-utils";

const point = (period: string, category: string, amount: number, records = 1) => ({ period, category, amount, records });
const record = (over: Record<string, unknown> = {}) => ({
  id: "r1", document_id: "d9", category: "heating", label: "Heizung (Verbrauch 9.870 kWh)", amount: 812.4, currency: "EUR",
  period_start: "2024-01-01", period_end: "2024-12-31", effective_date: "2024-12-31", quote: null, page: null,
  sender: "Hausverwaltung Müller GmbH", ...over,
});

const usagePoint = (period: string, category: string, unit: string, quantity: number) => ({ period, category, unit, quantity, records: 1 });
const usageRecord = (over: Record<string, unknown> = {}) => ({
  id: "u1", document_id: "d9", category: "heating", label: "Heizung", quantity: 9870, unit: "kWh", period_start: "2024-01-01",
  period_end: "2024-12-31", effective_date: "2024-12-31", quote: null, page: null, sender: "Hausverwaltung Müller GmbH", ...over,
});

function setup(summary: unknown, items: unknown[] = [], usage: { units: string[]; categories: string[]; series: unknown[] } = { units: [], categories: [], series: [] }, usageItems: unknown[] = []) {
  return mockApi({
    "GET /consumption/summary": () => json(usage),
    "GET /consumption": () => json({ items: usageItems, total: usageItems.length }),
    "GET /auth/me": () => json(USER),
    "GET /notifications": () => json({ items: [], unread_count: 0 }),
    "GET /costs/summary": () => json(summary),
    "GET /costs": () => json({ items, total: items.length }),
  });
}

it("explains how the history fills up when there is nothing yet", async () => {
  setup({ categories: [], series: [] });
  renderApp("/costs");
  expect(await screen.findByText(/Nothing here yet/)).toBeInTheDocument();
});

it("charts a category per year, with a table of the same numbers", async () => {
  setup({
    categories: ["heating", "utility_total", "water"],
    series: [point("2023", "utility_total", 2000), point("2024", "utility_total", 2184.6), point("2024", "heating", 812.4)],
  });
  renderApp("/costs");
  expect(await screen.findByRole("img", { name: "Utility costs, total per year" })).toBeInTheDocument();
  const table = screen.getByRole("table");
  expect(within(table).getByRole("rowheader", { name: "2023" })).toBeInTheDocument();
  expect(within(table).getAllByText(/2\.184,60/).length).toBeGreaterThan(0);
});

it("switches category and shows where each figure came from, linked to its letter", async () => {
  setup(
    { categories: ["heating", "utility_total"], series: [point("2024", "heating", 812.4), point("2024", "utility_total", 2184.6)] },
    [record()],
  );
  renderApp("/costs");
  await userEvent.click(await screen.findByRole("button", { name: "Heating" }));
  expect(screen.getByRole("button", { name: "Heating" })).toHaveAttribute("aria-pressed", "true");
  expect(await screen.findByRole("link", { name: "Hausverwaltung Müller GmbH" })).toHaveAttribute("href", "/documents/d9");
  expect(screen.getByText(/Heizung \(Verbrauch 9.870 kWh\)/)).toBeInTheDocument();
});

it("shows money you got back as a negative amount", async () => {
  setup({ categories: ["utility_balance"], series: [point("2024", "utility_balance", -215.4)] });
  renderApp("/costs");
  expect(await screen.findAllByText(/-215,40/)).not.toHaveLength(0);
});


it("shows no usage section until a statement with usage has been confirmed", async () => {
  setup({ categories: ["heating"], series: [point("2024", "heating", 812.4)] });
  renderApp("/costs");
  await screen.findByRole("img", { name: /Heating per year/ });
  expect(screen.queryByRole("heading", { name: "Usage" })).not.toBeInTheDocument();
});

it("charts usage per unit and never adds kWh to m³", async () => {
  setup(
    { categories: ["heating"], series: [point("2024", "heating", 812.4)] },
    [],
    {
      units: ["kWh", "m³"], categories: ["heating", "water"],
      series: [usagePoint("2023", "heating", "kWh", 9000), usagePoint("2024", "heating", "kWh", 9870), usagePoint("2024", "water", "m³", 62.5)],
    },
    [usageRecord()],
  );
  renderApp("/costs");
  expect(await screen.findByRole("heading", { name: "Usage" })).toBeInTheDocument();
  expect(await screen.findByRole("img", { name: "All usage in kWh per year" })).toBeInTheDocument();
  const table = screen.getByRole("table", { name: "Usage per period" });
  expect(within(table).getByRole("rowheader", { name: "2024" }).closest("tr")).toHaveTextContent("9.870 kWh");
  await userEvent.click(screen.getByRole("button", { name: "m³" }));
  expect(await screen.findByRole("img", { name: "All usage in m³ per year" })).toBeInTheDocument();
  expect(within(screen.getByRole("table", { name: "Usage per period" })).queryByText(/kWh/)).not.toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Hausverwaltung Müller GmbH" })).toHaveAttribute("href", "/documents/d9");
});
