import { Field } from "../ui";
import type { SourcedDate, SourcedNum, SourcedStr } from "../../lib/extraction";

type Show = (page: number) => void;

/** What the letter said, next to the value: the quote the model relied on, and a link to the page it came from, so the
 *  person can check the value against the original instead of trusting it. */
export function Source({ quote, page, onShowPage }: { quote?: string | null; page?: number | null; onShowPage: Show }) {
  if (!quote && !page) return null;
  return (
    <span>
      {quote && <q className="italic">{quote}</q>}{" "}
      {page && (
        <button type="button" onClick={() => onShowPage(page)} className="font-semibold text-brand-700 underline dark:text-brand-500">
          Show on page {page}
        </button>
      )}
    </span>
  );
}

type TextProps<T extends SourcedStr | SourcedDate> = {
  label: string;
  field: T;
  onChange: (next: T) => void;
  onShowPage: Show;
  type?: "text" | "date";
};

/** A text or date value with its source. Editing the value keeps the original quote and page. */
export function SourcedText<T extends SourcedStr | SourcedDate>({ label, field, onChange, onShowPage, type = "text" }: TextProps<T>) {
  return (
    <Field
      label={label}
      type={type}
      value={field.value ?? ""}
      onChange={(e) => onChange({ ...field, value: e.target.value === "" ? null : e.target.value })}
      hint={<Source quote={field.quote} page={field.page} onShowPage={onShowPage} />}
    />
  );
}

export function SourcedNumber({
  label,
  field,
  onChange,
  onShowPage,
}: {
  label: string;
  field: SourcedNum;
  onChange: (next: SourcedNum) => void;
  onShowPage: Show;
}) {
  return (
    <Field
      label={label}
      type="number"
      step="0.01"
      inputMode="decimal"
      value={field.value ?? ""}
      onChange={(e) => onChange({ ...field, value: e.target.value === "" ? null : Number(e.target.value) })}
      hint={<Source quote={field.quote} page={field.page} onShowPage={onShowPage} />}
    />
  );
}
