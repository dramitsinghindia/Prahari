'use client';

import { useState } from 'react';
import Link from 'next/link';
import useSWR from 'swr';
import { clsx } from 'clsx';
import { formatDistanceToNow } from 'date-fns';
import { Badge, type BadgeTone } from '@/components/ui/Badge';
import { alertsApi } from '@/lib/api';

const FILTERS = [
  { value: '', label: 'All' },
  { value: 'critical', label: 'Critical' },
  { value: 'high', label: 'High' },
  { value: 'medium', label: 'Medium' },
] as const;

/** The unresolved alerts to open first: worst severity, then newest, as the
 *  server ranks them. A failed read says so; it never reads as "all clear". */
export function NeedsAttention() {
  const [severity, setSeverity] = useState<string>('');
  const { data, error, isLoading } = useSWR(
    ['dashboard:needs-attention', severity],
    () => alertsApi.list({ unresolvedOnly: true, sort: 'priority', pageSize: 6, ...(severity && { severity }) }),
    { refreshInterval: 30_000, revalidateOnFocus: false },
  );
  const alerts = data?.alerts ?? [];

  return (
    <section aria-label="Needs attention" className="rounded-lg border border-surface-border bg-surface-card shadow-[var(--card-shadow)]">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-surface-border px-4 py-3">
        <div>
          <h3 className="text-base font-semibold text-fg-heading">Needs attention</h3>
          <p className="text-xs text-fg-muted">
            {data ? `${alerts.length} of ${data.total} unresolved · by severity, then most recent` : 'By severity, then most recent'}
          </p>
        </div>
        <div role="group" aria-label="Filter by severity" className="flex gap-1.5">
          {FILTERS.map((filter) => (
            <button
              key={filter.label}
              type="button"
              aria-pressed={severity === filter.value}
              onClick={() => setSeverity(filter.value)}
              className={clsx(
                'rounded border px-3 py-1.5 text-xs font-medium transition-colors',
                severity === filter.value
                  ? 'border-brand-600 bg-brand-600 text-white'
                  : 'border-gray-700 text-fg-secondary hover:bg-surface-hover',
              )}
            >
              {filter.label}
            </button>
          ))}
        </div>
      </div>

      {error ? (
        <p role="alert" className="px-4 py-8 text-center text-sm text-red-400">
          The alert queue could not be read, so what needs attention is unknown.
        </p>
      ) : isLoading || !data ? (
        <p className="px-4 py-8 text-center text-sm text-fg-muted">Loading…</p>
      ) : alerts.length === 0 ? (
        <p className="px-4 py-8 text-center text-sm text-fg-muted">
          {severity ? `No unresolved ${severity} alerts.` : 'No unresolved alerts.'}
        </p>
      ) : (
        <ul className="divide-y divide-surface-divider">
          {alerts.map((alert) => (
            <li key={alert.id} className="flex items-center gap-3 px-4 py-3">
              <Badge tone={`severity-${alert.severity}` as BadgeTone} className="w-20 shrink-0 justify-center uppercase">
                {alert.severity}
              </Badge>
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-semibold text-fg-primary">{alert.title}</p>
                <p className="truncate text-xs text-fg-muted">
                  {[alert.source, alert.status.replace(/_/g, ' ')].filter(Boolean).join(' · ')}
                </p>
              </div>
              <span className="hidden shrink-0 text-xs text-fg-muted sm:block">
                {formatDistanceToNow(new Date(alert.createdAt), { addSuffix: true })}
              </span>
              <Link
                href={`/alerts/${alert.id}`}
                aria-label={`Details for ${alert.title}`}
                className="shrink-0 rounded bg-brand-600 px-3 py-1.5 text-xs font-medium text-white transition-colors hover:bg-brand-700"
              >
                Details
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
