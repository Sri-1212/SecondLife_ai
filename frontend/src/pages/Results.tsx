import { Link } from 'react-router-dom';
import { useAppState } from '../context/AppContext';

/** Placeholder Results page (will render top-3 PFAR RankedIdea cards in a later prompt). */
export function Results() {
  const { condition, rankedIdeas } = useAppState();

  return (
    <div className="space-y-5">
      <div className="space-y-1">
        <h1 className="text-2xl font-bold tracking-tight text-stone-900 sm:text-3xl">
          Recommended ideas
        </h1>
        <p className="text-sm text-stone-600 sm:text-base">
          {condition
            ? `Ideas tailored for your ${condition.object}.`
            : 'Upload an item and complete your profile to see ranked ideas.'}
        </p>
      </div>

      <section className="rounded-2xl border border-stone-200 bg-white p-6 shadow-sm">
        {rankedIdeas.length > 0 ? (
          <div className="space-y-3">
            <p className="text-sm font-medium text-emerald-800">
              Loaded {rankedIdeas.length} ranked idea(s) from the backend.
            </p>
            <ul className="space-y-2">
              {rankedIdeas.map((entry) => (
                <li
                  key={entry.idea.id || entry.idea.title}
                  className="rounded-xl border border-stone-200 bg-stone-50 p-4"
                >
                  <p className="font-bold text-stone-900">{entry.idea.title}</p>
                  <p className="mt-1 text-sm text-stone-600">{entry.idea.summary}</p>
                </li>
              ))}
            </ul>
          </div>
        ) : (
          <p className="text-sm text-stone-600">
            No ranked ideas to display yet. Detailed PFAR idea cards will appear here once the
            ideas endpoint and Results view are connected.
          </p>
        )}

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
            Inspect Another Item
          </Link>
        </div>
      </section>
    </div>
  );
}
