import { STATUS_LABEL, STATUS_TONE, type DocumentStatus, type Tone } from "../lib/labels";

const DOT: Record<Tone, string> = {
  amber: "bg-warn",
  blue: "bg-accent",
  green: "bg-ok",
  red: "bg-danger",
  slate: "bg-ink-3",
};
const TEXT: Record<Tone, string> = {
  amber: "text-warn",
  blue: "text-accent",
  green: "text-ink-3",
  red: "text-danger",
  slate: "text-ink-3",
};

/** A status as a small dot and a word. Only the states that need you (review, failed) are coloured; "confirmed" is quiet
 *  because nothing is asked of you. (The component keeps its old name; it is no longer a pill.) */
export function StatusPill({ status }: { status: DocumentStatus }) {
  const tone = STATUS_TONE[status];
  const busy = status === "processing" || status === "uploaded";
  return (
    <span className={`inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap text-[0.8125rem] font-medium ${TEXT[tone]}`}>
      {busy ? (
        <span className="size-2.5 animate-spin rounded-full border-[1.5px] border-current border-t-transparent" aria-hidden />
      ) : (
        <span className={`size-1.5 rounded-full ${DOT[tone]}`} aria-hidden />
      )}
      {STATUS_LABEL[status]}
    </span>
  );
}
