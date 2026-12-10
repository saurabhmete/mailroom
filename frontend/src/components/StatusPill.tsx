import { STATUS_LABEL, STATUS_TONE, type DocumentStatus, type Tone } from "../lib/labels";

const TONES: Record<Tone, string> = {
  amber: "bg-amber-100 text-amber-900 dark:bg-amber-950 dark:text-amber-200",
  blue: "bg-sky-100 text-sky-900 dark:bg-sky-950 dark:text-sky-200",
  green: "bg-emerald-100 text-emerald-900 dark:bg-emerald-950 dark:text-emerald-200",
  red: "bg-red-100 text-red-900 dark:bg-red-950 dark:text-red-200",
  slate: "bg-slate-200 text-slate-800 dark:bg-slate-800 dark:text-slate-200",
};

export function StatusPill({ status }: { status: DocumentStatus }) {
  const busy = status === "processing" || status === "uploaded";
  return (
    <span className={`inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-semibold ${TONES[STATUS_TONE[status]]}`}>
      {busy && <span className="size-2.5 animate-spin rounded-full border-2 border-current border-t-transparent" aria-hidden />}
      {STATUS_LABEL[status]}
    </span>
  );
}
