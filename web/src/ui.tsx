import { useState, type ButtonHTMLAttributes, type ReactNode } from "react";
import { errorText } from "./api";
import { currentLocale, useI18n, type Key } from "./i18n";

export function Page({ title, actions, children }: { title: string; actions?: ReactNode; children: ReactNode }) {
  return (
    <section>
      <header className="page-header">
        <h1>{title}</h1>
        <div className="actions">{actions}</div>
      </header>
      {children}
    </section>
  );
}

export function ErrorBox({ error }: { error: unknown }) {
  const { t } = useI18n();
  if (!error) return null;
  return (
    <div role="alert" className="error">
      {errorText(error, t("common.genericError"))}
    </div>
  );
}

export function Button({ variant, ...props }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "danger" | "ghost" }) {
  return <button {...props} className={`btn ${variant ?? ""} ${props.className ?? ""}`} />;
}

export function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: string }) {
  return (
    <label className="field">
      <span>{label}</span>
      {children}
      {hint && <small>{hint}</small>}
    </label>
  );
}

export function Modal({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const { t } = useI18n();
  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label={title}>
      <div className="modal">
        <header>
          <h2>{title}</h2>
          <button className="btn ghost" onClick={onClose} aria-label={t("common.close")}>
            ✕
          </button>
        </header>
        {children}
      </div>
    </div>
  );
}

/** Status pill. The CSS class keeps the raw value; the text is translated. */
export function Badge({ value }: { value: string }) {
  const { t, has } = useI18n();
  const key = `status.${value}`;
  return <span className={`badge ${value}`}>{has(key) ? t(key as Key) : value.replace(/_/g, " ")}</span>;
}

/** Runs an async action and keeps its error, so forms can show it. */
export function useAction() {
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  async function run<T>(fn: () => Promise<T>): Promise<T | undefined> {
    setBusy(true);
    setError(null);
    try {
      return await fn();
    } catch (e) {
      setError(e);
      return undefined;
    } finally {
      setBusy(false);
    }
  }
  return { error, busy, run, setError };
}

/** Date and time in the selected language. */
export const fmt = (iso: string | null | undefined) => (iso ? new Date(iso).toLocaleString(currentLocale()) : "");

export const week = (year: number, w: number) => `${year}-W${String(w).padStart(2, "0")}`;
