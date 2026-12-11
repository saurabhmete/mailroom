import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";

import { api, type components } from "../api/client";
import { Alert, Button, Card, Spinner } from "../components/ui";
import { KIND_LABEL, WARNING_TEXT, dueLabel, daysUntil, formatDate } from "../lib/labels";

type Deadline = components["schemas"]["DeadlineOut"];
type Status = "open" | "done" | "dismissed";
type Action = "done" | "dismiss" | "reopen" | "arm-reminders";

const TABS: { key: Status; label: string }[] = [
  { key: "open", label: "Open" },
  { key: "done", label: "Done" },
  { key: "dismissed", label: "Dismissed" },
];

export function Due() {
  const [status, setStatus] = useState<Status>("open");
  const queryClient = useQueryClient();

  const list = useQuery({
    queryKey: ["deadlines", status],
    queryFn: async () => {
      const { data } = await api.GET("/deadlines", { params: { query: { status, limit: 100 } } });
      if (!data) throw new Error("Could not load deadlines.");
      return data;
    },
  });

  const act = useMutation({
    mutationFn: async ({ id, action }: { id: string; action: Action }) => {
      const params = { params: { path: { deadline_id: id } } };
      const { response } =
        action === "done" ? await api.POST("/deadlines/{deadline_id}/done", params)
        : action === "dismiss" ? await api.POST("/deadlines/{deadline_id}/dismiss", params)
        : action === "reopen" ? await api.POST("/deadlines/{deadline_id}/reopen", params)
        : await api.POST("/deadlines/{deadline_id}/arm-reminders", params);
      if (!response.ok) throw new Error("That did not work. Please try again.");
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["deadlines"] });
      await queryClient.invalidateQueries({ queryKey: ["document"] });
    },
  });

  const items = list.data?.items ?? [];
  const groups =
    status === "open"
      ? [
          { title: "Overdue", items: items.filter((d) => daysUntil(d.due_date) < 0) },
          { title: "Next 7 days", items: items.filter((d) => daysUntil(d.due_date) >= 0 && daysUntil(d.due_date) <= 7) },
          { title: "Later", items: items.filter((d) => daysUntil(d.due_date) > 7) },
        ]
      : [{ title: "", items }];

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <h1 className="text-2xl font-bold">Due</h1>

      <div role="tablist" aria-label="Which deadlines" className="flex gap-2">
        {TABS.map((t) => (
          <button
            key={t.key}
            role="tab"
            aria-selected={status === t.key}
            onClick={() => setStatus(t.key)}
            className={`min-h-9 rounded-full px-4 text-sm font-medium ${
              status === t.key
                ? "bg-brand-700 text-white"
                : "bg-white text-slate-700 ring-1 ring-slate-300 dark:bg-slate-900 dark:text-slate-200 dark:ring-slate-700"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {list.isPending && <Spinner label="Loading deadlines" />}
      {list.isError && (
        <Alert>
          Could not load deadlines.{" "}
          <button className="font-semibold underline" onClick={() => list.refetch()}>
            Try again
          </button>
        </Alert>
      )}
      {act.isError && <Alert>{act.error.message}</Alert>}
      {list.isSuccess && items.length === 0 && (
        <Card className="text-center">
          <p className="font-semibold">{status === "open" ? "Nothing is due." : "Nothing here."}</p>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
            {status === "open" ? "Deadlines from confirmed letters show up here." : "Nothing has been marked this way yet."}
          </p>
        </Card>
      )}

      {groups
        .filter((g) => g.items.length > 0)
        .map((g) => (
          <section key={g.title || status} aria-label={g.title || status} className="space-y-2">
            {g.title && (
              <h2 className={`text-sm font-semibold uppercase tracking-wide ${g.title === "Overdue" ? "text-red-700 dark:text-red-300" : "text-slate-500"}`}>
                {g.title}
              </h2>
            )}
            <ul className="space-y-3">
              {g.items.map((d) => (
                <li key={d.id}>
                  <DeadlineCard
                    deadline={d}
                    busy={act.isPending && act.variables?.id === d.id}
                    onAct={(action) => act.mutate({ id: d.id, action })}
                  />
                </li>
              ))}
            </ul>
          </section>
        ))}
    </div>
  );
}

function DeadlineCard({ deadline: d, busy, onAct }: { deadline: Deadline; busy: boolean; onAct: (a: Action) => void }) {
  const days = daysUntil(d.due_date);
  const over = d.status === "open" && days < 0;
  return (
    <Card className="space-y-2 !p-4">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="font-semibold">{d.description || KIND_LABEL[d.kind] || "Deadline"}</p>
          <p className="text-sm text-slate-600 dark:text-slate-300">
            {KIND_LABEL[d.kind] ?? d.kind} ·{" "}
            <Link to={`/documents/${d.document_id}`} className="font-medium text-brand-700 underline dark:text-brand-500">
              {d.sender ?? "Open the letter"}
            </Link>
          </p>
        </div>
        <div className="shrink-0 text-right">
          <p className="font-semibold">{formatDate(d.due_date)}</p>
          {d.status === "open" && (
            <p className={`text-sm font-medium ${over ? "text-red-700 dark:text-red-300" : days <= 7 ? "text-amber-700 dark:text-amber-300" : "text-slate-500"}`}>
              {dueLabel(days)}
            </p>
          )}
        </div>
      </div>

      {d.warnings.map((w) => (
        <p key={w} className="text-sm text-amber-800 dark:text-amber-300">
          {WARNING_TEXT[w] ?? w}
        </p>
      ))}
      {d.status === "open" && !over && (
        <p className="text-sm text-slate-500 dark:text-slate-400">{d.reminders_armed ? "Reminders are on." : "No reminders will be sent."}</p>
      )}

      <div className="flex flex-wrap gap-2 pt-1">
        {d.status === "open" && (
          <>
            <Button className="min-h-10" busy={busy} onClick={() => onAct("done")}>
              Mark done
            </Button>
            <Button className="min-h-10" variant="secondary" disabled={busy} onClick={() => onAct("dismiss")}>
              Dismiss
            </Button>
            {!d.reminders_armed && !over && (
              <Button className="min-h-10" variant="secondary" disabled={busy} onClick={() => onAct("arm-reminders")}>
                Remind me anyway
              </Button>
            )}
          </>
        )}
        {d.status !== "open" && (
          <Button className="min-h-10" variant="secondary" busy={busy} onClick={() => onAct("reopen")}>
            Reopen
          </Button>
        )}
      </div>
    </Card>
  );
}
