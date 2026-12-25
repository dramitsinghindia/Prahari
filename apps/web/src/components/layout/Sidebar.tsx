'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { clsx } from 'clsx';
import { ChevronDown, Menu, PanelLeftClose, PanelLeftOpen, Shield } from 'lucide-react';
import { LiveQueueBadge } from './LiveQueueBadge';
import { useBrandLogo, useBranding } from '@/hooks/useBranding';
import { useConsoleVersion } from '@/hooks/useConsoleVersion';
import { authApi } from '@/lib/api';
import { Logo } from '@/components/landing/Logo';
import { NAV_GROUPS, pageForPath, type NavPage } from '@/lib/navigation';
import { useTenant } from './TenantProvider';

const SIDEBAR_STORAGE_KEY = 'prahari-sidebar';
const GROUPS_STORAGE_KEY = 'prahari-sidebar-groups';

/** What an analyst uses all day. The rest opens on request, and the group
 *  holding the current page is always open. */
const OPEN_BY_DEFAULT = ['Overview', 'Respond'];

export function Sidebar() {
  // Resolved server-side from the organisation this tenant belongs to. An
  // unbranded deployment gets the platform defaults from the same call, so
  // there is one code path rather than two that drift.
  const { branding } = useBranding();
  const logoSrc = useBrandLogo(branding.logo_url);
  // Was `packageJson.version`, compiled into the bundle, while Settings →
  // About read a different build-time value. One runtime source now, so the
  // two footers cannot name different releases of the same console.
  const { version: consoleVersion } = useConsoleVersion();
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);

  // The width lives in a CSS variable keyed off `<html data-sidebar>`, so the
  // top bar and the main column follow without sharing React state.
  useEffect(() => {
    try {
      setCollapsed(window.localStorage.getItem(SIDEBAR_STORAGE_KEY) === 'collapsed');
    } catch {
      // Private mode: the menu simply starts expanded.
    }
  }, []);
  useEffect(() => {
    document.documentElement.dataset.sidebar = collapsed ? 'collapsed' : 'expanded';
  }, [collapsed]);
  const toggleCollapsed = () => {
    const next = !collapsed;
    setCollapsed(next);
    try {
      window.localStorage.setItem(SIDEBAR_STORAGE_KEY, next ? 'collapsed' : 'expanded');
    } catch {
      // As above; the choice lasts for this page.
    }
  };
  // On a phone the menu is a drawer and always shows its labels.
  const labelClass = collapsed ? 'md:hidden' : '';

  // Only a white-labelled organisation overrides the chrome. An unbranded
  // deployment keeps the compiled Tailwind palette, so the platform console
  // is byte-for-byte what it was rather than the same colours restated as
  // inline styles.
  const brandFrameStyle = branding.is_white_labelled
    ? { borderColor: branding.accent_color, backgroundColor: `${branding.accent_color}33` }
    : undefined;

  // Users management is admin-only. The nav item is hidden entirely for
  // viewer/infosec — the server refuses the page's API calls anyway, but
  // showing a door that only opens for someone else is a lie in chrome.
  // Client-side gate is a courtesy; `/api/v1/admin/users` is the real gate.
  const [meRole, setMeRole] = useState<string | null>(null);
  useEffect(() => {
    setMeRole(authApi.currentUser()?.role ?? null);
  }, []);
  const isAdmin = meRole === 'admin';

  const activeHref = pageForPath(pathname)?.href;

  const [openGroups, setOpenGroups] = useState<string[]>(OPEN_BY_DEFAULT);
  useEffect(() => {
    try {
      const saved: unknown = JSON.parse(window.localStorage.getItem(GROUPS_STORAGE_KEY) ?? 'null');
      if (Array.isArray(saved)) setOpenGroups(saved.filter((title) => typeof title === 'string'));
    } catch {
      // Unreadable or private mode: the defaults stand.
    }
  }, []);
  const toggleGroup = (title: string) => {
    const next = openGroups.includes(title) ? openGroups.filter((t) => t !== title) : [...openGroups, title];
    setOpenGroups(next);
    try {
      window.localStorage.setItem(GROUPS_STORAGE_KEY, JSON.stringify(next));
    } catch {
      // The choice lasts for this page.
    }
  };

  const { available } = useTenant();
  const managesTenants = available.some((tenant) => tenant.role === 'parent');
  const visible = (page: NavPage) => (!page.adminOnly || isAdmin) && (!page.managingTenantOnly || managesTenants);

  return (
    <>
      {/* Mobile hamburger */}
      <button
        type="button"
        aria-label="Open navigation"
        onClick={() => setMobileOpen(true)}
        className="md:hidden fixed top-3.5 left-3 z-30 p-2 rounded text-fg-secondary hover:text-fg-primary"
      >
        <Menu className="w-5 h-5" aria-hidden="true" />
      </button>

      {/* Backdrop */}
      {mobileOpen && (
        <div
          className="md:hidden fixed inset-0 z-30 bg-black/60"
          onClick={() => setMobileOpen(false)}
        />
      )}

    <aside
      aria-label="Application sidebar"
      data-theme="dark"
      className={clsx(
        'console-chrome fixed inset-y-0 left-0 w-60 md:w-[var(--sidebar-width)] flex flex-col bg-surface-raised border-t-[3px] border-t-accent z-40 transition-[transform,width] duration-200',
        mobileOpen ? 'translate-x-0' : '-translate-x-full md:translate-x-0'
      )}
    >
      {/* Logo */}
      <div className={clsx('flex shrink-0 items-center gap-3 px-4 h-[61px] bg-surface-subtle', collapsed && 'md:px-3.5')}>
        <div
          className="flex-shrink-0 w-9 h-9 rounded bg-surface-active border border-surface-border flex items-center justify-center overflow-hidden"
          style={brandFrameStyle}
        >
          {logoSrc ? (
            // An object URL over bytes this deployment served. The raw path
            // cannot go here: the asset route authenticates a bearer token
            // and an `<img>` can only carry a cookie.
            // eslint-disable-next-line @next/next/no-img-element
            <img src={logoSrc} alt="" className="w-full h-full object-contain" />
          ) : (
            // A white-labelled console without a logo gets the neutral shield:
            // it must not show this project's mark as the customer's own.
            <span className={branding.is_white_labelled ? 'text-accent' : 'text-white'}>
              {branding.is_white_labelled ? <Shield className="w-5 h-5" aria-hidden="true" /> : <Logo size={20} />}
            </span>
          )}
        </div>
        <div className={labelClass}>
          {branding.is_white_labelled ? (
            <span className="text-fg-primary font-bold text-base tracking-tight" style={{ color: branding.primary_color }}>
              {branding.product_name}
            </span>
          ) : (
            <>
              <span className="text-white font-bold text-lg tracking-tight">Pra</span>
              <span className="text-accent font-bold text-lg tracking-tight">hari</span>
              <p className="text-xs text-fg-subtle -mt-0.5">AI SOC</p>
            </>
          )}
        </div>
        {/* No status pill here. There is no data source in this file, so the
            green animated "Live" dot that used to sit beside the product name
            rendered on every page including one whose API was entirely down.
            `LiveFeedPanel` drives the same idea off the realtime socket and
            distinguishes connected-but-silent from receiving. */}
      </div>

      {/* Nav */}
      <nav aria-label="Main navigation" className="flex-1 overflow-y-auto py-3 px-2 space-y-2">
        {NAV_GROUPS.map((group) => {
          const pages = group.pages.filter(visible);
          const holdsCurrent = pages.some((page) => page.href === activeHref);
          const open = holdsCurrent || openGroups.includes(group.title);
          return (
            <div key={group.title}>
              <button
                type="button"
                aria-expanded={open}
                onClick={() => toggleGroup(group.title)}
                disabled={holdsCurrent}
                className={clsx(
                  'flex w-full items-center justify-between rounded px-3 py-1.5 text-[11px] font-semibold uppercase tracking-wider text-fg-subtle',
                  !holdsCurrent && 'hover:bg-surface-hover hover:text-white',
                  labelClass,
                )}
              >
                {group.title}
                <ChevronDown className={clsx('h-3.5 w-3.5 transition-transform', !open && '-rotate-90')} aria-hidden="true" />
              </button>
              {collapsed && <div aria-hidden="true" className="hidden md:block mx-3 my-2 h-px bg-surface-border" />}
              {/* The icon rail has no headings to open, so it shows every page. */}
              <ul className={clsx('space-y-0.5', !open && (collapsed ? 'hidden md:block' : 'hidden'))}>
                {pages.map((page) => {
                  const active = page.href === activeHref;
                  const Icon = page.icon;
                  return (
                    <li key={page.href}>
                      <Link
                        href={page.href}
                        onClick={() => setMobileOpen(false)}
                        aria-current={active ? 'page' : undefined}
                        title={collapsed ? `${page.label}: ${page.description}` : page.description}
                        className={clsx(
                          'relative flex items-center gap-3 px-3 py-2 rounded text-sm font-medium transition-colors duration-150',
                          active
                            ? 'bg-surface-active text-white before:absolute before:-left-2 before:inset-y-1.5 before:w-[3px] before:rounded-r before:bg-accent'
                            : 'text-fg-muted hover:text-white hover:bg-surface-hover',
                        )}
                      >
                        <Icon className="w-5 h-5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                        <span className={collapsed ? 'md:sr-only' : 'truncate'}>{page.label}</span>
                        {page.href === '/queue' && (
                          <span className={clsx('ml-auto', labelClass)}>
                            <LiveQueueBadge />
                          </span>
                        )}
                      </Link>
                    </li>
                  );
                })}
              </ul>
            </div>
          );
        })}
      </nav>

      {/* Footer */}
      <div className="flex shrink-0 items-center gap-2 px-3 py-2.5 border-t border-surface-border bg-surface-subtle">
        <button
          type="button"
          onClick={toggleCollapsed}
          aria-label={collapsed ? 'Expand menu' : 'Collapse menu'}
          aria-expanded={!collapsed}
          className="hidden md:inline-flex p-2 rounded text-fg-muted hover:text-white hover:bg-surface-hover"
        >
          {collapsed ? <PanelLeftOpen className="w-5 h-5" aria-hidden="true" /> : <PanelLeftClose className="w-5 h-5" aria-hidden="true" />}
        </button>
        <div className={clsx('flex items-center gap-2 text-xs text-fg-subtle', labelClass)}>
          {/* Nothing until the answer arrives, then the answer — including
              "unknown". A placeholder here would be a guess rendered in the
              same place a real version goes. */}
          <span className="font-mono">
            {consoleVersion === null ? '' : consoleVersion === 'unknown' ? 'version unknown' : `v${consoleVersion}`}
          </span>
          <span>·</span>
          <a
            href="https://github.com/dramitsinghindia/Prahari"
            target="_blank"
            rel="noopener noreferrer"
            className="hover:text-fg-muted transition-colors"
          >
            AGPL-3.0 License
          </a>
        </div>
      </div>
    </aside>
    </>
  );
}
