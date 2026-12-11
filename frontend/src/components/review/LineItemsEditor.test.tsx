import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";

import { blankUtility } from "../../lib/extraction";
import { LineItemsEditor } from "./LineItemsEditor";

const withLines = () => ({
  ...blankUtility(),
  line_item_amounts: [100, 50.5],
  line_items: [
    { label: "Heizung", amount_eur: 100 },
    { label: "Wasser", amount_eur: 50.5 },
  ],
});

function Harness({ start }: { start: ReturnType<typeof withLines> }) {
  const [u, setU] = useState(start);
  return (
    <>
      <LineItemsEditor utility={u} onChange={setU} />
      <output data-testid="amounts">{JSON.stringify(u.line_item_amounts)}</output>
    </>
  );
}

it("shows every line with its name and amount", () => {
  render(<Harness start={withLines()} />);
  expect(screen.getByLabelText("Cost line 2 name")).toHaveValue("Wasser");
  expect(screen.getByLabelText("Cost line 2 amount")).toHaveValue(50.5);
});

it("keeps the plain amounts list in step when a line is edited, removed or added", async () => {
  render(<Harness start={withLines()} />);
  await userEvent.clear(screen.getByLabelText("Cost line 1 amount"));
  await userEvent.type(screen.getByLabelText("Cost line 1 amount"), "120");
  expect(screen.getByTestId("amounts")).toHaveTextContent("[120,50.5]");
  await userEvent.click(screen.getByRole("button", { name: "Remove cost line 2" }));
  expect(screen.getByTestId("amounts")).toHaveTextContent("[120]");
  await userEvent.click(screen.getByRole("button", { name: "Add a cost line" }));
  expect(screen.getByLabelText("Cost line 2 name")).toHaveValue("");
  expect(screen.getByTestId("amounts")).toHaveTextContent("[120,0]");
});

it("explains letters read before names were recorded", () => {
  render(<Harness start={{ ...blankUtility(), line_item_amounts: [1, 2], line_items: [] }} />);
  expect(screen.getByText(/2 cost lines read without names/)).toBeInTheDocument();
});
