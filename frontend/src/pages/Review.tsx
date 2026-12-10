import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";

import { api, detailOf, type components } from "../api/client";
import { PageSheet, PageViewer } from "../components/PageViewer";
import { ReviewForm } from "../components/review/ReviewForm";
import { Alert, Button } from "../components/ui";
import { parseExtraction, problemsWith, sameExtraction, type Extraction } from "../lib/extraction";
import { useMediaQuery } from "../lib/useMediaQuery";

type Detail = components["schemas"]["DocumentDetail"];
type Dropped = components["schemas"]["DroppedOut"];

class Failure extends Error {}

/** Checking what the model read. The form edits a copy; "Save" stores it as the human-approved version (the model's
 *  original answer is never touched) and "Confirm" says "this is right", which is what creates deadlines and reminders. */
export function Review({ doc, onConfirmed }: { doc: Detail; onConfirmed: (dropped: Dropped[]) => void }) {
  const queryClient = useQueryClient();
  const baseline = useMemo(() => parseExtraction(doc.reviewed ?? doc.extraction), [doc.reviewed, doc.extraction]);
  const [draft, setDraft] = useState<Extraction | null>(baseline);
  const [viewPage, setViewPage] = useState(1);
  const [sheetOpen, setSheetOpen] = useState(false);
  const wide = useMediaQuery("(min-width: 768px)");

  const dirty = !sameExtraction(draft, baseline);
  const problems = draft ? problemsWith(draft) : [];

  // Warn before leaving the page with unsaved edits.
  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  // What confirming would do with the deadlines, asked of the server's engine shortly after the person stops typing.
  const [settled, setSettled] = useState(draft);
  useEffect(() => {
    const timer = setTimeout(() => setSettled(draft), 500);
    return () => clearTimeout(timer);
  }, [draft]);
  const preview = useQuery({
    queryKey: ["preview", doc.id, JSON.stringify(settled)],
    enabled: !!settled && problemsWith(settled).length === 0,
    queryFn: async () => {
      const { data } = await api.POST("/documents/{document_id}/deadline-preview", {
        params: { path: { document_id: doc.id } },
        body: settled!,
      });
      return data ?? null;
    },
    placeholderData: keepPreviousData,
    staleTime: 60_000,
  });

  async function store(body: Extraction) {
    const { response, error } = await api.PUT("/documents/{document_id}/review", { params: { path: { document_id: doc.id } }, body });
    if (!response.ok) throw new Failure(detailOf(error) ?? "The server did not accept these values.");
  }

  const save = useMutation({
    mutationFn: async () => store(draft!),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["document", doc.id] }),
  });

  const confirm = useMutation({
    mutationFn: async () => {
      if (dirty) await store(draft!); // confirm what is on screen, not what was saved last time
      const { data, error } = await api.POST("/documents/{document_id}/confirm", { params: { path: { document_id: doc.id } } });
      if (!data) throw new Failure(detailOf(error) ?? "Could not confirm this letter.");
      return data;
    },
    onSuccess: async (result) => {
      await queryClient.invalidateQueries({ queryKey: ["document", doc.id] });
      await queryClient.invalidateQueries({ queryKey: ["documents"] });
      onConfirmed(result.dropped_deadlines);
    },
  });

  if (!draft) {
    return <Alert>There is nothing to review yet: this letter has no extracted data.</Alert>;
  }

  const showPage = (page: number) => {
    setViewPage(Math.min(Math.max(page, 1), doc.pages.length));
    if (!wide) setSheetOpen(true);
  };
  const failure = (save.error ?? confirm.error) as Error | null;

  return (
    <div className="md:grid md:grid-cols-2 md:items-start md:gap-6">
      {wide && (
        <aside className="md:sticky md:top-4" aria-label="Letter pages">
          <PageViewer documentId={doc.id} pageCount={doc.pages.length} page={viewPage} onPageChange={setViewPage} />
        </aside>
      )}

      <div className="space-y-4">
        <Alert tone="info">
          Check each value against the letter. Tap &ldquo;Show on page&rdquo; to see where it came from. Nothing is final until
          you confirm.
        </Alert>

        <ReviewForm draft={draft} onChange={setDraft} preview={preview.data} onShowPage={showPage} />

        {problems.length > 0 && (
          <Alert>
            {problems.map((p) => (
              <p key={p}>{p}</p>
            ))}
          </Alert>
        )}
        {failure && <Alert>{failure.message}</Alert>}
        {save.isSuccess && !dirty && !failure && <p className="text-sm text-emerald-700 dark:text-emerald-300">Saved.</p>}

        <div className="sticky bottom-20 z-10 flex gap-3 rounded-xl border border-slate-200 bg-white/95 p-3 shadow-lg backdrop-blur md:bottom-4 dark:border-slate-700 dark:bg-slate-900/95">
          <Button variant="secondary" disabled={!dirty || problems.length > 0} busy={save.isPending} onClick={() => save.mutate()}>
            Save changes
          </Button>
          <Button className="flex-1" disabled={problems.length > 0} busy={confirm.isPending} onClick={() => confirm.mutate()}>
            {dirty ? "Save and confirm" : "Confirm"}
          </Button>
        </div>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Confirming creates the deadlines above and schedules their reminders. You can reopen a confirmed letter to correct it.
        </p>
      </div>

      {!wide && sheetOpen && (
        <PageSheet documentId={doc.id} pageCount={doc.pages.length} page={viewPage} onPageChange={setViewPage} onClose={() => setSheetOpen(false)} />
      )}
    </div>
  );
}
