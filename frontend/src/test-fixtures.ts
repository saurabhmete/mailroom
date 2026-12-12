/** A letter as the API returns it, for tests. */
export const extraction = {
  doc_type: "utility_statement",
  doc_type_confidence: 0.95,
  sender: { value: "Wohnungsbau Nordstadt eG", quote: "Wohnungsbau Nordstadt eG", page: 1 },
  letter_date: { value: "2025-01-31", quote: "Hamburg, 31.01.2025", page: 1 },
  summary_en: "A utility statement with a balance of 250.10 EUR owed.",
  deadlines: [
    { kind: "payment_due", date: "2025-02-28", description: "Pay the balance.", quote: "bis spätestens 28.02.2025", page: 2 },
  ],
  utility: {
    period_start: { value: "2023-01-01", quote: "01.01.2023", page: 1 },
    period_end: { value: "2023-12-31", quote: "31.12.2023", page: 1 },
    total_costs_eur: { value: 2890.1, quote: "2.890,10 €", page: 1 },
    prepayments_eur: { value: 2640, quote: "2.640,00 €", page: 1 },
    balance_eur: { value: 250.1, quote: "250,10 €", page: 2 },
    balance_direction: "owed",
    line_item_amounts: [176.4, 288.1, 389.7],
    line_items: [
      { label: "Heizung", amount_eur: 176.4 },
      { label: "Wasser/Abwasser", amount_eur: 288.1 },
      { label: "Hausmeister", amount_eur: 389.7 },
    ],
    consumptions: [{ label: "Heizung", quantity: 9870, unit: "kWh", quote: "9.870 kWh", page: 1 }],
  },
  health: null,
  tax: null,
};

export const doc = (over: Record<string, unknown> = {}) => ({
  id: "d1",
  status: "needs_review",
  is_synthetic: false,
  doc_type: "utility_statement",
  sender: null,
  letter_date: null,
  page_count: 2,
  error: null,
  created_at: "2025-03-01T10:00:00Z",
  updated_at: new Date().toISOString(),
  extraction,
  reviewed: null,
  provider: "gemini",
  model: "m",
  prompt_version: "p3",
  input_tokens: 1,
  output_tokens: 1,
  pages: [
    { page_number: 1, content_type: "image/jpeg", byte_size: 10, url: "/documents/d1/pages/1" },
    { page_number: 2, content_type: "image/jpeg", byte_size: 10, url: "/documents/d1/pages/2" },
  ],
  deadlines: [],
  summary_translations: {},
  ...over,
});

export const deadlineRow = (over: Record<string, unknown> = {}) => ({
  id: "dl1",
  document_id: "d1",
  kind: "payment_due",
  due_date: "2025-02-28",
  description: "Pay the balance.",
  quote: "q",
  page: 2,
  sender: "Wohnungsbau Nordstadt eG",
  warnings: [],
  reminders_armed: true,
  status: "open",
  created_at: "2025-03-01T10:00:00Z",
  updated_at: "2025-03-01T10:00:00Z",
  ...over,
});

/** A calendar date (YYYY-MM-DD, local time) this many days from today, so date-dependent tests never go stale. */
export function inDays(offset: number): string {
  const d = new Date();
  d.setDate(d.getDate() + offset);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}
