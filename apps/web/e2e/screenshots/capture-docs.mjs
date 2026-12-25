#!/usr/bin/env node
/**
 * Photograph a running console for the documentation.
 *
 *     PRAHARI_SCREENCAST_EMAIL=... PRAHARI_SCREENCAST_PASSWORD=... \
 *       node apps/web/e2e/screenshots/capture-docs.mjs [name ...]
 *
 * Reads the console at PRAHARI_SCREENCAST_URL (default http://localhost:3000)
 * and writes `apps/web/public/screenshots/`, then copies the ones the docs
 * site embeds. Name captures to take only those. It only looks: it creates and
 * changes nothing. What the images show is therefore whatever your system
 * holds, so read the captions again afterwards (see the README beside them).
 */
import { copyFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium, devices } from '@playwright/test';

const WEB = join(dirname(fileURLToPath(import.meta.url)), '../..');
const OUT = join(WEB, 'public/screenshots');
const DOCS = join(WEB, '../docs/static/img/console');
const BASE = (process.env.PRAHARI_SCREENCAST_URL ?? 'http://localhost:3000').replace(/\/$/, '');
const { PRAHARI_SCREENCAST_EMAIL: EMAIL, PRAHARI_SCREENCAST_PASSWORD: PASSWORD } = process.env;
if (!EMAIL || !PASSWORD) {
  console.error('Set PRAHARI_SCREENCAST_EMAIL and PRAHARI_SCREENCAST_PASSWORD.');
  process.exit(2);
}

const alertsWithRail = async (page, tab) => {
  await page.locator('main a[href^="/alerts/"]').first().click({ noWaitAfter: true });
  await page.waitForTimeout(2500);
  if (!tab) return;
  await page.getByRole('tab', { name: tab }).first().click();
  // The rail's own text is the subject here, and it starts below the fold.
  await page.getByRole('tab', { name: tab }).first().evaluate((node) => node.scrollIntoView({ block: 'center' }));
  await page.mouse.move(700, 600);
  await page.mouse.wheel(0, 260);
};
const openFirst = async (page, selector) => {
  const href = await page.locator(selector).first().getAttribute('href');
  await page.goto(BASE + href, { waitUntil: 'domcontentloaded' });
  await page.waitForTimeout(5000);
};
const openPlaybook = async (page) => {
  await page.getByPlaceholder(/search playbooks/i).fill('approval');
  await page.waitForTimeout(1500);
  await openFirst(page, 'main a[href^="/playbooks/"]:not([href$="/new"])');
};
const providerForm = async (page, provider) => {
  await page.getByRole('button', { name: /configure byok/i }).first().click();
  await page.getByRole('combobox', { name: /provider/i }).selectOption(provider);
  await page.getByRole('combobox', { name: /provider/i }).scrollIntoViewIfNeeded();
};

/** name, path, whether the docs site embeds it, and what to do on the page. */
const CAPTURES = [
  ['dashboard', '/dashboard', true],
  ['soc-operations', '/dashboards/operations', true],
  ['alerts-queue', '/alerts?view=alerts', true, (page) => alertsWithRail(page)],
  ['investigation-rail', '/alerts?view=alerts', false, (page) => alertsWithRail(page, 'Story')],
  ['ai-triage-verdict', '/alerts?view=alerts', true, (page) => alertsWithRail(page, 'Details')],
  ['entity-risk-queue', '/alerts', false],
  ['cases', '/cases', false],
  ['case-related-cases', '/cases', false, (page) => openFirst(page, 'main a[href^="/cases/"]')],
  ['threat-intel-kev', '/threat-intel', true],
  ['attack-graph', '/graph', false, (page) => page.waitForTimeout(5000)],
  ['hunt', '/hunt', false],
  ['federated-search', '/federated-search', false],
  ['detection-rules', '/detection', false],
  ['playbooks', '/playbooks', false],
  ['playbook-editor', '/playbooks', false, (page) => openPlaybook(page)],
  ['connector-wizard', '/connectors', false],
  ['onboarding-model', '/onboarding', false],
  ['byok-bedrock', '/settings?tab=deployment', false, (page) => providerForm(page, 'aws-bedrock')],
  ['byok-vertex', '/settings?tab=deployment', false, (page) => providerForm(page, 'google-vertex')],
  ['notifications-settings', '/settings?tab=notifications', 'docs-only'],
];

// With the graph store stopped the same page says so. Taken only by name.
const DEGRADED = ['attack-graph-core-degraded', '/graph', false];

const wanted = process.argv.slice(2);
const chosen = wanted.length ? [...CAPTURES, DEGRADED].filter(([name]) => wanted.includes(name)) : CAPTURES;
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH || undefined });
const failures = [];

async function session(options) {
  const context = await browser.newContext(options);
  // The development server's own badge is not part of the product.
  await context.addInitScript(() =>
    addEventListener('DOMContentLoaded', () => {
      const style = document.createElement('style');
      style.textContent = 'nextjs-portal{display:none!important}';
      document.head.append(style);
    }),
  );
  const page = await context.newPage();
  await page.goto(`${BASE}/login`, { waitUntil: 'networkidle', timeout: 120_000 });
  await page.locator('input[type="email"]').fill(EMAIL);
  await page.locator('input[type="password"]').fill(PASSWORD);
  await page.locator('input[type="password"]').press('Enter');
  await page.waitForURL((url) => !url.pathname.startsWith('/login'), { timeout: 60_000 });
  return page;
}

const page = await session({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1.5 });
for (const [name, path, docs, act] of chosen) {
  try {
    await page.goto(BASE + path, { waitUntil: 'domcontentloaded', timeout: 120_000 });
    await page.waitForTimeout(6000);
    await act?.(page);
    await page.waitForTimeout(2500);
    // A page that lost its session is a picture of the sign-in form.
    if (new URL(page.url()).pathname.startsWith('/login')) throw new Error('signed out');
    const file = join(docs === 'docs-only' ? DOCS : OUT, `${name}.png`);
    await page.screenshot({ path: file });
    if (docs === true) copyFileSync(file, join(DOCS, `${name}.png`));
    console.log(`  ${name}`);
  } catch (error) {
    failures.push(name);
    console.error(`  ${name}: ${error.message.split('\n')[0]}`);
  }
}

if (wanted.length === 0 || wanted.includes('responder-notifications')) {
  const phone = await session(devices['iPhone 14']);
  await phone.goto(`${BASE}/responder/settings`, { waitUntil: 'domcontentloaded', timeout: 120_000 });
  await phone.waitForTimeout(6000);
  await phone.screenshot({ path: join(DOCS, 'responder-notifications.png') });
  console.log('  responder-notifications');
}
await browser.close();
if (failures.length) {
  console.error(`not captured: ${failures.join(', ')}`);
  process.exit(1);
}
