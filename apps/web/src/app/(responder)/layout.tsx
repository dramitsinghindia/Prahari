import type { Metadata, Viewport } from 'next';
import { ResponderShell } from '@/components/responder/ResponderShell';

export const metadata: Metadata = {
  title: {
    default: 'Responder | Prahari',
    template: '%s | Prahari Responder',
  },
  description:
    'Mobile-first Prahari responder. Triage alerts, approve agent actions, page on-call — all from your phone.',
};

export const viewport: Viewport = {
  themeColor: '#0b2d5b',
  width: 'device-width',
  initialScale: 1,
  maximumScale: 1,
  userScalable: false,
};

export default function ResponderLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return <ResponderShell>{children}</ResponderShell>;
}
