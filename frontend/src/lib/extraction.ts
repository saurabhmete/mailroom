import type { components } from "../api/schema";

export type Extraction = components["schemas"]["Extraction"];
export type DocType = Extraction["doc_type"];
export type SourcedStr = components["schemas"]["SourcedStr"];
export type SourcedNum = components["schemas"]["SourcedNum"];
export type SourcedDate = components["schemas"]["SourcedDate"];
export type DeadlineDraft = components["schemas"]["Deadline"];
export type Utility = components["schemas"]["UtilityFacts"];
export type Health = components["schemas"]["HealthFacts"];
export type Tax = components["schemas"]["TaxFacts"];

export const DOC_TYPES: DocType[] = ["utility_statement", "health_insurance_premium_change", "tax_notice", "generic"];
export const DEADLINE_KINDS: DeadlineDraft["kind"][] = [
  "payment_due",
  "objection",
  "cancellation",
  "response",
  "submit_document",
  "other",
];

const blankStr = (): SourcedStr => ({ value: null, quote: null, page: null });
const blankNum = (): SourcedNum => ({ value: null, quote: null, page: null });
const blankDate = (): SourcedDate => ({ value: null, quote: null, page: null });

export const blankUtility = (): Utility => ({
  period_start: blankDate(),
  period_end: blankDate(),
  total_costs_eur: blankNum(),
  prepayments_eur: blankNum(),
  balance_eur: blankNum(),
  balance_direction: null,
  line_item_amounts: [],
  line_items: [],
  consumptions: [],
});
export const blankHealth = (): Health => ({ old_rate: blankStr(), new_rate: blankStr(), effective_date: blankDate() });
export const blankTax = (): Tax => ({ tax_year: null, outcome: null, amount_eur: blankNum() });

// ---- reading what the server stored (loose JSON) into the strict shape the form edits ----
const isObject = (x: unknown): x is Record<string, unknown> => !!x && typeof x === "object" && !Array.isArray(x);
const str = (x: unknown) => (typeof x === "string" ? x : null);
const num = (x: unknown) => (typeof x === "number" && Number.isFinite(x) ? x : null);

function sourcedStr(raw: unknown): SourcedStr {
  const r = isObject(raw) ? raw : {};
  return { value: str(r.value), quote: str(r.quote), page: num(r.page) };
}
function sourcedNum(raw: unknown): SourcedNum {
  const r = isObject(raw) ? raw : {};
  return { value: num(r.value), quote: str(r.quote), page: num(r.page) };
}
const sourcedDate = (raw: unknown): SourcedDate => sourcedStr(raw);

function oneOf<T extends string>(x: unknown, allowed: readonly T[]): T | null {
  return typeof x === "string" && (allowed as readonly string[]).includes(x) ? (x as T) : null;
}

/** Stored extractions are plain JSON that may predate the current schema; fill whatever is missing so the form never
 *  has to cope with `undefined`. Returns null when there is nothing to edit (the letter has not been read yet). */
export function parseExtraction(raw: unknown): Extraction | null {
  if (!isObject(raw)) return null;
  const u = isObject(raw.utility) ? raw.utility : null;
  const h = isObject(raw.health) ? raw.health : null;
  const t = isObject(raw.tax) ? raw.tax : null;
  return {
    doc_type: oneOf(raw.doc_type, DOC_TYPES) ?? "generic",
    doc_type_confidence: num(raw.doc_type_confidence) ?? 0,
    sender: sourcedStr(raw.sender),
    letter_date: sourcedDate(raw.letter_date),
    summary_en: str(raw.summary_en) ?? "",
    deadlines: (Array.isArray(raw.deadlines) ? raw.deadlines : []).filter(isObject).map((d) => ({
      kind: oneOf(d.kind, DEADLINE_KINDS) ?? "other",
      date: str(d.date) ?? "",
      description: str(d.description) ?? "",
      quote: str(d.quote) ?? "",
      page: num(d.page) ?? 1,
    })),
    utility: u
      ? {
          period_start: sourcedDate(u.period_start),
          period_end: sourcedDate(u.period_end),
          total_costs_eur: sourcedNum(u.total_costs_eur),
          prepayments_eur: sourcedNum(u.prepayments_eur),
          balance_eur: sourcedNum(u.balance_eur),
          balance_direction: oneOf(u.balance_direction, ["owed", "credit"] as const),
          line_item_amounts: (Array.isArray(u.line_item_amounts) ? u.line_item_amounts : []).filter(
            (n): n is number => typeof n === "number",
          ),
          line_items: (Array.isArray(u.line_items) ? u.line_items : []).filter(isObject).map((i) => ({
            label: str(i.label) ?? "",
            amount_eur: num(i.amount_eur) ?? 0,
          })),
          consumptions: (Array.isArray(u.consumptions) ? u.consumptions : []).filter(isObject).map((c) => ({
            label: str(c.label) ?? "",
            quantity: num(c.quantity) ?? 0,
            unit: str(c.unit) ?? "",
            quote: str(c.quote) ?? "",
            page: num(c.page) ?? 1,
          })),
        }
      : null,
    health: h ? { old_rate: sourcedStr(h.old_rate), new_rate: sourcedStr(h.new_rate), effective_date: sourcedDate(h.effective_date) } : null,
    tax: t
      ? {
          tax_year: num(t.tax_year),
          outcome: oneOf(t.outcome, ["refund", "payment", "zero"] as const),
          amount_eur: sourcedNum(t.amount_eur),
        }
      : null,
  };
}

/** When the person switches the document type, make sure the matching block exists to be filled in. */
export function withBlockFor(draft: Extraction): Extraction {
  if (draft.doc_type === "utility_statement" && !draft.utility) return { ...draft, utility: blankUtility() };
  if (draft.doc_type === "health_insurance_premium_change" && !draft.health) return { ...draft, health: blankHealth() };
  if (draft.doc_type === "tax_notice" && !draft.tax) return { ...draft, tax: blankTax() };
  return draft;
}

export const sameExtraction = (a: Extraction | null, b: Extraction | null) => JSON.stringify(a) === JSON.stringify(b);

/** Problems that would make the server refuse the form, in words. Empty = fine to save. */
export function problemsWith(draft: Extraction): string[] {
  const problems: string[] = [];
  const bad = (d: string | null | undefined) => d != null && d !== "" && !/^\d{4}-\d{2}-\d{2}$/.test(d);
  if (bad(draft.letter_date.value)) problems.push("The letter date is not a valid date.");
  draft.deadlines.forEach((d, i) => {
    if (!d.date) problems.push(`Deadline ${i + 1} needs a date.`);
  });
  return problems;
}
