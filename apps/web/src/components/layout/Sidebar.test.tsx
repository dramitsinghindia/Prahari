import { beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';

// Mock Next.js routing primitives. The Sidebar reads `usePathname` to decide
// which item is active and uses `<Link>` for navigation; for a smoke test we
// just need both to behave as plain functions/elements.
let path = '/dashboard';
let available: { role: string }[] = [];
vi.mock('./TenantProvider', () => ({ useTenant: () => ({ available }) }));
vi.mock('next/navigation', () => ({
  usePathname: () => path,
}));

vi.mock('next/link', () => ({
  default: ({
    children,
    href,
    className,
  }: {
    children: React.ReactNode;
    href: string;
    className?: string;
  }) => (
    <a href={href} className={className}>
      {children}
    </a>
  ),
}));

import { Sidebar } from './Sidebar';

const group = (name: string) => screen.getByRole('button', { name });
const isOpen = (name: string) => group(name).getAttribute('aria-expanded') === 'true';

describe('Sidebar', () => {
  beforeEach(() => {
    cleanup();
    localStorage.clear();
    path = '/dashboard';
    available = [];
  });

  it('renders the mark and opens only what an analyst uses all day', () => {
    render(<Sidebar />);
    expect(screen.getByText('Pra')).toBeInTheDocument();
    expect(screen.getByText('hari')).toBeInTheDocument();
    expect(['Overview', 'Respond'].every(isOpen)).toBe(true);
    expect(['Investigate', 'Detection', 'Watch', 'Automate & connect', 'Reports', 'Administration'].some(isOpen)).toBe(false);
  });

  it('opens a group on request and remembers it', () => {
    const { unmount } = render(<Sidebar />);
    fireEvent.click(group('Reports'));
    expect(isOpen('Reports')).toBe(true);
    unmount();
    render(<Sidebar />);
    expect(isOpen('Reports')).toBe(true);
  });

  it('always shows where you are', () => {
    path = '/honeytokens';
    render(<Sidebar />);
    expect(isOpen('Watch')).toBe(true);
    expect(screen.getByRole('link', { name: 'Decoy Traps' })).toBeVisible();
  });

  it('offers customer management only to a tenant that manages others', () => {
    const { unmount } = render(<Sidebar />);
    expect(screen.queryByText('Managed Customers')).toBeNull();
    unmount();
    available = [{ role: 'parent' }, { role: 'child' }];
    render(<Sidebar />);
    expect(screen.getByText('Managed Customers').closest('a')).toHaveAttribute('href', '/mssp');
  });

  it('renders the AGPL-3.0 license attribution in the footer', () => {
    render(<Sidebar />);
    expect(screen.getByRole('link', { name: /AGPL-3\.0 License/i })).toHaveAttribute('href', 'https://github.com/dramitsinghindia/Prahari');
  });
});
