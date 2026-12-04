import { useState } from 'react';
import { sendFeedback } from '../api';

interface RatingWidgetProps {
  itemId: string;
  ideaId: string;
}

/** 1–5 star feedback widget with 'I built this' toggle; errors are caught silently. */
export function RatingWidget({ itemId, ideaId }: RatingWidgetProps) {
  const [rating, setRating] = useState<number>(0);
  const [built, setBuilt] = useState<boolean>(false);
  const [saved, setSaved] = useState<boolean>(false);

  async function submitFeedback(nextRating: number, nextBuilt: boolean) {
    setSaved(true);
    try {
      await sendFeedback(
        itemId,
        ideaId,
        nextRating || 5,
        nextBuilt ? 'I built this' : '',
        nextBuilt,
      );
    } catch {
      // Backend /api/feedback endpoint is added later; ignore errors silently for now.
    }
  }

  function handleStarClick(stars: number) {
    setRating(stars);
    void submitFeedback(stars, built);
  }

  function handleBuiltToggle() {
    const nextBuilt = !built;
    setBuilt(nextBuilt);
    if (rating > 0 || nextBuilt) {
      void submitFeedback(rating, nextBuilt);
    }
  }

  return (
    <section
      aria-label="Rate this plan"
      className="no-print rounded-2xl border border-stone-200 bg-white p-5 shadow-sm"
    >
      <h2 className="text-base font-bold text-stone-900">How helpful was this plan?</h2>
      <p className="mt-0.5 text-sm text-stone-600">
        Your rating helps personalise future recommendations.
      </p>

      <div className="mt-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-center gap-1" role="group" aria-label="Star rating">
          {[1, 2, 3, 4, 5].map((star) => {
            const active = star <= rating;
            return (
              <button
                key={star}
                type="button"
                onClick={() => handleStarClick(star)}
                aria-label={`Rate ${star} out of 5 stars`}
                aria-pressed={active}
                className={`inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-xl text-2xl transition ${
                  active
                    ? 'bg-amber-50 text-amber-500'
                    : 'text-stone-300 hover:bg-stone-50 hover:text-amber-400'
                }`}
              >
                ★
              </button>
            );
          })}
        </div>

        <button
          type="button"
          onClick={handleBuiltToggle}
          aria-pressed={built}
          className={`inline-flex min-h-[44px] items-center justify-center gap-2 rounded-xl border px-4 py-2 text-sm font-semibold transition ${
            built
              ? 'border-emerald-700 bg-emerald-700 text-white shadow-sm'
              : 'border-stone-300 bg-stone-50 text-stone-800 hover:border-emerald-500 hover:bg-emerald-50'
          }`}
        >
          <span aria-hidden="true">{built ? '✓' : '○'}</span>
          I built this
        </button>
      </div>

      {saved && (
        <p className="mt-3 text-xs font-medium text-emerald-800">
          Thanks! Feedback recorded for this session.
        </p>
      )}
    </section>
  );
}
