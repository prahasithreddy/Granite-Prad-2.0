import { useEffect, useId, useRef, type ReactNode } from 'react';
import { AlertCircle, ArrowUpRight, Inbox, LoaderCircle, X } from 'lucide-react';
import type { UseQueryResult } from '@tanstack/react-query';
import { httpUrl, humanize } from '../lib/format';
import { fitLabel, fitTone } from '../lib/labels';

export function PageHeading({ eyebrow, title, description, action }: { eyebrow: string; title: string; description: string; action?: ReactNode }) {
  return <header className="page-heading"><div><p className="eyebrow">{eyebrow}</p><h1>{title}</h1><p className="muted">{description}</p></div>{action && <div className="heading-actions">{action}</div>}</header>;
}
export function Panel({ title, description, action, children, className = '' }: { title: string; description?: string; action?: ReactNode; children: ReactNode; className?: string }) {
  return <section className={`panel ${className}`}><header className="panel-header"><div><h2>{title}</h2>{description && <p className="muted small">{description}</p>}</div>{action}</header>{children}</section>;
}
export function EmptyState({ title, children, action }: { title: string; children: ReactNode; action?: ReactNode }) {
  return <div className="empty-state"><span className="empty-icon"><Inbox size={25} aria-hidden="true" /></span><h3>{title}</h3><p>{children}</p>{action}</div>;
}
export function ErrorNotice({ error, retry }: { error: unknown; retry?: () => void }) {
  if (!error) return null;
  return <div className="notice error" role="alert"><AlertCircle size={18} aria-hidden="true" /><div><p>{error instanceof Error ? error.message : 'Something went wrong. Please try again.'}</p>{retry && <button type="button" className="text-button" onClick={retry}>Try again</button>}</div></div>;
}
export function Loading({ label = 'Loading records…' }: { label?: string }) {
  return <div className="loading" role="status"><LoaderCircle className="spin" size={20} aria-hidden="true" />{label}</div>;
}
export function Remote<T>({ query, children }: { query: UseQueryResult<T, Error>; children: (data: T) => ReactNode }) {
  if (query.isPending) return <Loading />;
  if (query.data === undefined) return <ErrorNotice error={query.error} retry={() => { void query.refetch(); }} />;
  return <><ErrorNotice error={query.error} retry={() => { void query.refetch(); }} />{query.isError && <p className="muted small">Showing previously loaded records. They may be out of date.</p>}{children(query.data)}</>;
}
export function Badge({ children, tone = 'neutral' }: { children: ReactNode; tone?: 'neutral' | 'good' | 'amber' | 'bad' | 'navy' }) {
  return <span className={`badge ${tone}`}>{children}</span>;
}
export function StatusBadge({ value }: { value: string }) {
  const tone = ['succeeded', 'completed', 'collected', 'active', 'verified', 'A'].includes(value) ? 'good' : ['failed', 'rejected', 'D'].includes(value) ? 'bad' : ['queued', 'running', 'partial', 'B'].includes(value) ? 'amber' : 'neutral';
  return <Badge tone={tone}>{humanize(value)}</Badge>;
}
// Plain-language "how good a match is this buyer" pill. D (most common for new/unreviewed
// records) is intentionally neutral gray, not alarming red, since it just means "not reviewed yet".
export function FitBadge({ priority }: { priority: string }) {
  return <span className={`fit-badge badge ${fitTone(priority)}`}><span className={`status-dot ${fitTone(priority)}`} aria-hidden="true" />{fitLabel(priority)}</span>;
}
export function SourceLink({ url, children = 'View source' }: { url: string | null; children?: ReactNode }) {
  const safe = httpUrl(url);
  return safe ? <a className="source-link" href={safe} target="_blank" rel="noopener noreferrer">{children}<ArrowUpRight size={13} aria-hidden="true" /><span className="sr-only"> (opens in a new tab)</span></a> : <span className="muted small">No valid source URL</span>;
}
export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return <label className="field"><span>{label}</span>{children}{hint && <span className="field-hint">{hint}</span>}</label>;
}
export function Modal({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  useEffect(() => {
    const dialog = ref.current;
    const previous = document.activeElement;
    dialog?.showModal();
    return () => { dialog?.close(); if (previous instanceof HTMLElement) previous.focus(); };
  }, []);
  return (
    <dialog
      ref={ref}
      className="modal"
      aria-labelledby={titleId}
      onCancel={(event) => { event.preventDefault(); onClose(); }}
      onKeyDown={(event) => {
        if (event.key === 'Escape') { event.preventDefault(); onClose(); }
      }}
    >
      <header className="modal-header">
        <h2 id={titleId}>{title}</h2>
        <button className="icon-button" type="button" aria-label="Close dialog" onClick={onClose}><X size={20} /></button>
      </header>
      {children}
    </dialog>
  );
}
export function SubmitButton({ pending, children }: { pending: boolean; children: ReactNode }) {
  return <button className="button primary" type="submit" disabled={pending}>{pending && <LoaderCircle className="spin" size={16} aria-hidden="true" />}{pending ? 'Saving…' : children}</button>;
}
// Keeps technical/audit detail out of the way by default; nothing is hidden, just tucked behind one click.
export function Disclosure({ label = 'Show technical details', children }: { label?: string; children: ReactNode }) {
  return (
    <details className="disclosure">
      <summary>{label}</summary>
      <div className="disclosure-body">{children}</div>
    </details>
  );
}
