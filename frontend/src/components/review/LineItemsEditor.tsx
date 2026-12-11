import type { Extraction } from "../../lib/extraction";
import { Button, Field } from "../ui";

type Utility = NonNullable<Extraction["utility"]>;

/** The cost lines of a statement. Each becomes a cost record (and a bar in the cost history) when the letter is
 *  confirmed, so a wrong label or amount here is worth fixing now. `line_item_amounts` is kept in step with the rows. */
export function LineItemsEditor({ utility, onChange }: { utility: Utility; onChange: (next: Utility) => void }) {
  const items = utility.line_items;
  const update = (next: Utility["line_items"]) =>
    onChange({ ...utility, line_items: next, line_item_amounts: next.map((i) => i.amount_eur) });

  if (items.length === 0) {
    const legacy = utility.line_item_amounts.length;
    return (
      <div className="space-y-2">
        <h3 className="text-sm font-medium">Cost lines</h3>
        {legacy > 0 && (
          <p className="text-xs text-slate-500 dark:text-slate-400">
            {legacy} cost line{legacy === 1 ? "" : "s"} read without names (this letter was read before names were recorded). Only
            the totals will go into the cost history.
          </p>
        )}
        <Button variant="secondary" onClick={() => update([{ label: "", amount_eur: 0 }])}>
          Add a cost line
        </Button>
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <h3 className="text-sm font-medium">Cost lines ({items.length})</h3>
      <ul className="space-y-3">
        {items.map((item, index) => (
          <li key={index} className="grid grid-cols-[1fr_7rem_auto] items-end gap-2">
            <Field
              label={`Cost line ${index + 1} name`}
              value={item.label}
              onChange={(e) => update(items.map((x, i) => (i === index ? { ...x, label: e.target.value } : x)))}
            />
            <Field
              label={`Cost line ${index + 1} amount`}
              type="number"
              step="0.01"
              inputMode="decimal"
              value={item.amount_eur}
              onChange={(e) => update(items.map((x, i) => (i === index ? { ...x, amount_eur: Number(e.target.value) } : x)))}
            />
            <Button variant="secondary" aria-label={`Remove cost line ${index + 1}`} onClick={() => update(items.filter((_, i) => i !== index))}>
              Remove
            </Button>
          </li>
        ))}
      </ul>
      <Button variant="secondary" onClick={() => update([...items, { label: "", amount_eur: 0 }])}>
        Add a cost line
      </Button>
    </div>
  );
}
