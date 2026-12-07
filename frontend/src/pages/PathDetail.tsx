import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { Link, Navigate, useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import { ApiError, advisePaths, createListing, toFriendlyError } from '../api';
import type { FriendlyErrorInfo } from '../api';
import { ErrorState } from '../components/ErrorState';
import { PathIcon } from '../components/PathCard';
import { PATH_META, formatInrRange } from '../utils/pathMeta';
import { SafetyBanner } from '../components/SafetyBanner';
import { useAppState } from '../context/AppContext';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import type { HazardResult, Listing, ListingPath, PathAdvice, PathResult } from '../types';

interface PathDetailProps {
  pathType: ListingPath;
}

function computeMidPrice(range?: [number, number] | number[] | null): string {
  if (!Array.isArray(range) || range.length === 0) {
    return '';
  }
  const lo = range[0];
  const hi = typeof range[1] === 'number' ? range[1] : lo;
  if (!Number.isFinite(lo) || !Number.isFinite(hi)) {
    return '';
  }
  const mid = Math.round((lo + hi) / 2);
  return mid > 0 ? String(mid) : '';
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

function resolvePrefillTitle(
  pathType: ListingPath,
  pathAdvice: PathAdvice | null | undefined,
  pathResult: PathResult | undefined,
  objectName?: string,
): string {
  const stream = pathAdvice?.guidance?.recycle_stream || pathResult?.details?.stream || '';
  if (pathType === 'sell' || pathType === 'donate') {
    const suggested = pathAdvice?.suggested_title || pathResult?.details?.suggested_title;
    if (suggested) {
      return suggested;
    }
  }
  return buildDefaultTitle(pathType, objectName || pathAdvice?.category, stream);
}

function buildDefaultDescription(
  pathType: ListingPath,
  pathAdvice: PathAdvice | null | undefined,
  pathResult: PathResult | undefined,
  objectName?: string,
): string {
  const item = (objectName || pathAdvice?.category || 'item').trim();
  if (pathType === 'sell' || pathType === 'donate') {
    const suggested =
      pathAdvice?.suggested_description || pathResult?.details?.suggested_description;
    if (suggested) {
      return suggested;
    }
  }
  if (pathType === 'donate') {
    return `Clean ${item} in usable condition, ready for donation to a local community organisation.`;
  }
  if (pathType === 'recycle') {
    const streamValue = pathAdvice?.guidance?.recycle_stream || pathResult?.details?.stream || '';
    const stream = streamValue ? ` (${streamValue})` : '';
    return `Prepared ${item} ready for responsible recycling pickup${stream}.`;
  }
  return `Used ${item} ready for local pickup.`;
}

/** Detail & listing-publish screen for /paths/donate, /paths/sell, and /paths/recycle. */
export function PathDetail({ pathType }: PathDetailProps) {
  const navigate = useNavigate();
  const location = useLocation();
  const [searchParams] = useSearchParams();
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
    clearAnalysis,
  } = useAppState();

  const effectiveItemId = itemId || searchParams.get('item_id') || null;
  const userCity = user?.city;
  const [isLoadingAdvice, setIsLoadingAdvice] = useState(() =>
    Boolean(effectiveItemId && !pathAdvice),
  );
  const [adviceError, setAdviceError] = useState<FriendlyErrorInfo | null>(null);

  const pathResult = useMemo(
    () => pathAdvice?.paths?.find((p) => p.path === pathType),
    [pathAdvice, pathType],
  );

  const savedDraft = pathDrafts[pathType];
  const defaultMidPrice = computeMidPrice(pathResult?.value_band_inr ?? pathResult?.est_value_inr);

  const dirtyFieldsRef = useRef({
    title: Boolean(savedDraft),
    description: Boolean(savedDraft),
    price: Boolean(savedDraft),
  });

  const [title, setTitle] = useState<string>(() => {
    if (savedDraft) return savedDraft.title;
    if (pathAdvice || pathResult || condition) {
      return resolvePrefillTitle(pathType, pathAdvice, pathResult, condition?.object);
    }
    return '';
  });
  const [description, setDescription] = useState<string>(() => {
    if (savedDraft) return savedDraft.description;
    if (pathAdvice || pathResult || condition) {
      return buildDefaultDescription(pathType, pathAdvice, pathResult, condition?.object);
    }
    return '';
  });
  const [priceExpectedInr, setPriceExpectedInr] = useState<string>(() => {
    if (savedDraft) return savedDraft.priceExpectedInr;
    if (pathType === 'sell' && defaultMidPrice) return defaultMidPrice;
    return '';
  });
  const [city, setCity] = useState<string>(() => savedDraft?.city ?? user?.city ?? '');
  const [cityEdited, setCityEdited] = useState<boolean>(() => Boolean(savedDraft?.city));
  const [syncedUserCity, setSyncedUserCity] = useState<string>(() => user?.city ?? '');
  const [checkedPrep, setCheckedPrep] = useState<Record<number, boolean>>({});
  const [validationError, setValidationError] = useState<string | null>(null);
  const [submitError, setSubmitError] = useState<FriendlyErrorInfo | null>(null);
  const [isPublishing, setIsPublishing] = useState(false);
  const [publishedListing, setPublishedListing] = useState<Listing | null>(null);

  if (user?.city && user.city !== syncedUserCity) {
    setSyncedUserCity(user.city);
    if (!cityEdited && !city.trim()) {
      setCity(user.city);
    }
  }

  const applyAdvicePrefills = useCallback(
    (res: PathAdvice) => {
      if (savedDraft) return;
      const matched = res.paths?.find((p) => p.path === pathType);
      const nextTitle = resolvePrefillTitle(pathType, res, matched, condition?.object);
      const nextDesc = buildDefaultDescription(pathType, res, matched, condition?.object);
      if (!dirtyFieldsRef.current.title && nextTitle) {
        setTitle(nextTitle);
      }
      if (!dirtyFieldsRef.current.description && nextDesc) {
        setDescription(nextDesc);
      }
      if (pathType === 'sell' && !dirtyFieldsRef.current.price) {
        const mid = computeMidPrice(matched?.value_band_inr ?? matched?.est_value_inr);
        if (mid) {
          setPriceExpectedInr(mid);
        }
      }
    },
    [condition?.object, pathType, savedDraft],
  );

  const reloadAdvice = useCallback(async () => {
    if (!effectiveItemId) {
      return;
    }
    setIsLoadingAdvice(true);
    setAdviceError(null);
    try {
      const res = await advisePaths(effectiveItemId, pathGoal, userCity);
      setPathAdvice(res);
      applyAdvicePrefills(res);
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        clearAnalysis();
        navigate('/paths', { replace: true });
        return;
      }
      setAdviceError(toFriendlyError(err, 'Could not load path details.'));
    } finally {
      setIsLoadingAdvice(false);
    }
  }, [
    effectiveItemId,
    pathGoal,
    userCity,
    setPathAdvice,
    applyAdvicePrefills,
    clearAnalysis,
    navigate,
  ]);

  // Fetch advice if user landed directly on /paths/<type> or reloaded with stored item_id
  useEffect(() => {
    if (!effectiveItemId || pathAdvice) {
      return;
    }
    let active = true;
    advisePaths(effectiveItemId, pathGoal, userCity)
      .then((res) => {
        if (!active) return;
        setPathAdvice(res);
        setAdviceError(null);
        applyAdvicePrefills(res);
      })
      .catch((err) => {
        if (!active) return;
        if (err instanceof ApiError && err.status === 404) {
          clearAnalysis();
          navigate('/paths', { replace: true });
          return;
        }
        setAdviceError(toFriendlyError(err, 'Could not load path details.'));
      })
      .finally(() => {
        if (active) setIsLoadingAdvice(false);
      });
    return () => {
      active = false;
    };
  }, [
    effectiveItemId,
    pathAdvice,
    pathGoal,
    userCity,
    setPathAdvice,
    applyAdvicePrefills,
    clearAnalysis,
    navigate,
  ]);

  if (!effectiveItemId) {
    return <Navigate to="/paths" replace />;
  }

  const isSafeMode = Boolean(
    pathAdvice?.safe_mode || pathAdvice?.hazard?.level === 'block' || hazard?.level === 'block',
  );
  const isBlockedForThisPath = isSafeMode && (pathType === 'donate' || pathType === 'sell');

  const details = pathResult?.details;
  const guidance = pathAdvice?.guidance;
  const recycleStream = guidance?.recycle_stream || details?.stream || '';
  const acceptingOrgTypes = guidance?.accepting_org_types ?? details?.accepting_org_types ?? [];
  const prepSteps =
    pathType === 'donate'
      ? (guidance?.donate_prep ?? details?.prep ?? [])
      : pathType === 'recycle'
        ? (guidance?.recycle_prep ?? details?.prep ?? [])
        : (details?.prep ?? []);
  const donateNotIf = guidance?.donate_not_if ?? details?.not_if ?? [];
  const sellTips = guidance?.sell_tips ?? details?.tips ?? [];
  const hazardGuidance =
    pathAdvice?.hazard_guidance ??
    pathAdvice?.hazard?.guidance ??
    details?.hazard_guidance ??
    details?.guidance ??
    hazard?.guidance ??
    [];

  if (isBlockedForThisPath) {
    const fallbackHazard: HazardResult =
      hazard?.level === 'block'
        ? hazard
        : pathAdvice?.hazard?.level === 'block'
          ? pathAdvice.hazard
          : {
              level: 'block',
              matches: [],
              messages: ['Donating or selling this item is not safe.'],
              guidance:
                hazardGuidance.length > 0
                  ? hazardGuidance
                  : ['Only safe recycling and authorised disposal is allowed for hazardous items.'],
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
  const estValueLabel = formatInrRange(pathResult?.value_band_inr ?? pathResult?.est_value_inr);
  const co2Kg = pathResult?.co2e_saved_kg;
  const hasCo2 = typeof co2Kg === 'number' && Number.isFinite(co2Kg);
  const itemLabel =
    condition?.object ||
    (pathAdvice?.category
      ? `${pathAdvice.category}${pathAdvice.condition_label ? ` (${pathAdvice.condition_label})` : ''}`
      : '');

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
        city,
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
    const cleanCity = city.trim();
    if (!cleanTitle) {
      setValidationError('Please enter a listing title.');
      return;
    }
    if (cleanTitle.length > 100) {
      setValidationError('Listing title must be 100 characters or fewer.');
      return;
    }
    if (!cleanDescription) {
      setValidationError('Please enter a listing description.');
      return;
    }
    if (cleanDescription.length > 1000) {
      setValidationError('Listing description must be 1000 characters or fewer.');
      return;
    }
    if (!cleanCity) {
      setValidationError('Please enter your city.');
      return;
    }
    if (cleanCity.length > 100) {
      setValidationError('City must be 100 characters or fewer.');
      return;
    }

    let parsedPrice: number | null = null;
    if (pathType === 'sell' && priceExpectedInr.trim()) {
      const numeric = Number(priceExpectedInr);
      if (!Number.isFinite(numeric) || numeric < 0) {
        setValidationError('Expected price must be a non-negative number.');
        return;
      }
      parsedPrice = Math.round(numeric);
    }

    if (!effectiveItemId) {
      navigate('/paths', { replace: true });
      return;
    }

    setIsPublishing(true);
    try {
      const created = await createListing({
        item_id: effectiveItemId,
        path: pathType,
        title: cleanTitle,
        description: cleanDescription,
        city: cleanCity,
        ...(pathType === 'sell' ? { price_expected_inr: parsedPrice } : {}),
      });
      clearPathDraft(pathType);
      setPublishedListing(created);
      showToast('Your listing has been published!', 'info', 'Listing published');
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setPathDraft(pathType, { title, description, city, priceExpectedInr });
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
              {itemLabel ? `${itemLabel} · ${meta.subtitle}` : meta.subtitle}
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
          onRetry={() => void reloadAdvice()}
        />
      )}

      {isSafeMode && pathType === 'recycle' && (
        <SafetyBanner
          hazard={
            hazard?.level === 'block'
              ? hazard
              : pathAdvice?.hazard?.level === 'block'
                ? pathAdvice.hazard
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

              {hasCo2 && typeof co2Kg === 'number' && (
                <div className="rounded-2xl border border-emerald-200 bg-emerald-50 p-4 shadow-sm">
                  <p className="text-xs font-semibold uppercase tracking-wide text-emerald-800">
                    Environmental impact
                  </p>
                  <p className="mt-1 text-2xl font-extrabold text-emerald-900">
                    {co2Kg.toFixed(1)} kg CO2e saved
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
                {acceptingOrgTypes.length > 0 ? (
                  <div className="mt-2 flex flex-wrap gap-2">
                    {acceptingOrgTypes.map((org) => (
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

              {donateNotIf.length > 0 && (
                <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-950">
                  <h2 className="font-bold">What NOT to donate</h2>
                  <ul className="mt-1.5 space-y-1">
                    {donateNotIf.map((cond, idx) => (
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
          {pathType === 'sell' && sellTips.length > 0 && (
            <section className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
              <h2 className="text-base font-bold text-stone-900">Selling tips</h2>
              <ul className="mt-2 space-y-1.5 text-sm text-stone-700">
                {sellTips.map((tip, idx) => (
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
                  {recycleStream || 'Dry waste / local recycler'}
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
                    {city.trim() ? ` (${city.trim()})` : ''}.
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
                  onChange={(e) => {
                    dirtyFieldsRef.current.title = true;
                    setTitle(e.target.value);
                  }}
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
                  onChange={(e) => {
                    dirtyFieldsRef.current.description = true;
                    setDescription(e.target.value);
                  }}
                  placeholder="Describe condition, dimensions, and pickup notes"
                  className="mt-1.5 w-full rounded-xl border border-stone-300 px-3.5 py-2.5 text-sm text-stone-900 focus:border-emerald-600 focus:outline-none focus:ring-2 focus:ring-emerald-200"
                />
              </div>

              <div>
                <label htmlFor="listing-city" className="block text-sm font-semibold text-stone-800">
                  City <span className="text-red-700">*</span>
                </label>
                <input
                  id="listing-city"
                  type="text"
                  required
                  maxLength={100}
                  value={city}
                  onChange={(e) => {
                    setCityEdited(true);
                    setCity(e.target.value);
                  }}
                  placeholder="e.g. Bengaluru"
                  className="mt-1.5 min-h-[44px] w-full rounded-xl border border-stone-300 px-3.5 py-2 text-sm text-stone-900 focus:border-emerald-600 focus:outline-none focus:ring-2 focus:ring-emerald-200 sm:max-w-xs"
                />
                {isAuthenticated && !user?.city?.trim() && (
                  <p className="mt-1 text-xs text-amber-800">
                    Your account does not have a city saved yet. Please enter your city so local
                    buyers or partners can find this listing.
                  </p>
                )}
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
                    onChange={(e) => {
                      dirtyFieldsRef.current.price = true;
                      setPriceExpectedInr(e.target.value);
                    }}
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
