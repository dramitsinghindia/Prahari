import { GROUPS, STATUS_LABEL, type FrameworkData } from './FrameworkView';

/** Everything below is data: evidence is typed by people, so it is escaped. */
function esc(value: string | null | undefined): string {
  return (value ?? '').replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
}

export function checklistHtml(data: FrameworkData): string {
  const day = (value: string) => new Date(value).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' });
  const row = (item: FrameworkData['controls'][number]) => `
    <tr>
      <td>${esc(item.control.reference ?? item.control.control_id)}</td>
      <td><strong>${esc(item.control.title)}</strong><br>${esc(item.control.description)}</td>
      <td>${STATUS_LABEL[item.latest_status]}</td>
      <td>${
        item.evidence.map((ev) => `<p>${esc(ev.description ?? ev.title)}<br><small>${day(ev.collected_at)}, ${esc(STATUS_LABEL[ev.status as keyof typeof STATUS_LABEL])}</small></p>`).join('') ||
        `<em>None. ${esc(item.control.how)}</em>`
      }</td>
    </tr>`;
  const table = (items: FrameworkData['controls']) =>
    `<table><thead><tr><th>Rule</th><th>What is asked</th><th>Status</th><th>Proof</th></tr></thead><tbody>${items.map(row).join('')}</tbody></table>`;
  const grouped = data.controls.some((c) => c.control.support);
  const body = grouped
    ? GROUPS.map((g) => `<h2>${esc(g.title)}</h2>${table(data.controls.filter((c) => c.control.support === g.support))}`).join('')
    : table(data.controls);

  return `<!doctype html><html lang="en"><head><meta charset="utf-8"><title>${esc(data.framework_name)}</title><style>
    body{font:13px/1.45 Arial,sans-serif;color:#111;padding:24px}h1{font-size:20px;margin:0}h2{font-size:15px;margin:22px 0 6px}
    table{width:100%;border-collapse:collapse}th,td{border:1px solid #ccc;padding:6px;text-align:left;vertical-align:top}th{background:#f0f0f0}
    td:first-child{width:14%}td:nth-child(2){width:36%}td:nth-child(3){width:12%}p{margin:0 0 6px}tr{break-inside:avoid}@media print{body{padding:0}}
  </style></head><body>
    <h1>${esc(data.framework_name)}</h1>
    <p>${data.summary.approved} of ${data.summary.total} accepted. Printed from Prahari on ${day(data.generated_at)}.</p>
    ${data.source ? `<p>${esc(data.source.scope)} Source: ${esc(data.source.url)}, read on ${day(data.source.checked)}.</p>` : ''}
    <p>A working checklist. It is not legal advice, and completing it is not a certificate.</p>
    ${body}
  </body></html>`;
}

export function printChecklist(data: FrameworkData): void {
  const win = window.open('', '_blank');
  if (!win) return;
  win.document.write(checklistHtml(data));
  win.document.close();
  win.print();
}
