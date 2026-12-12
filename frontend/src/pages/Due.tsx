import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";

import { api, type components } from "../api/client";
import { Alert, Button, PageHeader, Segmented, Spinner } from "../components/ui";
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

  const overdue = status === "open" ? items.filter((d) => daysUntil(d.due_date) < 0).length : 0;
  const lede =
    status !== "open" ? undefined
    : list.isSuccess && items.length === 0 ? undefined
    : overdue > 0 ? `${overdue} overdue.`
    : list.isSuccess ? `${items.length} open, soonest first.` : undefined;

  return (
    <div className="space-y-5">
      <PageHeader title="Due" lede={lede} />

      <Segmented label="Which deadlines" value={status} onChange={setStatus} options={TABS.map((t) => ({ value: t.key, label: t.label }))} />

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
        <div className="px-1 py-10">
          <p className="font-serif text-xl">{status === "open" ? "Nothing is due." : "Nothing here."}</p>
          <p className="mt-1 max-w-sm text-ink-2">
            {status === "open" ? "Deadlines from confirmed letters show up here, soonest first." : "Nothing has been marked this way yet."}
          </p>
        </div>
      )}

      {groups
        .filter((g) => g.items.length > 0)
        .map((g) => (
          <section key={g.title || status} aria-label={g.title || status}>
            {g.title && <h2 className={`section-label ${g.title === "Overdue" ? "!text-danger" : ""}`}>{g.title}</h2>}
            <ul className="group">
              {g.items.map((d) => (
                <li key={d.id}>
                  <DeadlineRow deadline={d} busy={act.isPending && act.variables?.id === d.id} onAct={(action) => act.mutate({ id: d.id, action })} />
                </li>
              ))}
            </ul>
          </section>
        ))}
    </div>
  );
}

/** The days left are the biggest thing in the row, because that is the question this screen answers. */
function DeadlineRow({ deadline: d, busy, onAct }: { deadline: Deadline; busy: boolean; onAct: (a: Action) => void }) {
  const days = daysUntil(d.due_date);
  const open = d.status === "open";
  const over = open && days < 0;
  const tone = over ? "text-danger" : open && days <= 7 ? "text-warn" : "text-ink";
  return (
    <div className="flex gap-4 px-4 py-4">
      <div className={`num w-14 shrink-0 text-center ${open ? tone : "text-ink-3"}`}>
        {open ? (
          <>
            <p className="font-serif text-[1.75rem] font-medium leading-none">{days === 0 ? "0" : Math.abs(days)}</p>
            <p className="mt-1 text-[0.75rem]">{over ? (days === -1 ? "day late" : "days late") : days === 1 ? "day" : "days"}</p>
          </>
        ) : (
          <p className="pt-1 text-[0.8125rem]">{d.status === "done" ? "Done" : "Skipped"}</p>
        )}
      </div>
      <div className="min-w-0 flex-1">
        <p className="font-medium leading-snug">{d.description || KIND_LABEL[d.kind] || "Deadline"}</p>
        <p className="mt-0.5 text-sm text-ink-2">
          {KIND_LABEL[d.kind] ?? d.kind} · {formatDate(d.due_date)} ·{" "}
          <Link to={`/documents/${d.document_id}`} className="text-accent underline decoration-accent/40 underline-offset-2">
            {d.sender ?? "Open the letter"}
          </Link>
        </p>
        {d.warnings.map((w) => (
          <p key={w} className="mt-1 text-sm text-warn">
            {WARNING_TEXT[w] ?? w}
          </p>
        ))}
        {open && (
          <p className="mt-1 text-[0.8125rem] text-ink-3">
            <span>{dueLabel(days)}</span>
            {!over && (
              <>
                <span aria-hidden> · </span>
                <span>{d.reminders_armed ? "Reminders are on." : "No reminders will be sent."}</span>
              </>
            )}
          </p>
        )}
        <div className="mt-3 flex flex-wrap gap-2">
          {open ? (
            <>
              <Button className="min-h-10" variant="secondary" busy={busy} onClick={() => onAct("done")}>
                Mark done
              </Button>
              <Button className="min-h-10 !text-ink-2" variant="quiet" disabled={busy} onClick={() => onAct("dismiss")}>
                Dismiss
              </Button>
              {!d.reminders_armed && !over && (
                <Button className="min-h-10" variant="quiet" disabled={busy} onClick={() => onAct("arm-reminders")}>
                  Remind me anyway
                </Button>
              )}
            </>
          ) : (
            <Button className="min-h-10" variant="secondary" busy={busy} onClick={() => onAct("reopen")}>
              Reopen
            </Button>
          )}
        </div>
      </div>
    </div>
  );
}
