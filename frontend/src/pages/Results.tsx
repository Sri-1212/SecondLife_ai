import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { getIdeas, toFriendlyError } from '../api';
import type { FriendlyErrorInfo } from '../api';
import { ChatBox } from '../components/ChatBox';
import { ErrorState } from '../components/ErrorState';
import { IdeaCard } from '../components/IdeaCard';
import { useAppState } from '../context/AppContext';
import { useToast } from '../context/ToastContext';
import type { RankedIdea, RefineResponse } from '../types';

function ResultsSkeleton() {
  return (
    <div className="space-y-4" aria-label="Loading ideas">
      {[1, 2, 3].map((idx) => (
        <div
          key={idx}
          className="animate-pulse rounded-2xl border border-stone-200 bg-white p-5 shadow-sm"
        >
          <div className="flex items-start justify-between gap-3">
            <div className="h-6 w-2/3 rounded-lg bg-stone-200" />
            <div className="h-6 w-20 rounded-full bg-stone-200" />
          </div>
          <div className="mt-3 space-y-2">
            <div className="h-4 w-full rounded bg-stone-100" />
            <div className="h-4 w-5/6 rounded bg-stone-100" />
          </div>
          <div className="mt-4 grid grid-cols-3 gap-2 rounded-xl bg-stone-50 p-3">
            <div className="h-9 rounded bg-stone-200" />
            <div className="h-9 rounded bg-stone-200" />
            <div className="h-9 rounded bg-stone-200" />
          </div>
          <div className="mt-5 h-12 w-full rounded-xl bg-stone-200" />
        </div>
      ))}
    </div>
  );
}

/** Results page showing the top-3 PFAR RankedIdeas and transparent rejected ideas list. */
export function Results() {
  const navigate = useNavigate();
  const { showErrorToast } = useToast();
  const {
    sessionId,
    itemId,
    condition,
    profile,
    rankedIdeas,
    rejectedIdeas,
    setProfile,
    setIdeasResult,
    setSelectedIdea,
    setSelectedPlan,
  } = useAppState();

  const [isLoading, setIsLoading] = useState(false);
  const [errorInfo, setErrorInfo] = useState<FriendlyErrorInfo | null>(null);

  async function handleRefreshIdeas() {
    if (!itemId) {
      setErrorInfo({
        kind: 'bad_request',
        title: 'No item uploaded',
        message: 'Please upload and analyse a photo first.',
      });
      return;
    }
    setIsLoading(true);
    setErrorInfo(null);
    try {
      const response = await getIdeas(itemId, profile);
      setIdeasResult(response.ideas || [], response.rejected || response.rejected_ideas || []);
    } catch (err) {
      setErrorInfo(toFriendlyError(err, 'Failed to load ideas.'));
      showErrorToast(err, 'Failed to load ideas.');
    } finally {
      setIsLoading(false);
    }
  }

  function handleRefined(response: RefineResponse) {
    setProfile(response.profile);
    setIdeasResult(response.ranked || [], response.rejected || []);
  }

  function handleMakePlan(rankedIdea: RankedIdea) {
    setSelectedIdea(rankedIdea);
    setSelectedPlan(null);
    const params = new URLSearchParams();
    if (itemId) params.set('item_id', itemId);
    if (rankedIdea.idea.id) params.set('idea', rankedIdea.idea.id);
    navigate(`/plan?${params.toString()}`);
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <h1 className="text-2xl font-bold tracking-tight text-stone-900 sm:text-3xl">
            Recommended ideas
          </h1>
          <p className="text-sm text-stone-600 sm:text-base">
            {condition
              ? `Top personalised picks for your ${condition.object}.`
              : 'Upload an item and complete your profile to see ranked ideas.'}
          </p>
        </div>

        {itemId && (
          <div className="flex flex-wrap items-center gap-2">
            <Link
              to="/paths"
              className="inline-flex min-h-[44px] items-center rounded-xl border border-emerald-300 bg-emerald-50 px-4 py-2 text-sm font-semibold text-emerald-900 transition hover:bg-emerald-100"
            >
              Not sure? See all options
            </Link>
            <button
              type="button"
              onClick={handleRefreshIdeas}
              disabled={isLoading}
              className="inline-flex min-h-[44px] items-center rounded-xl border border-stone-300 bg-white px-4 py-2 text-sm font-semibold text-stone-700 transition hover:bg-stone-50 disabled:opacity-60"
            >
              {isLoading ? 'Refreshing...' : 'Refresh ideas'}
            </button>
          </div>
        )}
      </div>

      {errorInfo && (
        <ErrorState
          title={errorInfo.title}
          message={errorInfo.message}
          kind={errorInfo.kind}
          variant={rankedIdeas.length === 0 ? 'screen' : 'banner'}
          onRetry={itemId ? () => void handleRefreshIdeas() : undefined}
          backTo={rankedIdeas.length === 0 ? '/profile' : undefined}
          backLabel="← Back to Profile"
        />
      )}

      {itemId && (
        <ChatBox
          itemId={itemId}
          profile={profile}
          sessionId={sessionId}
          onRefined={handleRefined}
        />
      )}

      {isLoading ? (
        <ResultsSkeleton />
      ) : rankedIdeas.length > 0 ? (
        <div className="space-y-5">
          <div className="space-y-4">
            {rankedIdeas.slice(0, 3).map((rankedIdea, index) => (
              <IdeaCard
                key={rankedIdea.idea.id || `${rankedIdea.idea.title}-${index}`}
                rankedIdea={rankedIdea}
                ownedTools={profile.tools}
                onMakePlan={handleMakePlan}
              />
            ))}
          </div>

          {/* Transparency section for filtered-out ideas */}
          <details className="rounded-2xl border border-stone-200 bg-white p-4 shadow-sm">
            <summary className="flex min-h-[44px] cursor-pointer list-none items-center justify-between gap-2 text-sm font-semibold text-stone-800">
              <span>
                Why some ideas were hidden ({rejectedIdeas.length})
              </span>
              <span className="text-xs font-medium text-emerald-800">Show / Hide</span>
            </summary>

            {rejectedIdeas.length > 0 ? (
              <ul className="mt-3 space-y-2 border-t border-stone-100 pt-3 text-sm">
                {rejectedIdeas.map((item, idx) => {
                  const title = item.idea?.title || item.title || `Candidate idea #${idx + 1}`;
                  const reasons =
                    item.reasons && item.reasons.length > 0
                      ? item.reasons.join('; ')
                      : item.reason || 'Filtered by budget, skill, time, or safety constraints.';
                  return (
                    <li
                      key={item.id || `${title}-${idx}`}
                      className="rounded-xl border border-stone-200 bg-stone-50 px-3.5 py-2.5"
                    >
                      <p className="font-semibold text-stone-900">{title}</p>
                      <p className="mt-0.5 text-xs text-stone-600">{reasons}</p>
                    </li>
                  );
                })}
              </ul>
            ) : (
              <p className="mt-3 border-t border-stone-100 pt-3 text-xs text-stone-600">
                No candidate ideas were eliminated by your hard budget, tool, skill, time, or
                safety filters.
              </p>
            )}
          </details>
        </div>
      ) : (
        <section className="rounded-2xl border border-stone-200 bg-white p-6 shadow-sm">
          <p className="text-sm text-stone-600">
            No ranked ideas to display yet.{' '}
            {itemId
              ? 'Update your profile or click Refresh ideas to fetch recommendations.'
              : 'Upload a photo first, then set your profile constraints.'}
          </p>
          <div className="mt-5 flex flex-wrap gap-3">
            <Link
              to="/profile"
              className="inline-flex min-h-[44px] items-center rounded-xl border border-stone-300 bg-white px-4 py-2 text-sm font-semibold text-stone-700 hover:bg-stone-50"
            >
              ← Edit Profile
            </Link>
            <Link
              to="/"
              className="inline-flex min-h-[44px] items-center rounded-xl bg-emerald-700 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-800"
            >
              Inspect an Item
            </Link>
          </div>
        </section>
      )}
    </div>
  );
}
