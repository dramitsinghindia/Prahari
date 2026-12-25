'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { clsx } from 'clsx';
import {
  Activity,
  Bell,
  Bot,
  Briefcase,
  Building2,
  CalendarClock,
  Candy,
  ChartColumn,
  ClipboardCheck,
  Coins,
  Compass,
  Crosshair,
  DatabaseZap,
  FileCheck,
  FileText,
  FlaskConical,
  Globe,
  Grid3x3,
  History,
  Inbox,
  KeyRound,
  LayoutDashboard,
  Library,
  Lightbulb,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  Plug,
  Radar,
  Rocket,
  ScanSearch,
  ScrollText,
  Settings,
  Shield,
  ShieldPlus,
  SlidersHorizontal,
  Smartphone,
  Sparkles,
  Store,
  Swords,
  Timer,
  UserCheck,
  Users,
  Waypoints,
  Workflow,
  type LucideIcon,
} from 'lucide-react';
import { LiveQueueBadge } from './LiveQueueBadge';
import { useBrandLogo, useBranding } from '@/hooks/useBranding';
import { useConsoleVersion } from '@/hooks/useConsoleVersion';
import { authApi } from '@/lib/api';
import { Logo } from '@/components/landing/Logo';

interface NavItem {
  label: string;
  href: string;
  icon: LucideIcon;
  /** Hidden entirely for non-admin operators (server gates the API anyway). */
  adminOnly?: boolean;
  badge?: number;
  badgeColor?: string;
  /**
   * Optional live-data right slot. Renders in place of the static ``badge``
   * pill when present, so nav items that need real-time counts (e.g. the
   * Investigation Queue) can own their own polling without bloating this
   * component.
   */
  liveBadge?: React.ReactNode;
}

interface NavSection {
  title?: string;
  items: NavItem[];
}

const SIDEBAR_STORAGE_KEY = 'prahari-sidebar';

const navSections: NavSection[] = [
  {
    items: [
      {
        label: 'Dashboard',
        href: '/dashboard',
        icon: LayoutDashboard,
      },
      {
        label: 'SOC Insights',
        href: '/dashboards/soc-insights',
        icon: Lightbulb,
      },
      {
        label: 'SOC Operations',
        href: '/dashboards/operations',
        icon: Activity,
      },
    ],
  },
  {
    title: 'Threat Operations',
    items: [
      {
        label: 'Alerts',
        href: '/alerts',
        icon: Bell,
        badge: 0,
        badgeColor: 'bg-red-500',
      },
      {
        label: 'Investigation Queue',
        href: '/queue',
        icon: Inbox,
        liveBadge: <LiveQueueBadge />,
      },
      {
        label: 'Cases',
        href: '/cases',
        icon: Briefcase,
      },
      {
        label: 'Campaigns',
        href: '/campaigns',
        icon: Swords,
      },
      {
        label: 'Hunt',
        href: '/hunt',
        icon: Crosshair,
      },
      {
        label: 'Federated Search',
        href: '/federated-search',
        icon: DatabaseZap,
      },
      {
        label: 'Access Review',
        href: '/access-review',
        icon: UserCheck,
      },
      {
        label: 'Evaluate on History',
        href: '/evaluate',
        icon: History,
      },
      {
        label: 'Explore',
        href: '/explore',
        icon: Compass,
      },
      {
        label: 'Detection Rules',
        href: '/detection',
        icon: Radar,
      },
      {
        label: 'Detection Catalog',
        href: '/detection/catalog',
        icon: Library,
      },
      {
        label: 'MITRE Coverage',
        href: '/detection/coverage',
        icon: Grid3x3,
      },
      {
        label: 'Detection Tuning',
        href: '/detection/tuning',
        icon: SlidersHorizontal,
      },
      {
        label: 'Shifts',
        href: '/shifts',
        icon: CalendarClock,
      },
    ],
  },
  {
    title: 'Intelligence',
    items: [
      {
        label: 'Threat Intel',
        href: '/threat-intel',
        icon: Globe,
      },
      {
        label: 'Attack Graph',
        href: '/graph',
        icon: Waypoints,
      },
      {
        label: 'AI Copilot',
        href: '/copilot',
        icon: Sparkles,
      },
      {
        label: 'Coverage Advisor',
        href: '/coverage-advisor',
        icon: ShieldPlus,
      },
      {
        label: 'EASM',
        href: '/easm',
        icon: ScanSearch,
      },
    ],
  },
  {
    title: 'Automation',
    items: [
      {
        label: 'Playbooks',
        href: '/playbooks',
        icon: Workflow,
      },
      {
        label: 'Marketplace',
        href: '/marketplace',
        icon: Store,
      },
      {
        label: 'File Integrity (FIM)',
        href: '/fim',
        icon: FileCheck,
      },
      {
        label: 'Honeytokens',
        href: '/honeytokens',
        icon: Candy,
      },
      {
        label: 'AI Estate',
        href: '/ai-estate',
        icon: Bot,
      },
      {
        label: 'Purple Team',
        href: '/purple-team',
        icon: FlaskConical,
      },
    ],
  },
  {
    title: 'Platform',
    items: [
      {
        label: 'Get started',
        href: '/onboarding',
        icon: Rocket,
      },
      {
        label: 'Connectors',
        href: '/connectors',
        icon: Plug,
      },
      {
        label: 'Users',
        href: '/settings/users',
        icon: Users,
        adminOnly: true,
      },
      {
        label: 'Roles & Permissions',
        href: '/settings/rbac',
        icon: KeyRound,
      },
      {
        label: 'Two-factor auth',
        href: '/settings/mfa',
        icon: Smartphone,
      },
      {
        label: 'Compliance',
        href: '/compliance',
        icon: ClipboardCheck,
      },
      {
        label: 'MSSP Dashboard',
        href: '/mssp',
        icon: Building2,
      },
      {
        label: 'Team Analytics',
        href: '/analytics/team',
        icon: ChartColumn,
      },
      {
        label: 'SLA Tracking',
        href: '/sla',
        icon: Timer,
      },
      {
        label: 'Executive Digest',
        href: '/reports/digest',
        icon: FileText,
      },
      {
        label: 'Cost Dashboard',
        href: '/costs',
        icon: Coins,
      },
      {
        label: 'Audit Log',
        href: '/audit',
        icon: ScrollText,
      },
      {
        label: 'Settings',
        href: '/settings',
        icon: Settings,
      },
    ],
  },
];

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

  // The deepest matching link wins, so /detection/catalog does not also light
  // up Detection Rules.
  const activeHref = navSections
    .flatMap((section) => section.items)
    .map((item) => item.href)
    .filter((href) => pathname === href || pathname.startsWith(`${href}/`))
    .sort((a, b) => b.length - a.length)[0];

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
      <nav aria-label="Main navigation" className="flex-1 overflow-y-auto py-3 px-2 space-y-4">
        {navSections.map((section, si) => (
          <div key={si}>
            {section.title && (
              <>
                <p className={clsx('px-3 mb-1.5 text-[11px] font-semibold text-fg-subtle uppercase tracking-wider', labelClass)}>
                  {section.title}
                </p>
                {collapsed && <div aria-hidden="true" className="hidden md:block mx-3 mb-3 h-px bg-surface-border" />}
              </>
            )}
            <ul className="space-y-0.5">
              {section.items.filter((item) => !item.adminOnly || isAdmin).map((item) => {
                const active = item.href === activeHref;
                const Icon = item.icon;
                return (
                  <li key={item.href}>
                    <Link
                      href={item.href}
                      onClick={() => setMobileOpen(false)}
                      aria-current={active ? 'page' : undefined}
                      title={collapsed ? item.label : undefined}
                      className={clsx(
                        'relative flex items-center gap-3 px-3 py-2 rounded text-sm font-medium transition-colors duration-150',
                        active
                          ? 'bg-surface-active text-white before:absolute before:-left-2 before:inset-y-1.5 before:w-[3px] before:rounded-r before:bg-accent'
                          : 'text-fg-muted hover:text-white hover:bg-surface-hover'
                      )}
                    >
                      <Icon className="w-5 h-5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                      <span className={collapsed ? 'md:sr-only' : 'truncate'}>{item.label}</span>
                      {item.liveBadge
                        ? <span className={clsx('ml-auto', labelClass)}>{item.liveBadge}</span>
                        : typeof item.badge === 'number' && item.badge > 0 && (
                            <span
                              className={clsx('ml-auto text-xs font-bold px-1.5 py-0.5 rounded-full text-white', item.badgeColor ?? 'bg-gray-600', labelClass)}
                            >
                              {item.badge > 99 ? '99+' : item.badge}
                            </span>
                          )}
                    </Link>
                  </li>
                );
              })}
            </ul>
          </div>
        ))}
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
