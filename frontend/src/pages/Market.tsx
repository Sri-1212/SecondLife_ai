import { useCallback, useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { getMarket, getNewCount, toFriendlyError } from '../api';
import type { FriendlyErrorInfo } from '../api';
import { ErrorState } from '../components/ErrorState';
import type { FairPriceLabel, MarketItem, MarketSort } from '../types';

const PAGE_LIMIT = 20;
const POLL_INTERVAL_MS = 15_000;
const SEARCH_DEBOUNCE_MS = 400;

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

function formatTimeAgo(iso: string): string {
  const ts = Date.parse(iso.endsWith('Z') || iso.includes('+') ? iso : `${iso}Z`);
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

/** Public second-hand Marketplace feed with search, filters, fair-price badges, and live polling. */
export function Market() {
  const [searchInput, setSearchInput] = useState('');
  const [debouncedQuery, setDebouncedQuery] = useState('');
  const [category, setCategory] = useState('');
  const [city, setCity] = useState('');
  const [maxPrice, setMaxPrice] = useState('');
  const [condition, setCondition] = useState('');
  const [sort, setSort] = useState<MarketSort>('new');

  const [items, setItems] = useState<MarketItem[]>([]);
  const [total, setTotal] = useState(0);
  const [isLoading, setIsLoading] = useState(true);
  const [isLoadingMore, setIsLoadingMore] = useState(false);
  const [errorInfo, setErrorInfo] = useState<FriendlyErrorInfo | null>(null);
  const [newCount, setNewCount] = useState(0);
  const [refreshTick, setRefreshTick] = useState(0);

  const sinceRef = useRef<string>('');

  // Debounce keyword search input by 400 ms
  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedQuery(searchInput.trim());
    }, SEARCH_DEBOUNCE_MS);
    return () => window.clearTimeout(timer);
  }, [searchInput]);

  const parsedMaxPrice = maxPrice.trim() ? Number(maxPrice) : undefined;
  const validMaxPrice =
    parsedMaxPrice !== undefined && !Number.isNaN(parsedMaxPrice) && parsedMaxPrice >= 0
      ? parsedMaxPrice
      : undefined;

  const loadMore = useCallback(async () => {
    setIsLoadingMore(true);
    try {
      const res = await getMarket({
        query: debouncedQuery || undefined,
        category: category || undefined,
        city: city.trim() || undefined,
        max_price: validMaxPrice,
        condition: condition || undefined,
        sort,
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
  }, [debouncedQuery, category, city, validMaxPrice, condition, sort, items.length]);

  useEffect(() => {
    let active = true;
    getMarket({
      query: debouncedQuery || undefined,
      category: category || undefined,
      city: city.trim() || undefined,
      max_price: validMaxPrice,
      condition: condition || undefined,
      sort,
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
  }, [debouncedQuery, category, city, validMaxPrice, condition, sort, refreshTick]);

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
    setDebouncedQuery('');
    setCategory('');
    setCity('');
    setMaxPrice('');
    setCondition('');
    setSort('new');
  }

  const hasFilters = Boolean(
    searchInput || category || city || maxPrice || condition || sort !== 'new',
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

      {/* Filter and search bar */}
      <section className="rounded-2xl border border-stone-200 bg-white p-4 shadow-sm">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 md:grid-cols-3">
          <div className="sm:col-span-2 md:col-span-3">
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

          <div>
            <label htmlFor="market-category" className="mb-1 block text-xs font-medium text-stone-600">
              Category
            </label>
            <select
              id="market-category"
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="min-h-[42px] w-full rounded-xl border border-stone-300 bg-white px-3 py-2 text-sm text-stone-800 focus:border-emerald-600 focus:outline-none"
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
              value={city}
              onChange={(e) => setCity(e.target.value)}
              placeholder="e.g. Bengaluru"
              className="min-h-[42px] w-full rounded-xl border border-stone-300 bg-white px-3 py-2 text-sm text-stone-800 placeholder:text-stone-400 focus:border-emerald-600 focus:outline-none"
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
              value={maxPrice}
              onChange={(e) => setMaxPrice(e.target.value)}
              placeholder="Any price"
              className="min-h-[42px] w-full rounded-xl border border-stone-300 bg-white px-3 py-2 text-sm text-stone-800 placeholder:text-stone-400 focus:border-emerald-600 focus:outline-none"
            />
          </div>

          <div>
            <label htmlFor="market-condition" className="mb-1 block text-xs font-medium text-stone-600">
              Condition
            </label>
            <select
              id="market-condition"
              value={condition}
              onChange={(e) => setCondition(e.target.value)}
              className="min-h-[42px] w-full rounded-xl border border-stone-300 bg-white px-3 py-2 text-sm text-stone-800 focus:border-emerald-600 focus:outline-none"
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
              value={sort}
              onChange={(e) => setSort(e.target.value as MarketSort)}
              className="min-h-[42px] w-full rounded-xl border border-stone-300 bg-white px-3 py-2 text-sm text-stone-800 focus:border-emerald-600 focus:outline-none"
            >
              <option value="new">Newest</option>
              <option value="price_asc">Price low to high</option>
              <option value="price_desc">Price high to low</option>
            </select>
          </div>

          {hasFilters && (
            <div className="flex items-end">
              <button
                type="button"
                onClick={handleClearFilters}
                className="min-h-[42px] w-full rounded-xl border border-stone-300 bg-stone-50 px-3 py-2 text-sm font-medium text-stone-700 transition hover:bg-stone-100"
              >
                Clear filters
              </button>
            </div>
          )}
        </div>
      </section>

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
