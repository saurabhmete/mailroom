import type { components } from "../../api/client";
import { DEADLINE_KINDS, type DeadlineDraft } from "../../lib/extraction";
import { KIND_LABEL, WARNING_TEXT, formatDate } from "../../lib/labels";
import { Alert, Button, Card, Field, Select, Textarea } from "../ui";
import { Source } from "./fields";

type PreviewItem = components["schemas"]["PreviewItem"];
type Dropped = components["schemas"]["DroppedOut"];

type Props = {
  deadlines: DeadlineDraft[];
  onChange: (next: DeadlineDraft[]) => void;
  preview: PreviewItem[] | undefined;
  dropped: Dropped[] | undefined;
  onShowPage: (page: number) => void;
};

/** The dates the letter says you must act by. Each one shows what confirming would do with it, from the deadline
 *  engine (the same rules the server applies on confirm), so a bad date is fixed now, not after reminders are set. */
export function DeadlinesEditor({ deadlines, onChange, preview, dropped, onShowPage }: Props) {
  const update = (index: number, patch: Partial<DeadlineDraft>) =>
    onChange(deadlines.map((d, i) => (i === index ? { ...d, ...patch } : d)));

  return (
    <Card className="space-y-4">
      <div>
        <h2 className="text-lg font-semibold">Deadlines</h2>
        <p className="text-sm text-slate-600 dark:text-slate-300">
          Only dates printed in the letter that you must act by. Remove anything that is not a deadline.
        </p>
      </div>

      {deadlines.length === 0 && <p className="text-sm text-slate-600 dark:text-slate-300">No deadlines found in this letter.</p>}

      {deadlines.map((deadline, index) => {
        const verdict = preview?.find((p) => p.kind === deadline.kind && p.due_date === deadline.date);
        return (
          <fieldset key={index} className="space-y-3 rounded-xl border border-slate-200 p-3 dark:border-slate-700">
            <legend className="px-1 text-sm font-semibold">Deadline {index + 1}</legend>
            <Select label="Kind" value={deadline.kind} onChange={(e) => update(index, { kind: e.target.value as DeadlineDraft["kind"] })}>
              {DEADLINE_KINDS.map((k) => (
                <option key={k} value={k}>
                  {KIND_LABEL[k]}
                </option>
              ))}
            </Select>
            <Field label="Date" type="date" value={deadline.date} onChange={(e) => update(index, { date: e.target.value })} required />
            <Textarea label="What to do" rows={2} value={deadline.description} onChange={(e) => update(index, { description: e.target.value })} />
            <p className="text-xs text-slate-500 dark:text-slate-400">
              <Source quote={deadline.quote} page={deadline.page} onShowPage={onShowPage} />
            </p>
            {verdict && <Verdict item={verdict} />}
            <Button variant="secondary" className="min-h-9" onClick={() => onChange(deadlines.filter((_, i) => i !== index))}>
              Remove deadline {index + 1}
            </Button>
          </fieldset>
        );
      })}

      {dropped && dropped.length > 0 && (
        <Alert>
          These dates cannot be real calendar dates and will be ignored:{" "}
          {dropped.map((d) => d.date_text).join(", ")}. Fix or remove them above.
        </Alert>
      )}

      <Button
        variant="secondary"
        onClick={() =>
          onChange([...deadlines, { kind: "other", date: "", description: "", quote: "Added by hand", page: 1 }])
        }
      >
        Add a deadline
      </Button>
    </Card>
  );
}

function Verdict({ item }: { item: PreviewItem }) {
  if (item.warnings.length === 0) {
    return (
      <p className="rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-900 dark:bg-emerald-950 dark:text-emerald-200">
        Reminders will be sent before {formatDate(item.due_date)}.
      </p>
    );
  }
  return (
    <div className="space-y-1 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900 dark:bg-amber-950 dark:text-amber-200">
      {item.warnings.map((w) => (
        <p key={w}>{WARNING_TEXT[w] ?? w}</p>
      ))}
      <p className="font-medium">No reminders will be sent for it unless you turn them on after confirming.</p>
    </div>
  );
}
