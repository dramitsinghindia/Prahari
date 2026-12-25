import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { SWRConfig } from 'swr';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { AUTH_TOKEN_KEY, setActiveTenantId, type RegulatoryClock, type RegulatoryRegime } from '@/lib/api';
import { RegulatoryClocksPanel } from './RegulatoryClocksPanel';

const fetchMock = vi.fn<typeof fetch>();

const REGIMES: RegulatoryRegime[] = [
  { key: 'cert_in', label: 'CERT-In incident report', authority: 'CERT-In', starts_from: 'when noticed', region: 'India', note: '' },
  { key: 'gdpr_art33', label: 'GDPR Article 33 breach notification', authority: 'the DPA', starts_from: 'awareness', region: 'European Union', note: '' },
];

function clock(overrides: Partial<RegulatoryClock> = {}): RegulatoryClock {
  return {
    id: 'clock-1',
    regime: 'cert_in',
    label: 'CERT-In incident report',
    authority: 'CERT-In',
    starts_from: 'when noticed',
    rule_note: '',
    started_at: '2026-12-21T08:00:00Z',
    due_at: '2026-12-21T14:00:00Z',
    status: 'open',
    state: 'overdue',
    seconds_remaining: -60,
    filed_at: null,
    filed_by: null,
    reference: null,
    note: null,
    ...overrides,
  };
}

function route(clocks: RegulatoryClock[]) {
  fetchMock.mockImplementation(async (input, init) => {
    const url = String(input);
    if (url.endsWith('/api/v1/regulatory-regimes')) return Response.json(REGIMES);
    if (url.includes('/draft')) return Response.json({ regime: 'cert_in', text: 'CERT-In incident report\nPersons or records affected: [to be completed by the reporting officer]' });
    if (url.includes('/close')) {
      const body = JSON.parse(String(init?.body));
      if (body.status === 'not_required' && !body.note) {
        return new Response(JSON.stringify({ detail: 'say why the report was not required' }), { status: 422 });
      }
      return Response.json([clock({ status: body.status, state: 'filed_late', reference: body.reference })]);
    }
    return Response.json(clocks);
  });
}

function renderPanel() {
  const cache = new Map();
  return render(
    <SWRConfig value={{ provider: () => cache, dedupingInterval: 0 }}>
      <RegulatoryClocksPanel caseId="case-1" />
    </SWRConfig>,
  );
}

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal('fetch', fetchMock);
  window.localStorage.clear();
  window.localStorage.setItem(AUTH_TOKEN_KEY, 'regulatory-clocks-test-session');
  setActiveTenantId('tenant-one');
});

afterEach(() => {
  vi.unstubAllGlobals();
  window.localStorage.clear();
});

describe('RegulatoryClocksPanel', () => {
  it('shows an overdue clock as overdue and offers only regimes not yet started', async () => {
    route([clock()]);
    renderPanel();
    expect(await screen.findByText('Overdue')).toBeInTheDocument();
    expect(await screen.findByLabelText('GDPR Article 33 breach notification')).toBeInTheDocument();
    expect(screen.queryByLabelText('CERT-In incident report')).not.toBeInTheDocument();
  });

  it('shows the draft as the server wrote it, blanks included', async () => {
    route([clock()]);
    renderPanel();
    await userEvent.click(await screen.findByRole('button', { name: 'Draft report' }));
    expect(await screen.findByText(/to be completed by the reporting officer/)).toBeInTheDocument();
  });

  it("surfaces the server's refusal when 'not required' has no reason", async () => {
    route([clock()]);
    renderPanel();
    await userEvent.click(await screen.findByRole('button', { name: 'Not required' }));
    await waitFor(() => expect(screen.getByText(/say why the report was not required/)).toBeInTheDocument());
  });

  it('says so when no clock has been started', async () => {
    route([]);
    renderPanel();
    expect(await screen.findByText('No reporting clocks started.')).toBeInTheDocument();
  });

  it('names the zone of every time it shows, and gives UTC beside it', async () => {
    // It printed the browser's local time and called it UTC: in India, a
    // deadline five and a half hours away from the real one.
    vi.stubEnv('TZ', 'Asia/Kolkata');
    route([clock()]);
    renderPanel();
    expect(await screen.findByText(/19:30 GMT\+5:30 \(2026-12-21 14:00 UTC\)/)).toBeInTheDocument();
    vi.unstubAllEnvs();
  });

  it('groups the regimes by region and says what starts the one chosen', async () => {
    route([]);
    renderPanel();
    const india = await screen.findByRole('group', { name: 'India' });
    expect(india).toHaveTextContent('CERT-In incident report');
    expect(india).not.toHaveTextContent('GDPR');
    await userEvent.click(screen.getByLabelText('CERT-In incident report'));
    expect(screen.getByText(/starts when noticed/i)).toBeInTheDocument();
  });
});
