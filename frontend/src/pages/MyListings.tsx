import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  acceptOffer,
  completeListing,
  listingOffers,
  myListings,
  myOffers,
  rejectOffer,
} from '../api';
import type { FriendlyErrorInfo } from '../api';
import { ErrorState } from '../components/ErrorState';
import { useToast } from '../context/ToastContext';
import type { Listing, ListingPath, ListingStatus, Offer, OfferStatus } from '../types';
import { useApiErrorHandler } from '../utils/useApiErrorHandler';

const PATH_BADGE_CLASSES: Record<ListingPath, string> = {
  donate: 'border-teal-200 bg-teal-50 text-teal-900',
  sell: 'border-amber-200 bg-amber-50 text-amber-900',
  recycle: 'border-sky-200 bg-sky-50 text-sky-900',
};

const LISTING_STATUS_CLASSES: Record<ListingStatus, string> = {
  open: 'border-emerald-200 bg-emerald-50 text-emerald-900',
  claimed: 'border-amber-300 bg-amber-100 text-amber-950',
  completed: 'border-stone-300 bg-stone-200 text-stone-800',
  cancelled: 'border-red-200 bg-red-50 text-red-900',
};

const OFFER_STATUS_CLASSES: Record<OfferStatus, string> = {
  pending: 'border-amber-200 bg-amber-50 text-amber-900',
  accepted: 'border-emerald-300 bg-emerald-100 text-emerald-950',
  rejected: 'border-stone-200 bg-stone-100 text-stone-600',
};

/** Citizen's published listings page with expandable partner offers, accept/reject, and completion. */
export function MyListings() {
  const { showToast } = useToast();
  const handleApiError = useApiErrorHandler();

  const [activeTab, setActiveTab] = useState<'listings' | 'requests'>('listings');
  const [listings, setListings] = useState<Listing[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [errorInfo, setErrorInfo] = useState<FriendlyErrorInfo | null>(null);

  const [myRequests, setMyRequests] = useState<Offer[]>([]);
  const [isLoadingRequests, setIsLoadingRequests] = useState(false);
  const [requestsLoaded, setRequestsLoaded] = useState(false);
  const [requestsError, setRequestsError] = useState<FriendlyErrorInfo | null>(null);

  const [expandedListingId, setExpandedListingId] = useState<string | null>(null);
  const [offersByListing, setOffersByListing] = useState<Record<string, Offer[]>>({});
  const [loadingOffersId, setLoadingOffersId] = useState<string | null>(null);
  const [busyOfferId, setBusyOfferId] = useState<string | null>(null);
  const [completingId, setCompletingId] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    myListings()
      .then((rows) => {
        if (active) {
          setListings(rows);
          setErrorInfo(null);
        }
      })
      .catch((err) => {
        if (active) {
          setErrorInfo(handleApiError(err, 'Could not load your listings.'));
        }
      })
      .finally(() => {
        if (active) setIsLoading(false);
      });
    return () => {
      active = false;
    };
  }, [handleApiError]);

  useEffect(() => {
    if (activeTab !== 'requests' || requestsLoaded) {
      return;
    }
    let active = true;
    myOffers()
      .then((rows) => {
        if (active) {
          setMyRequests(rows);
          setRequestsError(null);
          setRequestsLoaded(true);
        }
      })
      .catch((err) => {
        if (active) {
          setRequestsError(handleApiError(err, 'Could not load your buy requests.'));
        }
      })
      .finally(() => {
        if (active) setIsLoadingRequests(false);
      });
    return () => {
      active = false;
    };
  }, [activeTab, requestsLoaded, handleApiError]);

  async function fetchOffersForListing(listingId: string) {
    setLoadingOffersId(listingId);
    try {
      const offers = await listingOffers(listingId);
      setOffersByListing((prev) => ({ ...prev, [listingId]: offers }));
    } catch (err) {
      handleApiError(err, 'Could not load offers for this listing.');
    } finally {
      setLoadingOffersId(null);
    }
  }

  function handleToggleListing(listingId: string) {
    if (expandedListingId === listingId) {
      setExpandedListingId(null);
      return;
    }
    setExpandedListingId(listingId);
    void fetchOffersForListing(listingId);
  }

  async function handleAccept(listingId: string, offerId: string) {
    setBusyOfferId(offerId);
    try {
      const updated = await acceptOffer(offerId);
      setListings((prev) =>
        prev.map((item) =>
          item.id === listingId ? { ...item, status: 'claimed', claimed_offer_id: offerId } : item,
        ),
      );
      setOffersByListing((prev) => {
        const current = prev[listingId] ?? [];
        return {
          ...prev,
          [listingId]: current.map((o) =>
            o.id === offerId ? { ...o, ...updated, status: 'accepted' } : { ...o, status: 'rejected' },
          ),
        };
      });
      // Re-fetch offers so contact_note from backend is guaranteed fresh
      const refreshed = await listingOffers(listingId);
      setOffersByListing((prev) => ({ ...prev, [listingId]: refreshed }));
      showToast('Offer accepted! Partner contact note is now visible.', 'info', 'Offer accepted');
    } catch (err) {
      handleApiError(err, 'Could not accept offer.');
    } finally {
      setBusyOfferId(null);
    }
  }

  async function handleReject(listingId: string, offerId: string) {
    setBusyOfferId(offerId);
    try {
      const updated = await rejectOffer(offerId);
      setOffersByListing((prev) => {
        const current = prev[listingId] ?? [];
        return {
          ...prev,
          [listingId]: current.map((o) =>
            o.id === offerId ? { ...o, ...updated, status: 'rejected' } : o,
          ),
        };
      });
      showToast('Offer rejected.', 'info', 'Updated');
    } catch (err) {
      handleApiError(err, 'Could not reject offer.');
    } finally {
      setBusyOfferId(null);
    }
  }

  async function handleMarkCompleted(listingId: string) {
    setCompletingId(listingId);
    try {
      const updated = await completeListing(listingId);
      setListings((prev) =>
        prev.map((item) => (item.id === listingId ? { ...item, ...updated, status: 'completed' } : item)),
      );
      showToast('Listing marked completed and added to your impact!', 'info', 'Completed');
    } catch (err) {
      handleApiError(err, 'Could not mark listing as completed.');
    } finally {
      setCompletingId(null);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <h1 className="text-2xl font-bold tracking-tight text-stone-900 sm:text-3xl">
            My listings
          </h1>
          <p className="text-sm text-stone-600 sm:text-base">
            Review partner offers and buyer requests, or track buy requests you sent.
          </p>
        </div>

        <Link
          to="/"
          className="inline-flex min-h-[44px] items-center rounded-xl border border-stone-300 bg-white px-4 py-2 text-sm font-semibold text-stone-700 transition hover:bg-stone-50"
        >
          + Inspect new item
        </Link>
      </div>

      {/* Tabs: My listings / My requests */}
      <div className="flex gap-2 border-b border-stone-200 pb-2" role="tablist">
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'listings'}
          onClick={() => setActiveTab('listings')}
          className={`min-h-[40px] rounded-xl px-4 py-2 text-sm font-semibold transition ${
            activeTab === 'listings'
              ? 'bg-emerald-700 text-white shadow-xs'
              : 'text-stone-700 hover:bg-stone-100'
          }`}
        >
          My listings
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'requests'}
          onClick={() => {
            if (!requestsLoaded) {
              setIsLoadingRequests(true);
            }
            setActiveTab('requests');
          }}
          className={`min-h-[40px] rounded-xl px-4 py-2 text-sm font-semibold transition ${
            activeTab === 'requests'
              ? 'bg-emerald-700 text-white shadow-xs'
              : 'text-stone-700 hover:bg-stone-100'
          }`}
        >
          My requests
        </button>
      </div>

      {activeTab === 'requests' ? (
        <div className="space-y-4">
          {requestsError && (
            <ErrorState
              title={requestsError.title}
              message={requestsError.message}
              kind={requestsError.kind}
            />
          )}

          {isLoadingRequests ? (
            <div className="space-y-3" aria-label="Loading your requests">
              {[1, 2].map((n) => (
                <div
                  key={n}
                  className="h-24 animate-pulse rounded-2xl border border-stone-200 bg-white p-5"
                />
              ))}
            </div>
          ) : myRequests.length === 0 ? (
            <section className="rounded-2xl border border-stone-200 bg-white p-6 text-center shadow-sm sm:p-8">
              <p className="text-base font-bold text-stone-900">No buy requests sent yet</p>
              <p className="mt-1 text-sm text-stone-600">
                Browse the Marketplace to find second-hand items from neighbours.
              </p>
              <div className="mt-5">
                <Link
                  to="/market"
                  className="inline-flex min-h-[44px] items-center rounded-xl bg-emerald-700 px-5 py-2.5 text-sm font-semibold text-white hover:bg-emerald-800"
                >
                  Browse Marketplace
                </Link>
              </div>
            </section>
          ) : (
            <ul className="space-y-3">
              {myRequests.map((req) => (
                <li
                  key={req.id}
                  className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm"
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <Link
                        to={`/market/${req.listing_id}`}
                        className="text-base font-bold text-stone-900 hover:text-emerald-700 hover:underline"
                      >
                        {req.listing_title || 'Marketplace listing'}
                      </Link>
                      {req.listing_city && (
                        <p className="text-xs text-stone-500">{req.listing_city}</p>
                      )}
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      {typeof req.offer_price_inr === 'number' && (
                        <span className="rounded-lg border border-amber-200 bg-amber-50 px-2.5 py-0.5 text-xs font-bold text-amber-900">
                          Offered: Rs. {Math.round(req.offer_price_inr)}
                        </span>
                      )}
                      <span
                        className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold capitalize ${
                          OFFER_STATUS_CLASSES[req.status]
                        }`}
                      >
                        {req.status}
                      </span>
                    </div>
                  </div>

                  <p className="mt-2 text-sm text-stone-700">{req.message}</p>

                  {req.status === 'accepted' && req.contact_note && (
                    <div className="mt-3 rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-sm text-emerald-950">
                      <span className="font-bold">Contact note: </span>
                      <span>{req.contact_note}</span>
                    </div>
                  )}
                </li>
              ))}
            </ul>
          )}
        </div>
      ) : (
        <>
          {errorInfo && (
            <ErrorState title={errorInfo.title} message={errorInfo.message} kind={errorInfo.kind} />
          )}

      {isLoading ? (
        <div className="space-y-3" aria-label="Loading your listings">
          {[1, 2].map((n) => (
            <div key={n} className="h-28 animate-pulse rounded-2xl border border-stone-200 bg-white p-5" />
          ))}
        </div>
      ) : listings.length === 0 ? (
        <section className="rounded-2xl border border-stone-200 bg-white p-6 text-center shadow-sm sm:p-8">
          <p className="text-base font-bold text-stone-900">No listings published yet</p>
          <p className="mt-1 text-sm text-stone-600">
            Inspect an item first to get Donate, Sell, or Recycle recommendations and publish a
            listing for verified local partners.
          </p>
          <div className="mt-5">
            <Link
              to="/"
              className="inline-flex min-h-[44px] items-center rounded-xl bg-emerald-700 px-5 py-2.5 text-sm font-semibold text-white hover:bg-emerald-800"
            >
              Inspect an Item
            </Link>
          </div>
        </section>
      ) : (
        <ul className="space-y-4">
          {listings.map((item) => {
            const isOpen = expandedListingId === item.id;
            const offers = offersByListing[item.id] ?? [];
            const isLoadingOffers = loadingOffersId === item.id;
            const offerCount = offersByListing[item.id] ? offers.length : item.offers_count ?? 0;

            return (
              <li
                key={item.id}
                className="overflow-hidden rounded-2xl border border-stone-200 bg-white shadow-sm"
              >
                <div className="p-5">
                  <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-start">
                    <div className="space-y-1.5">
                      <div className="flex flex-wrap items-center gap-2">
                        <span
                          className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-bold uppercase tracking-wide ${
                            PATH_BADGE_CLASSES[item.path]
                          }`}
                        >
                          {item.path}
                        </span>
                        <span
                          className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold capitalize ${
                            LISTING_STATUS_CLASSES[item.status]
                          }`}
                        >
                          {item.status}
                        </span>
                        <span className="inline-flex items-center rounded-full border border-stone-200 bg-stone-50 px-2.5 py-0.5 text-xs font-semibold text-stone-700">
                          {offerCount} {offerCount === 1 ? 'offer' : 'offers'}
                        </span>
                      </div>

                      <h2 className="text-lg font-bold text-stone-900">{item.title}</h2>
                      <p className="text-sm text-stone-600">{item.description}</p>
                      <p className="text-xs capitalize text-stone-500">
                        {item.city} · Condition: {item.condition_label}
                        {typeof item.price_expected_inr === 'number'
                          ? ` · Expected: Rs. ${Math.round(item.price_expected_inr)}`
                          : ''}
                      </p>
                    </div>

                    <div className="flex shrink-0 flex-wrap items-center gap-2">
                      {item.status === 'claimed' && (
                        <button
                          type="button"
                          onClick={() => void handleMarkCompleted(item.id)}
                          disabled={completingId === item.id}
                          className="inline-flex min-h-[44px] items-center rounded-xl bg-emerald-700 px-4 py-2 text-sm font-semibold text-white shadow-xs transition hover:bg-emerald-800 disabled:opacity-60"
                        >
                          {completingId === item.id ? 'Completing…' : 'Mark completed'}
                        </button>
                      )}

                      <button
                        type="button"
                        onClick={() => handleToggleListing(item.id)}
                        aria-expanded={isOpen}
                        className="inline-flex min-h-[44px] items-center rounded-xl border border-stone-300 bg-white px-4 py-2 text-sm font-semibold text-stone-800 transition hover:border-emerald-600 hover:bg-emerald-50"
                      >
                        {isOpen ? 'Hide offers' : 'View offers'}
                      </button>
                    </div>
                  </div>
                </div>

                {isOpen && (
                  <div className="border-t border-stone-200 bg-stone-50/70 p-5">
                    <h3 className="text-sm font-bold text-stone-900">
                      {item.path === 'sell' ? 'Offers & buy requests' : 'Partner offers'}
                    </h3>

                    {isLoadingOffers ? (
                      <div className="mt-3 h-16 animate-pulse rounded-xl bg-stone-200/80" />
                    ) : offers.length === 0 ? (
                      <p className="mt-2 rounded-xl border border-stone-200 bg-white p-4 text-sm text-stone-600">
                        {item.path === 'sell'
                          ? `No offers or buy requests yet. Neighbours and verified buyers in ${item.city} can send requests here.`
                          : `No partner offers yet. Verified partners in ${item.city} will see this listing and can send an offer here.`}
                      </p>
                    ) : (
                      <ul className="mt-3 space-y-3">
                        {offers.map((offer) => {
                          const isBusy = busyOfferId === offer.id;
                          const isCitizenBuyer = Boolean(offer.buyer_first_name) || !offer.partner_id;
                          const senderDisplay = isCitizenBuyer
                            ? offer.buyer_first_name || 'Citizen buyer'
                            : offer.org_name || offer.partner_name || 'Partner organisation';

                          return (
                            <li
                              key={offer.id}
                              className="rounded-xl border border-stone-200 bg-white p-4 shadow-2xs"
                            >
                              <div className="flex flex-wrap items-start justify-between gap-2">
                                <div>
                                  <p className="text-sm font-bold text-stone-900">{senderDisplay}</p>
                                  {isCitizenBuyer ? (
                                    <p className="text-xs uppercase tracking-wide text-stone-500">
                                      Marketplace buyer
                                    </p>
                                  ) : (
                                    offer.org_type && (
                                      <p className="text-xs uppercase tracking-wide text-stone-500">
                                        {offer.org_type}
                                      </p>
                                    )
                                  )}
                                </div>

                                <div className="flex flex-wrap items-center gap-2">
                                  {typeof offer.offer_price_inr === 'number' && (
                                    <span className="rounded-lg border border-amber-200 bg-amber-50 px-2.5 py-0.5 text-xs font-bold text-amber-900">
                                      Rs. {Math.round(offer.offer_price_inr)}
                                    </span>
                                  )}
                                  <span
                                    className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold capitalize ${
                                      OFFER_STATUS_CLASSES[offer.status]
                                    }`}
                                  >
                                    {offer.status}
                                  </span>
                                </div>
                              </div>

                              <p className="mt-2 text-sm text-stone-700">{offer.message}</p>

                              {offer.status === 'accepted' && offer.contact_note && (
                                <div className="mt-3 rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-sm text-emerald-950">
                                  <span className="font-bold">
                                    {isCitizenBuyer ? 'Buyer contact note: ' : 'Partner contact note: '}
                                  </span>
                                  <span>{offer.contact_note}</span>
                                </div>
                              )}

                              {offer.status === 'pending' && item.status === 'open' && (
                                <div className="mt-3 flex flex-wrap gap-2">
                                  <button
                                    type="button"
                                    disabled={isBusy}
                                    onClick={() => void handleAccept(item.id, offer.id)}
                                    className="inline-flex min-h-[40px] items-center rounded-xl bg-emerald-700 px-4 py-1.5 text-xs font-semibold text-white transition hover:bg-emerald-800 disabled:opacity-60"
                                  >
                                    {isBusy ? 'Processing…' : 'Accept'}
                                  </button>
                                  <button
                                    type="button"
                                    disabled={isBusy}
                                    onClick={() => void handleReject(item.id, offer.id)}
                                    className="inline-flex min-h-[40px] items-center rounded-xl border border-red-200 bg-white px-4 py-1.5 text-xs font-semibold text-red-800 transition hover:bg-red-50 disabled:opacity-60"
                                  >
                                    Reject
                                  </button>
                                </div>
                              )}
                            </li>
                          );
                        })}
                      </ul>
                    )}
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      )}
        </>
      )}
    </div>
  );
}
