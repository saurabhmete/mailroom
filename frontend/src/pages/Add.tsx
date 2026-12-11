import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState, type ChangeEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";

import { api } from "../api/client";
import { Alert, Button, Card } from "../components/ui";
import { shrinkImage } from "../lib/images";
import { takeSharedPhotos } from "../lib/shared";
import { UploadError, uploadErrorMessage, uploadLetter } from "../lib/upload";

type PagePhoto = { key: number; file: File; preview: string };

const DEFAULT_MAX_PAGES = 10;
let nextKey = 1;

export function Add() {
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const queryClient = useQueryClient();
  const meta = useQuery({
    queryKey: ["meta"],
    queryFn: async () => (await api.GET("/meta")).data ?? null,
    staleTime: 5 * 60_000,
  });
  const maxPages = meta.data?.max_pages ?? DEFAULT_MAX_PAGES;
  const realLettersBlocked = meta.data ? !meta.data.provider_allows_real_letters : false;

  const [pages, setPages] = useState<PagePhoto[]>([]);
  const [synthetic, setSynthetic] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [duplicateOf, setDuplicateOf] = useState<string | null>(null);
  const [phase, setPhase] = useState<"idle" | "preparing" | "uploading">("idle");
  const [progress, setProgress] = useState(0);
  const cameraInput = useRef<HTMLInputElement>(null);
  const galleryInput = useRef<HTMLInputElement>(null);

  // Previews are object URLs (memory held by the browser): give them back when the screen goes away.
  const latest = useRef(pages);
  latest.current = pages;
  useEffect(() => () => latest.current.forEach((p) => URL.revokeObjectURL(p.preview)), []);

  const busy = phase !== "idle";

  function addFileList(chosen: File[]) {
    if (chosen.length === 0) return;
    setError(null);
    const room = maxPages - pages.length;
    if (chosen.length > room) setError(`A letter can have at most ${maxPages} pages.`);
    const accepted = chosen.slice(0, Math.max(0, room)).map((file) => ({
      key: nextKey++,
      file,
      preview: URL.createObjectURL(file),
    }));
    setPages((current) => [...current, ...accepted]);
  }

  function addFiles(event: ChangeEvent<HTMLInputElement>) {
    const chosen = Array.from(event.target.files ?? []);
    event.target.value = ""; // allow picking the same photo again later
    addFileList(chosen);
  }

  // Photos shared into the app from another app (Android share sheet) arrive via the service worker: pick them up once.
  const sharedCount = params.get("shared");
  useEffect(() => {
    if (!sharedCount || meta.isPending) return; // wait for the server's page limit, so it applies to these photos too
    void takeSharedPhotos().then((files) => {
      addFileList(files);
      setParams({}, { replace: true }); // so a refresh does not look for them again
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sharedCount, meta.isPending]);

  function remove(key: number) {
    setPages((current) => {
      const gone = current.find((p) => p.key === key);
      if (gone) URL.revokeObjectURL(gone.preview);
      return current.filter((p) => p.key !== key);
    });
  }

  function move(index: number, by: -1 | 1) {
    setPages((current) => {
      const target = index + by;
      if (target < 0 || target >= current.length) return current;
      const next = [...current];
      [next[index], next[target]] = [next[target]!, next[index]!];
      return next;
    });
  }

  async function send(allowDuplicate = false) {
    setError(null);
    setDuplicateOf(null);
    setPhase("preparing");
    try {
      const prepared: Blob[] = [];
      for (const page of pages) prepared.push(await shrinkImage(page.file));
      setPhase("uploading");
      setProgress(0);
      const { id } = await uploadLetter(prepared, synthetic, setProgress, allowDuplicate);
      await queryClient.invalidateQueries({ queryKey: ["documents"] });
      navigate(`/documents/${id}`);
    } catch (problem) {
      if (problem instanceof UploadError && problem.duplicateOf) setDuplicateOf(problem.duplicateOf);
      else setError(uploadErrorMessage(problem));
      setPhase("idle");
    }
  }

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <h1 className="text-2xl font-bold">Add a letter</h1>

      {realLettersBlocked && !synthetic && (
        <Alert>
          This server is set up for <strong>test letters only</strong>: a real letter would be refused. Switch on
          &ldquo;This is test data&rdquo; below, or ask your administrator to enable a provider cleared for real letters.
        </Alert>
      )}

      <Card className="space-y-3">
        <p className="text-sm text-slate-600 dark:text-slate-300">
          Add the pages in order, first page first. Lay the letter flat, in good light, and fill the frame.
        </p>
        <div className="flex flex-col gap-2 sm:flex-row">
          <Button onClick={() => cameraInput.current?.click()} disabled={busy || pages.length >= maxPages} className="flex-1">
            Take a photo
          </Button>
          <Button
            variant="secondary"
            onClick={() => galleryInput.current?.click()}
            disabled={busy || pages.length >= maxPages}
            className="flex-1"
          >
            Choose photos
          </Button>
        </div>
        <input
          ref={cameraInput}
          type="file"
          accept="image/*"
          capture="environment"
          hidden
          onChange={addFiles}
          aria-label="Take a photo"
          data-testid="camera-input"
        />
        <input
          ref={galleryInput}
          type="file"
          accept="image/*"
          multiple
          hidden
          onChange={addFiles}
          aria-label="Choose photos"
          data-testid="gallery-input"
        />
        <p className="text-xs text-slate-500 dark:text-slate-400">
          {pages.length} of {maxPages} pages
        </p>
      </Card>

      {pages.length > 0 && (
        <ol className="space-y-2" aria-label="Pages of this letter">
          {pages.map((page, index) => (
            <li
              key={page.key}
              className="flex items-center gap-3 rounded-2xl bg-white p-2 pr-3 shadow-sm ring-1 ring-slate-200 dark:bg-slate-900 dark:ring-slate-800"
            >
              <img src={page.preview} alt={`Page ${index + 1}`} className="h-20 w-16 rounded-md bg-slate-200 object-cover" />
              <div className="flex-1 font-medium">Page {index + 1}</div>
              <div className="flex items-center gap-1">
                <IconButton label={`Move page ${index + 1} up`} disabled={busy || index === 0} onClick={() => move(index, -1)}>
                  ↑
                </IconButton>
                <IconButton
                  label={`Move page ${index + 1} down`}
                  disabled={busy || index === pages.length - 1}
                  onClick={() => move(index, 1)}
                >
                  ↓
                </IconButton>
                <IconButton label={`Remove page ${index + 1}`} disabled={busy} onClick={() => remove(page.key)}>
                  ✕
                </IconButton>
              </div>
            </li>
          ))}
        </ol>
      )}

      <label className="flex items-start gap-3 rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200 dark:bg-slate-900 dark:ring-slate-800">
        <input
          type="checkbox"
          checked={synthetic}
          onChange={(e) => setSynthetic(e.target.checked)}
          disabled={busy}
          className="mt-1 size-5 accent-brand-700"
        />
        <span>
          <span className="block font-medium">This is test data</span>
          <span className="block text-sm text-slate-600 dark:text-slate-300">
            Tick this for sample or made-up letters. Letters are treated as real, and kept away from providers that may use
            them for training, unless you say otherwise.
          </span>
        </span>
      </label>

      {error && <Alert>{error}</Alert>}

      {duplicateOf && (
        <Alert>
          You already uploaded these exact pages.{" "}
          <Link className="font-medium underline" to={`/documents/${duplicateOf}`}>
            Open that letter
          </Link>
          <span className="mt-2 block">
            <Button variant="secondary" onClick={() => void send(true)}>
              Upload again anyway
            </Button>
          </span>
        </Alert>
      )}

      {phase === "uploading" && (
        <div>
          <progress
            aria-label="Upload progress"
            max={100}
            value={Math.round(progress * 100)}
            className="h-2 w-full accent-brand-600"
          />
          <p className="mt-1 text-xs text-slate-500">Sending {Math.round(progress * 100)}%</p>
        </div>
      )}
      {phase === "preparing" && <p className="text-sm text-slate-500">Preparing photos…</p>}

      <Button onClick={() => void send()} disabled={pages.length === 0} busy={busy} className="w-full">
        {pages.length === 0 ? "Add at least one page" : `Send letter (${pages.length} ${pages.length === 1 ? "page" : "pages"})`}
      </Button>
    </div>
  );
}

function IconButton({
  label,
  onClick,
  disabled,
  children,
}: {
  label: string;
  onClick: () => void;
  disabled?: boolean;
  children: string;
}) {
  return (
    <button
      type="button"
      aria-label={label}
      onClick={onClick}
      disabled={disabled}
      className="grid size-10 place-items-center rounded-lg text-lg text-slate-600 hover:bg-slate-100 disabled:opacity-30 dark:text-slate-300 dark:hover:bg-slate-800"
    >
      {children}
    </button>
  );
}
