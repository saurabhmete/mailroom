import type { components } from "../api/schema";

export type DocumentStatus = components["schemas"]["DocumentStatus"];

export const STATUS_LABEL: Record<DocumentStatus, string> = {
  uploaded: "Waiting",
  processing: "Reading",
  needs_review: "Needs review",
  confirmed: "Confirmed",
  failed: "Failed",
};

export type Tone = "amber" | "blue" | "green" | "red" | "slate";

export const STATUS_TONE: Record<DocumentStatus, Tone> = {
  uploaded: "slate",
  processing: "blue",
  needs_review: "amber",
  confirmed: "green",
  failed: "red",
};

export const DOC_TYPE_LABEL: Record<string, string> = {
  utility_statement: "Utility statement",
  health_insurance_premium_change: "Health insurance",
  tax_notice: "Tax notice",
  generic: "Letter",
};

/** Still being worked on by the server: the screen keeps asking until this is false. */
export const isPending = (status: DocumentStatus) => status === "uploaded" || status === "processing";

export const docTypeLabel = (type: string | null | undefined) => (type ? (DOC_TYPE_LABEL[type] ?? type) : "Letter");

/** "5 Mar 2025" for a date like 2025-03-05. Parsed as a plain calendar date, so no timezone can shift it by a day. */
export function formatDate(iso: string | null | undefined): string {
  const match = iso ? /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso) : null;
  if (!match) return "";
  const [, y, m, d] = match;
  return new Date(Number(y), Number(m) - 1, Number(d)).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

/** "2 hours ago" style, for when a letter arrived. */
export function timeAgo(isoTimestamp: string, now: Date = new Date()): string {
  const seconds = Math.max(0, Math.round((now.getTime() - new Date(isoTimestamp).getTime()) / 1000));
  if (seconds < 60) return "just now";
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  const days = Math.round(hours / 24);
  return days === 1 ? "yesterday" : `${days} days ago`;
}

/** A letter that has been "waiting" or "reading" this long is stuck (a worker may have died), not just slow. */
export const STALE_MINUTES = 10;

export function isStale(updatedAt: string, now: Date = new Date()): boolean {
  return now.getTime() - new Date(updatedAt).getTime() > STALE_MINUTES * 60_000;
}

/** Server error messages are written for operators; show people what they can do about it. */
export function friendlyError(error: string | null | undefined): string | null {
  if (!error) return null;
  if (error.includes("not cleared for real letters")) {
    return "This server only accepts test letters right now. Send it again with \u201CThis is test data\u201D ticked, or ask your administrator to enable a provider cleared for real letters.";
  }
  return error;
}

export const KIND_LABEL: Record<string, string> = {
  payment_due: "Payment due",
  objection: "Objection",
  cancellation: "Cancellation",
  response: "Reply",
  submit_document: "Send a document",
  other: "Other",
};

/** The deadline engine's warnings, in words. (Codes come from mailroom/deadlines.py.) */
export const WARNING_TEXT: Record<string, string> = {
  already_past: "This date has already passed.",
  implausible_date: "This date looks wrong: it is very far away or before the letter was written.",
  looks_like_direct_debit: "This looks like an automatic debit, not something you have to do.",
};

/** True when a calendar date (YYYY-MM-DD) is before today in the viewer's own timezone. */
export function isPast(isoDate: string, now: Date = new Date()): boolean {
  const today = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
  return isoDate < today;
}

/** Whole calendar days from today (local time) to a date: 0 = today, negative = already over. */
export function daysUntil(isoDate: string, now: Date = new Date()): number {
  const [y, m, d] = isoDate.split("-").map(Number);
  const due = Date.UTC(y ?? 1970, (m ?? 1) - 1, d ?? 1);
  const today = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate());
  return Math.round((due - today) / 86_400_000);
}

export function dueLabel(days: number): string {
  if (days === 0) return "today";
  if (days === 1) return "tomorrow";
  if (days === -1) return "yesterday";
  return days > 0 ? `in ${days} days` : `${-days} days ago`;
}

export const COST_CATEGORY_LABEL: Record<string, string> = {
  utility_total: "Utility costs, total",
  utility_prepayments: "Utility prepayments",
  utility_balance: "Utility balance",
  heating: "Heating",
  water: "Water and sewage",
  waste: "Waste collection",
  insurance: "Building insurance",
  property_tax: "Property tax",
  caretaker: "Caretaker",
  cleaning: "Cleaning",
  garden: "Garden",
  elevator: "Elevator",
  common_electricity: "Common electricity",
  electricity: "Electricity",
  chimney: "Chimney sweep",
  cable_tv: "Cable and antenna",
  other: "Other costs",
  health_premium: "Health insurance premium (per month)",
  tax_payment: "Income tax paid",
  tax_refund: "Income tax refunded",
};
export const costCategoryLabel = (category: string) => COST_CATEGORY_LABEL[category] ?? category;

/** "1.234,50 €", with a minus sign for money you get back. */
export function formatEuro(amount: number): string {
  return new Intl.NumberFormat("de-DE", { style: "currency", currency: "EUR" }).format(amount);
}

/** "9.870,5", for a quantity such as kWh. */
export function formatNumber(n: number): string {
  return new Intl.NumberFormat("de-DE", { maximumFractionDigits: 1 }).format(n);
}

export const LANGUAGE_NAME: Record<string, string> = { en: "English", de: "Deutsch (German)", hi: "हिन्दी (Hindi)", mr: "मराठी (Marathi)" };
export const languageName = (code: string) => (LANGUAGE_NAME[code] ?? code).replace(/^.*\((.*)\)$/, "$1");
