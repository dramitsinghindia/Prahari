import type { Metadata } from 'next';

/**
 * `/terms` — terms of service.
 *
 * The AGPL-3.0 licence already covers the self-hosted distribution; this page
 * adds the additional terms that govern the public web pages. Same
 * last-updated convention as /privacy.
 */

export const metadata: Metadata = {
  title: 'Terms — Prahari',
  description:
    'Terms of service for Prahari: AGPL-3.0 licence governs the self-hosted distribution; additional terms cover the public web pages.',
  alternates: { canonical: '/terms' },
  openGraph: {
    title: 'Prahari terms of service',
    description:
      'AGPL-3.0-licensed distribution and public web pages, plain English, in one page.',
    type: 'article',
  },
};

const LAST_UPDATED = '2026-06-28';

const SECTIONS: Array<{ heading: string; body: string[] }> = [
  {
    heading: 'Self-hosted distribution',
    body: [
      'The Prahari source tree is released under the AGPL-3.0 licence — the canonical version lives at github.com/dramitsinghindia/Prahari/blob/main/LICENSE. The licence text is the binding instrument. These terms do not modify, restrict, or replace it.',
    ],
  },
  {
    heading: 'Public web pages',
    body: [
      'The marketing site is provided as-is for informational purposes. Numbers we cite (connector count, detection count, benchmark scores) are auto-generated from the repo by the same scripts that gate CI, so they reflect the on-disk state of the main branch at build time. We make no warranty that this represents your fork or your deployment.',
      'Do not attempt to circumvent the published rate-limits, abuse the contact endpoints, or use the marketing site to host third-party content. If you find a vulnerability, report it via SECURITY.md rather than exercising it in the wild.',
    ],
  },
  {
    heading: 'No warranty for the self-hosted distribution',
    body: [
      'The AGPL-3.0 licence already disclaims warranties; we restate the headline here for the operator who skims: the self-hosted distribution is provided WITHOUT WARRANTY OF ANY KIND, including fitness for a particular purpose, merchantability, and non-infringement. Run it through your own risk-management process before pointing it at a regulated workload.',
    ],
  },
  {
    heading: 'Disputes',
    body: [
      'Disputes about the self-hosted distribution: governed by the AGPL-3.0 licence text. Disputes about the public web pages: governed by Singapore law; raise the matter with the maintainers first — GitHub Discussions, or private vulnerability reporting for anything sensitive — before any formal action.',
    ],
  },
];

export default function TermsPage() {
  return (
    <main
      data-theme="dark"
      className="relative min-h-screen overflow-x-hidden bg-surface-base text-fg-primary"
    >
      <section className="px-6 pt-32 pb-16">
        <div className="mx-auto max-w-3xl">
          <span className="text-xs font-semibold uppercase tracking-wider text-brand-300">
            Terms of service
          </span>
          <h1 className="mt-3 text-4xl font-bold tracking-tight text-white md:text-5xl">
              AGPL-3.0 plus the small print for the parts that aren&apos;t.
          </h1>
          <p className="mt-3 text-xs text-gray-500">Last updated: {LAST_UPDATED}</p>

          <div className="mt-10 space-y-10">
            {SECTIONS.map((section) => (
              <section key={section.heading}>
                <h2 className="text-xl font-semibold text-white">
                  {section.heading}
                </h2>
                <div className="mt-3 space-y-3 text-sm leading-relaxed text-gray-300">
                  {section.body.map((para, idx) => (
                    <p key={idx}>{para}</p>
                  ))}
                </div>
              </section>
            ))}
          </div>
        </div>
      </section>

    </main>
  );
}
