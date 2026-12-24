import type { Metadata } from "next";
import SharedCaseView from "@/components/cases/SharedCaseView";

export const metadata: Metadata = {
  title: "Shared case | Prahari",
  description: "A case shared with you by a Prahari team",
  robots: { index: false, follow: false },
  referrer: "no-referrer",
};

export default function SharedCasePage() {
  return <SharedCaseView />;
}
