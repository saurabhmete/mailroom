import { parseExtraction } from "./extraction";
import { extraction } from "../test-fixtures";

it("keeps the labelled cost lines when a stored extraction is loaded for editing", () => {
  const parsed = parseExtraction(extraction)!;
  expect(parsed.utility!.line_items).toEqual(extraction.utility.line_items);
});

it("loads older extractions that have no labelled lines", () => {
  const old = JSON.parse(JSON.stringify(extraction));
  delete old.utility.line_items;
  const parsed = parseExtraction(old)!;
  expect(parsed.utility!.line_items).toEqual([]);
  expect(parsed.utility!.line_item_amounts).toEqual([176.4, 288.1, 389.7]);
});
