import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { myListings, toFriendlyError } from '../api';
import type { FriendlyErrorInfo } from '../api';
import { ErrorState } from '../components/ErrorState';
import type { Listing } from '../types';

/** Citizen's published listings overview page. */
export function MyListings() {
  const [listings, setListings] = useState<Listing[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [errorInfo, setErrorInfo] = useState<FriendlyErrorInfo | null>(null);

  useEffect(() => {
    let active = true;
    myListings()
      .then((rows) => {
        if (active) setListings(rows);
      })
      .catch((err) => {
        if (active) setErrorInfo(toFriendlyError(err, 'Could not load your listings.'));
      })
      .finally(() => {
        if (active) setIsLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="space-y-6">
      <div className="space-y-1">
        <h1 className="text-2xl font-bold tracking-tight text-stone-900 sm:text-3xl">
          My listings
        </h1>
        <p className="text-sm text-stone-600 sm:text-base">
          Track your donated, sold, and recycled item listings and partner offers.
        </p>
      </div>

      {errorInfo && (
        <ErrorState title={errorInfo.title} message={errorInfo.message} kind={errorInfo.kind} />
      )}

      <section className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
        {isLoading ? (
          <div className="space-y-3">
            {[1, 2].map((n) => (
              <div key={n} className="h-20 animate-pulse rounded-xl bg-stone-100" />
            ))}
          </div>
        ) : listings.length === 0 ? (
          <div className="space-y-4">
            <p className="text-sm text-stone-600">
              You haven&apos;t published any listings yet. Inspect an item first to pick a Donate,
              Sell, or Recycle path.
            </p>
            <Link
              to="/"
              className="inline-flex min-h-[44px] items-center rounded-xl bg-emerald-700 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-800"
            >
              Inspect an Item
            </Link>
          </div>
        ) : (
          <ul className="space-y-3">
            {listings.map((item) => (
              <li
                key={item.id}
                className="flex flex-col justify-between gap-2 rounded-xl border border-stone-200 bg-stone-50 p-4 sm:flex-row sm:items-center"
              >
                <div>
                  <p className="font-bold text-stone-900">{item.title}</p>
                  <p className="mt-0.5 text-xs capitalize text-stone-600">
                    {item.path} · {item.city} · Status: {item.status}
                  </p>
                </div>
                <span className="inline-flex self-start rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-900 sm:self-center">
                  {item.offers_count ?? 0} {item.offers_count === 1 ? 'offer' : 'offers'}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
