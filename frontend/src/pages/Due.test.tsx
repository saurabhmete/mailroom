import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { deadlineRow, inDays } from "../test-fixtures";
import { callsTo, json, mockApi, renderApp, USER } from "../test-utils";

const list = (items: unknown[]) => json({ items, total: items.length });

function setup(byStatus: Record<string, unknown[]>, extra: Parameters<typeof mockApi>[0] = {}) {
  return mockApi({
    "GET /auth/me": () => json(USER),
    "GET /notifications": () => json({ items: [], unread_count: 0 }),
    "GET /deadlines": (req) => list(byStatus[new URL(req.url).searchParams.get("status") ?? "open"] ?? []),
    ...extra,
  });
}

it("groups open deadlines into overdue, the next 7 days and later, soonest first, with days left", async () => {
  setup({
    open: [
      deadlineRow({ id: "a", description: "Pay the late invoice.", due_date: inDays(-3) }),
      deadlineRow({ id: "b", description: "Send the document.", due_date: inDays(0), kind: "submit_document" }),
      deadlineRow({ id: "c", description: "Object to the statement.", due_date: inDays(30), kind: "objection" }),
    ],
  });
  renderApp("/due");
  const overdue = await screen.findByRole("region", { name: "Overdue" });
  expect(within(overdue).getByText("Pay the late invoice.")).toBeInTheDocument();
  expect(within(overdue).getByText("3 days ago")).toBeInTheDocument();
  const soon = screen.getByRole("region", { name: "Next 7 days" });
  expect(within(soon).getByText("today")).toBeInTheDocument();
  const later = screen.getByRole("region", { name: "Later" });
  expect(within(later).getByText("in 30 days")).toBeInTheDocument();
  expect(within(later).getByText(/Objection/)).toBeInTheDocument();
});

it("names the letter each deadline comes from, linking to it", async () => {
  setup({ open: [deadlineRow({ due_date: inDays(5) })] });
  renderApp("/due");
  expect(await screen.findByRole("link", { name: "Wohnungsbau Nordstadt eG" })).toHaveAttribute("href", "/documents/d1");
});

it("says whether reminders will be sent", async () => {
  setup({ open: [deadlineRow({ id: "a", due_date: inDays(5) }), deadlineRow({ id: "b", due_date: inDays(6), reminders_armed: false, warnings: ["looks_like_direct_debit"] })] });
  renderApp("/due");
  expect(await screen.findByText("Reminders are on.")).toBeInTheDocument();
  expect(screen.getByText("No reminders will be sent.")).toBeInTheDocument();
  expect(screen.getByText(/looks like an automatic debit/)).toBeInTheDocument();
});

it("marks a deadline done and refreshes the list", async () => {
  let done = false;
  const fetchMock = setup(
    {},
    {
      "GET /deadlines": () => list(done ? [] : [deadlineRow({ due_date: inDays(2) })]),
      "POST /deadlines/dl1/done": () => ((done = true), json(deadlineRow({ status: "done" }))),
    },
  );
  renderApp("/due");
  await userEvent.click(await screen.findByRole("button", { name: "Mark done" }));
  expect(await screen.findByText("Nothing is due.")).toBeInTheDocument();
  expect(callsTo(fetchMock, "POST /deadlines/dl1/done")).toHaveLength(1);
});

it("dismisses a deadline", async () => {
  const fetchMock = setup({ open: [deadlineRow({ due_date: inDays(2) })] }, { "POST /deadlines/dl1/dismiss": () => json(deadlineRow({ status: "dismissed" })) });
  renderApp("/due");
  await userEvent.click(await screen.findByRole("button", { name: "Dismiss" }));
  await waitFor(() => expect(callsTo(fetchMock, "POST /deadlines/dl1/dismiss")).toHaveLength(1));
});

it("shows done and dismissed deadlines on their own tabs, and can reopen them", async () => {
  const fetchMock = setup(
    { done: [deadlineRow({ status: "done", due_date: inDays(-10) })] },
    { "POST /deadlines/dl1/reopen": () => json(deadlineRow()) },
  );
  renderApp("/due");
  await userEvent.click(await screen.findByRole("tab", { name: "Done" }));
  const requested = () => callsTo(fetchMock, "GET /deadlines").map(([r]) => new URL(r.url).searchParams.get("status"));
  await waitFor(() => expect(requested()).toContain("done"));
  await userEvent.click(await screen.findByRole("button", { name: "Reopen" }));
  await waitFor(() => expect(callsTo(fetchMock, "POST /deadlines/dl1/reopen")).toHaveLength(1));
});

it("offers 'Remind me anyway' for an unarmed future deadline, but not for one that is over", async () => {
  const fetchMock = setup(
    {
      open: [
        deadlineRow({ id: "future", description: "Future one.", due_date: inDays(10), reminders_armed: false, warnings: ["looks_like_direct_debit"] }),
        deadlineRow({ id: "past", description: "Past one.", due_date: inDays(-4), reminders_armed: false, warnings: ["already_past"] }),
      ],
    },
    { "POST /deadlines/future/arm-reminders": () => json(deadlineRow({ id: "future" })) },
  );
  renderApp("/due");
  const buttons = await screen.findAllByRole("button", { name: "Remind me anyway" });
  expect(buttons).toHaveLength(1);
  await userEvent.click(buttons[0]!);
  await waitFor(() => expect(callsTo(fetchMock, "POST /deadlines/future/arm-reminders")).toHaveLength(1));
});

it("has friendly empty states", async () => {
  setup({});
  renderApp("/due");
  expect(await screen.findByText("Nothing is due.")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("tab", { name: "Dismissed" }));
  expect(await screen.findByText("Nothing here.")).toBeInTheDocument();
});

it("explains a failed action and offers a retry when the list cannot load", async () => {
  mockApi({ "GET /auth/me": () => json(USER), "GET /notifications": () => json({ items: [], unread_count: 0 }), "GET /deadlines": () => json({ detail: "x" }, { status: 500 }) });
  renderApp("/due");
  expect(await screen.findByRole("alert")).toHaveTextContent("Could not load deadlines");
  expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
});
