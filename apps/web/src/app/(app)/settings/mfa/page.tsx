import { MfaView } from '@/components/settings/MfaView';

export const metadata = {
  title: 'Two-Step Login',
};

export default function MfaSettingsPage() {
  return (
    <div className="p-6">
      <MfaView />
    </div>
  );
}
