import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { getPlan, toFriendlyError } from '../api';
import type { FriendlyErrorInfo } from '../api';
import { CostBreakdown } from '../components/CostBreakdown';
import { ErrorState } from '../components/ErrorState';
import { RatingWidget } from '../components/RatingWidget';
import { StepList } from '../components/StepList';
import { useAppState } from '../context/AppContext';
import { useToast } from '../context/ToastContext';

function safeNumber(value: unknown, fallback = 0): number {
  return typeof value === 'number' && Number.isFinite(value) ? value : fallback;
}

function formatCostHeadline(lo: number, hi: number): string {
  const loRound = Math.round(lo);
  const hiRound = Math.round(hi);
  if (loRound === hiRound) {
    return `Rs. ${loRound}`;
  }
  return `Rs. ${loRound} – ${hiRound}`;
}

/** Plan view: fetches flat Plan on arrival and renders cost breakdown, CO2 impact, steps, and rating. */
export function PlanView() {
  const [searchParams] = useSearchParams();
  const { showErrorToast } = useToast();
  const {
    sessionId,
    itemId,
    profile,
    rankedIdeas,
    selectedIdea,
    selectedPlan,
    setSelectedPlan,
  } = useAppState();

  const effectiveItemId = itemId || searchParams.get('item_id') || '';
  const effectiveIdeaId = selectedIdea?.idea?.id || searchParams.get('idea') || '';

  const [isLoading, setIsLoading] = useState(false);
  const [errorInfo, setErrorInfo] = useState<FriendlyErrorInfo | null>(null);
  const lastFetchedKeyRef = useRef<string | null>(null);

  const fetchPlan = useCallback(async () => {
    if (!effectiveItemId || !effectiveIdeaId) {
      return;
    }
    lastFetchedKeyRef.current = `${effectiveItemId}:${effectiveIdeaId}`;
    setIsLoading(true);
    setErrorInfo(null);
    try {
      const plan = await getPlan(effectiveItemId, effectiveIdeaId, profile);
      setSelectedPlan(plan);
    } catch (err) {
      setErrorInfo(toFriendlyError(err, 'Failed to generate plan.'));
      showErrorToast(err, 'Failed to generate plan.');
    } finally {
      setIsLoading(false);
    }
  }, [effectiveItemId, effectiveIdeaId, profile, setSelectedPlan, showErrorToast]);

  useEffect(() => {
    if (!effectiveItemId || !effectiveIdeaId) {
      return;
    }
    const requestKey = `${effectiveItemId}:${effectiveIdeaId}`;
    if (selectedPlan && selectedPlan.idea_id === effectiveIdeaId) {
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

  if (errorInfo) {
    return (
      <ErrorState
        title={errorInfo.title}
        message={errorInfo.message}
        kind={errorInfo.kind}
        variant="screen"
        onRetry={() => void fetchPlan()}
        backTo="/results"
        backLabel="← Back to Results"
      />
    );
  }

  if (!selectedPlan) {
    return null;
  }

  const plan = selectedPlan;
  const targetIdeaId = plan.idea_id || effectiveIdeaId;
  const matchingIdea =
    (selectedIdea?.idea?.id === targetIdeaId ? selectedIdea : undefined) ??
    rankedIdeas.find((entry) => entry.idea?.id === targetIdeaId);
  const planTitle = matchingIdea?.idea?.title?.trim() || 'Your project plan';

  const difficulty = typeof plan.difficulty === 'string' && plan.difficulty.trim()
    ? plan.difficulty
    : 'beginner';
  const totalHours = safeNumber(plan.total_hours, 0);
  const costLo = safeNumber(plan.cost_lo, 0);
  const costHi = safeNumber(plan.cost_hi, costLo);
  const co2SavedKg = safeNumber(plan.co2e_saved_kg, 0);
  const safetyNotes = Array.isArray(plan.safety_notes) ? plan.safety_notes.filter(Boolean) : [];
  const bom = Array.isArray(plan.bom) ? plan.bom : [];
  const steps = Array.isArray(plan.steps) ? plan.steps : [];
  const disclaimer = typeof plan.disclaimer === 'string' ? plan.disclaimer.trim() : '';
  const stepStorageKey = `${effectiveItemId}_${targetIdeaId}`;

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
            {difficulty}
          </span>
          <span className="inline-flex items-center rounded-full border border-stone-200 bg-stone-100 px-3 py-1 text-xs font-semibold text-stone-700">
            ⏱ {totalHours} {totalHours === 1 ? 'hr' : 'hrs'} total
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
              {formatCostHeadline(costLo, costHi)}
            </p>
          </div>

          <div className="rounded-2xl border border-teal-200 bg-teal-50/80 p-4">
            <p className="text-xs font-semibold uppercase tracking-wide text-teal-800">
              Environmental Impact
            </p>
            <p className="mt-1 text-2xl font-extrabold tracking-tight text-teal-950">
              {co2SavedKg.toFixed(1)} kg CO2e saved
            </p>
          </div>
        </div>
      </section>

      {/* Amber safety notes */}
      {safetyNotes.length > 0 && (
        <section
          aria-label="Safety notes"
          className="rounded-2xl border-2 border-amber-300 bg-amber-50 p-4 text-amber-950 sm:p-5"
        >
          <h2 className="text-base font-bold">Safety Notes</h2>
          <ul className="mt-2 space-y-1.5 text-sm">
            {safetyNotes.map((note, idx) => (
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
      <CostBreakdown bom={bom} costLo={costLo} costHi={costHi} />

      {/* Numbered interactive checklist */}
      <StepList key={stepStorageKey} planId={stepStorageKey} steps={steps} />

      {/* Feedback rating widget */}
      <RatingWidget
        itemId={effectiveItemId}
        ideaId={targetIdeaId}
        sessionId={sessionId}
      />

      {/* Disclaimer */}
      {disclaimer && (
        <footer className="rounded-2xl border border-stone-200 bg-stone-100 px-4 py-3 text-xs leading-relaxed text-stone-600">
          <strong>Disclaimer:</strong> {disclaimer}
        </footer>
      )}
    </div>
  );
}
