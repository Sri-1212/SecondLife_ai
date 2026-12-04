import { Link } from 'react-router-dom';
import { useAppState } from '../context/AppContext';

/** Placeholder Plan page (will display step-by-step DIY plan and BOM in a later prompt). */
export function PlanView() {
  const { selectedPlan } = useAppState();

  return (
    <div className="space-y-5">
      <div className="space-y-1">
        <h1 className="text-2xl font-bold tracking-tight text-stone-900 sm:text-3xl">
          DIY Build Plan
        </h1>
        <p className="text-sm text-stone-600 sm:text-base">
          Step-by-step instructions, grounded INR material costs, and CO2e savings.
        </p>
      </div>

      <section className="rounded-2xl border border-stone-200 bg-white p-6 shadow-sm">
        <p className="text-sm text-stone-600">
          {selectedPlan
            ? `Loaded plan ${selectedPlan.plan_id}.`
            : 'Select an idea from Results to generate a detailed DIY plan.'}
        </p>
        <div className="mt-5">
          <Link
            to="/results"
            className="inline-flex min-h-[44px] items-center rounded-xl border border-stone-300 bg-white px-4 py-2 text-sm font-semibold text-stone-700 hover:bg-stone-50"
          >
            ← Back to Results
          </Link>
        </div>
      </section>
    </div>
  );
}
