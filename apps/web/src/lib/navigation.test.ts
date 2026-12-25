import { existsSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { NAV_GROUPS, NAV_PAGES, pageForPath } from './navigation';

const APP = join(process.cwd(), 'src/app');

describe('navigation', () => {
  it.each(NAV_PAGES.map((page) => [page.label, page.href]))('%s opens a page that exists', (_label, href) => {
    expect(['(app)', '(admin)'].some((group) => existsSync(join(APP, group, href, 'page.tsx')))).toBe(true);
  });

  it('gives every page its own name, address and icon', () => {
    for (const key of ['label', 'href', 'icon'] as const) {
      expect(new Set(NAV_PAGES.map((page) => page[key])).size).toBe(NAV_PAGES.length);
    }
    expect(new Set(NAV_GROUPS.map((group) => group.title)).size).toBe(NAV_GROUPS.length);
  });

  it.each([
    ['honeytokens', '/honeytokens'],
    ['purple team', '/purple-team'],
    ['soc insights', '/dashboards/soc-insights'],
    ['detection tuning', '/detection/tuning'],
    ['executive digest', '/reports/digest'],
  ])('still finds a renamed page by its old name: %s', (term, href) => {
    expect(NAV_PAGES.filter((page) => page.keywords.includes(term)).map((page) => page.href)).toEqual([href]);
  });

  it('matches the deepest page', () => {
    expect(pageForPath('/detection/catalog')?.label).toBe('Rule Library');
    expect(pageForPath('/detection/new')?.label).toBe('Detection Rules');
    expect(pageForPath('/alerts/123')?.label).toBe('Alerts');
    expect(pageForPath('/nowhere')).toBeUndefined();
  });
});
