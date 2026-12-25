import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { SWRConfig } from 'swr';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { alertsApi } from '@/lib/api';
import { NeedsAttention } from './NeedsAttention';

const row = {
  id: 'a-1',
  title: 'Encoded PowerShell from Office',
  description: '',
  severity: 'critical',
  status: 'new',
  source: 'crowdstrike',
  tenantId: 't',
  createdAt: new Date().toISOString(),
  updatedAt: new Date().toISOString(),
};
const page = (alerts: unknown[], total: number) => ({ alerts, total, page: 1, pageSize: 6, facets: undefined }) as never;

function mount() {
  return render(
    <SWRConfig value={{ provider: () => new Map(), shouldRetryOnError: false }}>
      <NeedsAttention />
    </SWRConfig>,
  );
}

describe('NeedsAttention', () => {
  let list: ReturnType<typeof vi.spyOn>;
  beforeEach(() => {
    list = vi.spyOn(alertsApi, 'list').mockResolvedValue(page([row], 41));
  });
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('asks for unresolved alerts in the server’s priority order and links to each', async () => {
    mount();
    expect(await screen.findByRole('link', { name: /Details for Encoded PowerShell/ })).toHaveAttribute('href', '/alerts/a-1');
    expect(list).toHaveBeenCalledWith(expect.objectContaining({ unresolvedOnly: true, sort: 'priority' }));
    expect(screen.getByText(/1 of 41 unresolved/)).toBeInTheDocument();
  });

  it('narrows on the server, not over the six rows it holds', async () => {
    mount();
    fireEvent.click(screen.getByRole('button', { name: 'High' }));
    await screen.findByRole('link', { name: /Details/ });
    expect(list).toHaveBeenLastCalledWith(expect.objectContaining({ severity: 'high' }));
  });

  it('says a failed read is unknown, never that nothing is wrong', async () => {
    list.mockRejectedValue(new Error('503'));
    mount();
    expect(await screen.findByRole('alert')).toHaveTextContent('unknown');
    expect(screen.queryByText(/No unresolved/)).not.toBeInTheDocument();
  });
});
