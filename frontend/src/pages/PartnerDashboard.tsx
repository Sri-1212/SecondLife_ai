import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { createOffer, myOffers, partnerListings } from '../api';
import type { FriendlyErrorInfo } from '../api';
import { ErrorState } from '../components/ErrorState';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import type { Listing, ListingPath, Offer, OfferStatus } from '../types';
import { useApiErrorHandler } from '../utils/useApiErrorHandler';

const ORG_TYPE_LABELS: Record<string, string> = {
  ngo: 'NGO / Donation Partner',
  recycler: 'Recycler',
  buyer: 'Buyer / Refurbisher',
};

const PATH_BADGE_CLASSES: Record<ListingPath, string> = {
  donate: 'border-teal-200 bg-teal-50 text-teal-900',
  sell: 'border-amber-200 bg-amber-50 text-amber-900',
  recycle: 'border-sky-200 bg-sky-50 text-sky-900',
};

const OFFER_STATUS_CLASSES: Record<OfferStatus, string> = {
  pending: 'border-amber-200 bg-amber-50 text-amber-900',
  accepted: 'border-emerald-300 bg-emerald-100 text-emerald-950',
  rejected: 'border-stone-200 bg-stone-100 text-stone-600',
};

type PartnerTab = 'open' | 'offers';

interface OfferFormState {
  message: string;
  offerPrice: string;
  contactNote: string;
}

const EMPTY_FORM: OfferFormState = {
  message: '',
  offerPrice: '',
  contactNote: '',
};

/** Partner dashboard with Open listings, inline offer submission, and My offers tabs. */
export function PartnerDashboard() {
  const { user, verified } = useAuth();
  const { showToast } = useToast();
  const handleApiError = useApiErrorHandler();

  const [activeTab, setActiveTab] = useState<PartnerTab>('open');
  const [listings, setListings] = useState<Listing[]>([]);
  const [offers, setOffers] = useState<Offer[]>([]);
  const [isLoading, setIsLoading] = useState(() => Boolean(verified));
  const [errorInfo, setErrorInfo] = useState<FriendlyErrorInfo | null>(null);

  const [activeOfferListingId, setActiveOfferListingId] = useState<string | null>(null);
  const [formState, setFormState] = useState<OfferFormState>(EMPTY_FORM);
  const [formValidationError, setFormValidationError] = useState<string | null>(null);
  const [isSubmittingOffer, setIsSubmittingOffer] = useState(false);

  useEffect(() => {
    if (!verified) {
      return;
    }
    let active = true;
    Promise.all([partnerListings(), myOffers()])
      .then(([openRows, offerRows]) => {
        if (!active) return;
        setListings(openRows);
        setOffers(offerRows);
        setErrorInfo(null);
      })
      .catch((err) => {
        if (!active) return;
        setErrorInfo(handleApiError(err, 'Could not load partner listings.'));
      })
      .finally(() => {
        if (active) setIsLoading(false);
      });

    return () => {
      active = false;
    };
  }, [verified, handleApiError]);

  function openOfferForm(listing: Listing) {
    if (activeOfferListingId === listing.id) {
      setActiveOfferListingId(null);
      setFormValidationError(null);
      return;
    }
    setActiveOfferListingId(listing.id);
    setFormState({
      message: '',
      offerPrice:
        typeof listing.price_expected_inr === 'number'
          ? String(Math.round(listing.price_expected_inr))
          : '',
      contactNote: '',
    });
    setFormValidationError(null);
  }

  async function handleSubmitOffer(event: FormEvent, listingId: string) {
    event.preventDefault();
    setFormValidationError(null);

    const cleanMessage = formState.message.trim();
    const cleanContact = formState.contactNote.trim();

    if (!cleanMessage) {
      setFormValidationError('Please enter a message for the citizen.');
      return;
    }
    if (cleanMessage.length > 500) {
      setFormValidationError('Message must be 500 characters or less.');
      return;
    }
    if (!cleanContact) {
      setFormValidationError(
        'Please enter a contact note (shared only if the citizen accepts your offer).',
      );
      return;
    }
    if (cleanContact.length > 200) {
      setFormValidationError('Contact note must be 200 characters or less.');
      return;
    }

    let parsedPrice: number | null = null;
    if (formState.offerPrice.trim()) {
      const num = Number(formState.offerPrice);
      if (!Number.isFinite(num) || num < 0) {
        setFormValidationError('Offer price must be a non-negative number.');
        return;
      }
      parsedPrice = Math.round(num);
    }

    setIsSubmittingOffer(true);
    try {
      const created = await createOffer(listingId, {
        message: cleanMessage,
        offer_price_inr: parsedPrice,
        contact_note: cleanContact,
      });
      setOffers((prev) => [created, ...prev]);
      setActiveOfferListingId(null);
      setFormState(EMPTY_FORM);
      showToast('Your offer has been sent to the citizen.', 'info', 'Offer sent');
    } catch (err) {
      handleApiError(err, 'Could not send offer.');
    } finally {
      setIsSubmittingOffer(false);
    }
  }

  const offeredListingIds = new Set(
    offers.filter((o) => o.status === 'pending' || o.status === 'accepted').map((o) => o.listing_id),
  );

  return (
    <div className="space-y-6">
      <div className="space-y-1">
        <h1 className="text-2xl font-bold tracking-tight text-stone-900 sm:text-3xl">
          Partner Dashboard
        </h1>
        <p className="text-sm text-stone-600 sm:text-base">
          View open citizen listings in your city and manage your pickup offers.
        </p>
      </div>

      {user && (
        <section className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wide text-emerald-700">
                Organisation
              </p>
              <h2 className="mt-0.5 text-lg font-bold text-stone-900">
                {user.org_name || user.name}
              </h2>
              <p className="text-sm text-stone-600">
                {(user.org_type && ORG_TYPE_LABELS[user.org_type]) || 'Partner'} · {user.city}
              </p>
            </div>
            <span
              className={`inline-flex items-center rounded-full px-3 py-1 text-xs font-bold uppercase tracking-wide ${
                verified
                  ? 'bg-emerald-100 text-emerald-900'
                  : 'bg-amber-100 text-amber-900'
              }`}
            >
              {verified ? 'Verified' : 'Pending verification'}
            </span>
          </div>
        </section>
      )}

      {!verified ? (
        <section className="rounded-2xl border border-amber-300 bg-amber-50/70 p-6 text-sm text-amber-950 shadow-sm">
          <p className="font-bold">Waiting for verification</p>
          <p className="mt-1">
            Your organisation is waiting for verification by the SecondLife team. No open listings
            are visible until verification is complete.
          </p>
        </section>
      ) : (
        <>
          {/* Tabs */}
          <div
            role="tablist"
            aria-label="Partner dashboard sections"
            className="flex gap-2 rounded-2xl border border-stone-200 bg-white p-1.5 shadow-sm"
          >
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'open'}
              onClick={() => setActiveTab('open')}
              className={`min-h-[44px] flex-1 rounded-xl px-4 py-2 text-sm font-semibold ${
                activeTab === 'open'
                  ? 'bg-emerald-700 text-white shadow-xs'
                  : 'text-stone-700 hover:bg-stone-100'
              }`}
            >
              Open listings ({listings.length})
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'offers'}
              onClick={() => setActiveTab('offers')}
              className={`min-h-[44px] flex-1 rounded-xl px-4 py-2 text-sm font-semibold ${
                activeTab === 'offers'
                  ? 'bg-emerald-700 text-white shadow-xs'
                  : 'text-stone-700 hover:bg-stone-100'
              }`}
            >
              My offers ({offers.length})
            </button>
          </div>

          {errorInfo && (
            <ErrorState
              title={errorInfo.title}
              message={errorInfo.message}
              kind={errorInfo.kind}
            />
          )}

          {isLoading ? (
            <div className="space-y-3" aria-label="Loading partner dashboard">
              {[1, 2].map((n) => (
                <div
                  key={n}
                  className="h-32 animate-pulse rounded-2xl border border-stone-200 bg-white p-5"
                />
              ))}
            </div>
          ) : activeTab === 'open' ? (
            listings.length === 0 ? (
              <section className="rounded-2xl border border-stone-200 bg-white p-6 text-center shadow-sm">
                <p className="text-base font-bold text-stone-900">No open listings right now</p>
                <p className="mt-1 text-sm text-stone-600">
                  There are currently no open items matching your organisation type in{' '}
                  <strong>{user?.city}</strong>. Check back soon!
                </p>
              </section>
            ) : (
              <ul className="space-y-4">
                {listings.map((listing) => {
                  const isFormOpen = activeOfferListingId === listing.id;
                  const alreadyOffered = offeredListingIds.has(listing.id);

                  return (
                    <li
                      key={listing.id}
                      className="overflow-hidden rounded-2xl border border-stone-200 bg-white shadow-sm"
                    >
                      <div className="p-5">
                        <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-start">
                          <div className="space-y-1.5">
                            <div className="flex flex-wrap items-center gap-2">
                              <span
                                className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-bold uppercase tracking-wide ${
                                  PATH_BADGE_CLASSES[listing.path]
                                }`}
                              >
                                {listing.path}
                              </span>
                              <span className="inline-flex items-center rounded-full border border-stone-200 bg-stone-100 px-2.5 py-0.5 text-xs font-medium capitalize text-stone-700">
                                {listing.category.replace(/_/g, ' ')}
                              </span>
                              <span className="inline-flex items-center rounded-full border border-stone-200 bg-stone-50 px-2.5 py-0.5 text-xs font-medium capitalize text-stone-700">
                                Condition: {listing.condition_label}
                              </span>
                              {alreadyOffered && (
                                <span className="inline-flex items-center rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 text-xs font-semibold text-emerald-900">
                                  Offer sent
                                </span>
                              )}
                            </div>

                            <h3 className="text-lg font-bold text-stone-900">{listing.title}</h3>
                            <p className="text-sm text-stone-600">{listing.description}</p>
                            <p className="text-xs text-stone-500">
                              City: <strong className="text-stone-700">{listing.city}</strong>
                              {typeof listing.price_expected_inr === 'number' && (
                                <>
                                  {' '}
                                  · Expected price:{' '}
                                  <strong className="text-stone-800">
                                    Rs. {Math.round(listing.price_expected_inr)}
                                  </strong>
                                </>
                              )}
                            </p>
                          </div>

                          <button
                            type="button"
                            onClick={() => openOfferForm(listing)}
                            aria-expanded={isFormOpen}
                            className={`inline-flex min-h-[44px] shrink-0 items-center justify-center rounded-xl px-4 py-2 text-sm font-semibold transition ${
                              isFormOpen
                                ? 'border border-stone-300 bg-stone-100 text-stone-800'
                                : 'bg-emerald-700 text-white shadow-xs hover:bg-emerald-800'
                            }`}
                          >
                            {isFormOpen ? 'Cancel' : 'Send offer'}
                          </button>
                        </div>
                      </div>

                      {isFormOpen && (
                        <form
                          onSubmit={(e) => void handleSubmitOffer(e, listing.id)}
                          noValidate
                          className="space-y-4 border-t border-stone-200 bg-stone-50/80 p-5"
                        >
                          <div>
                            <label
                              htmlFor={`offer-msg-${listing.id}`}
                              className="block text-sm font-semibold text-stone-800"
                            >
                              Message
                            </label>
                            <textarea
                              id={`offer-msg-${listing.id}`}
                              rows={2}
                              maxLength={500}
                              value={formState.message}
                              onChange={(e) =>
                                setFormState((prev) => ({ ...prev, message: e.target.value }))
                              }
                              placeholder="Introduce your organisation and proposed pickup window"
                              className="mt-1 w-full rounded-xl border border-stone-300 bg-white px-3.5 py-2 text-sm text-stone-900 focus:border-emerald-600 focus:outline-none focus:ring-2 focus:ring-emerald-200"
                            />
                          </div>

                          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                            <div>
                              <label
                                htmlFor={`offer-price-${listing.id}`}
                                className="block text-sm font-semibold text-stone-800"
                              >
                                Offer price (Rs.) — optional
                              </label>
                              <input
                                id={`offer-price-${listing.id}`}
                                type="number"
                                min={0}
                                step={5}
                                value={formState.offerPrice}
                                onChange={(e) =>
                                  setFormState((prev) => ({ ...prev, offerPrice: e.target.value }))
                                }
                                placeholder="Leave blank for free pickup"
                                className="mt-1 min-h-[44px] w-full rounded-xl border border-stone-300 bg-white px-3.5 py-2 text-sm text-stone-900 focus:border-emerald-600 focus:outline-none focus:ring-2 focus:ring-emerald-200"
                              />
                            </div>

                            <div>
                              <label
                                htmlFor={`offer-contact-${listing.id}`}
                                className="block text-sm font-semibold text-stone-800"
                              >
                                Contact note
                              </label>
                              <input
                                id={`offer-contact-${listing.id}`}
                                type="text"
                                maxLength={200}
                                value={formState.contactNote}
                                onChange={(e) =>
                                  setFormState((prev) => ({ ...prev, contactNote: e.target.value }))
                                }
                                placeholder="e.g. Pickup desk +91-00000-00000"
                                className="mt-1 min-h-[44px] w-full rounded-xl border border-stone-300 bg-white px-3.5 py-2 text-sm text-stone-900 focus:border-emerald-600 focus:outline-none focus:ring-2 focus:ring-emerald-200"
                              />
                              <p className="mt-1 text-[11px] text-stone-500">
                                Hidden from the citizen until they accept your offer.
                              </p>
                            </div>
                          </div>

                          {formValidationError && (
                            <div
                              role="alert"
                              className="rounded-xl border border-red-200 bg-red-50 px-3.5 py-2 text-sm font-medium text-red-900"
                            >
                              {formValidationError}
                            </div>
                          )}

                          <div className="flex justify-end">
                            <button
                              type="submit"
                              disabled={isSubmittingOffer}
                              className="inline-flex min-h-[44px] items-center rounded-xl bg-emerald-700 px-5 py-2 text-sm font-semibold text-white shadow-xs transition hover:bg-emerald-800 disabled:opacity-60"
                            >
                              {isSubmittingOffer ? 'Sending…' : 'Submit offer'}
                            </button>
                          </div>
                        </form>
                      )}
                    </li>
                  );
                })}
              </ul>
            )
          ) : offers.length === 0 ? (
            <section className="rounded-2xl border border-stone-200 bg-white p-6 text-center shadow-sm">
              <p className="text-base font-bold text-stone-900">No offers sent yet</p>
              <p className="mt-1 text-sm text-stone-600">
                Switch to &ldquo;Open listings&rdquo; to send an offer on an item in{' '}
                <strong>{user?.city}</strong>.
              </p>
            </section>
          ) : (
            <ul className="space-y-3">
              {offers.map((offer) => (
                <li
                  key={offer.id}
                  className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm"
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        {offer.listing_path && (
                          <span
                            className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-bold uppercase tracking-wide ${
                              PATH_BADGE_CLASSES[offer.listing_path]
                            }`}
                          >
                            {offer.listing_path}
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
                      <h3 className="mt-1.5 text-base font-bold text-stone-900">
                        {offer.listing_title || `Listing ${offer.listing_id}`}
                      </h3>
                    </div>

                    {typeof offer.offer_price_inr === 'number' && (
                      <span className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-1 text-xs font-bold text-amber-900">
                        Offered: Rs. {Math.round(offer.offer_price_inr)}
                      </span>
                    )}
                  </div>

                  <p className="mt-2 text-sm text-stone-700">{offer.message}</p>
                  {offer.contact_note && (
                    <p className="mt-2 text-xs text-stone-500">
                      Contact note shared on acceptance: {offer.contact_note}
                    </p>
                  )}
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </div>
  );
}
