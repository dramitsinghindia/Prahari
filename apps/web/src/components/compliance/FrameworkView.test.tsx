import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { SWRConfig } from 'swr';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';

import { FrameworkView, type FrameworkData } from './FrameworkView';
import { checklistHtml } from './printChecklist';

const fetchMock = vi.fn<typeof fetch>();

function control(id: string, title: string, over: Record<string, unknown> = {}, evidence: FrameworkData['controls'][number]['evidence'] = []) {
  return {
    control: { control_id: id, title, description: `Asks ${id}`, automatable: false, support: 'yours', how: `How ${id}`, reference: `Rule ${id}`, ...over },
    evidence,
    latest_status: evidence[0]?.status ?? 'missing',
  } as FrameworkData['controls'][number];
}

const DATA: FrameworkData = {
  framework: 'CERT-In',
  framework_name: 'CERT-In directions, 28 April 2022',
  source: { name: 'CERT-In', scope: 'For everyone.', url: 'https://example.test/rule', checked: '2026-12-26' },
  summary: { total: 3, approved: 0, collected: 1, rejected: 0, missing: 2, pct: 0 },
  controls: [
    control('A', 'Report in 6 hours', { support: 'evidence', automatable: true }, [
      { id: 'ev-1', evidence_type: 'attestation', title: 't', description: '2 filed, <b>1</b> late', status: 'pending', collected_at: '2026-12-26T10:00:00Z' },
    ]),
    control('B', 'Keep logs', { support: 'evidence', automatable: true }),
    control('C', 'Name a contact'),
  ],
  generated_at: '2026-12-26T10:00:00Z',
};

const posted = () => fetchMock.mock.calls.filter(([, init]) => init?.method === 'POST').map(([url, init]) => ({ url: String(url), body: JSON.parse(String(init?.body)) }));

function show(review: () => Response = () => Response.json({})) {
  fetchMock.mockImplementation(async (input) => {
    const url = String(input);
    if (url.endsWith('/collect')) {
      return Response.json({
        collected: 1,
        manual: 2,
        results: [
          { control_id: 'B', outcome: 'manual', detail: 'Set to keep 90 days.' },
          { control_id: 'C', outcome: 'manual', detail: 'No attestation is implemented.' },
        ],
      });
    }
    if (url.includes('/review')) return review();
    if (url.includes('/evidence')) return Response.json({}, { status: 201 });
    return Response.json(DATA);
  });
  render(
    <SWRConfig value={{ provider: () => new Map(), dedupingInterval: 0 }}>
      <FrameworkView framework="cert_in" />
    </SWRConfig>,
  );
}

beforeEach(() => vi.stubGlobal('fetch', fetchMock));
afterEach(() => {
  fetchMock.mockReset();
  vi.unstubAllGlobals();
});

it('separates what Prahari shows from what the organisation must', async () => {
  show();
  expect(await screen.findByRole('heading', { name: 'Prahari can show its records' })).toBeInTheDocument();
  expect(screen.getByRole('heading', { name: 'Yours to show' })).toBeInTheDocument();
  expect(screen.queryByRole('heading', { name: 'Prahari does part of this' })).not.toBeInTheDocument();
  expect(screen.getByRole('link', { name: 'Read the rule' })).toHaveAttribute('href', 'https://example.test/rule');
});

it('filters by the statuses the API sends', async () => {
  show();
  await userEvent.click(await screen.findByRole('button', { name: 'Waiting for review 1' }));
  expect(screen.getByText('Report in 6 hours')).toBeInTheDocument();
  expect(screen.queryByText('Keep logs')).not.toBeInTheDocument();
});

it('accepts evidence, and says so when the role may not', async () => {
  show(() => Response.json({ detail: 'missing settings:write' }, { status: 403 }));
  await userEvent.click(await screen.findByRole('button', { name: /Report in 6 hours/ }));
  await userEvent.click(screen.getByRole('button', { name: 'Accept' }));
  expect(await screen.findByText(/Ask an administrator/)).toBeInTheDocument();
  expect(posted()[0]).toEqual({ url: expect.stringContaining('/evidence/ev-1/review'), body: { decision: 'accepted' } });
});

it('adds the organisation’s own proof under the key the API stores', async () => {
  show();
  await userEvent.click(await screen.findByRole('button', { name: /Name a contact/ }));
  await userEvent.type(screen.getByLabelText(/Add your own proof/), 'Form sent 3 March');
  await userEvent.click(screen.getByRole('button', { name: 'Add' }));
  await waitFor(() => expect(posted()[0]?.body).toMatchObject({ framework: 'CERT-In', control_id: 'C', evidence_kind: 'policy', summary: 'Form sent 3 March' }));
});

it('gives the reason when Prahari looked and had nothing', async () => {
  show();
  await userEvent.click(await screen.findByRole('button', { name: 'Collect proof from Prahari' }));
  expect(await screen.findByRole('status')).toHaveTextContent('Collected proof for 1 of 3');
  await userEvent.click(screen.getByRole('button', { name: /Keep logs/ }));
  expect(screen.getByText(/Set to keep 90 days/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: /Name a contact/ }));
  expect(screen.queryByText(/No attestation is implemented/)).not.toBeInTheDocument();
});

it('prints every duty, with typed text escaped', () => {
  const html = checklistHtml(DATA);
  expect(html).not.toContain('<b>1</b>');
  for (const text of ['Report in 6 hours', 'Keep logs', 'Name a contact', 'not a certificate']) expect(html).toContain(text);
});
