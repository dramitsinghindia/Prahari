'use client';

import { useState } from 'react';
import useSWR from 'swr';
import { clsx } from 'clsx';
import { format } from 'date-fns';

import { apiErrorDetail, apiFetch } from '@/lib/api';
import { printChecklist } from './printChecklist';

export type Status = 'accepted' | 'pending' | 'rejected' | 'missing';
type Support = 'evidence' | 'partly' | 'yours';

export interface Evidence {
  id: string;
  evidence_type: string;
  title: string;
  description: string | null;
  status: string;
  collected_at: string;
}

export interface ControlWithEvidence {
  control: {
    control_id: string;
    title: string;
    description: string | null;
    automatable: boolean;
    support: Support | null;
    how: string | null;
    reference: string | null;
  };
  evidence: Evidence[];
  latest_status: Status;
}

export interface FrameworkData {
  framework: string;
  framework_name: string;
  source: { name: string; scope: string; url: string; checked: string } | null;
  summary: { total: number; approved: number; collected: number; rejected: number; missing: number; pct: number };
  controls: ControlWithEvidence[];
  generated_at: string;
}

interface CollectResult {
  collected: number;
  manual: number;
  results: { control_id: string; outcome: 'collected' | 'manual'; detail: string }[];
}

/** The evidence table's own words, and how the page says them. */
export const STATUS_LABEL: Record<Status, string> = {
  accepted: 'Accepted',
  pending: 'Waiting for review',
  rejected: 'Rejected',
  missing: 'Nothing yet',
};

const STATUS_STYLE: Record<Status, string> = {
  accepted: 'bg-emerald-500/15 text-emerald-200',
  pending: 'bg-amber-500/15 text-amber-200',
  rejected: 'bg-red-500/20 text-red-200',
  missing: 'bg-slate-500/15 text-slate-300',
};

export const GROUPS: { support: Support; title: string; text: string }[] = [
  { support: 'evidence', title: 'Prahari can show its records', text: 'Collect the proof, check it, and have an administrator accept it.' },
  { support: 'partly', title: 'Prahari does part of this', text: 'Collect what Prahari has, and add your own proof for the rest.' },
  { support: 'yours', title: 'Yours to show', text: 'Outside Prahari. Listed so that nobody assumes it is covered.' },
];

const KINDS = [
  { value: 'policy', label: 'Policy or plan' },
  { value: 'attestation', label: 'Statement' },
  { value: 'log', label: 'Log or report' },
  { value: 'screenshot', label: 'Screenshot' },
  { value: 'other', label: 'Something else' },
];

const BUTTON = 'rounded-md px-3 py-1.5 text-sm font-medium transition-colors disabled:opacity-50';
const PLAIN = 'border border-surface-border text-slate-200 hover:bg-surface-hover';

async function call<T>(path: string, body?: unknown): Promise<T> {
  const res = await apiFetch(path, {
    method: body === undefined ? 'GET' : 'POST',
    ...(body === undefined ? {} : { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }),
  });
  const text = await res.text();
  if (res.status === 403) throw new Error('Your role does not allow this. Ask an administrator.');
  if (!res.ok) throw new Error(apiErrorDetail(text) || `The request failed (${res.status}).`);
  return JSON.parse(text) as T;
}

function AddProof({ framework, item, onSaved }: { framework: string; item: ControlWithEvidence; onSaved: () => void }) {
  const [kind, setKind] = useState('policy');
  const [summary, setSummary] = useState('');
  const [error, setError] = useState<string | null>(null);

  const save = async () => {
    setError(null);
    try {
      await call('/api/v1/compliance/evidence', {
        framework,
        control_id: item.control.control_id,
        control_title: item.control.title,
        evidence_kind: kind,
        summary: summary.trim(),
      });
      setSummary('');
      onSaved();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  return (
    <div className="space-y-2 rounded-md border border-surface-border p-3">
      <label className="block text-xs text-slate-400" htmlFor={`proof-${item.control.control_id}`}>
        Add your own proof: say what the document is, its date, and where it is kept. Prahari does not store the file.
      </label>
      <div className="flex flex-wrap gap-2">
        <select
          aria-label="Kind of proof"
          value={kind}
          onChange={(e) => setKind(e.target.value)}
          className="rounded-md border border-surface-border bg-surface-raised px-2 py-1.5 text-sm text-slate-200"
        >
          {KINDS.map((k) => (
            <option key={k.value} value={k.value}>
              {k.label}
            </option>
          ))}
        </select>
        <input
          id={`proof-${item.control.control_id}`}
          value={summary}
          onChange={(e) => setSummary(e.target.value)}
          className="min-w-0 flex-1 rounded-md border border-surface-border bg-surface-raised px-2 py-1.5 text-sm text-slate-200"
        />
        <button type="button" onClick={save} disabled={!summary.trim()} className={clsx(BUTTON, 'bg-blue-600 text-white hover:bg-blue-700')}>
          Add
        </button>
      </div>
      {error && <p className="text-xs text-red-300">{error}</p>}
    </div>
  );
}

function ControlRow({ framework, item, looked, onChanged }: { framework: string; item: ControlWithEvidence; looked?: string; onChanged: () => void }) {
  const [open, setOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { control, evidence } = item;

  const review = async (id: string, decision: 'accepted' | 'rejected') => {
    setError(null);
    try {
      await call(`/api/v1/compliance/evidence/${id}/review`, { decision });
      onChanged();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  return (
    <li className="rounded-lg border border-surface-border bg-surface-card">
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className="flex w-full items-center gap-3 p-4 text-left">
        <span className="min-w-0 flex-1">
          <span className="block text-sm font-medium text-white">{control.title}</span>
          <span className="block text-xs text-slate-400">{control.reference ?? control.control_id}</span>
        </span>
        <span className={clsx('shrink-0 rounded px-2 py-0.5 text-xs', STATUS_STYLE[item.latest_status])}>{STATUS_LABEL[item.latest_status]}</span>
      </button>

      {open && (
        <div className="space-y-3 border-t border-surface-border p-4 text-sm">
          {control.description && (
            <p className="text-slate-200">
              <strong className="font-medium">What is asked:</strong> {control.description}
            </p>
          )}
          {control.how && (
            <p className="text-slate-200">
              <strong className="font-medium">What to do:</strong> {control.how}
            </p>
          )}
          {looked && <p className="rounded-md bg-amber-500/10 p-2 text-amber-100">Prahari looked and had nothing to show: {looked}</p>}
          {evidence.map((ev) => (
            <div key={ev.id} className="rounded-md border border-surface-border bg-surface-raised p-3">
              <p className="text-slate-200">{ev.description ?? ev.title}</p>
              <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-slate-400">
                <span>{format(new Date(ev.collected_at), 'd MMM yyyy, HH:mm')}</span>
                <span className={clsx('rounded px-2 py-0.5', STATUS_STYLE[ev.status as Status])}>{STATUS_LABEL[ev.status as Status]}</span>
                {ev.status === 'pending' && (
                  <>
                    <button type="button" onClick={() => review(ev.id, 'accepted')} className={clsx(BUTTON, PLAIN)}>
                      Accept
                    </button>
                    <button type="button" onClick={() => review(ev.id, 'rejected')} className={clsx(BUTTON, PLAIN)}>
                      Reject
                    </button>
                  </>
                )}
              </div>
            </div>
          ))}
          {error && <p className="text-xs text-red-300">{error}</p>}
          <AddProof framework={framework} item={item} onSaved={onChanged} />
        </div>
      )}
    </li>
  );
}

export function FrameworkView({ framework }: { framework: string }) {
  const path = `/api/v1/compliance/${framework}`;
  const { data, error, mutate } = useSWR<FrameworkData>(path, (url: string) => call<FrameworkData>(url));
  const [filter, setFilter] = useState<Status | 'all'>('all');
  const [collecting, setCollecting] = useState(false);
  const [result, setResult] = useState<CollectResult | null>(null);
  const [failure, setFailure] = useState<string | null>(null);

  if (error) return <p className="text-red-300">This checklist could not be loaded. {(error as Error).message}</p>;
  if (!data) return <p className="text-slate-400">Loading…</p>;

  const refresh = () => void mutate();

  const collect = async () => {
    setCollecting(true);
    setFailure(null);
    try {
      setResult(await call<CollectResult>(`${path}/collect`, {}));
      refresh();
    } catch (err) {
      setFailure((err as Error).message);
    } finally {
      setCollecting(false);
    }
  };

  const download = async () => {
    setFailure(null);
    try {
      const res = await apiFetch(`${path}/export?fmt=csv`);
      if (!res.ok) throw new Error(`The download failed (${res.status}).`);
      const link = document.createElement('a');
      link.href = URL.createObjectURL(await res.blob());
      link.download = `${data.framework}-evidence.csv`;
      link.click();
      URL.revokeObjectURL(link.href);
    } catch (err) {
      setFailure((err as Error).message);
    }
  };

  // Only where Prahari has a way to look: the rest of the "manual" results say
  // no more than the page already does.
  const looked = Object.fromEntries(
    (result?.results ?? [])
      .filter((r) => r.outcome === 'manual' && data.controls.some((c) => c.control.control_id === r.control_id && c.control.automatable))
      .map((r) => [r.control_id, r.detail]),
  );
  const shown = data.controls.filter((c) => filter === 'all' || c.latest_status === filter);
  const grouped = data.controls.some((c) => c.control.support);
  const counts: { status: Status; value: number }[] = [
    { status: 'accepted', value: data.summary.approved },
    { status: 'pending', value: data.summary.collected },
    { status: 'rejected', value: data.summary.rejected },
    { status: 'missing', value: data.summary.missing },
  ];

  const list = (items: ControlWithEvidence[]) => (
    <ul className="space-y-2">
      {items.map((item) => (
        <ControlRow key={item.control.control_id} framework={data.framework} item={item} looked={looked[item.control.control_id]} onChanged={refresh} />
      ))}
    </ul>
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="max-w-3xl">
          <h1 className="text-2xl font-bold text-white">{data.framework_name}</h1>
          {data.source && (
            <p className="mt-1 text-sm text-slate-400">
              {data.source.scope}{' '}
              <a href={data.source.url} target="_blank" rel="noreferrer" className="text-blue-400 hover:text-blue-300">
                Read the rule
              </a>
              . Text checked on {format(new Date(data.source.checked), 'd MMMM yyyy')}.
            </p>
          )}
          <p className="mt-1 text-sm text-slate-400">A working checklist for your auditor. It is not legal advice, and completing it is not a certificate.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={collect} disabled={collecting} className={clsx(BUTTON, 'bg-blue-600 text-white hover:bg-blue-700')}>
            {collecting ? 'Collecting…' : 'Collect proof from Prahari'}
          </button>
          <button type="button" onClick={() => printChecklist(data)} className={clsx(BUTTON, PLAIN)}>
            Print or save as PDF
          </button>
          <button type="button" onClick={download} className={clsx(BUTTON, PLAIN)}>
            Download evidence
          </button>
        </div>
      </div>

      {failure && <p className="text-sm text-red-300">{failure}</p>}
      {result && (
        <p role="status" className="text-sm text-slate-200">
          Collected proof for {result.collected} of {data.summary.total}. Open an item to review it.
        </p>
      )}

      <div className="flex flex-wrap gap-2">
        <button type="button" aria-pressed={filter === 'all'} onClick={() => setFilter('all')} className={clsx(BUTTON, filter === 'all' ? 'bg-blue-600 text-white' : PLAIN)}>
          All {data.summary.total}
        </button>
        {counts.map(({ status, value }) => (
          <button
            key={status}
            type="button"
            aria-pressed={filter === status}
            onClick={() => setFilter(status)}
            className={clsx(BUTTON, filter === status ? 'bg-blue-600 text-white' : PLAIN)}
          >
            {STATUS_LABEL[status]} {value}
          </button>
        ))}
      </div>

      {shown.length === 0 && <p className="text-sm text-slate-400">Nothing here. Choose another filter.</p>}
      {grouped
        ? GROUPS.map((group) => {
            const items = shown.filter((c) => c.control.support === group.support);
            return (
              items.length > 0 && (
                <section key={group.support} className="space-y-3">
                  <div>
                    <h2 className="text-lg font-semibold text-white">{group.title}</h2>
                    <p className="text-sm text-slate-400">{group.text}</p>
                  </div>
                  {list(items)}
                </section>
              )
            );
          })
        : list(shown)}
    </div>
  );
}
