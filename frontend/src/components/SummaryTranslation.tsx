import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { api, detailOf, type components } from "../api/client";
import { useMe } from "../auth";
import { languageName } from "../lib/labels";
import { Alert, Button, Card } from "./ui";

type Detail = components["schemas"]["DocumentDetail"];
type Target = "de" | "hi" | "mr";
const POLL_MS = 3000;
const GIVE_UP_MS = 90_000;

/** The summary in the reader's own language (Settings). The English summary is always shown by the screen itself; this
 *  adds the translation when one exists, or a button that asks the worker for it and then waits for it to appear. */
export function SummaryTranslation({ doc }: { doc: Detail }) {
  const { data: me } = useMe();
  const queryClient = useQueryClient();
  const [waitingSince, setWaitingSince] = useState<number | null>(null);
  const [gaveUp, setGaveUp] = useState(false);
  const language = me?.language ?? "en";
  const translated = language === "en" ? undefined : doc.summary_translations?.[language];

  const request = useMutation({
    mutationFn: async () => {
      const { response, error } = await api.POST("/documents/{document_id}/summary-translation", {
        params: { path: { document_id: doc.id } },
        body: { language: language as Target },
      });
      if (!response.ok) throw new Error(detailOf(error) ?? "Could not ask for a translation.");
    },
    onSuccess: () => {
      setGaveUp(false);
      setWaitingSince(Date.now());
    },
  });

  // While waiting, look at the letter again every few seconds; stop when it arrives or after a while.
  useEffect(() => {
    if (waitingSince === null) return;
    if (translated) {
      setWaitingSince(null);
      return;
    }
    const timer = setInterval(() => {
      if (Date.now() - waitingSince > GIVE_UP_MS) {
        setWaitingSince(null);
        setGaveUp(true);
      } else void queryClient.invalidateQueries({ queryKey: ["document", doc.id] });
    }, POLL_MS);
    return () => clearInterval(timer);
  }, [waitingSince, translated, queryClient, doc.id]);

  if (language === "en") return null;
  const name = languageName(language);

  if (translated) {
    return (
      <Card>
        <h2 className="mb-1 text-sm font-semibold uppercase tracking-wide text-slate-500">Summary in {name}</h2>
        <p lang={language}>{translated}</p>
        <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">Translated by the model from the English summary; check the letter when it matters.</p>
      </Card>
    );
  }
  return (
    <Card className="space-y-2">
      {waitingSince !== null ? (
        <p role="status">Translating the summary into {name}…</p>
      ) : (
        <Button variant="secondary" busy={request.isPending} onClick={() => request.mutate()}>
          Translate the summary into {name}
        </Button>
      )}
      {gaveUp && <Alert>The translation is taking too long. Try again in a moment.</Alert>}
      {request.isError && <Alert>{request.error.message}</Alert>}
    </Card>
  );
}
