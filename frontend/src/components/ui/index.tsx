import { forwardRef, useEffect, useRef, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes } from "react";
import { AlertTriangle, Inbox, Loader2, RefreshCw, ShieldAlert } from "lucide-react";
import clsx from "clsx";

type Variant = "primary" | "accent" | "secondary" | "ghost" | "danger";
export function Button({ variant = "primary", loading, className, children, disabled, ...rest }:
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; loading?: boolean }) {
  return (
    <button className={clsx("btn", `btn-${variant}`, className)} disabled={disabled || loading} {...rest}>
      {loading && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />}{children}
    </button>
  );
}

export const Card = ({ className, children, ...rest }: { className?: string; children: ReactNode } & React.HTMLAttributes<HTMLDivElement>) =>
  <div className={clsx("card", className)} {...rest}>{children}</div>;

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: string; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div><h1 className="text-2xl font-bold sm:text-3xl">{title}</h1>{subtitle && <p className="mt-1 max-w-2xl text-sm text-slate-600">{subtitle}</p>}</div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

export function Field({ label, htmlFor, error, hint, children }: { label: string; htmlFor: string; error?: string; hint?: string; children: ReactNode }) {
  return (
    <div>
      <label htmlFor={htmlFor} className="label">{label}</label>
      {children}
      {hint && !error && <p id={`${htmlFor}-hint`} className="mt-1 text-xs text-slate-500">{hint}</p>}
      {error && <p id={`${htmlFor}-err`} role="alert" className="mt-1 text-xs font-medium text-danger-600">{error}</p>}
    </div>
  );
}
export const TextInput = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement> & { invalid?: boolean }>(
  ({ invalid, className, id, ...rest }, ref) =>
    <input ref={ref} id={id} className={clsx("input", invalid && "input-error", className)} aria-invalid={invalid || undefined}
      aria-describedby={invalid ? `${id}-err` : `${id}-hint`} {...rest} />);
TextInput.displayName = "TextInput";
export const Select = forwardRef<HTMLSelectElement, SelectHTMLAttributes<HTMLSelectElement> & { invalid?: boolean }>(
  ({ invalid, className, id, children, ...rest }, ref) =>
    <select ref={ref} id={id} className={clsx("input pr-8", invalid && "input-error", className)} aria-invalid={invalid || undefined}
      aria-describedby={invalid ? `${id}-err` : `${id}-hint`} {...rest}>{children}</select>);
Select.displayName = "Select";

export const Skeleton = ({ className }: { className?: string }) => <div className={clsx("skeleton", className)} aria-hidden />;
export const PageSkeleton = () => (
  <div className="space-y-4" role="status" aria-label="Loading">
    <Skeleton className="h-8 w-64" /><div className="grid gap-4 sm:grid-cols-3"><Skeleton className="h-28" /><Skeleton className="h-28" /><Skeleton className="h-28" /></div><Skeleton className="h-72" />
  </div>
);

export function EmptyState({ title, text, action }: { title: string; text: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center px-6 py-12 text-center">
      <div className="mb-3 rounded-full bg-navy-50 p-3 text-navy-600"><Inbox className="h-6 w-6" aria-hidden /></div>
      <h3 className="text-base font-semibold">{title}</h3><p className="mt-1 max-w-sm text-sm text-slate-600">{text}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}
export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex flex-col items-center rounded-2xl border border-danger-500/30 bg-danger-50 px-6 py-10 text-center">
      <AlertTriangle className="mb-2 h-6 w-6 text-danger-600" aria-hidden />
      <p className="max-w-md text-sm font-medium text-danger-700">{message}</p>
      {onRetry && <Button variant="secondary" className="mt-4" onClick={onRetry}><RefreshCw className="h-4 w-4" />Try again</Button>}
    </div>
  );
}

export function Badge({ tone = "gray", children }: { tone?: "gray" | "teal" | "amber" | "green" | "red" | "navy"; children: ReactNode }) {
  const t = { gray: "bg-slate-100 text-slate-700", teal: "bg-teal-50 text-teal-800", amber: "bg-warn-50 text-warn-700", green: "bg-mint-50 text-mint-700", red: "bg-danger-50 text-danger-700", navy: "bg-navy-50 text-navy-800" }[tone];
  return <span className={clsx("inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold", t)}>{children}</span>;
}

export function Stat({ label, value, note }: { label: string; value: ReactNode; note?: string }) {
  return (
    <Card className="p-5"><p className="text-xs font-semibold uppercase tracking-wide text-slate-500">{label}</p>
      <p className="mt-2 text-2xl font-bold text-navy-900">{value}</p>{note && <p className="mt-1 text-xs text-slate-500">{note}</p>}</Card>
  );
}

export function Pagination({ page, pageSize, total, onChange }: { page: number; pageSize: number; total: number; onChange: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  return (
    <nav className="flex items-center justify-between gap-3 px-4 py-3 text-sm" aria-label="Pagination">
      <span className="text-slate-600">{total === 0 ? "No results" : `Page ${page} of ${pages} · ${total} total`}</span>
      <div className="flex gap-2">
        <Button variant="secondary" disabled={page <= 1} onClick={() => onChange(page - 1)}>Previous</Button>
        <Button variant="secondary" disabled={page >= pages} onClick={() => onChange(page + 1)}>Next</Button>
      </div>
    </nav>
  );
}

export function Modal({ open, title, children, onClose }: { open: boolean; title: string; children: ReactNode; onClose: () => void }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const prev = document.activeElement as HTMLElement | null;
    ref.current?.querySelector<HTMLElement>("input,button,select")?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("keydown", onKey); prev?.focus(); };
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-40 flex items-end justify-center bg-navy-950/50 p-4 sm:items-center" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div ref={ref} role="dialog" aria-modal="true" aria-label={title} className="w-full max-w-md animate-fade-in rounded-2xl bg-white p-6 shadow-pop">
        <h2 className="text-lg font-semibold">{title}</h2><div className="mt-3">{children}</div>
      </div>
    </div>
  );
}

export function EmergencyAlert({ text }: { text?: string }) {
  return (
    <div role="note" className="flex gap-3 rounded-xl border border-warn-500/40 bg-warn-50 p-4 text-sm text-warn-700">
      <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0" aria-hidden />
      <p><strong>Seek medical help for symptoms.</strong>{" "}{text ?? "If you have chest pain, severe difficulty breathing, fainting or other potentially serious symptoms, get immediate medical attention (in India call 112) instead of relying on this app."}</p>
    </div>
  );
}
export const Disclaimer = () => (
  <p className="text-xs leading-relaxed text-slate-500">
    CardioInsight AI is an educational machine-learning project. Output is a statistical model estimate, not a diagnosis, and has not been clinically validated.
  </p>
);
