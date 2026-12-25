import type { Metadata } from 'next';

/**
 * `/privacy` — privacy policy.
 *
 * Split into two halves: the self-hosted distribution (where we
 * collect nothing because we never see the bytes) and a public copy
 * of these pages (where a web server keeps ordinary access logs). Last-updated date is checked into the
 * page so a reader can match it against a specific commit.
 */

export const metadata: Metadata = {
  title: 'Privacy — Prahari',
  description:
    'What we collect, why we collect it, and how to delete it — split between the self-hosted distribution (nothing) and a public copy of these pages (ordinary web-server access logs).',
  alternates: { canonical: '/privacy' },
  openGraph: {
    title: 'Prahari privacy policy',
    description:
      'Self-hosted: we never see your data. No third-party ad networks.',
    type: 'article',
  },
};

const LAST_UPDATED = '2026-06-28';

const SECTIONS: Array<{ heading: string; body: string[] }> = [
  {
    heading: 'Self-hosted distribution',
    body: [
      'The AGPL-3.0-licensed Prahari distribution runs entirely inside your environment. There is no phone-home, no telemetry endpoint, no opt-in analytics SDK, and no anonymous usage report shipped from your cluster back to us. When `PRAHARI_AIRGAPPED=true` the platform refuses to make outbound calls of any kind — including to LLM providers — so an air-gapped deployment can demonstrate the no-egress property by inspecting its own network.',
      'You configure your own LLM provider (OpenAI, Anthropic, Azure, Bedrock, or a private gateway). Their privacy policy governs the prompts you choose to send them — we are not a party to that traffic.',
    ],
  },
  {
    heading: 'Public web pages',
    body: [
      'Like every static site, our hosting provider records standard HTTP access logs (IP, user-agent, requested path, referrer, timestamp). We retain these for up to 30 days for abuse mitigation and then discard them. We do not run third-party ad networks, do not embed cross-site trackers, and do not sell or share access logs.',
    ],
  },
  {
    heading: 'Children',
    body: [
      'Prahari is a B2B security product. We do not direct it at children under 16 and do not knowingly collect data from them.',
    ],
  },
  {
    heading: 'Contact',
    body: [
      // The three addresses this named lived at a domain that publishes no
      // MX record, so every request bounced — and SECURITY.md's actual
      // channel is GitHub private vulnerability reporting, not an inbox.
      'Privacy questions and deletion requests: open a thread in GitHub Discussions (github.com/dramitsinghindia/Prahari/discussions); for a self-hosted deployment, your operator is the data controller. Security disclosures: use GitHub private vulnerability reporting as described in SECURITY.md — please do not file a public issue.',
    ],
  },
];

export default function PrivacyPage() {
  return (
    <main
      data-theme="dark"
      className="relative min-h-screen overflow-x-hidden bg-surface-base text-fg-primary"
    >
      <section className="px-6 pt-32 pb-16">
        <div className="mx-auto max-w-3xl">
          <span className="text-xs font-semibold uppercase tracking-wider text-brand-300">
            Privacy policy
          </span>
          <h1 className="mt-3 text-4xl font-bold tracking-tight text-white md:text-5xl">
            What we collect. Why. How to delete it.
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
