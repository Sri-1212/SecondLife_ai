import { useEffect, useMemo, useState } from 'react';
import type { FormEvent } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { ApiError, advisePaths, createListing, toFriendlyError } from '../api';
import type { FriendlyErrorInfo } from '../api';
import { ErrorState } from '../components/ErrorState';
import { PathIcon } from '../components/PathCard';
import { PATH_META, formatInrRange } from '../utils/pathMeta';
import { SafetyBanner } from '../components/SafetyBanner';
import { useAppState } from '../context/AppContext';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import type { HazardResult, Listing, ListingPath, PathResult } from '../types';

interface PathDetailProps {
  pathType: ListingPath;
}

function buildDefaultTitle(pathType: ListingPath, objectName?: string, stream?: string): string {
  const item = objectName ? objectName.trim() : 'household item';
  const capitalized = item.charAt(0).toUpperCase() + item.slice(1);
  if (pathType === 'donate') {
    return `${capitalized} available for donation`;
  }
  if (pathType === 'recycle') {
    return stream ? `${capitalized} for ${stream} recycling` : `${capitalized} ready for recycling`;
  }
  return capitalized;
}

function buildDefaultDescription(
  pathType: ListingPath,
  pathResult: PathResult | undefined,
  objectName?: string,
): string {
  const item = objectName ? objectName.trim() : 'item';
  if (pathType === 'sell' && pathResult?.details.suggested_description) {
    return pathResult.details.suggested_description;
  }
  if (pathType === 'donate') {
    return `Clean ${item} in usable condition, ready for donation to a local community organisation.`;
  }
  if (pathType === 'recycle') {
    const stream = pathResult?.details.stream ? ` (${pathResult.details.stream})` : '';
    return `Prepared ${item} ready for responsible recycling pickup${stream}.`;
  }
  return `Used ${item} ready for local pickup.`;
}

/** Detail & listing-publish screen for /paths/donate, /paths/sell, and /paths/recycle. */
export function PathDetail({ pathType }: PathDetailProps) {
  const navigate = useNavigate();
  const location = useLocation();
  const { isAuthenticated, role, user, logout } = useAuth();
  const { showErrorToast, showToast } = useToast();
  const {
    itemId,
    condition,
    hazard,
    pathGoal,
    pathAdvice,
    pathDrafts,
    setPathAdvice,
    setPathDraft,
    clearPathDraft,
  } = useAppState();

  const [isLoadingAdvice, setIsLoadingAdvice] = useState(() => Boolean(itemId && !pathAdvice));
  const [adviceError, setAdviceError] = useState<FriendlyErrorInfo | null>(null);

  const pathResult = useMemo(
    () => pathAdvice?.paths.find((p) => p.path === pathType),
    [pathAdvice, pathType],
  );

  const savedDraft = pathDrafts[pathType];
  const estValueRange = pathResult?.est_value_inr;
  const defaultMidPrice =
    Array.isArray(estValueRange) && estValueRange.length > 0
      ? String(
          Math.round(
            typeof estValueRange[1] === 'number'
              ? (estValueRange[0] + estValueRange[1]) / 2
              : estValueRange[0],
          ),
        )
      : '';

  const [title, setTitle] = useState<string>(() => {
    if (savedDraft) return savedDraft.title;
    if (pathResult || condition) {
      return (
        pathResult?.details.suggested_title ||
        buildDefaultTitle(pathType, condition?.object, pathResult?.details.stream)
      );
    }
    return '';
  });
  const [description, setDescription] = useState<string>(() => {
    if (savedDraft) return savedDraft.description;
    if (pathResult || condition) {
      return buildDefaultDescription(pathType, pathResult, condition?.object);
    }
    return '';
  });
  const [priceExpectedInr, setPriceExpectedInr] = useState<string>(() => {
    if (savedDraft) return savedDraft.priceExpectedInr;
    if (pathType === 'sell' && defaultMidPrice) return defaultMidPrice;
    return '';
  });
  const [checkedPrep, setCheckedPrep] = useState<Record<number, boolean>>({});
  const [validationError, setValidationError] = useState<string | null>(null);
  const [submitError, setSubmitError] = useState<FriendlyErrorInfo | null>(null);
  const [isPublishing, setIsPublishing] = useState(false);
  const [publishedListing, setPublishedListing] = useState<Listing | null>(null);

  // Fetch advice if user landed directly on /paths/<type> with an itemId in state
  useEffect(() => {
    if (!itemId || pathAdvice) {
      return;
    }
    let active = true;
    advisePaths(itemId, pathGoal, user?.city)
      .then((res) => {
        if (!active) return;
        setPathAdvice(res);
        if (!savedDraft) {
          const matched = res.paths.find((p) => p.path === pathType);
          const nextTitle =
            matched?.details.suggested_title ||
            buildDefaultTitle(pathType, condition?.object, matched?.details.stream);
          const nextDesc = buildDefaultDescription(pathType, matched, condition?.object);
          setTitle((prev) => prev || nextTitle);
          setDescription((prev) => prev || nextDesc);
          if (pathType === 'sell' && Array.isArray(matched?.est_value_inr) && matched.est_value_inr.length > 0) {
            const range = matched.est_value_inr;
            const mid = Math.round(
              typeof range[1] === 'number' ? (range[0] + range[1]) / 2 : range[0],
            );
            setPriceExpectedInr((prev) => prev || String(mid));
          }
        }
      })
      .catch((err) => {
        if (active) setAdviceError(toFriendlyError(err, 'Could not load path details.'));
      })
      .finally(() => {
        if (active) setIsLoadingAdvice(false);
      });
    return () => {
      active = false;
    };
  }, [itemId, pathAdvice, pathGoal, pathType, condition?.object, savedDraft, user?.city, setPathAdvice]);

  if (!itemId) {
    return (
      <div className="space-y-5">
        <h1 className="text-2xl font-bold tracking-tight text-stone-900 sm:text-3xl">
          {PATH_META[pathType].title}
        </h1>
        <section className="rounded-2xl border border-stone-200 bg-white p-6 shadow-sm">
          <p className="text-sm text-stone-600">
            Please upload and inspect an item photo before viewing {pathType} details or publishing
            a listing.
          </p>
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

  const isSafeMode = Boolean(pathAdvice?.safe_mode || hazard?.level === 'block');
  const isBlockedForThisPath = isSafeMode && (pathType === 'donate' || pathType === 'sell');

  if (isBlockedForThisPath) {
    const fallbackHazard: HazardResult =
      hazard?.level === 'block'
        ? hazard
        : {
            level: 'block',
            matches: [],
            messages: ['Donating or selling this item is not safe.'],
            guidance: [
              'Only safe recycling and authorised disposal is allowed for hazardous items.',
            ],
          };

    return (
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h1 className="text-2xl font-bold tracking-tight text-stone-900 sm:text-3xl">
            {PATH_META[pathType].title}
          </h1>
          <Link
            to="/paths"
            className="inline-flex min-h-[44px] items-center rounded-xl border border-stone-300 bg-white px-4 py-2 text-sm font-semibold text-stone-700 hover:bg-stone-50"
          >
            ← Back to Paths
          </Link>
        </div>

        <SafetyBanner hazard={fallbackHazard} />

        <section
          role="alert"
          className="rounded-2xl border border-red-300 bg-red-50 p-5 text-sm text-red-950"
        >
          <p className="font-bold">Donating or selling this item is not safe.</p>
          <p className="mt-1">
            Hazardous items cannot be published as donate or sell listings. Please use the safe
            recycling guide instead.
          </p>
          <div className="mt-4">
            <Link
              to="/paths/recycle"
              className="inline-flex min-h-[44px] items-center rounded-xl bg-red-700 px-4 py-2 text-sm font-semibold text-white hover:bg-red-800"
            >
              Go to Safe Recycling →
            </Link>
          </div>
        </section>
      </div>
    );
  }

  const meta = PATH_META[pathType];
  const details = pathResult?.details ?? {};
  const estValueLabel = formatInrRange(pathResult?.est_value_inr);
  const hasCo2 =
    typeof pathResult?.co2e_saved_kg === 'number' && Number.isFinite(pathResult.co2e_saved_kg);
  const prepSteps = details.prep ?? [];
  const hazardGuidance = details.hazard_guidance ?? details.guidance ?? hazard?.guidance ?? [];

  function togglePrepStep(index: number) {
    setCheckedPrep((prev) => ({ ...prev, [index]: !prev[index] }));
  }

  async function handlePublish(event: FormEvent) {
    event.preventDefault();
    setValidationError(null);
    setSubmitError(null);

    if (!isAuthenticated) {
      setPathDraft(pathType, {
        title,
        description,
        priceExpectedInr,
      });
      showToast('Sign in to publish your listing. You will return here right after.', 'info');
      navigate('/login', { state: { from: location.pathname } });
      return;
    }

    if (role === 'partner') {
      setValidationError(
        'Only citizen accounts can publish listings. Please log in with a citizen account.',
      );
      return;
    }

    const cleanTitle = title.trim();
    const cleanDescription = description.trim();
    if (!cleanTitle) {
      setValidationError('Please enter a listing title.');
      return;
    }
    if (!cleanDescription) {
      setValidationError('Please enter a listing description.');
      return;
    }

    let parsedPrice: number | null = null;
    if (priceExpectedInr.trim()) {
      const numeric = Number(priceExpectedInr);
      if (!Number.isFinite(numeric) || numeric < 0) {
        setValidationError('Expected price must be a non-negative number.');
        return;
      }
      parsedPrice = Math.round(numeric);
    }

    setIsPublishing(true);
    try {
      const created = await createListing({
        item_id: itemId!,
        path: pathType,
        title: cleanTitle,
        description: cleanDescription,
        ...(pathType === 'sell' || parsedPrice !== null
          ? { price_expected_inr: parsedPrice }
          : {}),
      });
      clearPathDraft(pathType);
      setPublishedListing(created);
      showToast('Your listing has been published!', 'info', 'Listing published');
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setPathDraft(pathType, { title, description, priceExpectedInr });
        logout();
        showToast('Your session expired. Please sign in again.', 'error', 'Session expired');
        navigate('/login', { state: { from: location.pathname } });
        return;
      }
      const friendly = toFriendlyError(err, 'Could not publish listing.');
      setSubmitError(friendly);
      showErrorToast(err, 'Could not publish listing.');
    } finally {
      setIsPublishing(false);
    }
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-center gap-3">
          <span
            className={`flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl ${meta.accentBg} ${meta.accentText}`}
          >
            <PathIcon path={pathType} className="h-7 w-7" />
          </span>
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-stone-900 sm:text-3xl">
              {meta.title}
            </h1>
            <p className="text-sm text-stone-600 sm:text-base">
              {condition ? `${condition.object} · ${meta.subtitle}` : meta.subtitle}
            </p>
          </div>
        </div>

        <Link
          to="/paths"
          className="inline-flex min-h-[44px] items-center rounded-xl border border-stone-300 bg-white px-4 py-2 text-sm font-semibold text-stone-700 transition hover:bg-stone-50"
        >
          ← Back to all paths
        </Link>
      </div>

      {adviceError && (
        <ErrorState
          title={adviceError.title}
          message={adviceError.message}
          kind={adviceError.kind}
        />
      )}

      {isSafeMode && pathType === 'recycle' && (
        <SafetyBanner
          hazard={
            hazard?.level === 'block'
              ? hazard
              : {
                  level: 'block',
                  matches: [],
                  messages: ['Hazardous item — follow safe recycling guidance strictly.'],
                  guidance: hazardGuidance,
                }
          }
        />
      )}

      {isLoadingAdvice ? (
        <div className="h-44 animate-pulse rounded-2xl border border-stone-200 bg-white p-5" />
      ) : (
        <>
          {/* Value band & CO2 summary */}
          {(estValueLabel || hasCo2) && (
            <section className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              {estValueLabel && (
                <div className="rounded-2xl border border-stone-200 bg-white p-4 shadow-sm">
                  <p className="text-xs font-semibold uppercase tracking-wide text-stone-500">
                    {pathType === 'recycle' ? 'Estimated scrap value' : 'Estimated value band'}
                  </p>
                  <p className="mt-1 text-2xl font-extrabold text-stone-900">{estValueLabel}</p>
                  <p className="mt-0.5 text-xs text-stone-500">
                    Approximate indicative range for local condition.
                  </p>
                </div>
              )}

              {hasCo2 && (
                <div className="rounded-2xl border border-emerald-200 bg-emerald-50 p-4 shadow-sm">
                  <p className="text-xs font-semibold uppercase tracking-wide text-emerald-800">
                    Environmental impact
                  </p>
                  <p className="mt-1 text-2xl font-extrabold text-emerald-900">
                    {pathResult!.co2e_saved_kg!.toFixed(1)} kg CO2e saved
                  </p>
                  {pathResult?.co2_basis && (
                    <p className="mt-0.5 text-xs text-emerald-900/80">{pathResult.co2_basis}</p>
                  )}
                </div>
              )}
            </section>
          )}

          {/* Donate-specific guidance */}
          {pathType === 'donate' && (
            <section className="space-y-4 rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
              <div>
                <h2 className="text-base font-bold text-stone-900">Accepting organisation types</h2>
                {details.accepting_org_types && details.accepting_org_types.length > 0 ? (
                  <div className="mt-2 flex flex-wrap gap-2">
                    {details.accepting_org_types.map((org) => (
                      <span
                        key={org}
                        className="inline-flex items-center rounded-full border border-teal-200 bg-teal-50 px-3 py-1 text-xs font-semibold capitalize text-teal-900"
                      >
                        {org}
                      </span>
                    ))}
                  </div>
                ) : (
                  <p className="mt-1 text-sm text-stone-600">
                    Local community centres, schools, and shelters.
                  </p>
                )}
              </div>

              {prepSteps.length > 0 && (
                <div className="border-t border-stone-100 pt-4">
                  <h2 className="text-base font-bold text-stone-900">Preparation checklist</h2>
                  <ul className="mt-2 space-y-2">
                    {prepSteps.map((step, idx) => (
                      <li key={`donate-prep-${idx}`}>
                        <label className="flex cursor-pointer items-start gap-2.5 text-sm text-stone-700">
                          <input
                            type="checkbox"
                            checked={Boolean(checkedPrep[idx])}
                            onChange={() => togglePrepStep(idx)}
                            className="mt-0.5 h-4 w-4 rounded border-stone-300 text-emerald-700 focus:ring-emerald-500"
                          />
                          <span className={checkedPrep[idx] ? 'line-through opacity-70' : ''}>
                            {step}
                          </span>
                        </label>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {details.not_if && details.not_if.length > 0 && (
                <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-950">
                  <h2 className="font-bold">What NOT to donate</h2>
                  <ul className="mt-1.5 space-y-1">
                    {details.not_if.map((cond, idx) => (
                      <li key={`not-if-${idx}`} className="flex items-start gap-2">
                        <span aria-hidden="true" className="font-bold">
                          ×
                        </span>
                        <span>{cond}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </section>
          )}

          {/* Sell-specific tips */}
          {pathType === 'sell' && details.tips && details.tips.length > 0 && (
            <section className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
              <h2 className="text-base font-bold text-stone-900">Selling tips</h2>
              <ul className="mt-2 space-y-1.5 text-sm text-stone-700">
                {details.tips.map((tip, idx) => (
                  <li key={`sell-tip-${idx}`} className="flex items-start gap-2">
                    <span aria-hidden="true" className="mt-0.5 font-bold text-amber-700">
                      •
                    </span>
                    <span>{tip}</span>
                  </li>
                ))}
              </ul>
            </section>
          )}

          {/* Recycle-specific stream and prep */}
          {pathType === 'recycle' && (
            <section className="space-y-4 rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
              <div>
                <h2 className="text-base font-bold text-stone-900">Recycling stream</h2>
                <p className="mt-1 inline-flex items-center rounded-full border border-sky-200 bg-sky-50 px-3 py-1 text-sm font-semibold capitalize text-sky-900">
                  {details.stream || 'Dry waste / local recycler'}
                </p>
              </div>

              {prepSteps.length > 0 && (
                <div className="border-t border-stone-100 pt-4">
                  <h2 className="text-base font-bold text-stone-900">Preparation checklist</h2>
                  <ul className="mt-2 space-y-2">
                    {prepSteps.map((step, idx) => (
                      <li key={`recycle-prep-${idx}`}>
                        <label className="flex cursor-pointer items-start gap-2.5 text-sm text-stone-700">
                          <input
                            type="checkbox"
                            checked={Boolean(checkedPrep[idx])}
                            onChange={() => togglePrepStep(idx)}
                            className="mt-0.5 h-4 w-4 rounded border-stone-300 text-emerald-700 focus:ring-emerald-500"
                          />
                          <span className={checkedPrep[idx] ? 'line-through opacity-70' : ''}>
                            {step}
                          </span>
                        </label>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {hazardGuidance.length > 0 && !isSafeMode && (
                <div className="rounded-xl border border-sky-200 bg-sky-50 p-4 text-sm text-sky-950">
                  <h2 className="font-bold">Handling guidance</h2>
                  <ul className="mt-1.5 space-y-1">
                    {hazardGuidance.map((line, idx) => (
                      <li key={`guide-${idx}`} className="flex items-start gap-2">
                        <span aria-hidden="true">→</span>
                        <span>{line}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </section>
          )}

          {/* Publish confirmation or Publish listing form */}
          {publishedListing ? (
            <section
              role="status"
              className="space-y-4 rounded-2xl border-2 border-emerald-400 bg-emerald-50 p-5 text-emerald-950 shadow-sm sm:p-6"
            >
              <div className="space-y-1">
                <span className="inline-flex items-center rounded-full bg-emerald-700 px-3 py-1 text-xs font-bold uppercase tracking-wide text-white">
                  Published
                </span>
                <h2 className="pt-1 text-xl font-bold">Your listing is live!</h2>
                <p className="text-sm text-emerald-900">
                  <strong>{publishedListing.title}</strong> ({publishedListing.path} ·{' '}
                  {publishedListing.city})
                </p>
                {(pathType === 'donate' || pathType === 'recycle') && (
                  <p className="text-sm font-semibold text-emerald-900">
                    Partners in your city will see this.
                  </p>
                )}
              </div>

              <div className="flex flex-wrap gap-3">
                <Link
                  to="/my-listings"
                  className="inline-flex min-h-[44px] items-center rounded-xl bg-emerald-700 px-5 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-emerald-800"
                >
                  Go to My listings →
                </Link>
                <Link
                  to="/paths"
                  className="inline-flex min-h-[44px] items-center rounded-xl border border-emerald-300 bg-white px-4 py-2.5 text-sm font-semibold text-emerald-900 hover:bg-emerald-100"
                >
                  Back to Paths
                </Link>
              </div>
            </section>
          ) : (
            <form
              onSubmit={handlePublish}
              noValidate
              className="space-y-4 rounded-2xl border border-stone-200 bg-white p-5 shadow-sm sm:p-6"
            >
              <div>
                <h2 className="text-lg font-bold text-stone-900">Publish listing</h2>
                {(pathType === 'donate' || pathType === 'recycle') && (
                  <p className="mt-1 text-sm font-medium text-emerald-800">
                    Partners in your city will see this
                    {user?.city ? ` (${user.city})` : ''}.
                  </p>
                )}
              </div>

              <div>
                <label htmlFor="listing-title" className="block text-sm font-semibold text-stone-800">
                  {pathType === 'sell' ? 'Suggested title' : 'Listing title'}
                </label>
                <input
                  id="listing-title"
                  type="text"
                  maxLength={100}
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="Enter a clear title for your item"
                  className="mt-1.5 min-h-[44px] w-full rounded-xl border border-stone-300 px-3.5 py-2 text-sm text-stone-900 focus:border-emerald-600 focus:outline-none focus:ring-2 focus:ring-emerald-200"
                />
              </div>

              <div>
                <label
                  htmlFor="listing-description"
                  className="block text-sm font-semibold text-stone-800"
                >
                  {pathType === 'sell' ? 'Suggested description' : 'Listing description'}
                </label>
                <textarea
                  id="listing-description"
                  rows={3}
                  maxLength={1000}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder="Describe condition, dimensions, and pickup notes"
                  className="mt-1.5 w-full rounded-xl border border-stone-300 px-3.5 py-2.5 text-sm text-stone-900 focus:border-emerald-600 focus:outline-none focus:ring-2 focus:ring-emerald-200"
                />
              </div>

              {pathType === 'sell' && (
                <div>
                  <label
                    htmlFor="listing-price"
                    className="block text-sm font-semibold text-stone-800"
                  >
                    Expected price (Rs.) — optional
                  </label>
                  <input
                    id="listing-price"
                    type="number"
                    min={0}
                    step={5}
                    value={priceExpectedInr}
                    onChange={(e) => setPriceExpectedInr(e.target.value)}
                    placeholder={defaultMidPrice || 'e.g. 250'}
                    className="mt-1.5 min-h-[44px] w-full rounded-xl border border-stone-300 px-3.5 py-2 text-sm text-stone-900 focus:border-emerald-600 focus:outline-none focus:ring-2 focus:ring-emerald-200 sm:max-w-xs"
                  />
                </div>
              )}

              {validationError && (
                <div
                  role="alert"
                  className="rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm font-medium text-red-900"
                >
                  {validationError}
                </div>
              )}

              {submitError && (
                <ErrorState
                  title={submitError.title}
                  message={submitError.message}
                  kind={submitError.kind}
                />
              )}

              <div className="space-y-2">
                <button
                  type="submit"
                  disabled={isPublishing}
                  className="inline-flex min-h-[48px] w-full items-center justify-center gap-2 rounded-xl bg-emerald-700 px-6 py-3 text-base font-semibold text-white shadow-sm transition hover:bg-emerald-800 disabled:opacity-65 sm:w-auto"
                >
                  {isPublishing && (
                    <span
                      className="h-5 w-5 animate-spin rounded-full border-2 border-white border-t-transparent"
                      aria-hidden="true"
                    />
                  )}
                  {isPublishing ? 'Publishing…' : 'Publish listing'}
                </button>

                {!isAuthenticated && (
                  <p className="text-xs text-stone-500">
                    Not signed in? Clicking &ldquo;Publish listing&rdquo; will take you to login and
                    bring you right back here.
                  </p>
                )}
              </div>
            </form>
          )}
        </>
      )}
    </div>
  );
}
