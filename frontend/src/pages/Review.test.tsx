import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { deadlineRow, doc, extraction } from "../test-fixtures";
import { callsTo, json, mockApi, renderApp, USER } from "../test-utils";

const EMPTY_PREVIEW = { deadlines: [], dropped: [] };
const previewItem = (over: Record<string, unknown> = {}) => ({
  kind: "payment_due",
  due_date: "2025-02-28",
  description: "Pay the balance.",
  quote: "q",
  page: 2,
  warnings: [],
  arm_reminders: true,
  ...over,
});

function setup(routes: Parameters<typeof mockApi>[0] = {}, document = doc()) {
  return mockApi({
    "GET /auth/me": () => json(USER),
    "GET /documents/d1": () => json(document),
    "POST /documents/d1/deadline-preview": () => json(EMPTY_PREVIEW),
    ...routes,
  });
}

const bodyOf = async (fetchMock: ReturnType<typeof mockApi>, key: string, n = 0) => {
  const [request] = callsTo(fetchMock, key)[n]!;
  return request.clone().json();
};

const screenWidth = (matches: boolean) =>
  vi.stubGlobal("matchMedia", (query: string) => ({ matches, media: query, addEventListener: () => {}, removeEventListener: () => {} }));
const wide = () => screenWidth(true);
const narrow = () => screenWidth(false); // jsdom's default window is 1024 px wide, which counts as "wide"

describe("what the form shows", () => {
  it("fills the form from what the model read, with each value's quote and page", async () => {
    setup();
    renderApp("/documents/d1");
    expect(await screen.findByLabelText("Sender")).toHaveValue("Wohnungsbau Nordstadt eG");
    expect(screen.getByLabelText("Letter date")).toHaveValue("2025-01-31");
    expect(screen.getByLabelText("Summary")).toHaveValue(extraction.summary_en);
    expect(screen.getByLabelText("Type")).toHaveValue("utility_statement");
    expect(screen.getByLabelText("Total costs (EUR)")).toHaveValue(2890.1);
    expect(screen.getByLabelText("Balance, as printed (EUR)")).toHaveValue(250.1);
    expect(screen.getByLabelText("Balance direction")).toHaveValue("owed");
    expect(screen.getByText("250,10 €")).toBeInTheDocument(); // the quote it relied on (quotation marks are drawn by CSS)
    expect(screen.getByLabelText("Cost line 1 name")).toHaveValue("Heizung");
    expect(screen.getByLabelText("Cost line 3 amount")).toHaveValue(389.7);
  });

  it("lists the deadlines the model found", async () => {
    setup();
    renderApp("/documents/d1");
    expect(await screen.findByDisplayValue("Pay the balance.")).toBeInTheDocument();
    expect(screen.getByLabelText("Kind")).toHaveValue("payment_due");
    expect(screen.getByLabelText("Date")).toHaveValue("2025-02-28");
  });

  it("shows the human-approved values when there are saved edits", async () => {
    setup({}, doc({ reviewed: { ...extraction, summary_en: "Edited earlier." } }));
    renderApp("/documents/d1");
    expect(await screen.findByLabelText("Summary")).toHaveValue("Edited earlier.");
  });

  it("copes with an old extraction that lacks newer fields", async () => {
    setup({}, doc({ extraction: { doc_type: "generic", sender: { value: "Old Co" }, summary_en: "x" } }));
    renderApp("/documents/d1");
    expect(await screen.findByLabelText("Sender")).toHaveValue("Old Co");
    expect(screen.getByText("No deadlines found in this letter.")).toBeInTheDocument();
  });
});

describe("saving and confirming", () => {
  it("starts clean: nothing to save, the main action is plain Confirm", async () => {
    setup();
    renderApp("/documents/d1");
    expect(await screen.findByRole("button", { name: "Confirm" })).toBeEnabled();
    expect(screen.getByRole("button", { name: "Save changes" })).toBeDisabled();
  });

  it("saves an edit as a whole object that keeps the original quotes and pages", async () => {
    const fetchMock = setup({ "PUT /documents/d1/review": () => json(doc()) });
    renderApp("/documents/d1");
    const sender = await screen.findByLabelText("Sender");
    await userEvent.clear(sender);
    await userEvent.type(sender, "Corrected GmbH");
    expect(screen.getByRole("button", { name: "Save and confirm" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
    await waitFor(() => expect(callsTo(fetchMock, "PUT /documents/d1/review")).toHaveLength(1));
    const body = await bodyOf(fetchMock, "PUT /documents/d1/review");
    expect(body.sender).toEqual({ value: "Corrected GmbH", quote: "Wohnungsbau Nordstadt eG", page: 1 });
    expect(body.utility.balance_eur.value).toBe(250.1); // untouched fields travel unchanged
    expect(body.deadlines).toHaveLength(1);
  });

  it("confirming an unedited letter confirms it without saving anything first", async () => {
    const fetchMock = setup({ "POST /documents/d1/confirm": () => json({ ...doc({ status: "confirmed", deadlines: [deadlineRow()] }), dropped_deadlines: [] }) });
    renderApp("/documents/d1");
    await userEvent.click(await screen.findByRole("button", { name: "Confirm" }));
    await waitFor(() => expect(callsTo(fetchMock, "POST /documents/d1/confirm")).toHaveLength(1));
    expect(callsTo(fetchMock, "PUT /documents/d1/review")).toHaveLength(0);
  });

  it("confirming after edits saves what is on screen first, then confirms", async () => {
    const order: string[] = [];
    setup({
      "PUT /documents/d1/review": () => (order.push("save"), json(doc())),
      "POST /documents/d1/confirm": () => (order.push("confirm"), json({ ...doc({ status: "confirmed" }), dropped_deadlines: [] })),
    });
    renderApp("/documents/d1");
    const summary = await screen.findByLabelText("Summary");
    await userEvent.clear(summary);
    await userEvent.type(summary, "My own words.");
    await userEvent.click(screen.getByRole("button", { name: "Save and confirm" }));
    await waitFor(() => expect(order).toEqual(["save", "confirm"]));
  });

  it("shows the server's reason when confirming is refused", async () => {
    setup({ "POST /documents/d1/confirm": () => json({ detail: "the reviewed data no longer matches the schema" }, { status: 409 }) });
    renderApp("/documents/d1");
    await userEvent.click(await screen.findByRole("button", { name: "Confirm" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("no longer matches the schema");
  });

  it("shows the first validation message when the server rejects an edit", async () => {
    setup({ "PUT /documents/d1/review": () => json({ detail: [{ loc: ["body", "letter_date", "value"], msg: "String should match pattern" }] }, { status: 422 }) });
    renderApp("/documents/d1");
    const summary = await screen.findByLabelText("Summary");
    await userEvent.type(summary, " more");
    await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("letter_date › value: String should match pattern");
  });
});

describe("editing the structure", () => {
  it("switching the type shows that type's fields", async () => {
    setup();
    renderApp("/documents/d1");
    await userEvent.selectOptions(await screen.findByLabelText("Type"), "tax_notice");
    expect(screen.getByLabelText("Tax year")).toBeInTheDocument();
    expect(screen.getByLabelText("Outcome")).toBeInTheDocument();
    expect(screen.queryByLabelText("Total costs (EUR)")).not.toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Type"), "health_insurance_premium_change");
    expect(screen.getByLabelText("Old rate")).toBeInTheDocument();
    expect(screen.getByLabelText("Effective from")).toBeInTheDocument();
  });

  it("clearing a number sends null, not zero", async () => {
    const fetchMock = setup({ "PUT /documents/d1/review": () => json(doc()) });
    renderApp("/documents/d1");
    await userEvent.clear(await screen.findByLabelText("Prepayments (EUR)"));
    await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
    await waitFor(() => expect(callsTo(fetchMock, "PUT /documents/d1/review")).toHaveLength(1));
    expect((await bodyOf(fetchMock, "PUT /documents/d1/review")).utility.prepayments_eur.value).toBeNull();
  });

  it("removes and adds deadlines; a new one must get a date before anything can be saved", async () => {
    setup();
    renderApp("/documents/d1");
    await userEvent.click(await screen.findByRole("button", { name: "Remove deadline 1" }));
    expect(screen.getByText("No deadlines found in this letter.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Add a deadline" }));
    expect(await screen.findByText("Deadline 1 needs a date.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /confirm/i })).toBeDisabled();
    await userEvent.type(screen.getByLabelText("Date"), "2025-05-01");
    await waitFor(() => expect(screen.queryByText("Deadline 1 needs a date.")).not.toBeInTheDocument());
    expect(screen.getByRole("button", { name: /confirm/i })).toBeEnabled();
  });
});

describe("what the deadline engine says", () => {
  it("shows a clean verdict, spelling out when reminders will be sent", async () => {
    setup({ "POST /documents/d1/deadline-preview": () => json({ deadlines: [previewItem()], dropped: [] }) });
    renderApp("/documents/d1");
    expect(await screen.findByText("Reminders will be sent before 28 Feb 2025.", {}, { timeout: 3000 })).toBeInTheDocument();
  });

  it("explains a warning in words and says that no reminders will be sent", async () => {
    setup({
      "POST /documents/d1/deadline-preview": () =>
        json({ deadlines: [previewItem({ warnings: ["looks_like_direct_debit"], arm_reminders: false })], dropped: [] }),
    });
    renderApp("/documents/d1");
    expect(await screen.findByText(/looks like an automatic debit/, {}, { timeout: 3000 })).toBeInTheDocument();
    expect(screen.getByText(/No reminders will be sent for it unless you turn them on/)).toBeInTheDocument();
  });

  it("asks again, with the current form values, after the person edits a date", async () => {
    const fetchMock = setup();
    renderApp("/documents/d1");
    const date = await screen.findByLabelText("Date");
    await userEvent.clear(date);
    await userEvent.type(date, "2025-04-10");
    await waitFor(
      async () => {
        const bodies = await Promise.all(callsTo(fetchMock, "POST /documents/d1/deadline-preview").map(([r]) => r.clone().json()));
        expect(bodies.some((b) => b.deadlines[0].date === "2025-04-10")).toBe(true);
      },
      { timeout: 3000 },
    );
  });

  it("flags dates that cannot exist", async () => {
    setup({ "POST /documents/d1/deadline-preview": () => json({ deadlines: [], dropped: [{ date_text: "2025-02-30", reason: "x", quote: "q" }] }) });
    renderApp("/documents/d1");
    expect(await screen.findByText(/cannot be real calendar dates/, {}, { timeout: 3000 })).toHaveTextContent("2025-02-30");
  });
});

describe("looking at the letter while checking it", () => {
  it("on a phone, 'Show on page' opens the page as a full-screen sheet at the right page", async () => {
    narrow();
    setup();
    renderApp("/documents/d1");
    const links = await screen.findAllByRole("button", { name: "Show on page 2" });
    await userEvent.click(links[0]!);
    const sheet = await screen.findByRole("dialog", { name: "Letter page" });
    expect(within(sheet).getByAltText("Page 2")).toHaveAttribute("src", "/documents/d1/pages/2");
    expect(within(sheet).getByText("Page 2 of 2")).toBeInTheDocument();
    await userEvent.click(within(sheet).getByRole("button", { name: "Close" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("the sheet closes with the Escape key and can turn pages and zoom", async () => {
    narrow();
    setup();
    renderApp("/documents/d1");
    await userEvent.click((await screen.findAllByRole("button", { name: "Show on page 1" }))[0]!);
    const sheet = await screen.findByRole("dialog");
    await userEvent.click(within(sheet).getByRole("button", { name: "Next page" }));
    expect(within(sheet).getByText("Page 2 of 2")).toBeInTheDocument();
    await userEvent.click(within(sheet).getByRole("button", { name: "Zoom in" }));
    expect(within(sheet).getByAltText("Page 2")).toHaveClass("w-[200%]");
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("on a wide screen the page sits beside the form and the quote links turn its pages", async () => {
    wide();
    setup();
    renderApp("/documents/d1");
    const viewer = await screen.findByRole("complementary", { name: "Letter pages" });
    expect(within(viewer).getByAltText("Page 1")).toBeInTheDocument();
    await userEvent.click(screen.getAllByRole("button", { name: "Show on page 2" })[0]!);
    expect(within(viewer).getByAltText("Page 2")).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument(); // no sheet needed
  });
});

describe("confirmed letters", () => {
  const confirmed = (deadlines: unknown[]) => doc({ status: "confirmed", reviewed: extraction, deadlines });

  it("shows the approved facts, formatted", async () => {
    setup({}, confirmed([deadlineRow({ due_date: "2099-02-28" })]));
    renderApp("/documents/d1");
    expect(await screen.findByText(/250,10/)).toHaveTextContent("owed");
    expect(screen.getByText(/2\.890,10/)).toBeInTheDocument();
    expect(screen.getByText("Reminders are on.")).toBeInTheDocument();
  });

  it("does not offer or claim reminders for a date that has already passed", async () => {
    setup({}, confirmed([deadlineRow({ due_date: "2020-01-01", warnings: ["already_past"], reminders_armed: false }),
                         deadlineRow({ id: "dl2", due_date: "2020-02-02", warnings: ["already_past", "looks_like_direct_debit"], reminders_armed: true })]));
    renderApp("/documents/d1");
    expect(await screen.findAllByText("This date has already passed.")).toHaveLength(2);
    expect(screen.queryByRole("button", { name: "Remind me anyway" })).not.toBeInTheDocument();
    expect(screen.queryByText("Reminders are on.")).not.toBeInTheDocument();
  });

  it("explains a warned deadline and lets the person turn reminders on anyway", async () => {
    const fetchMock = setup(
      { "POST /deadlines/dl1/arm-reminders": () => json(deadlineRow({ reminders_armed: true })) },
      confirmed([deadlineRow({ due_date: "2099-06-05", warnings: ["looks_like_direct_debit"], reminders_armed: false })]),
    );
    renderApp("/documents/d1");
    expect(await screen.findByText(/looks like an automatic debit/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Remind me anyway" }));
    await waitFor(() => expect(callsTo(fetchMock, "POST /deadlines/dl1/arm-reminders")).toHaveLength(1));
  });

  it("can be reopened for editing", async () => {
    const fetchMock = setup({ "POST /documents/d1/reopen": () => json(doc()) }, confirmed([]));
    renderApp("/documents/d1");
    await userEvent.click(await screen.findByRole("button", { name: "Reopen to edit" }));
    await waitFor(() => expect(callsTo(fetchMock, "POST /documents/d1/reopen")).toHaveLength(1));
  });

  it("says when there are no deadlines", async () => {
    setup({}, confirmed([]));
    renderApp("/documents/d1");
    expect(await screen.findByText("This letter has no deadlines.")).toBeInTheDocument();
  });
});
