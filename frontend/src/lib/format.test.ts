import { retryMessage } from "./format";

describe("retryMessage", () => {
  it("rounds seconds up to whole minutes", () => {
    expect(retryMessage("899")).toBe("Too many failed attempts. Try again in 15 minutes.");
    expect(retryMessage("61")).toContain("2 minutes");
  });
  it("uses the singular for one minute", () => {
    expect(retryMessage("30")).toBe("Too many failed attempts. Try again in 1 minute.");
  });
  it("falls back to a generic hint when the header is missing or nonsense", () => {
    expect(retryMessage(null)).toContain("a few minutes");
    expect(retryMessage("soon")).toContain("a few minutes");
  });
});
