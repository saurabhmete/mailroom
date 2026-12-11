import { daysUntil, docTypeLabel, dueLabel, formatDate, friendlyError, isPast, isPending, isStale, timeAgo } from "./labels";

it("formats calendar dates without timezone drift", () => {
  expect(formatDate("2025-03-05")).toBe("5 Mar 2025");
  expect(formatDate("2026-01-01")).toBe("1 Jan 2026");
  expect(formatDate(null)).toBe("");
  expect(formatDate("not a date")).toBe("");
});

it("names document types, falling back to something readable", () => {
  expect(docTypeLabel("utility_statement")).toBe("Utility statement");
  expect(docTypeLabel("something_new")).toBe("something_new");
  expect(docTypeLabel(null)).toBe("Letter");
});

it("knows which statuses are still being worked on", () => {
  expect(isPending("uploaded") && isPending("processing")).toBe(true);
  expect(["needs_review", "confirmed", "failed"].some((s) => isPending(s as never))).toBe(false);
});

it("says how long ago something arrived", () => {
  const now = new Date("2025-03-05T12:00:00Z");
  expect(timeAgo("2025-03-05T11:59:40Z", now)).toBe("just now");
  expect(timeAgo("2025-03-05T11:30:00Z", now)).toBe("30 min ago");
  expect(timeAgo("2025-03-05T08:00:00Z", now)).toBe("4 h ago");
  expect(timeAgo("2025-03-04T11:00:00Z", now)).toBe("yesterday");
  expect(timeAgo("2025-03-01T12:00:00Z", now)).toBe("4 days ago");
});

it("recognises a letter that has been stuck for too long", () => {
  const now = new Date("2025-03-05T12:00:00Z");
  expect(isStale("2025-03-05T11:55:00Z", now)).toBe(false);
  expect(isStale("2025-03-05T11:49:00Z", now)).toBe(true);
});

it("translates operator messages into advice", () => {
  expect(friendlyError("provider 'gemini' is not cleared for real letters; upload with synthetic=true")).toContain("test letters");
  expect(friendlyError("provider 'gemini' is not cleared for real letters")).not.toContain("synthetic=true");
  expect(friendlyError("ProviderError: bad key")).toBe("ProviderError: bad key");
  expect(friendlyError(null)).toBeNull();
});

it("tells whether a due date is already over, today not counting as over", () => {
  const now = new Date(2025, 2, 5, 15, 0); // 5 March 2025, local time
  expect(isPast("2025-03-04", now)).toBe(true);
  expect(isPast("2025-03-05", now)).toBe(false);
  expect(isPast("2026-01-01", now)).toBe(false);
});

it("counts whole days to a date, in local time, across month ends", () => {
  const now = new Date(2025, 0, 30, 23, 59); // 30 January, one minute to midnight
  expect(daysUntil("2025-01-30", now)).toBe(0);
  expect(daysUntil("2025-01-31", now)).toBe(1);
  expect(daysUntil("2025-02-03", now)).toBe(4);
  expect(daysUntil("2025-01-28", now)).toBe(-2);
});

it("words a distance in days", () => {
  expect([0, 1, -1, 5, -3].map(dueLabel)).toEqual(["today", "tomorrow", "yesterday", "in 5 days", "3 days ago"]);
});
