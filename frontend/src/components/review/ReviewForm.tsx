import type { components } from "../../api/client";
import { withBlockFor, DOC_TYPES, type Extraction } from "../../lib/extraction";
import { docTypeLabel } from "../../lib/labels";
import { Card, Select, Textarea } from "../ui";
import { DeadlinesEditor } from "./DeadlinesEditor";
import { ConsumptionEditor } from "./ConsumptionEditor";
import { LineItemsEditor } from "./LineItemsEditor";
import { SourcedNumber, SourcedText } from "./fields";

type Preview = components["schemas"]["DeadlinePreview"];

type Props = {
  draft: Extraction;
  onChange: (next: Extraction) => void;
  preview: Preview | null | undefined;
  onShowPage: (page: number) => void;
};

export function ReviewForm({ draft, onChange, preview, onShowPage }: Props) {
  const set = (patch: Partial<Extraction>) => onChange({ ...draft, ...patch });
  return (
    <div className="space-y-4">
      <Card className="space-y-4">
        <h2 className="text-lg font-semibold">The letter</h2>
        <Select label="Type" value={draft.doc_type} onChange={(e) => onChange(withBlockFor({ ...draft, doc_type: e.target.value as Extraction["doc_type"] }))}>
          {DOC_TYPES.map((t) => (
            <option key={t} value={t}>
              {docTypeLabel(t)}
            </option>
          ))}
        </Select>
        <SourcedText label="Sender" field={draft.sender} onChange={(sender) => set({ sender })} onShowPage={onShowPage} />
        <SourcedText label="Letter date" type="date" field={draft.letter_date} onChange={(letter_date) => set({ letter_date })} onShowPage={onShowPage} />
        <Textarea label="Summary" value={draft.summary_en} onChange={(e) => set({ summary_en: e.target.value })} />
      </Card>

      {draft.doc_type === "utility_statement" && draft.utility && (
        <Card className="space-y-4">
          <h2 className="text-lg font-semibold">Utility statement</h2>
          <SourcedText label="Period start" type="date" field={draft.utility.period_start} onShowPage={onShowPage} onChange={(f) => set({ utility: { ...draft.utility!, period_start: f } })} />
          <SourcedText label="Period end" type="date" field={draft.utility.period_end} onShowPage={onShowPage} onChange={(f) => set({ utility: { ...draft.utility!, period_end: f } })} />
          <SourcedNumber label="Total costs (EUR)" field={draft.utility.total_costs_eur} onShowPage={onShowPage} onChange={(f) => set({ utility: { ...draft.utility!, total_costs_eur: f } })} />
          <SourcedNumber label="Prepayments (EUR)" field={draft.utility.prepayments_eur} onShowPage={onShowPage} onChange={(f) => set({ utility: { ...draft.utility!, prepayments_eur: f } })} />
          <SourcedNumber label="Balance, as printed (EUR)" field={draft.utility.balance_eur} onShowPage={onShowPage} onChange={(f) => set({ utility: { ...draft.utility!, balance_eur: f } })} />
          <Select
            label="Balance direction"
            value={draft.utility.balance_direction ?? ""}
            onChange={(e) => set({ utility: { ...draft.utility!, balance_direction: (e.target.value || null) as "owed" | "credit" | null } })}
            hint="Owed: you have to pay it. Credit: you get money back."
          >
            <option value="">Not stated</option>
            <option value="owed">Owed (Nachzahlung)</option>
            <option value="credit">Credit (Guthaben)</option>
          </Select>
          <LineItemsEditor utility={draft.utility} onChange={(utility) => set({ utility })} />
          <ConsumptionEditor utility={draft.utility} onChange={(utility) => set({ utility })} />
        </Card>
      )}

      {draft.doc_type === "health_insurance_premium_change" && draft.health && (
        <Card className="space-y-4">
          <h2 className="text-lg font-semibold">Health insurance change</h2>
          <SourcedText label="Old rate" field={draft.health.old_rate} onShowPage={onShowPage} onChange={(f) => set({ health: { ...draft.health!, old_rate: f } })} />
          <SourcedText label="New rate" field={draft.health.new_rate} onShowPage={onShowPage} onChange={(f) => set({ health: { ...draft.health!, new_rate: f } })} />
          <SourcedText label="Effective from" type="date" field={draft.health.effective_date} onShowPage={onShowPage} onChange={(f) => set({ health: { ...draft.health!, effective_date: f } })} />
        </Card>
      )}

      {draft.doc_type === "tax_notice" && draft.tax && (
        <Card className="space-y-4">
          <h2 className="text-lg font-semibold">Tax notice</h2>
          <TaxYear value={draft.tax.tax_year ?? null} onChange={(tax_year) => set({ tax: { ...draft.tax!, tax_year } })} />
          <Select label="Outcome" value={draft.tax.outcome ?? ""} onChange={(e) => set({ tax: { ...draft.tax!, outcome: (e.target.value || null) as "refund" | "payment" | "zero" | null } })}>
            <option value="">Not stated</option>
            <option value="refund">Refund (you get money back)</option>
            <option value="payment">Payment (you have to pay)</option>
            <option value="zero">Nothing to pay or get back</option>
          </Select>
          <SourcedNumber label="Amount, as printed (EUR)" field={draft.tax.amount_eur} onShowPage={onShowPage} onChange={(f) => set({ tax: { ...draft.tax!, amount_eur: f } })} />
        </Card>
      )}

      <DeadlinesEditor
        deadlines={draft.deadlines}
        onChange={(deadlines) => set({ deadlines })}
        preview={preview?.deadlines}
        dropped={preview?.dropped}
        onShowPage={onShowPage}
      />
    </div>
  );
}

function TaxYear({ value, onChange }: { value: number | null; onChange: (year: number | null) => void }) {
  return (
    <div>
      <label htmlFor="tax-year" className="mb-1 block text-sm font-medium text-slate-700 dark:text-slate-200">
        Tax year
      </label>
      <input
        id="tax-year"
        type="number"
        inputMode="numeric"
        value={value ?? ""}
        onChange={(e) => onChange(e.target.value === "" ? null : Number(e.target.value))}
        className="block min-h-11 w-full rounded-lg border-0 bg-white px-3 text-base text-slate-900 shadow-sm ring-1 ring-slate-300 focus:ring-2 focus:ring-brand-600 dark:bg-slate-900 dark:text-slate-100 dark:ring-slate-600"
      />
    </div>
  );
}
