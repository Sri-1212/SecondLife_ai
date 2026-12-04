import { Link } from 'react-router-dom';
import { useAppState } from '../context/AppContext';

/** Placeholder History page (will display past analyzed items and CO2e impact in a later prompt). */
export function History() {
  const { sessionId } = useAppState();

  return (
    <div className="space-y-5">
      <div className="space-y-1">
        <h1 className="text-2xl font-bold tracking-tight text-stone-900 sm:text-3xl">
          Session History
        </h1>
        <p className="text-sm text-stone-600 sm:text-base">
          Your past inspected items and saved upcycling plans.
        </p>
      </div>

      <section className="rounded-2xl border border-stone-200 bg-white p-6 shadow-sm">
        <p className="text-sm text-stone-600">
          History view will load saved items for session{' '}
          <code className="rounded bg-stone-100 px-1.5 py-0.5 text-xs text-stone-800">
            {sessionId}
          </code>
          .
        </p>
        <div className="mt-5">
          <Link
            to="/"
            className="inline-flex min-h-[44px] items-center rounded-xl bg-emerald-700 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-800"
          >
            Upload an Item
          </Link>
        </div>
      </section>
    </div>
  );
}
