'use client';

import { useState } from 'react';
import useSWR from 'swr';
import { apiFetch, authedFetcher } from '@/lib/api';

interface ControlOut {
  id: string;
  framework: string;
  control_id: string;
  category: string;
  title: string;
  description: string | null;
}

interface EvidenceOut {
  id: string;
  control_id: string;
  evidence_type: string;
  title: string;
  description: string | null;
  status: string;
  collected_at: string;
}

interface ControlWithEvidence {
  control: ControlOut;
  evidence: EvidenceOut[];
  latest_status: string;
}

interface SOC2Summary {
  total: number;
  collected: number;
  review: number;
  approved: number;
  rejected: number;
  pct: number;
}

interface SOC2Response {
  summary: SOC2Summary;
  controls: ControlWithEvidence[];
}


const STATUS_STYLES: Record<string, string> = {
  collected: 'bg-green-900/60 text-green-300 border-green-800',
  approved: 'bg-emerald-900/60 text-emerald-300 border-emerald-800',
  review: 'bg-yellow-900/60 text-yellow-300 border-yellow-800',
  rejected: 'bg-red-900/60 text-red-300 border-red-800',
  missing: 'bg-surface-hover text-fg-muted border-surface-border',
};

const STATUS_DOT: Record<string, string> = {
  collected: 'bg-green-400',
  approved: 'bg-emerald-500',
  review: 'bg-yellow-400',
  rejected: 'bg-red-400',
  missing: 'bg-gray-300',
};

function StatusBadge({ status }: { status: string }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-xs font-medium border ${STATUS_STYLES[status] ?? STATUS_STYLES.missing}`}
    >
      <span className={`w-1.5 h-1.5 rounded-full ${STATUS_DOT[status] ?? STATUS_DOT.missing}`} />
      {status}
    </span>
  );
}

function SummaryCard({ label, value, color }: { label: string; value: number; color: string }) {
  return (
    <div className="bg-surface-card rounded-lg border border-surface-border p-4">
      <p className="text-sm text-fg-muted">{label}</p>
      <p className={`text-3xl font-bold mt-1 ${color}`}>{value}</p>
    </div>
  );
}

export function SOC2View() {
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [collecting, setCollecting] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [categoryFilter, setCategoryFilter] = useState('');

  const { data, error, isLoading, mutate } = useSWR<SOC2Response>(
    '/api/v1/compliance/soc2',
    authedFetcher,
    { revalidateOnFocus: false }
  );

  const handleCollect = async () => {
    setCollecting(true);
    try {
      await apiFetch('/api/v1/compliance/soc2/collect', {
        method: 'POST',
        credentials: 'include',
      });
      await mutate();
    } finally {
      setCollecting(false);
    }
  };

  const handleExport = async () => {
    setExporting(true);
    try {
      const res = await apiFetch('/api/v1/compliance/soc2/export', { credentials: 'include' });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const json = await res.json();
      // Generate a printable HTML page for PDF export
      const html = buildPDFHtml(json);
      const win = window.open('', '_blank');
      if (win) {
        win.document.write(html);
        win.document.close();
        win.focus();
        setTimeout(() => win.print(), 500);
      }
    } finally {
      setExporting(false);
    }
  };

  const categories = data
    ? [...new Set(data.controls.map((c) => c.control.category))]
    : [];

  const filtered = data?.controls.filter(
    (c) => !categoryFilter || c.control.category === categoryFilter
  );

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-start justify-between">
        <div>
          <h1 className="text-2xl font-bold text-fg-primary">SOC 2 Evidence Dashboard</h1>
          <p className="text-sm text-fg-muted mt-1">
            Trust Services Criteria — auto-collected from platform activity
          </p>
        </div>
        <div className="flex gap-2">
          <button
            onClick={handleCollect}
            disabled={collecting}
            className="px-4 py-2 text-sm font-medium bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 disabled:opacity-50 transition-colors"
          >
            {collecting ? 'Collecting…' : '↻ Collect Evidence'}
          </button>
          <button
            onClick={handleExport}
            disabled={exporting || !data}
            className="px-4 py-2 text-sm font-medium bg-surface-card border border-surface-border text-fg-secondary rounded-lg hover:bg-surface-subtle disabled:opacity-50 transition-colors"
          >
            {exporting ? 'Generating…' : '⬇ Export PDF'}
          </button>
        </div>
      </div>

      {/* Summary cards */}
      {data && (
        <>
          {/* Readiness gauge */}
          <div className="bg-surface-card rounded-xl border border-surface-border p-6">
            <div className="flex items-center justify-between mb-3">
              <span className="font-semibold text-fg-primary">Overall Readiness</span>
              <span className="text-2xl font-bold text-indigo-400">{data.summary.pct}%</span>
            </div>
            <div className="w-full bg-surface-hover rounded-full h-3">
              <div
                className="h-3 rounded-full bg-emerald-500 transition-all duration-700"
                style={{ width: `${data.summary.pct}%` }}
              />
            </div>
            <p className="text-xs text-fg-subtle mt-2">
              {data.summary.collected + data.summary.approved} of {data.summary.total} controls have evidence
            </p>
          </div>

          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <SummaryCard label="Total Controls" value={data.summary.total} color="text-fg-primary" />
            <SummaryCard label="Collected" value={data.summary.collected} color="text-green-400" />
            <SummaryCard label="Needs Review" value={data.summary.review} color="text-yellow-400" />
            <SummaryCard label="Approved" value={data.summary.approved} color="text-emerald-400" />
          </div>
        </>
      )}

      {/* Category filter */}
      {categories.length > 0 && (
        <div className="flex flex-wrap gap-2">
          <button
            onClick={() => setCategoryFilter('')}
            className={`px-3 py-1.5 text-xs rounded-full border transition-colors ${
              !categoryFilter
                ? 'bg-indigo-950/40 border-indigo-800 text-indigo-300'
                : 'bg-surface-card border-surface-border text-fg-muted hover:border-surface-border'
            }`}
          >
            All
          </button>
          {categories.map((cat) => (
            <button
              key={cat}
              onClick={() => setCategoryFilter(cat === categoryFilter ? '' : cat)}
              className={`px-3 py-1.5 text-xs rounded-full border transition-colors ${
                categoryFilter === cat
                  ? 'bg-indigo-950/40 border-indigo-800 text-indigo-300'
                  : 'bg-surface-card border-surface-border text-fg-muted hover:border-surface-border'
              }`}
            >
              {cat}
            </button>
          ))}
        </div>
      )}

      {/* Loading / error states */}
      {isLoading && (
        <div className="bg-surface-card rounded-xl border border-surface-border p-12 text-center text-fg-subtle text-sm">
          Loading compliance data…
        </div>
      )}
      {error && (
        <div className="bg-red-950/40 rounded-xl border border-red-800 p-6 text-center text-red-400 text-sm">
          Failed to load SOC 2 data. Ensure evidence has been collected.
        </div>
      )}

      {/* Controls list */}
      {filtered && filtered.length > 0 && (
        <div className="space-y-2">
          {filtered.map((item) => (
            <div
              key={item.control.id}
              className="bg-surface-card rounded-xl border border-surface-border shadow-sm overflow-hidden"
            >
              <button
                className="w-full text-left px-5 py-4 flex items-start gap-4 hover:bg-surface-subtle transition-colors"
                onClick={() =>
                  setExpandedId(expandedId === item.control.id ? null : item.control.id)
                }
              >
                <div className="flex-shrink-0 w-16 text-center">
                  <span className="text-xs font-mono font-bold text-indigo-400">
                    {item.control.control_id}
                  </span>
                </div>
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-semibold text-fg-primary">{item.control.title}</p>
                  <p className="text-xs text-fg-subtle mt-0.5">{item.control.category}</p>
                </div>
                <StatusBadge status={item.latest_status} />
                <span className="text-fg-subtle text-xs ml-2">
                  {expandedId === item.control.id ? '▲' : '▼'}
                </span>
              </button>

              {expandedId === item.control.id && (
                <div className="px-5 pb-5 border-t border-surface-border bg-surface-subtle">
                  {item.control.description && (
                    <p className="text-sm text-fg-muted mt-3 mb-4">{item.control.description}</p>
                  )}
                  <h4 className="text-xs font-semibold text-fg-muted uppercase tracking-wider mb-2">
                    Evidence ({item.evidence.length})
                  </h4>
                  {item.evidence.length === 0 ? (
                    <p className="text-sm text-fg-subtle italic">
                      No evidence collected yet. Click &ldquo;Collect Evidence&rdquo; to auto-gather.
                    </p>
                  ) : (
                    <div className="space-y-2">
                      {item.evidence.map((ev) => (
                        <div
                          key={ev.id}
                          className="bg-surface-card rounded-lg border border-surface-border p-3 flex items-start gap-3"
                        >
                          <div className="flex-1">
                            <p className="text-sm font-medium text-fg-primary">{ev.title}</p>
                            {ev.description && (
                              <p className="text-xs text-fg-muted mt-0.5">{ev.description}</p>
                            )}
                            <p className="text-xs text-fg-subtle mt-1" suppressHydrationWarning>
                              {new Date(ev.collected_at).toLocaleString()} · {ev.evidence_type}
                            </p>
                          </div>
                          <StatusBadge status={ev.status} />
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {!isLoading && !error && data && data.controls.length === 0 && (
        <div className="bg-surface-card rounded-xl border border-surface-border p-12 text-center">
          <p className="text-fg-muted text-sm mb-4">No SOC 2 controls found in the database.</p>
          <button
            onClick={handleCollect}
            className="px-4 py-2 text-sm font-medium bg-indigo-600 text-white rounded-lg hover:bg-indigo-700"
          >
            Collect Evidence Now
          </button>
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// PDF export helper — generates a printable HTML document
// ---------------------------------------------------------------------------

function buildPDFHtml(data: any): string {
  const controlRows = (data.controls ?? [])
    .map(
      (c: any) => `
    <tr>
      <td class="ctrl-id">${c.control_id}</td>
      <td>${c.title}</td>
      <td>${c.category}</td>
      <td class="status-${c.latest_status}">${c.latest_status}</td>
      <td>${(c.evidence ?? []).map((e: any) => e.title).join('<br/>')}</td>
    </tr>`
    )
    .join('');

  return `<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8" />
  <title>SOC 2 Evidence Report</title>
  <style>
    body { font-family: Arial, sans-serif; font-size: 12px; color: #111; margin: 2cm; }
    h1 { font-size: 20px; margin-bottom: 4px; }
    .meta { color: #555; font-size: 11px; margin-bottom: 24px; }
    .summary { display: flex; gap: 24px; margin-bottom: 24px; }
    .summary-item { border: 1px solid #ddd; border-radius: 8px; padding: 12px 20px; }
    .summary-item .val { font-size: 28px; font-weight: bold; }
    .summary-item .lbl { font-size: 11px; color: #666; }
    table { width: 100%; border-collapse: collapse; }
    th { background: #f0f0f0; text-align: left; padding: 8px; font-size: 11px; }
    td { padding: 7px 8px; border-bottom: 1px solid #eee; vertical-align: top; font-size: 11px; }
    .ctrl-id { font-family: monospace; font-weight: bold; color: #4f46e5; }
    .status-collected { color: #16a34a; font-weight: 600; }
    .status-approved { color: #059669; font-weight: 600; }
    .status-review { color: #d97706; font-weight: 600; }
    .status-rejected { color: #dc2626; font-weight: 600; }
    .status-missing { color: #9ca3af; }
    @media print { body { margin: 1cm; } }
  </style>
</head>
<body>
  <h1>SOC 2 Type I Evidence Report</h1>
  <p class="meta">Generated: ${data.generated_at} · Tenant: ${data.tenant_id}</p>
  <div class="summary">
    <div class="summary-item"><div class="val">${data.summary?.pct ?? 0}%</div><div class="lbl">Readiness</div></div>
    <div class="summary-item"><div class="val">${data.summary?.total ?? 0}</div><div class="lbl">Total Controls</div></div>
    <div class="summary-item"><div class="val">${data.summary?.collected ?? 0}</div><div class="lbl">Collected</div></div>
    <div class="summary-item"><div class="val">${data.summary?.review ?? 0}</div><div class="lbl">Needs Review</div></div>
    <div class="summary-item"><div class="val">${data.summary?.approved ?? 0}</div><div class="lbl">Approved</div></div>
  </div>
  <table>
    <thead>
      <tr>
        <th>Control</th>
        <th>Title</th>
        <th>Category</th>
        <th>Status</th>
        <th>Evidence</th>
      </tr>
    </thead>
    <tbody>${controlRows}</tbody>
  </table>
</body>
</html>`;
}
