import { useMutation, useQueryClient } from "@tanstack/react-query";

import { api, type components } from "../api/client";
import { SummaryTranslation } from "../components/SummaryTranslation";
import { Alert, Button, Card } from "../components/ui";
import { parseExtraction } from "../lib/extraction";
import { KIND_LABEL, WARNING_TEXT, formatDate, isPast } from "../lib/labels";

type Detail = components["schemas"]["DocumentDetail"];
type Dropped = components["schemas"]["DroppedOut"];

const eur = (n: number | null) =>
  n === null ? "—" : new Intl.NumberFormat("de-DE", { style: "currency", currency: "EUR" }).format(n);

/** A confirmed letter: what was approved, the deadlines it created (with what the engine said about each), and a way back. */
export function Confirmed({ doc, dropped }: { doc: Detail; dropped: Dropped[] }) {
  const queryClient = useQueryClient();
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["document", doc.id] });
  const facts = parseExtraction(doc.reviewed ?? doc.extraction);

  const reopen = useMutation({
    mutationFn: async () => {
      const { response } = await api.POST("/documents/{document_id}/reopen", { params: { path: { document_id: doc.id } } });
      if (!response.ok) throw new Error("Could not reopen this letter.");
    },
    onSuccess: async () => {
      await refresh();
      await queryClient.invalidateQueries({ queryKey: ["documents"] });
    },
  });

  const arm = useMutation({
    mutationFn: async (deadlineId: string) => {
      const { response } = await api.POST("/deadlines/{deadline_id}/arm-reminders", { params: { path: { deadline_id: deadlineId } } });
      if (!response.ok) throw new Error("Could not turn reminders on.");
    },
    onSuccess: refresh,
  });

  return (
    <div className="space-y-4">
      {dropped.length > 0 && (
        <Alert>
          These dates were ignored because they are not real calendar dates: {dropped.map((d) => d.date_text).join(", ")}.
        </Alert>
      )}

      {facts?.summary_en && (
        <Card>
          <h2 className="mb-1 text-sm font-semibold uppercase tracking-wide text-slate-500">Summary</h2>
          <p>{facts.summary_en}</p>
        </Card>
      )}
      {facts?.summary_en && <SummaryTranslation doc={doc} />}

      {facts?.utility && (
        <Card>
          <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-slate-500">Utility statement</h2>
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
            <dt className="text-slate-500">Period</dt>
            <dd>
              {formatDate(facts.utility.period_start.value) || "—"} to {formatDate(facts.utility.period_end.value) || "—"}
            </dd>
            <dt className="text-slate-500">Total costs</dt>
            <dd>{eur(facts.utility.total_costs_eur.value ?? null)}</dd>
            <dt className="text-slate-500">Prepayments</dt>
            <dd>{eur(facts.utility.prepayments_eur.value ?? null)}</dd>
            <dt className="text-slate-500">Balance</dt>
            <dd className="font-semibold">
              {eur(facts.utility.balance_eur.value ?? null)}
              {facts.utility.balance_direction === "owed" && " owed"}
              {facts.utility.balance_direction === "credit" && " credit"}
            </dd>
          </dl>
        </Card>
      )}

      {facts?.health && (
        <Card>
          <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-slate-500">Health insurance change</h2>
          <p>
            {facts.health.old_rate.value ?? "—"} → <strong>{facts.health.new_rate.value ?? "—"}</strong> from{" "}
            {formatDate(facts.health.effective_date.value) || "—"}
          </p>
        </Card>
      )}

      {facts?.tax && (
        <Card>
          <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-slate-500">Tax notice</h2>
          <p>
            {facts.tax.tax_year ?? "—"}: {facts.tax.outcome ?? "outcome not stated"} of{" "}
            <strong>{eur(facts.tax.amount_eur.value ?? null)}</strong>
          </p>
        </Card>
      )}

      <Card className="space-y-3">
        <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-500">Deadlines</h2>
        {doc.deadlines.length === 0 && <p className="text-sm text-slate-600 dark:text-slate-300">This letter has no deadlines.</p>}
        {doc.deadlines.map((d) => (
          <div key={d.id} className="space-y-1 rounded-xl border border-slate-200 p-3 dark:border-slate-700">
            <div className="flex justify-between gap-3">
              <span className="font-medium">{d.description || KIND_LABEL[d.kind]}</span>
              <span className="shrink-0 font-semibold">{formatDate(d.due_date)}</span>
            </div>
            {d.warnings.map((w) => (
              <p key={w} className="text-sm text-amber-800 dark:text-amber-300">
                {WARNING_TEXT[w] ?? w}
              </p>
            ))}
            {/* A date that has passed gets no reminders, so say nothing about them rather than something untrue. */}
            {d.status === "open" && d.reminders_armed && !isPast(d.due_date) && (
              <p className="text-sm text-emerald-700 dark:text-emerald-300">Reminders are on.</p>
            )}
            {d.status === "open" && !d.reminders_armed && !isPast(d.due_date) && (
              <Button variant="secondary" className="min-h-9" busy={arm.isPending && arm.variables === d.id} onClick={() => arm.mutate(d.id)}>
                Remind me anyway
              </Button>
            )}
            {d.status !== "open" && <p className="text-sm text-slate-500">{d.status === "done" ? "Done." : "Dismissed."}</p>}
          </div>
        ))}
        {arm.isError && <Alert>Could not turn reminders on. Please try again.</Alert>}
      </Card>

      <Card className="space-y-2">
        <p className="text-sm text-slate-600 dark:text-slate-300">
          Found a mistake? Reopening takes this letter back to review. Its open deadlines are removed until you confirm it again;
          ones you marked done or dismissed are kept.
        </p>
        <Button variant="secondary" busy={reopen.isPending} onClick={() => reopen.mutate()} className="w-full">
          Reopen to edit
        </Button>
        {reopen.isError && <Alert>Could not reopen this letter.</Alert>}
      </Card>
    </div>
  );
}
