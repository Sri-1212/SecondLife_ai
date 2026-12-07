import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { getMarket, getNewCount, toFriendlyError } from '../api';
import type { FriendlyErrorInfo } from '../api';
import { ErrorState } from '../components/ErrorState';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import type { FairPriceLabel, MarketItem, MarketQueryParams, MarketSort } from '../types';

const PAGE_LIMIT = 20;
const POLL_INTERVAL_MS = 15_000;
const SEARCH_DEBOUNCE_MS = 400;
const MAX_SAVED_SEARCHES = 8;

const CATEGORIES = [
  'furniture',
  'wood',
  'glassware',
  'textile',
  'metal',
  'plastic',
  'paper',
  'electronics',
  'other',
];

const VALID_SORTS: MarketSort[] = ['new', 'price_asc', 'price_desc'];

interface SavedSearch {
  id: string;
  label: string;
  params: MarketQueryParams;
  savedAt: string;
}

function savedSearchesStorageKey(userId: string): string {
  return `secondlife_saved_searches_${userId}`;
}

function loadSavedSearches(userId: string | undefined): SavedSearch[] {
  if (!userId) return [];
  try {
    const raw = window.localStorage.getItem(savedSearchesStorageKey(userId));
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed.filter(
      (entry): entry is SavedSearch =>
        Boolean(entry && typeof entry.id === 'string' && typeof entry.label === 'string' && entry.params),
    );
  } catch {
    return [];
  }
}

function persistSavedSearches(userId: string | undefined, searches: SavedSearch[]): void {
  if (!userId) return;
  try {
    window.localStorage.setItem(
      savedSearchesStorageKey(userId),
      JSON.stringify(searches.slice(0, MAX_SAVED_SEARCHES)),
    );
  } catch {
    // Ignore localStorage quota or private-mode errors
  }
}

function parseTimestampMs(iso?: string | null): number {
  if (!iso) return Number.NaN;
  const normalized = iso.trim().replace(' ', 'T');
  const withZone =
    normalized.endsWith('Z') || /[+-]\d{2}:?\d{2}$/.test(normalized)
      ? normalized
      : `${normalized}Z`;
  return Date.parse(withZone);
}

function formatTimeAgo(iso: string): string {
  const ts = parseTimestampMs(iso);
  if (Number.isNaN(ts)) {
    return 'recently';
  }
  const diffSec = Math.max(0, Math.floor((Date.now() - ts) / 1000));
  if (diffSec < 60) return 'just now';
  const diffMin = Math.floor(diffSec / 60);
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHr = Math.floor(diffMin / 60);
  if (diffHr < 24) return `${diffHr}h ago`;
  const diffDays = Math.floor(diffHr / 24);
  return `${diffDays}d ago`;
}

function fairPriceBadge(label: FairPriceLabel | null): {
  text: string;
  className: string;
} | null {
  if (label === 'good_deal') {
    return {
      text: 'Good deal',
      className: 'border-emerald-200 bg-emerald-100 text-emerald-800',
    };
  }
  if (label === 'fair') {
    return {
      text: 'Fair price',
      className: 'border-stone-200 bg-stone-100 text-stone-700',
    };
  }
  if (label === 'high') {
    return {
      text: 'Above usual',
      className: 'border-amber-200 bg-amber-100 text-amber-900',
    };
  }
  return null;
}

function buildSearchParamsFromFilters(filters: {
  query?: string;
  category?: string;
  city?: string;
  maxPrice?: string;
  condition?: string;
  sort?: MarketSort;
}): URLSearchParams {
  const next = new URLSearchParams();
  if (filters.query?.trim()) next.set('query', filters.query.trim());
  if (filters.category?.trim()) next.set('category', filters.category.trim());
  if (filters.city?.trim()) next.set('city', filters.city.trim());
  if (filters.maxPrice?.trim()) {
    const n = Number(filters.maxPrice.trim());
    if (!Number.isNaN(n) && n >= 0) {
      next.set('max_price', String(Math.round(n)));
    }
  }
  if (filters.condition?.trim()) next.set('condition', filters.condition.trim());
  if (filters.sort && filters.sort !== 'new') next.set('sort', filters.sort);
  return next;
}

function formatSavedSearchLabel(filters: {
  query: string;
  category: string;
  city: string;
  maxPrice: string;
  condition: string;
  sort: MarketSort;
}): string {
  const parts: string[] = [];
  if (filters.query) parts.push(`"${filters.query}"`);
  if (filters.category) {
    parts.push(filters.category.charAt(0).toUpperCase() + filters.category.slice(1));
  }
  if (filters.city) parts.push(filters.city);
  if (filters.maxPrice) parts.push(`≤ Rs. ${filters.maxPrice}`);
  if (filters.condition) parts.push(`${filters.condition}`);
  if (parts.length === 0 && filters.sort !== 'new') {
    parts.push(filters.sort === 'price_asc' ? 'Price: Low-High' : 'Price: High-Low');
  }
  return parts.length > 0 ? parts.join(' · ') : 'All marketplace items';
}

function formatResultCountLine(
  total: number,
  filters: {
    query: string;
    category: string;
    city: string;
    validMaxPrice?: number;
    condition: string;
  },
): string {
  const noun = total === 1 ? 'item' : 'items';
  const catPrefix = filters.category ? `${filters.category} ` : '';
  const parts = [`${total} ${catPrefix}${noun}`];
  if (filters.city) parts.push(`in ${filters.city}`);
  if (filters.validMaxPrice !== undefined) {
    parts.push(`under Rs. ${Math.round(filters.validMaxPrice)}`);
  }
  if (filters.condition) parts.push(`(${filters.condition} condition)`);
  if (filters.query) parts.push(`matching "${filters.query}"`);
  return parts.join(' ');
}

function MarketCard({ item }: { item: MarketItem }) {
  const [imgFailed, setImgFailed] = useState(false);
  const badge = fairPriceBadge(item.fair_price_label);

  return (
    <Link
      to={`/market/${item.id}`}
      className="flex flex-col overflow-hidden rounded-2xl border border-stone-200 bg-white shadow-sm transition hover:border-emerald-300 hover:shadow-md"
    >
      <div className="relative h-44 w-full bg-stone-100">
        {item.image_url && !imgFailed ? (
          <img
            src={item.image_url}
            alt={item.title}
            loading="lazy"
            onError={() => setImgFailed(true)}
            className="h-full w-full object-cover"
          />
        ) : (
          <div className="flex h-full w-full flex-col items-center justify-center text-stone-400">
            <svg
              className="h-9 w-9"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.5"
              aria-hidden="true"
            >
              <rect width="18" height="18" x="3" y="3" rx="2" ry="2" />
              <circle cx="9" cy="9" r="2" />
              <path d="m21 15-3.086-3.086a2 2 0 0 0-2.828 0L6 21" />
            </svg>
            <span className="mt-1 text-xs">No photo</span>
          </div>
        )}
      </div>

      <div className="flex flex-1 flex-col justify-between space-y-3 p-4">
        <div className="space-y-2">
          <div className="flex items-start justify-between gap-2">
            <h2 className="line-clamp-2 text-base font-bold text-stone-900">{item.title}</h2>
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-base font-bold text-emerald-800">
              {item.price_expected_inr !== null && item.price_expected_inr !== undefined
                ? `Rs. ${Math.round(item.price_expected_inr)}`
                : 'Open to offers'}
            </span>
            {badge && (
              <span
                className={`rounded-full border px-2 py-0.5 text-xs font-semibold ${badge.className}`}
              >
                {badge.text}
              </span>
            )}
          </div>
        </div>

        <div className="space-y-2 border-t border-stone-100 pt-2.5 text-xs text-stone-600">
          <p className="truncate font-medium text-stone-700">
            Sold by {item.seller_first_name} from {item.city}
          </p>
          <div className="flex items-center justify-between gap-2">
            <span className="rounded-md bg-stone-100 px-2 py-0.5 font-medium capitalize text-stone-700">
              {item.condition_label}
            </span>
            <span className="text-stone-500">{formatTimeAgo(item.created_at)}</span>
          </div>
        </div>
      </div>
    </Link>
  );
}

/** Public second-hand Marketplace feed with URL-synced filters, saved searches, and live polling. */
export function Market() {
  const { isAuthenticated, user } = useAuth();
  const { showToast } = useToast();
  const [searchParams, setSearchParams] = useSearchParams();

  const urlQuery = (searchParams.get('query') || '').trim();
  const urlCategory = (searchParams.get('category') || '').trim();
  const urlCity = (searchParams.get('city') || '').trim();
  const urlMaxPrice = (searchParams.get('max_price') || '').trim();
  const urlCondition = (searchParams.get('condition') || '').trim();
  const rawSort = searchParams.get('sort') || 'new';
  const urlSort: MarketSort = VALID_SORTS.includes(rawSort as MarketSort)
    ? (rawSort as MarketSort)
    : 'new';

  const [searchInput, setSearchInput] = useState(urlQuery);
  const [cityInput, setCityInput] = useState(urlCity);
  const [maxPriceInput, setMaxPriceInput] = useState(urlMaxPrice);
  const [syncedSearchKey, setSyncedSearchKey] = useState(() => searchParams.toString());
  const [mobileFiltersOpen, setMobileFiltersOpen] = useState(false);

  const currentSearchKey = searchParams.toString();
  if (currentSearchKey !== syncedSearchKey) {
    setSyncedSearchKey(currentSearchKey);
    if (searchInput.trim() !== urlQuery) setSearchInput(urlQuery);
    if (cityInput.trim() !== urlCity) setCityInput(urlCity);
    if (maxPriceInput.trim() !== urlMaxPrice) setMaxPriceInput(urlMaxPrice);
  }

  const [items, setItems] = useState<MarketItem[]>([]);
  const [total, setTotal] = useState(0);
  const [isLoading, setIsLoading] = useState(true);
  const [isLoadingMore, setIsLoadingMore] = useState(false);
  const [errorInfo, setErrorInfo] = useState<FriendlyErrorInfo | null>(null);
  const [newCount, setNewCount] = useState(0);
  const [refreshTick, setRefreshTick] = useState(0);

  const [savedSearches, setSavedSearches] = useState<SavedSearch[]>(() =>
    loadSavedSearches(user?.id),
  );
  const [syncedUserId, setSyncedUserId] = useState<string | undefined>(() => user?.id);
  const [savedNewCounts, setSavedNewCounts] = useState<Record<string, number>>({});

  if (user?.id !== syncedUserId) {
    setSyncedUserId(user?.id);
    setSavedSearches(loadSavedSearches(user?.id));
    setSavedNewCounts({});
  }

  const sinceRef = useRef<string>('');

  // Debounce text/numeric filter inputs into URL query params
  useEffect(() => {
    const cleanSearch = searchInput.trim();
    const cleanCity = cityInput.trim();
    const cleanMaxPrice = maxPriceInput.trim();
    if (cleanSearch === urlQuery && cleanCity === urlCity && cleanMaxPrice === urlMaxPrice) {
      return;
    }
    const timer = window.setTimeout(() => {
      const next = buildSearchParamsFromFilters({
        query: cleanSearch,
        category: urlCategory,
        city: cleanCity,
        maxPrice: cleanMaxPrice,
        condition: urlCondition,
        sort: urlSort,
      });
      setSearchParams(next, { replace: true });
    }, SEARCH_DEBOUNCE_MS);
    return () => window.clearTimeout(timer);
  }, [
    searchInput,
    cityInput,
    maxPriceInput,
    urlQuery,
    urlCategory,
    urlCity,
    urlMaxPrice,
    urlCondition,
    urlSort,
    setSearchParams,
  ]);

  const parsedMaxPrice = urlMaxPrice ? Number(urlMaxPrice) : undefined;
  const validMaxPrice =
    parsedMaxPrice !== undefined && !Number.isNaN(parsedMaxPrice) && parsedMaxPrice >= 0
      ? parsedMaxPrice
      : undefined;

  const updateFilterParams = useCallback(
    (overrides: {
      query?: string;
      category?: string;
      city?: string;
      maxPrice?: string;
      condition?: string;
      sort?: MarketSort;
    }) => {
      const next = buildSearchParamsFromFilters({
        query: overrides.query ?? searchInput.trim(),
        category: overrides.category ?? urlCategory,
        city: overrides.city ?? cityInput.trim(),
        maxPrice: overrides.maxPrice ?? maxPriceInput.trim(),
        condition: overrides.condition ?? urlCondition,
        sort: overrides.sort ?? urlSort,
      });
      setSearchParams(next);
    },
    [searchInput, urlCategory, cityInput, maxPriceInput, urlCondition, urlSort, setSearchParams],
  );

  const loadMore = useCallback(async () => {
    setIsLoadingMore(true);
    try {
      const res = await getMarket({
        query: urlQuery || undefined,
        category: urlCategory || undefined,
        city: urlCity || undefined,
        max_price: validMaxPrice,
        condition: urlCondition || undefined,
        sort: urlSort,
        limit: PAGE_LIMIT,
        offset: items.length,
      });
      setItems((prev) => [...prev, ...res.items]);
      setTotal(res.total);
    } catch (err) {
      setErrorInfo(toFriendlyError(err, 'Could not load more listings.'));
    } finally {
      setIsLoadingMore(false);
    }
  }, [urlQuery, urlCategory, urlCity, validMaxPrice, urlCondition, urlSort, items.length]);

  useEffect(() => {
    let active = true;
    getMarket({
      query: urlQuery || undefined,
      category: urlCategory || undefined,
      city: urlCity || undefined,
      max_price: validMaxPrice,
      condition: urlCondition || undefined,
      sort: urlSort,
      limit: PAGE_LIMIT,
      offset: 0,
    })
      .then((res) => {
        if (!active) return;
        setItems(res.items);
        setTotal(res.total);
        setErrorInfo(null);
        sinceRef.current = new Date().toISOString();
        setNewCount(0);
      })
      .catch((err) => {
        if (!active) return;
        setErrorInfo(toFriendlyError(err, 'Could not load marketplace listings.'));
      })
      .finally(() => {
        if (active) {
          setIsLoading(false);
        }
      });

    return () => {
      active = false;
    };
  }, [urlQuery, urlCategory, urlCity, validMaxPrice, urlCondition, urlSort, refreshTick]);

  // Compute how many new items match each saved search since it was saved
  useEffect(() => {
    if (!isAuthenticated || savedSearches.length === 0) {
      return;
    }
    let active = true;
    Promise.all(
      savedSearches.map(async (saved) => {
        try {
          const res = await getMarket({
            ...saved.params,
            limit: 50,
            offset: 0,
          });
          const savedMs = parseTimestampMs(saved.savedAt);
          const count = Number.isNaN(savedMs)
            ? 0
            : res.items.filter((it) => {
                const createdMs = parseTimestampMs(it.created_at);
                return !Number.isNaN(createdMs) && createdMs > savedMs;
              }).length;
          return [saved.id, count] as const;
        } catch {
          return [saved.id, 0] as const;
        }
      }),
    ).then((entries) => {
      if (!active) return;
      setSavedNewCounts(Object.fromEntries(entries));
    });

    return () => {
      active = false;
    };
  }, [isAuthenticated, savedSearches, refreshTick]);

  // Poll every 15s while tab is visible; pause when hidden; clear on unmount
  useEffect(() => {
    let timerId: number | null = null;

    async function checkNew() {
      if (document.visibilityState !== 'visible' || !sinceRef.current) {
        return;
      }
      try {
        const res = await getNewCount(sinceRef.current);
        if (res.count > 0) {
          setNewCount(res.count);
        }
      } catch {
        // Ignore transient polling errors
      }
    }

    function startPolling() {
      if (timerId !== null) {
        window.clearInterval(timerId);
      }
      if (document.visibilityState === 'visible') {
        timerId = window.setInterval(() => {
          void checkNew();
        }, POLL_INTERVAL_MS);
      }
    }

    function handleVisibilityChange() {
      if (document.visibilityState === 'visible') {
        void checkNew();
        startPolling();
      } else if (timerId !== null) {
        window.clearInterval(timerId);
        timerId = null;
      }
    }

    startPolling();
    document.addEventListener('visibilitychange', handleVisibilityChange);

    return () => {
      if (timerId !== null) {
        window.clearInterval(timerId);
      }
      document.removeEventListener('visibilitychange', handleVisibilityChange);
    };
  }, []);

  function handleClearFilters() {
    setSearchInput('');
    setCityInput('');
    setMaxPriceInput('');
    setSearchParams({});
  }

  function handleSaveSearch() {
    if (!isAuthenticated || !user) return;
    const cleanQuery = searchInput.trim();
    const cleanCity = cityInput.trim();
    const cleanMaxPrice = maxPriceInput.trim();
    const parsedMax = cleanMaxPrice ? Number(cleanMaxPrice) : undefined;
    const maxNum =
      parsedMax !== undefined && !Number.isNaN(parsedMax) && parsedMax >= 0
        ? Math.round(parsedMax)
        : undefined;

    const params: MarketQueryParams = {
      ...(cleanQuery ? { query: cleanQuery } : {}),
      ...(urlCategory ? { category: urlCategory } : {}),
      ...(cleanCity ? { city: cleanCity } : {}),
      ...(maxNum !== undefined ? { max_price: maxNum } : {}),
      ...(urlCondition ? { condition: urlCondition } : {}),
      ...(urlSort !== 'new' ? { sort: urlSort } : {}),
    };

    const label = formatSavedSearchLabel({
      query: cleanQuery,
      category: urlCategory,
      city: cleanCity,
      maxPrice: maxNum !== undefined ? String(maxNum) : '',
      condition: urlCondition,
      sort: urlSort,
    });

    const entry: SavedSearch = {
      id: `search-${Date.now()}`,
      label,
      params,
      savedAt: new Date().toISOString(),
    };

    const deduped = savedSearches.filter(
      (existing) => JSON.stringify(existing.params) !== JSON.stringify(params),
    );
    const updated = [entry, ...deduped].slice(0, MAX_SAVED_SEARCHES);
    setSavedSearches(updated);
    persistSavedSearches(user.id, updated);
    setSavedNewCounts((prev) => ({ ...prev, [entry.id]: 0 }));
    showToast(`Saved "${label}"`, 'info', 'Search saved');
  }

  function handleApplySavedSearch(saved: SavedSearch) {
    const nextQuery = saved.params.query || '';
    const nextCity = saved.params.city || '';
    const nextMax =
      saved.params.max_price !== undefined && saved.params.max_price !== null
        ? String(saved.params.max_price)
        : '';
    setSearchInput(nextQuery);
    setCityInput(nextCity);
    setMaxPriceInput(nextMax);
    setSearchParams(
      buildSearchParamsFromFilters({
        query: nextQuery,
        category: saved.params.category || '',
        city: nextCity,
        maxPrice: nextMax,
        condition: saved.params.condition || '',
        sort: saved.params.sort || 'new',
      }),
    );
    setMobileFiltersOpen(false);
  }

  function handleRemoveSavedSearch(id: string) {
    const updated = savedSearches.filter((s) => s.id !== id);
    setSavedSearches(updated);
    persistSavedSearches(user?.id, updated);
  }

  const activeAdvancedFilterCount = [
    urlCategory,
    urlCity,
    urlMaxPrice,
    urlCondition,
    urlSort !== 'new' ? urlSort : '',
  ].filter(Boolean).length;

  const hasFilters = Boolean(
    searchInput ||
      urlQuery ||
      urlCategory ||
      cityInput ||
      urlCity ||
      maxPriceInput ||
      urlMaxPrice ||
      urlCondition ||
      urlSort !== 'new',
  );

  const resultSummary = useMemo(
    () =>
      formatResultCountLine(total, {
        query: urlQuery,
        category: urlCategory,
        city: urlCity,
        validMaxPrice,
        condition: urlCondition,
      }),
    [total, urlQuery, urlCategory, urlCity, validMaxPrice, urlCondition],
  );

  return (
    <div className="space-y-5">
      <div className="space-y-1">
        <h1 className="text-2xl font-bold tracking-tight text-stone-900 sm:text-3xl">
          Marketplace
        </h1>
        <p className="text-sm text-stone-600">
          Browse second-hand items from neighbours with fair-price checks. Deals happen offline —
          always meet in a public place.
        </p>
      </div>

      {/* Sticky filter and search bar */}
      <section
        aria-label="Marketplace filters"
        className="sticky top-[104px] z-10 rounded-2xl border border-stone-200 bg-white/95 p-3 shadow-sm backdrop-blur sm:top-[68px] sm:p-4"
      >
        <div className="space-y-3">
          {/* Primary search row (always visible on mobile & desktop) */}
          <div className="flex flex-wrap items-center gap-2">
            <div className="min-w-0 flex-1">
              <label htmlFor="market-search" className="sr-only">
                Search marketplace
              </label>
              <input
                id="market-search"
                type="search"
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                placeholder="Search chairs, jars, electronics..."
                className="min-h-[44px] w-full rounded-xl border border-stone-300 bg-stone-50 px-3.5 py-2 text-sm text-stone-900 placeholder:text-stone-400 focus:border-emerald-600 focus:bg-white focus:outline-none"
              />
            </div>

            <button
              type="button"
              onClick={() => setMobileFiltersOpen((prev) => !prev)}
              aria-expanded={mobileFiltersOpen}
              className="inline-flex min-h-[44px] shrink-0 items-center gap-1.5 rounded-xl border border-stone-300 bg-white px-3.5 py-2 text-sm font-semibold text-stone-800 hover:bg-stone-50 sm:hidden"
            >
              <span>Filters</span>
              {activeAdvancedFilterCount > 0 && (
                <span className="inline-flex h-5 min-w-[20px] items-center justify-center rounded-full bg-emerald-700 px-1.5 text-xs font-bold text-white">
                  {activeAdvancedFilterCount}
                </span>
              )}
            </button>
          </div>

          {/* Filter controls: collapsible on phone, always visible on sm+ */}
          <div
            className={`${
              mobileFiltersOpen ? 'grid' : 'hidden sm:grid'
            } grid-cols-1 gap-3 sm:grid-cols-2 md:grid-cols-3`}
          >
            <div>
              <label htmlFor="market-category" className="mb-1 block text-xs font-medium text-stone-600">
                Category
              </label>
              <select
                id="market-category"
                value={urlCategory}
                onChange={(e) => updateFilterParams({ category: e.target.value })}
                className="min-h-[44px] w-full rounded-xl border border-stone-300 bg-white px-3 py-2 text-sm text-stone-800 focus:border-emerald-600 focus:outline-none"
              >
                <option value="">All categories</option>
                {CATEGORIES.map((cat) => (
                  <option key={cat} value={cat}>
                    {cat.charAt(0).toUpperCase() + cat.slice(1)}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label htmlFor="market-city" className="mb-1 block text-xs font-medium text-stone-600">
                City
              </label>
              <input
                id="market-city"
                type="text"
                value={cityInput}
                onChange={(e) => setCityInput(e.target.value)}
                placeholder="e.g. Bengaluru"
                className="min-h-[44px] w-full rounded-xl border border-stone-300 bg-white px-3 py-2 text-sm text-stone-800 placeholder:text-stone-400 focus:border-emerald-600 focus:outline-none"
              />
            </div>

            <div>
              <label htmlFor="market-max-price" className="mb-1 block text-xs font-medium text-stone-600">
                Max price (Rs.)
              </label>
              <input
                id="market-max-price"
                type="number"
                min="0"
                value={maxPriceInput}
                onChange={(e) => setMaxPriceInput(e.target.value)}
                placeholder="Any price"
                className="min-h-[44px] w-full rounded-xl border border-stone-300 bg-white px-3 py-2 text-sm text-stone-800 placeholder:text-stone-400 focus:border-emerald-600 focus:outline-none"
              />
            </div>

            <div>
              <label htmlFor="market-condition" className="mb-1 block text-xs font-medium text-stone-600">
                Condition
              </label>
              <select
                id="market-condition"
                value={urlCondition}
                onChange={(e) => updateFilterParams({ condition: e.target.value })}
                className="min-h-[44px] w-full rounded-xl border border-stone-300 bg-white px-3 py-2 text-sm text-stone-800 focus:border-emerald-600 focus:outline-none"
              >
                <option value="">All conditions</option>
                <option value="good">Good</option>
                <option value="fair">Fair</option>
                <option value="poor">Poor</option>
              </select>
            </div>

            <div>
              <label htmlFor="market-sort" className="mb-1 block text-xs font-medium text-stone-600">
                Sort by
              </label>
              <select
                id="market-sort"
                value={urlSort}
                onChange={(e) => updateFilterParams({ sort: e.target.value as MarketSort })}
                className="min-h-[44px] w-full rounded-xl border border-stone-300 bg-white px-3 py-2 text-sm text-stone-800 focus:border-emerald-600 focus:outline-none"
              >
                <option value="new">Newest</option>
                <option value="price_asc">Price low to high</option>
                <option value="price_desc">Price high to low</option>
              </select>
            </div>

            <div className="flex flex-wrap items-end gap-2">
              {isAuthenticated && (
                <button
                  type="button"
                  onClick={handleSaveSearch}
                  className="min-h-[44px] flex-1 rounded-xl border border-emerald-300 bg-emerald-50 px-3 py-2 text-sm font-semibold text-emerald-900 transition hover:bg-emerald-100"
                >
                  Save this search
                </button>
              )}
              {hasFilters && (
                <button
                  type="button"
                  onClick={handleClearFilters}
                  className="min-h-[44px] flex-1 rounded-xl border border-stone-300 bg-stone-50 px-3 py-2 text-sm font-medium text-stone-700 transition hover:bg-stone-100"
                >
                  Clear filters
                </button>
              )}
            </div>
          </div>
        </div>
      </section>

      {/* Saved searches chips (logged-in users only) */}
      {isAuthenticated && savedSearches.length > 0 && (
        <section aria-label="Saved searches" className="space-y-2">
          <p className="text-xs font-semibold uppercase tracking-wide text-stone-500">
            Saved searches
          </p>
          <div className="flex flex-wrap gap-2">
            {savedSearches.map((saved) => {
              const matchedNew = savedNewCounts[saved.id] ?? 0;
              return (
                <div
                  key={saved.id}
                  className="inline-flex items-center overflow-hidden rounded-full border border-emerald-200 bg-emerald-50 text-xs font-semibold text-emerald-900"
                >
                  <button
                    type="button"
                    onClick={() => handleApplySavedSearch(saved)}
                    className="inline-flex min-h-[36px] items-center gap-1.5 px-3 py-1 transition hover:bg-emerald-100"
                  >
                    <span>{saved.label}</span>
                    {matchedNew > 0 && (
                      <span className="rounded-full bg-emerald-700 px-1.5 py-0.5 text-[11px] font-bold text-white">
                        {matchedNew} new
                      </span>
                    )}
                  </button>
                  <button
                    type="button"
                    onClick={() => handleRemoveSavedSearch(saved.id)}
                    aria-label={`Remove saved search ${saved.label}`}
                    className="inline-flex min-h-[36px] items-center border-l border-emerald-200 px-2 text-emerald-800 hover:bg-emerald-100 hover:text-red-700"
                  >
                    ×
                  </button>
                </div>
              );
            })}
          </div>
        </section>
      )}

      {/* Quick category chips */}
      <div
        aria-label="Quick category filters"
        className="flex gap-2 overflow-x-auto pb-1 sm:flex-wrap sm:overflow-visible sm:pb-0"
      >
        <button
          type="button"
          onClick={() => updateFilterParams({ category: '' })}
          aria-pressed={urlCategory === ''}
          className={`min-h-[38px] shrink-0 rounded-full border px-3.5 py-1.5 text-xs font-semibold transition ${
            urlCategory === ''
              ? 'border-emerald-700 bg-emerald-700 text-white shadow-xs'
              : 'border-stone-300 bg-white text-stone-700 hover:border-emerald-500 hover:bg-emerald-50'
          }`}
        >
          All
        </button>
        {CATEGORIES.map((cat) => {
          const active = urlCategory.toLowerCase() === cat;
          return (
            <button
              key={cat}
              type="button"
              onClick={() => updateFilterParams({ category: active ? '' : cat })}
              aria-pressed={active}
              className={`min-h-[38px] shrink-0 rounded-full border px-3.5 py-1.5 text-xs font-semibold capitalize transition ${
                active
                  ? 'border-emerald-700 bg-emerald-700 text-white shadow-xs'
                  : 'border-stone-300 bg-white text-stone-700 hover:border-emerald-500 hover:bg-emerald-50'
              }`}
            >
              {cat}
            </button>
          );
        })}
      </div>

      {/* Live polling banner */}
      {newCount > 0 && (
        <button
          type="button"
          onClick={() => {
            setIsLoading(true);
            setRefreshTick((t) => t + 1);
          }}
          className="flex w-full items-center justify-center gap-2 rounded-xl border border-emerald-300 bg-emerald-50 px-4 py-2.5 text-sm font-semibold text-emerald-900 shadow-xs transition hover:bg-emerald-100"
        >
          <span>
            {newCount} new {newCount === 1 ? 'item' : 'items'}, tap to refresh
          </span>
        </button>
      )}

      {/* Result count line */}
      {!isLoading && !errorInfo && (
        <div className="flex flex-wrap items-center justify-between gap-2 text-sm text-stone-700">
          <p className="font-semibold">{resultSummary}</p>
          {hasFilters && (
            <button
              type="button"
              onClick={handleClearFilters}
              className="text-xs font-semibold text-emerald-800 underline hover:text-emerald-950"
            >
              Clear filters
            </button>
          )}
        </div>
      )}

      {/* Error state */}
      {errorInfo && (
        <ErrorState
          title={errorInfo.title}
          message={errorInfo.message}
          kind={errorInfo.kind}
          onRetry={() => {
            setIsLoading(true);
            setErrorInfo(null);
            setRefreshTick((t) => t + 1);
          }}
        />
      )}

      {/* Loading skeletons */}
      {isLoading ? (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3" aria-label="Loading marketplace items">
          {[1, 2, 3, 4, 5, 6].map((n) => (
            <div
              key={n}
              className="overflow-hidden rounded-2xl border border-stone-200 bg-white p-4 shadow-sm"
            >
              <div className="h-36 w-full animate-pulse rounded-xl bg-stone-200" />
              <div className="mt-3 h-4 w-3/4 animate-pulse rounded bg-stone-200" />
              <div className="mt-2 h-4 w-1/2 animate-pulse rounded bg-stone-200" />
              <div className="mt-4 h-3 w-full animate-pulse rounded bg-stone-100" />
            </div>
          ))}
        </div>
      ) : items.length === 0 && !errorInfo ? (
        <div className="rounded-2xl border border-stone-200 bg-white p-8 text-center shadow-sm">
          <p className="text-base font-bold text-stone-800">No items match your search</p>
          <p className="mt-1 text-sm text-stone-600">
            Try clearing some filters or checking back soon for new listings.
          </p>
          {hasFilters && (
            <button
              type="button"
              onClick={handleClearFilters}
              className="mt-4 inline-flex min-h-[40px] items-center justify-center rounded-xl bg-emerald-700 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-800"
            >
              Clear filters
            </button>
          )}
        </div>
      ) : (
        <>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            {items.map((item) => (
              <MarketCard key={item.id} item={item} />
            ))}
          </div>

          {items.length < total && (
            <div className="flex justify-center pt-2">
              <button
                type="button"
                onClick={() => void loadMore()}
                disabled={isLoadingMore}
                className="inline-flex min-h-[44px] items-center justify-center rounded-xl border border-stone-300 bg-white px-6 py-2.5 text-sm font-semibold text-stone-800 shadow-xs transition hover:border-emerald-600 hover:bg-emerald-50 disabled:opacity-60"
              >
                {isLoadingMore ? 'Loading...' : 'Load more'}
              </button>
            </div>
          )}
        </>
      )}
    </div>
  );
}
