import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { getPlan } from '../api';
import { CostBreakdown } from '../components/CostBreakdown';
import { RatingWidget } from '../components/RatingWidget';
import { StepList } from '../components/StepList';
import { useAppState } from '../context/AppContext';

function formatCostHeadline(lo: number, hi: number): string {
  const loRound = Math.round(lo);
  const hiRound = Math.round(hi);
  if (loRound === hiRound) {
    return `Rs. ${loRound}`;
  }
  return `Rs. ${loRound} – ${hiRound}`;
}

/** Plan view: fetches getPlan on arrival and renders cost breakdown, CO2 impact, steps, and rating. */
export function PlanView() {
  const [searchParams] = useSearchParams();
  const { sessionId, itemId, profile, selectedIdea, selectedPlan, setSelectedPlan } = useAppState();

  const effectiveItemId = itemId || searchParams.get('item_id') || '';
  const effectiveIdeaId = selectedIdea?.idea.id || searchParams.get('idea') || '';

  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const lastFetchedKeyRef = useRef<string | null>(null);

  const fetchPlan = useCallback(async () => {
    if (!effectiveItemId || !effectiveIdeaId) {
      return;
    }
    lastFetchedKeyRef.current = `${effectiveItemId}:${effectiveIdeaId}`;
    setIsLoading(true);
    setError(null);
    try {
      const response = await getPlan(effectiveItemId, effectiveIdeaId, profile);
      setSelectedPlan(response);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to generate plan.');
    } finally {
      setIsLoading(false);
    }
  }, [effectiveItemId, effectiveIdeaId, profile, setSelectedPlan]);

  useEffect(() => {
    if (!effectiveItemId || !effectiveIdeaId) {
      return;
    }
    const requestKey = `${effectiveItemId}:${effectiveIdeaId}`;
    if (selectedPlan && selectedPlan.plan.idea_id === effectiveIdeaId) {
      return;
    }
    if (lastFetchedKeyRef.current === requestKey) {
      return;
    }
    void fetchPlan();
  }, [effectiveItemId, effectiveIdeaId, selectedPlan, fetchPlan]);

  if (!effectiveItemId || !effectiveIdeaId) {
    return (
      <div className="space-y-5">
        <h1 className="text-2xl font-bold tracking-tight text-stone-900 sm:text-3xl">
          DIY Build Plan
        </h1>
        <section className="rounded-2xl border border-stone-200 bg-white p-6 shadow-sm">
          <p className="text-sm text-stone-600">
            Select an idea from Results to generate a detailed step-by-step DIY plan.
          </p>
          <div className="mt-5 flex flex-wrap gap-3">
            <Link
              to="/results"
              className="inline-flex min-h-[44px] items-center rounded-xl border border-stone-300 bg-white px-4 py-2 text-sm font-semibold text-stone-700 hover:bg-stone-50"
            >
              ← Back to Results
            </Link>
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

  if (isLoading) {
    return (
      <section
        aria-live="polite"
        className="flex flex-col items-center justify-center rounded-2xl border border-stone-200 bg-white px-6 py-16 text-center shadow-sm"
      >
        <span
          className="h-10 w-10 animate-spin rounded-full border-4 border-emerald-700 border-t-transparent"
          aria-hidden="true"
        />
        <p className="mt-4 text-lg font-bold text-stone-900">Writing your plan…</p>
        <p className="mt-1 text-sm text-stone-500">
          Preparing steps, grounded material prices, and CO2 savings.
        </p>
      </section>
    );
  }

  if (error) {
    return (
      <div className="space-y-4">
        <div
          role="alert"
          className="rounded-2xl border border-red-200 bg-red-50 p-5 text-red-950"
        >
          <p className="font-bold">Could not load your plan</p>
          <p className="mt-1 text-sm">{error}</p>
        </div>
        <div className="flex flex-wrap gap-3">
          <button
            type="button"
            onClick={() => void fetchPlan()}
            className="inline-flex min-h-[44px] items-center rounded-xl bg-emerald-700 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-800"
          >
            Try again
          </button>
          <Link
            to="/results"
            className="inline-flex min-h-[44px] items-center rounded-xl border border-stone-300 bg-white px-4 py-2 text-sm font-semibold text-stone-700 hover:bg-stone-50"
          >
            ← Back to Results
          </Link>
        </div>
      </div>
    );
  }

  if (!selectedPlan) {
    return null;
  }

  const { plan_id: planId, plan } = selectedPlan;
  const planTitle = plan.title || selectedIdea?.idea.title || 'DIY Upcycling Plan';
  const co2Basis =
    plan.co2_basis ||
    'Based on avoided virgin material production and landfill emissions from local emission factors.';

  return (
    <div className="space-y-5">
      {/* Top action bar */}
      <div className="no-print flex flex-wrap items-center justify-between gap-3">
        <Link
          to="/results"
          className="inline-flex min-h-[44px] items-center rounded-xl border border-stone-300 bg-white px-4 py-2 text-sm font-semibold text-stone-700 hover:bg-stone-50"
        >
          ← Back to Results
        </Link>
        <button
          type="button"
          onClick={() => window.print()}
          className="inline-flex min-h-[44px] items-center justify-center gap-2 rounded-xl bg-emerald-700 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-emerald-800"
        >
          Print / Save as PDF
        </button>
      </div>

      {/* Plan summary header */}
      <section className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm sm:p-6">
        <div className="flex flex-wrap items-center gap-2">
          <span className="inline-flex items-center rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 text-xs font-bold capitalize text-emerald-900">
            {plan.difficulty}
          </span>
          <span className="inline-flex items-center rounded-full border border-stone-200 bg-stone-100 px-3 py-1 text-xs font-semibold text-stone-700">
            ⏱ {plan.total_hours} {plan.total_hours === 1 ? 'hr' : 'hrs'} total
          </span>
        </div>

        <h1 className="mt-3 text-2xl font-bold tracking-tight text-stone-900 sm:text-3xl">
          {planTitle}
        </h1>

        <div className="mt-5 grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div className="rounded-2xl border border-emerald-200 bg-emerald-50/80 p-4">
            <p className="text-xs font-semibold uppercase tracking-wide text-emerald-800">
              Estimated Material Cost
            </p>
            <p className="mt-1 text-3xl font-extrabold tracking-tight text-emerald-950">
              {formatCostHeadline(plan.cost_lo, plan.cost_hi)}
            </p>
          </div>

          <div className="rounded-2xl border border-teal-200 bg-teal-50/80 p-4">
            <p className="text-xs font-semibold uppercase tracking-wide text-teal-800">
              Environmental Impact
            </p>
            <p className="mt-1 text-2xl font-extrabold tracking-tight text-teal-950">
              {plan.co2e_saved_kg.toFixed(1)} kg CO2e saved
            </p>
            <p className="mt-1 text-xs leading-snug text-teal-900/80">{co2Basis}</p>
          </div>
        </div>
      </section>

      {/* Amber safety notes */}
      {plan.safety_notes.length > 0 && (
        <section
          aria-label="Safety notes"
          className="rounded-2xl border-2 border-amber-300 bg-amber-50 p-4 text-amber-950 sm:p-5"
        >
          <h2 className="text-base font-bold">Safety Notes</h2>
          <ul className="mt-2 space-y-1.5 text-sm">
            {plan.safety_notes.map((note, idx) => (
              <li key={`${note}-${idx}`} className="flex items-start gap-2">
                <span aria-hidden="true" className="font-bold">
                  !
                </span>
                <span>{note}</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {/* Cost Breakdown BOM table */}
      <CostBreakdown bom={plan.bom} costLo={plan.cost_lo} costHi={plan.cost_hi} />

      {/* Numbered interactive checklist */}
      <StepList
        key={planId || effectiveIdeaId}
        planId={planId || effectiveIdeaId}
        steps={plan.steps}
      />

      {/* Feedback rating widget */}
      <RatingWidget
        itemId={effectiveItemId}
        ideaId={plan.idea_id || effectiveIdeaId}
        sessionId={sessionId}
      />

      {/* Disclaimer */}
      {plan.disclaimer && (
        <footer className="rounded-2xl border border-stone-200 bg-stone-100 px-4 py-3 text-xs leading-relaxed text-stone-600">
          <strong>Disclaimer:</strong> {plan.disclaimer}
        </footer>
      )}
    </div>
  );
}
