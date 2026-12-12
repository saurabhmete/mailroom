import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";

import { blankUtility, parseExtraction } from "../../lib/extraction";
import { extraction as EXTRACTION } from "../../test-fixtures";
import { ConsumptionEditor } from "./ConsumptionEditor";

const start = () => ({
  ...blankUtility(),
  consumptions: [{ label: "Heizung", quantity: 9870, unit: "kWh", quote: "9.870 kWh", page: 1 }],
});

function Harness({ initial }: { initial: ReturnType<typeof start> }) {
  const [u, setU] = useState(initial);
  return (
    <>
      <ConsumptionEditor utility={u} onChange={setU} />
      <output data-testid="json">{JSON.stringify(u.consumptions)}</output>
    </>
  );
}

it("shows each usage figure with name, amount and unit", () => {
  render(<Harness initial={start()} />);
  expect(screen.getByLabelText("Usage 1 name")).toHaveValue("Heizung");
  expect(screen.getByLabelText("Usage 1 amount")).toHaveValue(9870);
  expect(screen.getByLabelText("Usage 1 unit")).toHaveValue("kWh");
});

it("edits, adds and removes rows, keeping the quote of rows it did not touch", async () => {
  render(<Harness initial={start()} />);
  await userEvent.clear(screen.getByLabelText("Usage 1 amount"));
  await userEvent.type(screen.getByLabelText("Usage 1 amount"), "9900");
  expect(screen.getByTestId("json")).toHaveTextContent('"quantity":9900');
  expect(screen.getByTestId("json")).toHaveTextContent('"quote":"9.870 kWh"');
  await userEvent.click(screen.getByRole("button", { name: "Add a usage figure" }));
  expect(screen.getByLabelText("Usage 2 unit")).toHaveValue("kWh");
  await userEvent.click(screen.getByRole("button", { name: "Remove usage 1" }));
  expect(screen.getByLabelText("Usage 1 name")).toHaveValue("");
});

it("says so when no usage was found", () => {
  render(<Harness initial={{ ...start(), consumptions: [] }} />);
  expect(screen.getByText(/No usage figures/)).toBeInTheDocument();
});

it("is not dropped when a stored letter is loaded into the form (and older letters get an empty list)", () => {
  expect(parseExtraction(EXTRACTION)?.utility?.consumptions).toEqual(EXTRACTION.utility.consumptions);
  const old = JSON.parse(JSON.stringify(EXTRACTION));
  delete old.utility.consumptions;
  expect(parseExtraction(old)?.utility?.consumptions).toEqual([]);
});
