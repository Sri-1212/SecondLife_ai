import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { ApiError, getMarketItem, reportListing, requestToBuy, toFriendlyError } from '../api';
import type { FriendlyErrorInfo } from '../api';
import { ErrorState } from '../components/ErrorState';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import type { FairPriceLabel, MarketItem } from '../types';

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

/** Public Marketplace listing detail page with buy-request modal and report form. */
export function MarketDetail() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { isAuthenticated } = useAuth();
  const { showToast } = useToast();

  const [item, setItem] = useState<MarketItem | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [errorInfo, setErrorInfo] = useState<FriendlyErrorInfo | null>(null);
  const [imgFailed, setImgFailed] = useState(false);

  const [alreadyRequested, setAlreadyRequested] = useState(false);
  const [isBuyModalOpen, setIsBuyModalOpen] = useState(false);
  const [message, setMessage] = useState('');
  const [offerPrice, setOfferPrice] = useState('');
  const [contactNote, setContactNote] = useState('');
  const [buyError, setBuyError] = useState<string | null>(null);
  const [isSubmittingBuy, setIsSubmittingBuy] = useState(false);

  const [isReportOpen, setIsReportOpen] = useState(false);
  const [reportReason, setReportReason] = useState('');
  const [reportError, setReportError] = useState<string | null>(null);
  const [reportMessage, setReportMessage] = useState<string | null>(null);
  const [isSubmittingReport, setIsSubmittingReport] = useState(false);
  const [reloadTick, setReloadTick] = useState(0);

  useEffect(() => {
    if (!id) {
      return;
    }
    let active = true;
    getMarketItem(id)
      .then((data) => {
        if (!active) return;
        setItem(data);
        setAlreadyRequested(Boolean(data.already_requested));
        setOfferPrice(
          data.price_expected_inr !== null && data.price_expected_inr !== undefined
            ? String(Math.round(data.price_expected_inr))
            : '',
        );
        setErrorInfo(null);
      })
      .catch((err) => {
        if (!active) return;
        setErrorInfo(toFriendlyError(err, 'Could not load this listing.'));
      })
      .finally(() => {
        if (active) {
          setIsLoading(false);
        }
      });

    return () => {
      active = false;
    };
  }, [id, reloadTick]);

  function handleOpenBuyModal() {
    if (!item) return;
    if (!isAuthenticated) {
      navigate('/login', { state: { from: `/market/${item.id}` } });
      return;
    }
    setBuyError(null);
    setIsBuyModalOpen(true);
  }

  function handleToggleReport() {
    if (!item) return;
    if (!isAuthenticated) {
      navigate('/login', { state: { from: `/market/${item.id}` } });
      return;
    }
    setReportError(null);
    setIsReportOpen((prev) => !prev);
  }

  async function handleSubmitBuyRequest(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!item) return;

    const cleanMessage = message.trim();
    const cleanNote = contactNote.trim();
    if (cleanMessage.length < 1 || cleanMessage.length > 500) {
      setBuyError('Message must be between 1 and 500 characters.');
      return;
    }
    if (cleanNote.length > 200) {
      setBuyError('Contact note must be 200 characters or less.');
      return;
    }

    let parsedPrice: number | null = null;
    if (offerPrice.trim()) {
      const n = Number(offerPrice);
      if (Number.isNaN(n) || n < 0) {
        setBuyError('Offered price must be a valid non-negative number.');
        return;
      }
      parsedPrice = n;
    }

    setIsSubmittingBuy(true);
    setBuyError(null);
    try {
      await requestToBuy(item.id, {
        message: cleanMessage,
        offer_price_inr: parsedPrice,
        contact_note: cleanNote,
      });
      setAlreadyRequested(true);
      setIsBuyModalOpen(false);
      setMessage('');
      setContactNote('');
      showToast('Your buy request has been sent to the seller.', 'info', 'Request sent');
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.status === 403) {
          setBuyError('You cannot send a buy request on your own listing.');
        } else if (err.status === 409) {
          setAlreadyRequested(true);
          setBuyError('You have already requested this item.');
        } else {
          setBuyError(err.message);
        }
      } else {
        setBuyError(toFriendlyError(err, 'Could not send buy request.').message);
      }
    } finally {
      setIsSubmittingBuy(false);
    }
  }

  async function handleSubmitReport(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!item) return;

    const cleanReason = reportReason.trim();
    if (cleanReason.length < 1 || cleanReason.length > 300) {
      setReportError('Please enter a reason between 1 and 300 characters.');
      return;
    }

    setIsSubmittingReport(true);
    setReportError(null);
    try {
      await reportListing(item.id, cleanReason);
      setReportMessage('Thanks, we will review this');
      setIsReportOpen(false);
      setReportReason('');
      showToast('Thanks, we will review this.', 'info', 'Report submitted');
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setReportError('You have already reported this listing.');
      } else {
        setReportError(toFriendlyError(err, 'Could not submit report.').message);
      }
    } finally {
      setIsSubmittingReport(false);
    }
  }

  if (isLoading) {
    return (
      <div className="space-y-4">
        <div className="h-5 w-32 animate-pulse rounded bg-stone-200" />
        <div className="overflow-hidden rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
          <div className="h-72 w-full animate-pulse rounded-xl bg-stone-200" />
          <div className="mt-4 h-6 w-2/3 animate-pulse rounded bg-stone-200" />
          <div className="mt-2 h-4 w-full animate-pulse rounded bg-stone-100" />
        </div>
      </div>
    );
  }

  if (errorInfo || !item) {
    return (
      <div className="space-y-4">
        <Link to="/market" className="inline-block text-sm font-semibold text-emerald-700 hover:underline">
          ← Back to Marketplace
        </Link>
        <ErrorState
          title={errorInfo?.title || 'Listing unavailable'}
          message={errorInfo?.message || 'This listing could not be found.'}
          kind={errorInfo?.kind || 'not_found'}
          onRetry={() => {
            setIsLoading(true);
            setErrorInfo(null);
            setReloadTick((t) => t + 1);
          }}
        />
      </div>
    );
  }

  const badge = fairPriceBadge(item.fair_price_label);
  const hasFairBand = Array.isArray(item.fair_band) && item.fair_band.length === 2;

  return (
    <div className="space-y-5">
      <Link to="/market" className="inline-block text-sm font-semibold text-emerald-700 hover:underline">
        ← Back to Marketplace
      </Link>

      <article className="overflow-hidden rounded-2xl border border-stone-200 bg-white shadow-sm">
        <div className="bg-stone-100">
          {item.image_url && !imgFailed ? (
            <img
              src={item.image_url}
              alt={item.title}
              onError={() => setImgFailed(true)}
              className="mx-auto max-h-96 w-full object-contain"
            />
          ) : (
            <div className="flex h-64 w-full flex-col items-center justify-center text-stone-400">
              <svg
                className="h-12 w-12"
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
              <span className="mt-2 text-sm">No photo available</span>
            </div>
          )}
        </div>

        <div className="space-y-4 p-5 sm:p-6">
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded-md bg-stone-100 px-2.5 py-0.5 text-xs font-medium capitalize text-stone-700">
                {item.category}
              </span>
              <span className="rounded-md bg-stone-100 px-2.5 py-0.5 text-xs font-medium capitalize text-stone-700">
                Condition: {item.condition_label}
              </span>
            </div>

            <h1 className="text-2xl font-bold tracking-tight text-stone-900">{item.title}</h1>

            <div className="flex flex-wrap items-center gap-2.5">
              <span className="text-2xl font-bold text-emerald-800">
                {item.price_expected_inr !== null && item.price_expected_inr !== undefined
                  ? `Rs. ${Math.round(item.price_expected_inr)}`
                  : 'Open to offers'}
              </span>
              {badge && (
                <span
                  className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold ${badge.className}`}
                >
                  {badge.text}
                </span>
              )}
              {hasFairBand && (
                <span className="text-xs text-stone-600">
                  Usual price Rs. {item.fair_band[0]} - {item.fair_band[1]}
                </span>
              )}
            </div>
          </div>

          {item.description && (
            <p className="whitespace-pre-line text-sm leading-relaxed text-stone-700">
              {item.description}
            </p>
          )}

          <div className="rounded-xl border border-stone-200 bg-stone-50 px-4 py-3 text-sm text-stone-700">
            Sold by <span className="font-semibold text-stone-900">{item.seller_first_name}</span>{' '}
            in <span className="font-semibold text-stone-900">{item.city}</span>
          </div>

          <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs font-medium text-amber-950">
            Meet in a safe public place. SecondLife AI does not handle payments.
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
            <button
              type="button"
              onClick={handleOpenBuyModal}
              disabled={alreadyRequested}
              className="inline-flex min-h-[48px] items-center justify-center rounded-xl bg-emerald-700 px-6 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-emerald-800 disabled:cursor-not-allowed disabled:bg-stone-300 disabled:text-stone-700"
            >
              {alreadyRequested ? 'Requested' : 'Request to buy'}
            </button>

            <button
              type="button"
              onClick={handleToggleReport}
              className="text-sm font-medium text-stone-500 underline hover:text-red-700"
            >
              Report
            </button>
          </div>

          {reportMessage && (
            <p className="rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-2 text-sm font-medium text-emerald-900">
              {reportMessage}
            </p>
          )}

          {isReportOpen && (
            <form
              onSubmit={(e) => void handleSubmitReport(e)}
              className="space-y-3 rounded-xl border border-stone-200 bg-stone-50 p-4"
            >
              <label htmlFor="report-reason" className="block text-sm font-semibold text-stone-800">
                Why are you reporting this listing?
              </label>
              <textarea
                id="report-reason"
                rows={2}
                maxLength={300}
                value={reportReason}
                onChange={(e) => setReportReason(e.target.value)}
                placeholder="Describe the issue (1-300 characters)"
                className="w-full rounded-xl border border-stone-300 bg-white px-3 py-2 text-sm text-stone-900 focus:border-emerald-600 focus:outline-none"
              />
              {reportError && <p className="text-xs font-medium text-red-700">{reportError}</p>}
              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setIsReportOpen(false)}
                  className="rounded-xl border border-stone-300 bg-white px-3.5 py-1.5 text-xs font-medium text-stone-700 hover:bg-stone-100"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={isSubmittingReport}
                  className="rounded-xl bg-red-700 px-4 py-1.5 text-xs font-semibold text-white hover:bg-red-800 disabled:opacity-60"
                >
                  {isSubmittingReport ? 'Submitting...' : 'Submit report'}
                </button>
              </div>
            </form>
          )}
        </div>
      </article>

      {/* Buy Request Modal */}
      {isBuyModalOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4"
          role="dialog"
          aria-modal="true"
          aria-label="Request to buy"
        >
          <div className="w-full max-w-md rounded-2xl border border-stone-200 bg-white p-5 shadow-xl">
            <div className="flex items-center justify-between border-b border-stone-200 pb-3">
              <h2 className="text-lg font-bold text-stone-900">Request to buy</h2>
              <button
                type="button"
                onClick={() => setIsBuyModalOpen(false)}
                className="rounded-lg px-2 py-1 text-sm font-medium text-stone-500 hover:bg-stone-100"
              >
                Cancel
              </button>
            </div>

            <form onSubmit={(e) => void handleSubmitBuyRequest(e)} className="mt-4 space-y-4">
              <div>
                <label htmlFor="buy-message" className="mb-1 block text-sm font-semibold text-stone-800">
                  Message to seller *
                </label>
                <textarea
                  id="buy-message"
                  rows={3}
                  maxLength={500}
                  required
                  value={message}
                  onChange={(e) => setMessage(e.target.value)}
                  placeholder="Hi, is this still available? I can pick it up..."
                  className="w-full rounded-xl border border-stone-300 px-3 py-2 text-sm text-stone-900 focus:border-emerald-600 focus:outline-none"
                />
                <p className="mt-1 text-right text-xs text-stone-400">{message.length}/500</p>
              </div>

              <div>
                <label htmlFor="buy-price" className="mb-1 block text-sm font-semibold text-stone-800">
                  Offered price (Rs.)
                </label>
                <input
                  id="buy-price"
                  type="number"
                  min="0"
                  value={offerPrice}
                  onChange={(e) => setOfferPrice(e.target.value)}
                  placeholder="Optional"
                  className="min-h-[42px] w-full rounded-xl border border-stone-300 px-3 py-2 text-sm text-stone-900 focus:border-emerald-600 focus:outline-none"
                />
              </div>

              <div>
                <label htmlFor="buy-contact" className="mb-1 block text-sm font-semibold text-stone-800">
                  Contact note
                </label>
                <input
                  id="buy-contact"
                  type="text"
                  maxLength={200}
                  value={contactNote}
                  onChange={(e) => setContactNote(e.target.value)}
                  placeholder="Phone number or preferred public meeting spot/time"
                  className="min-h-[42px] w-full rounded-xl border border-stone-300 px-3 py-2 text-sm text-stone-900 focus:border-emerald-600 focus:outline-none"
                />
                <p className="mt-1 text-xs text-stone-500">
                  Shared with the seller only after they accept your request ({contactNote.length}/200).
                </p>
              </div>

              {buyError && (
                <p className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs font-medium text-red-800">
                  {buyError}
                </p>
              )}

              <div className="flex justify-end gap-2 pt-1">
                <button
                  type="button"
                  onClick={() => setIsBuyModalOpen(false)}
                  className="inline-flex min-h-[42px] items-center justify-center rounded-xl border border-stone-300 bg-white px-4 py-2 text-sm font-medium text-stone-700 hover:bg-stone-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={isSubmittingBuy}
                  className="inline-flex min-h-[42px] items-center justify-center rounded-xl bg-emerald-700 px-5 py-2 text-sm font-semibold text-white hover:bg-emerald-800 disabled:opacity-60"
                >
                  {isSubmittingBuy ? 'Sending...' : 'Send request'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
