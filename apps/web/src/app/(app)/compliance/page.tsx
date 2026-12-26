import { Metadata } from 'next';
import Link from 'next/link';

export const metadata: Metadata = {
  title: 'Compliance',
};

const INDIA = [
  {
    id: 'cert_in',
    name: 'CERT-In directions',
    description: 'Report incidents in 6 hours, keep logs for 180 days, and the rest of the April 2022 directions.',
    badge: 'All organisations',
  },
  {
    id: 'rbi',
    name: 'RBI cybersecurity directions',
    description: 'What the 2026 directions ask of a bank’s security operations centre.',
    badge: 'Banks',
  },
  {
    id: 'sebi_cscrf',
    name: 'SEBI CSCRF',
    description: 'Monitoring, response and reporting duties for entities SEBI regulates.',
    badge: 'Securities market',
  },
  {
    id: 'dpdp',
    name: 'DPDP Rules',
    description: 'Safeguards for personal data and what to do after a breach. In force from May 2027.',
    badge: 'Personal data',
  },
];

const INTERNATIONAL = [
  {
    id: 'soc2',
    name: 'SOC 2 Type II',
    description: 'Trust Services Criteria for security, availability, and confidentiality.',
    badge: 'Enterprise',
  },
  {
    id: 'iso27001',
    name: 'ISO/IEC 27001:2022',
    description: 'International standard for information security management systems.',
    badge: 'International',
  },
  {
    id: 'nist_csf',
    name: 'NIST CSF 2.0',
    description: 'NIST Cybersecurity Framework covering Govern, Identify, Protect, Detect, Respond, Recover.',
    badge: 'US Government',
  },
  {
    id: 'pci_dss',
    name: 'PCI DSS v4.0',
    description: 'Payment Card Industry Data Security Standard for cardholder data environments.',
    badge: 'Financial',
  },
  {
    id: 'hipaa',
    name: 'HIPAA Security Rule',
    description: 'Administrative, physical, and technical safeguards for protected health information.',
    badge: 'Healthcare',
  },
  {
    id: 'dora',
    name: 'DORA',
    description: 'EU Digital Operational Resilience Act for financial sector ICT risk management.',
    badge: 'EU Regulation',
  },
  {
    id: 'nis2',
    name: 'NIS2',
    description: 'EU NIS2 Directive risk-management measures and incident reporting obligations.',
    badge: 'EU Directive',
  },
  {
    id: 'cmmc_l2',
    name: 'CMMC Level 2',
    description: 'US DoD Cybersecurity Maturity Model Certification practices drawn from NIST SP 800-171.',
    badge: 'US Defense',
  },
  {
    id: 'iso42001',
    name: 'ISO/IEC 42001',
    description: 'AI management system controls for operating, logging and reporting on AI systems.',
    badge: 'AI Governance',
  },
  {
    id: 'eu_ai_act',
    name: 'EU AI Act',
    description: 'Record-keeping, human oversight, robustness and incident reporting for high-risk AI.',
    badge: 'EU Regulation',
  },
];

function Cards({ frameworks }: { frameworks: typeof INDIA }) {
  return (
    <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
      {frameworks.map((fw) => (
        <Link
          key={fw.id}
          href={`/compliance/${fw.id}`}
          className="group block rounded-lg border border-surface-border bg-surface-card p-5 shadow-[var(--card-shadow)] transition-all hover:border-brand-500"
        >
          <div className="mb-3 flex items-start justify-between">
            <h3 className="text-base font-semibold text-white transition-colors group-hover:text-blue-400">{fw.name}</h3>
            <span className="ml-2 shrink-0 rounded-full bg-gray-700 px-2 py-0.5 text-xs text-gray-300">{fw.badge}</span>
          </div>
          <p className="text-sm leading-relaxed text-gray-400">{fw.description}</p>
        </Link>
      ))}
    </div>
  );
}

export default function CompliancePage() {
  return (
    <div className="space-y-6 p-6">
      <div>
        <h1 className="text-2xl font-bold text-white">Compliance</h1>
        <p className="mt-1 text-sm text-gray-400">
          Pick a rule book to see what it asks, collect the proof Prahari holds, add your own and print it for an auditor.
        </p>
      </div>
      <section className="space-y-3">
        <h2 className="text-lg font-semibold text-white">India</h2>
        <Cards frameworks={INDIA} />
      </section>
      <section className="space-y-3">
        <h2 className="text-lg font-semibold text-white">International</h2>
        <Cards frameworks={INTERNATIONAL} />
      </section>
    </div>
  );
}
