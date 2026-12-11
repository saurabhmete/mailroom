import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { api, type components } from "../api/client";
import { StatusPill } from "../components/StatusPill";
import { SummaryTranslation } from "../components/SummaryTranslation";
import { Alert, Button, Card, Spinner } from "../components/ui";
import { Confirmed } from "./Confirmed";
import { Review } from "./Review";
import { docTypeLabel, formatDate, friendlyError, isPending, isStale } from "../lib/labels";

type Detail = components["schemas"]["DocumentDetail"];

/** The facts as the person should see them: what a human approved if there is such a version, else what the model read. */
function facts(doc: Detail) {
  const source = (doc.reviewed ?? doc.extraction ?? {}) as Record<string, unknown>;
  const value = (key: string) => {
    const node = source[key];
    return node && typeof node === "object" ? ((node as { value?: unknown }).value as string | null | undefined) : null;
  };
  return {
    sender: value("sender") ?? null,
    letterDate: value("letter_date") ?? null,
    summary: typeof source.summary_en === "string" ? source.summary_en : null,
  };
}

export function Letter() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [confirmingDelete, setConfirmingDelete] = useState(false);
  const [dropped, setDropped] = useState<components["schemas"]["DroppedOut"][]>([]);

  const query = useQuery({
    queryKey: ["document", id],
    queryFn: async () => {
      const { data, response } = await api.GET("/documents/{document_id}", { params: { path: { document_id: id } } });
      if (response.status === 404) return null;
      if (!data) throw new Error("Could not load this letter.");
      return data;
    },
    // Poll while the server is still reading the letter; stop once it has a result.
    refetchInterval: (q) => (q.state.data && isPending(q.state.data.status) ? 3000 : false),
  });

  const retry = useMutation({
    mutationFn: async () => {
      const { response } = await api.POST("/documents/{document_id}/retry", { params: { path: { document_id: id } } });
      if (!response.ok) throw new Error("Could not retry.");
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["document", id] }),
  });

  const remove = useMutation({
    mutationFn: async () => {
      const { response } = await api.DELETE("/documents/{document_id}", { params: { path: { document_id: id } } });
      if (!response.ok) throw new Error("Could not delete.");
    },
    onSuccess: async () => {
      queryClient.removeQueries({ queryKey: ["document", id] });
      await queryClient.invalidateQueries({ queryKey: ["documents"] });
      navigate("/", { replace: true });
    },
  });

  if (query.isPending) return <Spinner label="Loading" />;
  if (query.isError) return <Alert>Could not load this letter.</Alert>;
  const doc = query.data;
  if (!doc) {
    return (
      <Card>
        <p className="font-semibold">Letter not found.</p>
        <Link to="/" className="text-brand-700 dark:text-brand-500">
          Back to the inbox
        </Link>
      </Card>
    );
  }

  const { sender, letterDate, summary } = facts(doc);
  const title = sender ?? (isPending(doc.status) ? "Reading your letter…" : "Letter");

  const reviewing = doc.status === "needs_review";
  return (
    <div className={`mx-auto space-y-4 ${reviewing ? "max-w-6xl" : "max-w-3xl"}`}>
      <Link to="/" className="text-sm font-medium text-brand-700 dark:text-brand-500">
        ← Inbox
      </Link>
      <div className="flex items-start justify-between gap-3">
        <h1 className="text-2xl font-bold">{title}</h1>
        <StatusPill status={doc.status} />
      </div>
      <p className="text-sm text-slate-600 dark:text-slate-300">
        {[doc.doc_type ? docTypeLabel(doc.doc_type) : null, formatDate(letterDate) || null].filter(Boolean).join(" · ")}
        {doc.is_synthetic && <span className="ml-2 rounded bg-slate-200 px-1.5 py-0.5 text-xs dark:bg-slate-800">test data</span>}
      </p>

      {isPending(doc.status) && !isStale(doc.updated_at) && (
        <Alert tone="info">
          Mailroom is reading your letter. This usually takes under a minute; you can leave this screen and come back.
        </Alert>
      )}
      {isPending(doc.status) && isStale(doc.updated_at) && (
        <Alert>
          This letter has been waiting much longer than usual, so something probably went wrong on the server. Delete it
          below and send it again; if that keeps happening, tell your administrator.
        </Alert>
      )}

      {doc.status === "failed" && (
        <Card className="space-y-3">
          <p className="font-semibold text-red-700 dark:text-red-300">This letter could not be read.</p>
          {doc.error && <p className="text-sm">{friendlyError(doc.error)}</p>}
          <Button onClick={() => retry.mutate()} busy={retry.isPending} variant="secondary">
            Try again
          </Button>
          {retry.isError && <Alert>Could not retry. Please try again in a moment.</Alert>}
        </Card>
      )}

      {reviewing && <Review doc={doc} onConfirmed={setDropped} />}
      {doc.status === "confirmed" && <Confirmed doc={doc} dropped={dropped} />}

      {!reviewing && summary && doc.status !== "confirmed" && (
        <Card>
          <h2 className="mb-1 text-sm font-semibold uppercase tracking-wide text-slate-500">Summary</h2>
          <p>{summary}</p>
        </Card>
      )}
      {!reviewing && summary && doc.status !== "confirmed" && <SummaryTranslation doc={doc} />}

      {!reviewing && (
        <section aria-label="Pages">
          <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-slate-500">
            {doc.pages.length} {doc.pages.length === 1 ? "page" : "pages"}
          </h2>
          <div className="flex gap-3 overflow-x-auto pb-1">
            {doc.pages.map((page) => (
              <a key={page.page_number} href={page.url} target="_blank" rel="noreferrer" className="shrink-0">
                <img
                  src={`${page.url}/thumbnail?size=m`}
                  alt={`Page ${page.page_number}`}
                  loading="lazy"
                  className="h-48 rounded-lg bg-slate-200 ring-1 ring-slate-300 dark:bg-slate-800 dark:ring-slate-700"
                />
              </a>
            ))}
          </div>
        </section>
      )}

      <Card className="space-y-2">
        {!confirmingDelete ? (
          <Button variant="secondary" onClick={() => setConfirmingDelete(true)} className="w-full">
            Delete this letter
          </Button>
        ) : (
          <>
            <p className="text-sm">Delete this letter, its pages and its deadlines? This cannot be undone.</p>
            <div className="flex gap-3">
              <Button variant="secondary" onClick={() => setConfirmingDelete(false)} className="flex-1">
                Cancel
              </Button>
              <Button variant="danger" onClick={() => remove.mutate()} busy={remove.isPending} className="flex-1">
                Delete for good
              </Button>
            </div>
            {remove.isError && <Alert>Could not delete. Please try again.</Alert>}
          </>
        )}
      </Card>
    </div>
  );
}
