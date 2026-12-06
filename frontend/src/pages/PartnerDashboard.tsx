import { useAuth } from '../context/AuthContext';

const ORG_TYPE_LABELS: Record<string, string> = {
  ngo: 'NGO / Donation Partner',
  recycler: 'Recycler',
  buyer: 'Buyer / Refurbisher',
};

/** Partner dashboard shell showing verification state and organisation summary. */
export function PartnerDashboard() {
  const { user, verified } = useAuth();

  return (
    <div className="space-y-6">
      <div className="space-y-1">
        <h1 className="text-2xl font-bold tracking-tight text-stone-900 sm:text-3xl">
          Partner Dashboard
        </h1>
        <p className="text-sm text-stone-600 sm:text-base">
          View open citizen listings in your city and manage your pickup offers.
        </p>
      </div>

      {user && (
        <section className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wide text-emerald-700">
                Organisation
              </p>
              <h2 className="mt-0.5 text-lg font-bold text-stone-900">
                {user.org_name || user.name}
              </h2>
              <p className="text-sm text-stone-600">
                {(user.org_type && ORG_TYPE_LABELS[user.org_type]) || 'Partner'} · {user.city}
              </p>
            </div>
            <span
              className={`inline-flex items-center rounded-full px-3 py-1 text-xs font-bold uppercase tracking-wide ${
                verified
                  ? 'bg-emerald-100 text-emerald-900'
                  : 'bg-amber-100 text-amber-900'
              }`}
            >
              {verified ? 'Verified' : 'Pending verification'}
            </span>
          </div>
        </section>
      )}

      <section className="rounded-2xl border border-stone-200 bg-white p-6 shadow-sm">
        {verified ? (
          <p className="text-sm text-stone-600">
            Your organisation is verified. Open listings and offer tools for{' '}
            <strong>{user?.city}</strong> will appear here.
          </p>
        ) : (
          <p className="text-sm text-stone-600">
            Once the SecondLife team marks your organisation as verified, you will be able to
            browse open listings in <strong>{user?.city}</strong> and send offers.
          </p>
        )}
      </section>
    </div>
  );
}
