import { useEffect, useState } from "react";

import { Button } from "./ui";

type Props = { documentId: string; pageCount: number; page: number; onPageChange: (page: number) => void };

const ZOOM_CLASS = { 1: "w-full", 2: "w-[200%] max-w-none", 3: "w-[300%] max-w-none" } as const;

/** One page of the letter at full size, with page switching and zoom. Zoom changes the image's width through CSS
 *  classes (not inline styles, which the page's Content-Security-Policy forbids) inside a scrollable frame. */
export function PageViewer({ documentId, pageCount, page, onPageChange }: Props) {
  const [zoom, setZoom] = useState<1 | 2 | 3>(1);
  useEffect(() => setZoom(1), [page]);

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-1">
          <Button variant="secondary" className="min-h-9 px-3" disabled={page <= 1} onClick={() => onPageChange(page - 1)} aria-label="Previous page">
            ←
          </Button>
          <span className="px-2 text-sm font-medium" aria-live="polite">
            Page {page} of {pageCount}
          </span>
          <Button variant="secondary" className="min-h-9 px-3" disabled={page >= pageCount} onClick={() => onPageChange(page + 1)} aria-label="Next page">
            →
          </Button>
        </div>
        <div className="flex items-center gap-1">
          <Button variant="secondary" className="min-h-9 px-3" disabled={zoom <= 1} onClick={() => setZoom((z) => (z - 1) as 1 | 2 | 3)} aria-label="Zoom out">
            −
          </Button>
          <Button variant="secondary" className="min-h-9 px-3" disabled={zoom >= 3} onClick={() => setZoom((z) => (z + 1) as 1 | 2 | 3)} aria-label="Zoom in">
            +
          </Button>
        </div>
      </div>
      <div className="max-h-[70vh] overflow-auto rounded-lg bg-slate-200 ring-1 ring-slate-300 dark:bg-slate-800 dark:ring-slate-700">
        <img key={page} src={`/documents/${documentId}/pages/${page}`} alt={`Page ${page}`} className={`block h-auto ${ZOOM_CLASS[zoom]}`} />
      </div>
    </div>
  );
}

/** The same viewer as a full-screen sheet, for phones where there is no room beside the form. */
export function PageSheet({ onClose, ...viewer }: Props & { onClose: () => void }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div role="dialog" aria-modal="true" aria-label="Letter page" className="fixed inset-0 z-50 flex flex-col bg-white p-4 dark:bg-slate-950">
      <div className="mb-3 flex justify-end">
        <Button variant="secondary" onClick={onClose}>
          Close
        </Button>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto">
        <PageViewer {...viewer} />
      </div>
    </div>
  );
}
