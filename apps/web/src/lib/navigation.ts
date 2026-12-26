import {
  Activity, Bell, Bot, Briefcase, Building2, CalendarClock, Candy, ClipboardCheck, Coins, Compass, Crosshair, DatabaseZap,
  FileCheck, FileText, FlaskConical, Globe, Grid3x3, Inbox, KeyRound, LayoutDashboard, Library, Plug, Radar,
  Rocket, ScrollText, Settings, ShieldPlus, SlidersHorizontal, Smartphone, Sparkles, Store, Swords, Target, Timer,
  TrendingUp, UserCheck, Users, Waypoints, Workflow, type LucideIcon,
} from 'lucide-react';

/**
 * Every page the menu can open: what it is called, what it is for, and where.
 *
 * The one list behind the sidebar, the top bar's title and the command
 * palette. They each had their own, and the palette knew twelve of forty-one.
 *
 * `description` says what the page does and is what the menu shows on hover.
 * `keywords` carries the industry term where the label is plainer, so somebody
 * looking for "honeytokens" or "MTTR" still arrives.
 */
export interface NavPage {
  label: string;
  href: string;
  description: string;
  icon: LucideIcon;
  keywords: readonly string[];
  /** Only for administrators. The API enforces it; this hides a dead door. */
  adminOnly?: boolean;
  /** Only where this tenant manages others. */
  managingTenantOnly?: boolean;
}

export interface NavGroup {
  title: string;
  pages: readonly NavPage[];
}

export const NAV_GROUPS: readonly NavGroup[] = [
  {
    title: 'Overview',
    pages: [
      { label: 'Dashboard', href: '/dashboard', icon: LayoutDashboard, description: 'What is happening right now', keywords: ['home', 'overview', 'metrics'] },
      { label: 'System Health', href: '/dashboards/operations', icon: Activity, description: 'Whether events are arriving and being processed', keywords: ['soc operations', 'pipeline', 'ingest'] },
      { label: 'Performance Trends', href: '/dashboards/soc-insights', icon: TrendingUp, description: 'Response speed, false alarms and AI cost over time', keywords: ['soc insights', 'mttr', 'mtta', 'kpi'] },
    ],
  },
  {
    title: 'Respond',
    pages: [
      { label: 'Work Queue', href: '/queue', icon: Inbox, description: 'What to work on next, most urgent first', keywords: ['investigation queue', 'mine', 'unassigned', 'triage'] },
      { label: 'Alerts', href: '/alerts', icon: Bell, description: 'Every alert, by user, device or list', keywords: ['notifications', 'incidents', 'entities'] },
      { label: 'Cases', href: '/cases', icon: Briefcase, description: 'Alerts grouped into one investigation', keywords: ['investigations', 'tickets', 'incidents'] },
      { label: 'Attack Stories', href: '/campaigns', icon: Swords, description: 'Alerts linked across devices and days', keywords: ['campaigns', 'chain', 'multi-day', 'correlation'] },
      { label: 'AI Copilot', href: '/copilot', icon: Sparkles, description: 'Ask questions in plain English', keywords: ['assistant', 'chat', 'ai'] },
      { label: 'Shift Handover', href: '/shifts', icon: CalendarClock, description: 'Open work passed to the next team', keywords: ['shifts', 'handoff', 'on-call', 'rota'] },
    ],
  },
  {
    title: 'Investigate',
    pages: [
      { label: 'Threat Hunting', href: '/hunt', icon: Crosshair, description: 'Ask a question, save it, run it on a schedule', keywords: ['hunt', 'search', 'kql', 'esql', 'spl'] },
      { label: 'Search All Data', href: '/explore', icon: Compass, description: 'Events, identities, configuration and threat data', keywords: ['data explorer', 'explore', 'lake', 'sql', 'query', 'logs'] },
      { label: 'Search Your SIEMs', href: '/federated-search', icon: DatabaseZap, description: 'One search across every SIEM you have connected', keywords: ['federated search', 'splunk', 'sentinel', 'elastic', 'qradar'] },
      { label: 'Attack Graph', href: '/graph', icon: Waypoints, description: 'How users, devices and techniques connect', keywords: ['map', 'paths', 'entities'] },
      { label: 'Threat Intelligence', href: '/threat-intel', icon: Globe, description: 'Look up a suspicious address, domain or file', keywords: ['ioc', 'indicators', 'feeds', 'cti', 'kev'] },
    ],
  },
  {
    title: 'Detection',
    pages: [
      { label: 'Detection Rules', href: '/detection', icon: Radar, description: 'Write rules and switch them on or off', keywords: ['rules', 'detections', 'sigma'] },
      { label: 'Rule Library', href: '/detection/catalog', icon: Library, description: 'Browse and install ready-made rules', keywords: ['detection catalog', 'community', 'sigma'] },
      { label: 'Noisy Rules', href: '/detection/tuning', icon: SlidersHorizontal, description: 'Rules that raise too many false alarms', keywords: ['detection tuning', 'noise', 'false positive', 'suppress'] },
      { label: 'MITRE Coverage', href: '/detection/coverage', icon: Grid3x3, description: 'Which attack techniques your rules cover', keywords: ['att&ck', 'heatmap', 'techniques'] },
      { label: 'Weak Coverage', href: '/coverage-advisor', icon: ShieldPlus, description: 'Techniques with the fewest active rules', keywords: ['coverage advisor', 'gaps'] },
      { label: 'Attack Simulation', href: '/purple-team', icon: FlaskConical, description: 'Run safe attack tests and drills', keywords: ['purple team', 'atomic red team', 'caldera', 'tabletop'] },
      { label: 'AI Accuracy Check', href: '/evaluate', icon: Target, description: 'Compare the AI with your analysts’ past decisions', keywords: ['evaluate on history', 'replay', 'precision', 'recall'] },
    ],
  },
  {
    title: 'Watch',
    pages: [
      { label: 'Access Review', href: '/access-review', icon: UserCheck, description: 'Permissions people hold, and whether they use them', keywords: ['privileges', 'entitlements', 'unused'] },
      { label: 'File Changes', href: '/fim', icon: FileCheck, description: 'Changes to files that should not change', keywords: ['file integrity', 'fim', 'osquery'] },
      { label: 'Decoy Traps', href: '/honeytokens', icon: Candy, description: 'Fake credentials that alert when used', keywords: ['honeytokens', 'canary', 'deception'] },
      { label: 'AI Tools in Use', href: '/ai-estate', icon: Bot, description: 'AI apps, agents and keys seen in your estate', keywords: ['ai estate', 'shadow ai', 'mcp', 'llm'] },
    ],
  },
  {
    title: 'Automate & connect',
    pages: [
      { label: 'Connectors', href: '/connectors', icon: Plug, description: 'Bring in data from your security tools', keywords: ['integrations', 'data sources'] },
      { label: 'Response Playbooks', href: '/playbooks', icon: Workflow, description: 'Steps to run when something happens', keywords: ['playbooks', 'soar', 'automation'] },
      { label: 'Marketplace', href: '/marketplace', icon: Store, description: 'Ready-made rules, playbooks and plugins', keywords: ['add-ons', 'plugins', 'packs'] },
    ],
  },
  {
    title: 'Reports',
    pages: [
      { label: 'Weekly Report', href: '/reports/digest', icon: FileText, description: 'A summary for management, to print or save as PDF', keywords: ['executive digest', 'board'] },
      { label: 'Response Targets', href: '/sla', icon: Timer, description: 'Whether you respond within your SLA', keywords: ['sla tracking', 'breach', 'deadline'] },
      { label: 'Compliance', href: '/compliance', icon: ClipboardCheck, description: 'Checklists and proof for CERT-In, RBI, SEBI, DPDP, ISO 27001 and others', keywords: ['audit', 'frameworks', 'nist', 'pci', 'soc 2', 'cert-in', 'rbi', 'sebi', 'dpdp'] },
      { label: 'Costs', href: '/costs', icon: Coins, description: 'What the AI and the platform cost to run', keywords: ['cost dashboard', 'spend', 'tokens'] },
      { label: 'Audit Log', href: '/audit', icon: ScrollText, description: 'Who did what in Prahari, and when', keywords: ['activity', 'history'] },
    ],
  },
  {
    title: 'Administration',
    pages: [
      { label: 'Setup Guide', href: '/onboarding', icon: Rocket, description: 'Get this deployment ready to use', keywords: ['get started', 'onboarding'] },
      { label: 'Users', href: '/settings/users', icon: Users, description: 'Members and their roles', keywords: ['members', 'accounts'], adminOnly: true },
      { label: 'Roles & Permissions', href: '/settings/rbac', icon: KeyRound, description: 'What each role may do', keywords: ['rbac', 'access control'] },
      { label: 'Two-Step Login', href: '/settings/mfa', icon: Smartphone, description: 'A second check when signing in', keywords: ['two-factor', '2fa', 'mfa', 'passkey'] },
      { label: 'Managed Customers', href: '/mssp', icon: Building2, description: 'The organisations you look after', keywords: ['mssp', 'tenants', 'portfolio'], managingTenantOnly: true },
      { label: 'Settings', href: '/settings', icon: Settings, description: 'This deployment and your preferences', keywords: ['preferences', 'profile', 'tenant'] },
    ],
  },
];

export const NAV_PAGES: readonly NavPage[] = NAV_GROUPS.flatMap((group) => group.pages);

/** The page a path belongs to: the deepest match, so `/detection/catalog` is
 *  the library and not Detection Rules. */
export function pageForPath(pathname: string): NavPage | undefined {
  return NAV_PAGES.filter((page) => pathname === page.href || pathname.startsWith(`${page.href}/`)).sort(
    (a, b) => b.href.length - a.href.length,
  )[0];
}
