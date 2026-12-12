import type {
  ButtonHTMLAttributes,
  InputHTMLAttributes,
  ReactNode,
  SelectHTMLAttributes,
  TextareaHTMLAttributes,
} from "react";

export const cx = (...parts: (string | false | undefined)[]) => parts.filter(Boolean).join(" ");

export function Spinner({ label, fullScreen = false }: { label: string; fullScreen?: boolean }) {
  return (
    <div role="status" className={cx("flex items-center justify-center gap-3 py-6 text-ink-3", fullScreen && "min-h-dvh")}>
      <span className="size-4 animate-spin rounded-full border-2 border-line-strong border-t-ink-2" aria-hidden />
      <span className="text-sm">{label}…</span>
    </div>
  );
}

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "danger" | "quiet";
  busy?: boolean;
};

/** Primary is ink on paper (dark mode: paper on ink): one calm, high-contrast action per screen. Quiet is text only. */
export function Button({ variant = "primary", busy = false, className, children, disabled, ...rest }: ButtonProps) {
  const styles = {
    primary: "bg-ink text-canvas hover:opacity-90 active:opacity-80",
    secondary: "bg-surface text-ink ring-1 ring-inset ring-line-strong hover:bg-sunken active:bg-sunken",
    quiet: "text-accent hover:bg-accent-soft",
    danger: "bg-danger text-canvas hover:opacity-90",
  }[variant];
  return (
    <button
      {...rest}
      disabled={disabled || busy}
      className={cx(
        "inline-flex min-h-11 items-center justify-center gap-2 rounded-[var(--radius-control)] px-4 text-[0.9375rem] font-medium transition-colors",
        "disabled:cursor-not-allowed disabled:opacity-50",
        styles,
        className,
      )}
    >
      {busy && <span className="size-4 animate-spin rounded-full border-2 border-current/30 border-t-current" aria-hidden />}
      {children}
    </button>
  );
}

const controlClass =
  "block min-h-11 w-full rounded-[var(--radius-control)] border-0 bg-surface px-3 text-base text-ink ring-1 ring-inset ring-line-strong " +
  "placeholder:text-ink-3 focus:ring-2 focus:ring-accent";

const labelClass = "mb-1.5 block text-[0.8125rem] font-medium text-ink-2";

type FieldProps = InputHTMLAttributes<HTMLInputElement> & { label: string; hint?: ReactNode };

export function Field({ label, hint, id, className, ...rest }: FieldProps) {
  const inputId = id ?? `field-${label.toLowerCase().replace(/\W+/g, "-")}`;
  return (
    <div>
      <label htmlFor={inputId} className={labelClass}>
        {label}
      </label>
      <input id={inputId} {...rest} aria-describedby={hint ? `${inputId}-hint` : undefined} className={cx(controlClass, className)} />
      {hint && (
        <div id={`${inputId}-hint`} className="mt-1.5 text-[0.8125rem] text-ink-3">
          {hint}
        </div>
      )}
    </div>
  );
}

export function Select({
  label,
  children,
  hint,
  ...rest
}: SelectHTMLAttributes<HTMLSelectElement> & { label: string; hint?: ReactNode }) {
  const id = rest.id ?? `select-${label.toLowerCase().replace(/\W+/g, "-")}`;
  return (
    <div>
      <label htmlFor={id} className={labelClass}>
        {label}
      </label>
      <select id={id} {...rest} className={controlClass}>
        {children}
      </select>
      {hint && <div className="mt-1.5 text-[0.8125rem] text-ink-3">{hint}</div>}
    </div>
  );
}

export function Textarea({ label, ...rest }: TextareaHTMLAttributes<HTMLTextAreaElement> & { label: string }) {
  const id = rest.id ?? `area-${label.toLowerCase().replace(/\W+/g, "-")}`;
  return (
    <div>
      <label htmlFor={id} className={labelClass}>
        {label}
      </label>
      <textarea id={id} rows={4} {...rest} className={`${controlClass} py-2`} />
    </div>
  );
}

/** A notice in words, tinted by meaning. No icon: the text says what is going on. */
export function Alert({ children, tone = "error" }: { children: ReactNode; tone?: "error" | "info" | "warn" }) {
  const styles = {
    error: "bg-danger-soft text-danger",
    warn: "bg-warn-soft text-warn",
    info: "bg-sunken text-ink-2",
  }[tone];
  return (
    <div role={tone === "error" ? "alert" : "status"} className={cx("rounded-[var(--radius-control)] px-3.5 py-2.5 text-sm", styles)}>
      {children}
    </div>
  );
}

/** A block of related content: one hairline box on the paper. No shadow, no heavy rounding. */
export function Card({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cx("rounded-[var(--radius-group)] border border-line bg-surface p-5", className)}>{children}</div>;
}

/** Page header: serif title, optional one-line lede, optional action on the right. */
export function PageHeader({ title, lede, action }: { title: string; lede?: ReactNode; action?: ReactNode }) {
  return (
    <header className="mb-6 flex items-end justify-between gap-4">
      <div className="min-w-0">
        <h1 className="page-title">{title}</h1>
        {lede && <p className="page-lede">{lede}</p>}
      </div>
      {action}
    </header>
  );
}

/** A choice between a few views of the same list (the iOS segmented control): one box, the selected segment raised. */
export function Segmented<T extends string>({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: T;
  options: { value: T; label: ReactNode }[];
  onChange: (next: T) => void;
}) {
  return (
    <div role="tablist" aria-label={label} className="-mx-4 overflow-x-auto px-4 py-1 [scrollbar-width:none]">
      <div className="inline-flex gap-0.5 rounded-[0.7rem] bg-sunken p-0.5">
        {options.map((o) => (
          <button
            key={o.value}
            role="tab"
            type="button"
            aria-selected={o.value === value}
            onClick={() => onChange(o.value)}
            className={cx(
              "min-h-9 whitespace-nowrap rounded-[0.55rem] px-3.5 text-sm font-medium transition-colors",
              o.value === value ? "bg-surface text-ink shadow-[0_0_0_1px_var(--line)]" : "text-ink-2 hover:text-ink",
            )}
          >
            {o.label}
          </button>
        ))}
      </div>
    </div>
  );
}

/** A row of toggle buttons for narrowing a view (a category, a unit). Quieter than tabs: text, with the chosen one filled. */
export function Choice({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div role="group" aria-label={label} className="-mx-4 flex gap-1 overflow-x-auto px-4 [scrollbar-width:none] md:mx-0 md:flex-wrap md:overflow-visible md:px-0">
      {children}
    </div>
  );
}

export function ChoiceButton({ active, onClick, children }: { active: boolean; onClick: () => void; children: ReactNode }) {
  return (
    <button
      type="button"
      aria-pressed={active}
      onClick={onClick}
      className={cx(
        "min-h-9 shrink-0 whitespace-nowrap rounded-[0.55rem] px-3 text-sm font-medium transition-colors",
        active ? "bg-ink text-canvas" : "text-ink-2 hover:bg-sunken hover:text-ink",
      )}
    >
      {children}
    </button>
  );
}
