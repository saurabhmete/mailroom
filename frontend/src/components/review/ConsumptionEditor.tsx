import type { Extraction } from "../../lib/extraction";
import { Button, Field } from "../ui";

type Utility = NonNullable<Extraction["utility"]>;
type Row = Utility["consumptions"][number];

const blank = (): Row => ({ label: "", quantity: 0, unit: "kWh", quote: "", page: 1 });

/** What the statement says was used (kWh, m³, ...). Each row becomes a usage record when the letter is confirmed, kept
 *  apart from the euro amounts. Rows the model read carry their quote and page; rows added here have none. */
export function ConsumptionEditor({ utility, onChange }: { utility: Utility; onChange: (next: Utility) => void }) {
  const rows = utility.consumptions;
  const update = (next: Row[]) => onChange({ ...utility, consumptions: next });
  const patch = (index: number, change: Partial<Row>) => update(rows.map((r, i) => (i === index ? { ...r, ...change } : r)));

  return (
    <div className="space-y-3">
      <h3 className="text-sm font-medium">Usage ({rows.length})</h3>
      {rows.length === 0 && (
        <p className="text-xs text-slate-500 dark:text-slate-400">No usage figures (such as kWh or m³) were found on this statement.</p>
      )}
      <ul className="space-y-3">
        {rows.map((row, index) => (
          <li key={index} className="grid grid-cols-[1fr_6rem_5rem_auto] items-end gap-2">
            <Field label={`Usage ${index + 1} name`} value={row.label} onChange={(e) => patch(index, { label: e.target.value })} />
            <Field
              label={`Usage ${index + 1} amount`}
              type="number"
              step="any"
              inputMode="decimal"
              value={row.quantity}
              onChange={(e) => patch(index, { quantity: Number(e.target.value) })}
            />
            <Field label={`Usage ${index + 1} unit`} value={row.unit} onChange={(e) => patch(index, { unit: e.target.value })} />
            <Button variant="secondary" aria-label={`Remove usage ${index + 1}`} onClick={() => update(rows.filter((_, i) => i !== index))}>
              Remove
            </Button>
          </li>
        ))}
      </ul>
      <Button variant="secondary" onClick={() => update([...rows, blank()])}>
        Add a usage figure
      </Button>
    </div>
  );
}
