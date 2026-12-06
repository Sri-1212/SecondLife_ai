import { useAuth } from '../context/AuthContext';

/** Displays a yellow verification notice whenever a logged-in partner is not yet verified. */
export function UnverifiedPartnerBanner() {
  const { role, verified } = useAuth();

  if (role !== 'partner' || verified) {
    return null;
  }

  return (
    <div
      role="status"
      aria-live="polite"
      className="rounded-2xl border-2 border-amber-300 bg-amber-50 px-4 py-3 text-sm font-medium text-amber-950 shadow-xs"
    >
      <p className="font-bold">Verification pending</p>
      <p className="mt-0.5">
        Your organisation is waiting for verification by the SecondLife team.
      </p>
    </div>
  );
}
