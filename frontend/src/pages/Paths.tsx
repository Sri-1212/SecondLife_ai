import { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { advisePaths, toFriendlyError } from '../api';
import type { FriendlyErrorInfo } from '../api';
import { ErrorState } from '../components/ErrorState';
import { PathCard } from '../components/PathCard';
import { SafetyBanner } from '../components/SafetyBanner';
import { useAppState } from '../context/AppContext';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import type { HazardResult, PathGoal, PathName } from '../types';

const GOAL_OPTIONS: { value: PathGoal; label: string }[] = [
  { value: 'balanced', label: 'Balanced' },
  { value: 'money', label: 'Earn money' },
  { value: 'help', label: 'Help someone' },
  { value: 'eco', label: 'Save the planet' },
  { value: 'creative', label: 'Be creative' },
];

function PathsSkeleton() {
  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2" aria-label="Loading path options">
      {[1, 2, 3, 4].map((idx) => (
        <div
          key={idx}
          className="animate-pulse rounded-2xl border border-stone-200 bg-white p-5 shadow-sm"
        >
          <div className="flex items-center gap-3">
            <div className="h-11 w-11 rounded-xl bg-stone-200" />
            <div className="space-y-1.5">
              <div className="h-5 w-24 rounded bg-stone-200" />
              <div className="h-3 w-36 rounded bg-stone-100" />
            </div>
          </div>
          <div className="mt-4 h-2.5 w-full rounded-full bg-stone-200" />
          <div className="mt-4 space-y-2">
            <div className="h-3.5 w-full rounded bg-stone-100" />
            <div className="h-3.5 w-5/6 rounded bg-stone-100" />
          </div>
          <div className="mt-5 h-12 w-full rounded-xl bg-stone-200" />
        </div>
      ))}
    </div>
  );
}

/** Circular Path Advisor screen showing Make, Donate, Sell, and Recycle options for an inspected item. */
export function Paths() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const { showErrorToast } = useToast();
  const {
    itemId,
    condition,
    hazard,
    pathGoal,
    pathAdvice,
    setPathGoal,
    setPathAdvice,
  } = useAppState();

  const [isLoading, setIsLoading] = useState(() => Boolean(itemId));
  const [errorInfo, setErrorInfo] = useState<FriendlyErrorInfo | null>(null);

  const loadAdvice = useCallback(
    async (targetItemId: string, goal: PathGoal, city?: string) => {
      setIsLoading(true);
      setErrorInfo(null);
      try {
        const result = await advisePaths(targetItemId, goal, city);
        setPathAdvice(result);
      } catch (err) {
        setErrorInfo(toFriendlyError(err, 'Could not load path recommendations.'));
        showErrorToast(err, 'Could not load path recommendations.');
      } finally {
        setIsLoading(false);
      }
    },
    [setPathAdvice, showErrorToast],
  );

  useEffect(() => {
    if (!itemId) {
      return;
    }
    let active = true;
    advisePaths(itemId, pathGoal, user?.city)
      .then((result) => {
        if (active) {
          setPathAdvice(result);
          setErrorInfo(null);
        }
      })
      .catch((err) => {
        if (active) {
          setErrorInfo(toFriendlyError(err, 'Could not load path recommendations.'));
          showErrorToast(err, 'Could not load path recommendations.');
        }
      })
      .finally(() => {
        if (active) setIsLoading(false);
      });
    return () => {
      active = false;
    };
  }, [itemId, pathGoal, user?.city, setPathAdvice, showErrorToast]);

  function handleGoalSelect(nextGoal: PathGoal) {
    if (nextGoal === pathGoal) {
      return;
    }
    setIsLoading(true);
    setErrorInfo(null);
    setPathGoal(nextGoal);
  }

  function handleSelectPath(path: PathName) {
    if (path === 'make') {
      navigate('/profile');
      return;
    }
    navigate(`/paths/${path}`);
  }

  if (!itemId) {
    return (
      <div className="space-y-6">
        <div className="space-y-1">
          <h1 className="text-2xl font-bold tracking-tight text-stone-900 sm:text-3xl">
            Choose your path
          </h1>
          <p className="text-sm text-stone-600 sm:text-base">
            Upload and inspect an item photo first so we can rank Make, Donate, Sell, and Recycle
            options.
          </p>
        </div>

        <section className="rounded-2xl border border-stone-200 bg-white p-6 shadow-sm">
          <p className="text-sm text-stone-600">No analysed item found in this session yet.</p>
          <div className="mt-4">
            <Link
              to="/"
              className="inline-flex min-h-[44px] items-center rounded-xl bg-emerald-700 px-5 py-2.5 text-sm font-semibold text-white hover:bg-emerald-800"
            >
              ← Inspect an Item
            </Link>
          </div>
        </section>
      </div>
    );
  }

  const pathsList = pathAdvice?.paths ?? [];
  const isSafeMode = Boolean(
    pathAdvice?.safe_mode || pathAdvice?.hazard?.level === 'block' || hazard?.level === 'block',
  );
  const recyclePath = pathsList.find((p) => p.path === 'recycle');

  const safeBannerHazard: HazardResult | null = isSafeMode
    ? hazard?.level === 'block'
      ? hazard
      : pathAdvice?.hazard?.level === 'block'
        ? pathAdvice.hazard
        : {
            level: 'block',
            matches: [],
            messages: [
              'This item has been flagged as hazardous. Donating, selling, or DIY making is not safe.',
            ],
            guidance:
              pathAdvice?.hazard_guidance ??
              pathAdvice?.guidance?.recycle_prep ??
              recyclePath?.details?.hazard_guidance ??
              recyclePath?.details?.guidance ??
              recyclePath?.details?.prep ??
              [],
          }
    : hazard?.level === 'warn'
      ? hazard
      : pathAdvice?.hazard?.level === 'warn'
        ? pathAdvice.hazard
        : null;

  const visiblePaths = isSafeMode
    ? pathsList.filter((p) => p.path === 'recycle')
    : pathsList;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <h1 className="text-2xl font-bold tracking-tight text-stone-900 sm:text-3xl">
            Choose your path
          </h1>
          <p className="text-sm text-stone-600 sm:text-base">
            {condition
              ? `Best circular options for your ${condition.object}.`
              : pathAdvice?.category
                ? `Best circular options for your ${pathAdvice.category} item (${pathAdvice.condition_label} condition).`
                : 'Compare making it yourself, donating, selling, or recycling.'}
          </p>
        </div>

        <Link
          to="/"
          className="inline-flex min-h-[44px] items-center rounded-xl border border-stone-300 bg-white px-4 py-2 text-sm font-semibold text-stone-700 transition hover:bg-stone-50"
        >
          ← Inspect another item
        </Link>
      </div>

      {/* Goal selector */}
      <section
        aria-label="Your goal"
        className="rounded-2xl border border-stone-200 bg-white p-4 shadow-sm sm:p-5"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-sm font-bold text-stone-900">What matters most to you?</p>
          {isLoading && (
            <span className="text-xs font-medium text-emerald-700">Updating ranking…</span>
          )}
        </div>
        <div className="mt-3 flex flex-wrap gap-2" role="group" aria-label="Goal selector">
          {GOAL_OPTIONS.map((opt) => {
            const active = pathGoal === opt.value;
            return (
              <button
                key={opt.value}
                type="button"
                onClick={() => handleGoalSelect(opt.value)}
                disabled={isLoading}
                aria-pressed={active}
                className={`inline-flex min-h-[44px] items-center rounded-xl border px-4 py-2 text-sm font-semibold transition disabled:opacity-60 ${
                  active
                    ? 'border-emerald-700 bg-emerald-700 text-white shadow-xs'
                    : 'border-stone-300 bg-stone-50 text-stone-800 hover:border-emerald-500 hover:bg-emerald-50'
                }`}
              >
                {opt.label}
              </button>
            );
          })}
        </div>
      </section>

      {/* Safety banner (red block in safe_mode, or amber warning) */}
      {safeBannerHazard && <SafetyBanner hazard={safeBannerHazard} />}

      {isSafeMode && (
        <section
          role="alert"
          className="rounded-2xl border border-red-300 bg-red-50/90 p-4 text-sm text-red-950"
        >
          <p className="font-bold">Donating or selling this item is not safe.</p>
          <p className="mt-1">
            Because of safety hazards detected during inspection, only the safe recycling and
            disposal path is shown below.
          </p>
        </section>
      )}

      {errorInfo && (
        <ErrorState
          title={errorInfo.title}
          message={errorInfo.message}
          kind={errorInfo.kind}
          onRetry={() => void loadAdvice(itemId, pathGoal, user?.city)}
        />
      )}

      {isLoading && !pathAdvice ? (
        <PathsSkeleton />
      ) : visiblePaths.length > 0 ? (
        <div
          className={`grid grid-cols-1 gap-4 ${
            visiblePaths.length === 1 ? 'max-w-xl' : 'sm:grid-cols-2'
          }`}
        >
          {visiblePaths.map((pathResult) => (
            <PathCard
              key={pathResult.path}
              pathResult={pathResult}
              isRecommended={
                isSafeMode
                  ? pathResult.path === 'recycle'
                  : Boolean(pathResult.recommended || pathResult.path === pathAdvice?.recommended_path)
              }
              onSelect={handleSelectPath}
            />
          ))}
        </div>
      ) : null}
    </div>
  );
}
