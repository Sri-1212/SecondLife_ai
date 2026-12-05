import { useState } from 'react';
import type { FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { getIdeas, toFriendlyError } from '../api';
import type { FriendlyErrorInfo } from '../api';
import { ErrorState } from '../components/ErrorState';
import { useAppState } from '../context/AppContext';
import { useToast } from '../context/ToastContext';

const TOOL_OPTIONS = [
  { id: 'hammer', label: 'Hammer' },
  { id: 'saw', label: 'Saw' },
  { id: 'drill', label: 'Drill' },
  { id: 'screwdriver', label: 'Screwdriver' },
  { id: 'scissors', label: 'Scissors' },
  { id: 'sandpaper', label: 'Sandpaper' },
  { id: 'glue_gun', label: 'Glue gun' },
  { id: 'paintbrush', label: 'Paintbrush' },
  { id: 'needle_thread', label: 'Needle & thread' },
  { id: 'pliers', label: 'Pliers' },
  { id: 'none', label: 'None' },
];

const SKILL_LEVELS = [
  { value: 0, label: 'Beginner', hint: 'Simple steps & hand tools' },
  { value: 1, label: 'Intermediate', hint: 'Basic repairs & assembly' },
  { value: 2, label: 'Advanced', hint: 'Detailed craft & power tools' },
];

const PREFERENCE_TAGS = [
  { id: 'plants', label: 'Plants' },
  { id: 'storage', label: 'Storage' },
  { id: 'decor', label: 'Decor' },
  { id: 'kids', label: 'Kids' },
  { id: 'minimal', label: 'Minimal' },
  { id: 'colourful', label: 'Colourful' },
  { id: 'functional', label: 'Functional' },
  { id: 'gift', label: 'Gift' },
];

/** User constraints form: budget, tools, skill, time available, and style preferences. */
export function Profile() {
  const navigate = useNavigate();
  const { showErrorToast } = useToast();
  const { itemId, condition, hazard, profile, setProfile, setIdeasResult } = useAppState();

  const [isLoading, setIsLoading] = useState(false);
  const [errorInfo, setErrorInfo] = useState<FriendlyErrorInfo | null>(null);

  const isBlocked = hazard?.level === 'block';

  function updateBudget(value: number) {
    const safeBudget = Number.isFinite(value) ? Math.max(0, value) : 0;
    setProfile({ ...profile, budget_inr: safeBudget });
  }

  function updateTimeHours(value: number) {
    const safeHours = Number.isFinite(value) ? Math.max(0.5, value) : 0.5;
    setProfile({ ...profile, time_hours: safeHours });
  }

  function toggleTool(toolId: string) {
    if (toolId === 'none') {
      const nextTools = profile.tools.includes('none') ? [] : ['none'];
      setProfile({ ...profile, tools: nextTools });
      return;
    }

    const withoutNone = profile.tools.filter((t) => t !== 'none');
    const exists = withoutNone.includes(toolId);
    const nextTools = exists
      ? withoutNone.filter((t) => t !== toolId)
      : [...withoutNone, toolId];
    setProfile({ ...profile, tools: nextTools });
  }

  function togglePreference(tag: string) {
    const exists = profile.preferences.includes(tag);
    const nextPreferences = exists
      ? profile.preferences.filter((p) => p !== tag)
      : [...profile.preferences, tag];
    setProfile({ ...profile, preferences: nextPreferences });
  }

  async function submitProfile() {
    setErrorInfo(null);

    if (!itemId) {
      const msg = 'Please upload and analyse a photo first so we know what item you have.';
      setErrorInfo({ kind: 'bad_request', title: 'No item uploaded', message: msg });
      return;
    }

    if (isBlocked) {
      const msg = 'This item was flagged as hazardous. Please upload a different item.';
      setErrorInfo({ kind: 'bad_request', title: 'Hazardous item', message: msg });
      return;
    }

    setIsLoading(true);
    try {
      const response = await getIdeas(itemId, profile);
      setIdeasResult(response.ideas || [], response.rejected || response.rejected_ideas || []);
      navigate('/results');
    } catch (err) {
      setErrorInfo(toFriendlyError(err, 'Failed to fetch ideas.'));
      showErrorToast(err, 'Failed to fetch ideas.');
    } finally {
      setIsLoading(false);
    }
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    void submitProfile();
  }

  return (
    <div className="space-y-6">
      <div className="space-y-1">
        <h1 className="text-2xl font-bold tracking-tight text-stone-900 sm:text-3xl">
          Your tools &amp; preferences
        </h1>
        <p className="text-sm text-stone-600 sm:text-base">
          Tell us your budget, available tools, skill, and time so we can rank the best DIY ideas
          for you.
        </p>
      </div>

      {/* Item context summary */}
      {condition ? (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-950">
          <span>
            Inspecting: <strong className="capitalize">{condition.object}</strong>
          </span>
          <Link to="/" className="font-semibold text-emerald-800 underline hover:text-emerald-950">
            Change item
          </Link>
        </div>
      ) : (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-950">
          <span>No item analysed yet. Upload a photo before generating ideas.</span>
          <Link to="/" className="font-semibold text-amber-900 underline">
            Go to Upload
          </Link>
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-6">
        {/* Budget */}
        <section className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <label htmlFor="budget-number" className="text-base font-bold text-stone-900">
              Budget (Rs.)
            </label>
            <div className="flex items-center gap-2">
              <span className="text-sm font-semibold text-stone-600">Rs.</span>
              <input
                id="budget-number"
                type="number"
                min={0}
                max={10000}
                step={50}
                value={profile.budget_inr}
                onChange={(e) => updateBudget(Number(e.target.value))}
                className="min-h-[44px] w-28 rounded-xl border border-stone-300 px-3 py-2 text-right text-base font-semibold text-stone-900 focus:border-emerald-600 focus:outline-none focus:ring-2 focus:ring-emerald-200"
              />
            </div>
          </div>

          <input
            type="range"
            min={0}
            max={3000}
            step={50}
            value={Math.min(3000, profile.budget_inr)}
            onChange={(e) => updateBudget(Number(e.target.value))}
            aria-label="Budget slider in rupees"
            className="mt-4 h-2 w-full cursor-pointer accent-emerald-700"
          />
          <div className="mt-1.5 flex justify-between text-xs text-stone-500">
            <span>Rs. 0</span>
            <span>Rs. 1,500</span>
            <span>Rs. 3,000+</span>
          </div>
        </section>

        {/* Tools multi-select */}
        <section className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-bold text-stone-900">Tools you have</h2>
          <p className="mt-0.5 text-sm text-stone-500">Select all tools available at home.</p>
          <div className="mt-3 flex flex-wrap gap-2">
            {TOOL_OPTIONS.map((tool) => {
              const selected = profile.tools.includes(tool.id);
              return (
                <button
                  key={tool.id}
                  type="button"
                  onClick={() => toggleTool(tool.id)}
                  aria-pressed={selected}
                  className={`inline-flex min-h-[44px] items-center rounded-xl border px-4 py-2 text-sm font-medium transition ${
                    selected
                      ? 'border-emerald-700 bg-emerald-700 text-white shadow-sm'
                      : 'border-stone-300 bg-stone-50 text-stone-800 hover:border-emerald-500 hover:bg-emerald-50'
                  }`}
                >
                  {tool.label}
                </button>
              );
            })}
          </div>
        </section>

        {/* Skill level */}
        <section className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-bold text-stone-900">Skill level</h2>
          <div className="mt-3 grid grid-cols-1 gap-2.5 sm:grid-cols-3">
            {SKILL_LEVELS.map((level) => {
              const selected = profile.skill === level.value;
              return (
                <button
                  key={level.value}
                  type="button"
                  onClick={() => setProfile({ ...profile, skill: level.value })}
                  aria-pressed={selected}
                  className={`flex min-h-[56px] flex-col items-start justify-center rounded-xl border p-3.5 text-left transition ${
                    selected
                      ? 'border-emerald-700 bg-emerald-50 text-emerald-950 ring-2 ring-emerald-600'
                      : 'border-stone-200 bg-stone-50 text-stone-800 hover:border-emerald-400'
                  }`}
                >
                  <span className="text-sm font-bold">{level.label}</span>
                  <span className="mt-0.5 text-xs text-stone-600">{level.hint}</span>
                </button>
              );
            })}
          </div>
        </section>

        {/* Time available */}
        <section className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <label htmlFor="time-hours" className="text-base font-bold text-stone-900">
              Time available (hours)
            </label>
            <div className="flex items-center gap-2">
              <input
                id="time-hours"
                type="number"
                min={0.5}
                max={40}
                step={0.5}
                value={profile.time_hours}
                onChange={(e) => updateTimeHours(Number(e.target.value))}
                className="min-h-[44px] w-24 rounded-xl border border-stone-300 px-3 py-2 text-right text-base font-semibold text-stone-900 focus:border-emerald-600 focus:outline-none focus:ring-2 focus:ring-emerald-200"
              />
              <span className="text-sm font-medium text-stone-600">hrs</span>
            </div>
          </div>

          <input
            type="range"
            min={0.5}
            max={12}
            step={0.5}
            value={Math.min(12, profile.time_hours)}
            onChange={(e) => updateTimeHours(Number(e.target.value))}
            aria-label="Time available slider in hours"
            className="mt-4 h-2 w-full cursor-pointer accent-emerald-700"
          />
          <div className="mt-1.5 flex justify-between text-xs text-stone-500">
            <span>0.5 hr</span>
            <span>6 hrs</span>
            <span>12+ hrs</span>
          </div>
        </section>

        {/* Preferences tags */}
        <section className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-bold text-stone-900">Style &amp; purpose preferences</h2>
          <p className="mt-0.5 text-sm text-stone-500">
            Pick what you would enjoy making (optional).
          </p>
          <div className="mt-3 flex flex-wrap gap-2">
            {PREFERENCE_TAGS.map((tag) => {
              const selected = profile.preferences.includes(tag.id);
              return (
                <button
                  key={tag.id}
                  type="button"
                  onClick={() => togglePreference(tag.id)}
                  aria-pressed={selected}
                  className={`inline-flex min-h-[44px] items-center rounded-xl border px-4 py-2 text-sm font-medium transition ${
                    selected
                      ? 'border-emerald-700 bg-emerald-700 text-white shadow-sm'
                      : 'border-stone-300 bg-stone-50 text-stone-800 hover:border-emerald-500 hover:bg-emerald-50'
                  }`}
                >
                  {tag.label}
                </button>
              );
            })}
          </div>
        </section>

        {errorInfo && (
          <div className="space-y-2">
            <ErrorState
              title={errorInfo.title}
              message={errorInfo.message}
              kind={errorInfo.kind}
              onRetry={itemId && !isBlocked ? () => void submitProfile() : undefined}
            />
            {itemId && (
              <Link
                to="/results"
                className="inline-block text-xs font-semibold text-stone-700 underline hover:text-stone-900"
              >
                Open Results page →
              </Link>
            )}
          </div>
        )}

        <div className="flex flex-col-reverse gap-3 sm:flex-row sm:justify-between">
          <Link
            to="/"
            className="inline-flex min-h-[48px] items-center justify-center rounded-xl border border-stone-300 bg-white px-5 py-3 text-sm font-semibold text-stone-700 transition hover:bg-stone-50"
          >
            ← Back to Upload
          </Link>

          <button
            type="submit"
            disabled={isLoading || isBlocked}
            className="inline-flex min-h-[48px] items-center justify-center gap-2 rounded-xl bg-emerald-700 px-6 py-3 text-base font-semibold text-white shadow-sm transition hover:bg-emerald-800 disabled:cursor-not-allowed disabled:opacity-65"
          >
            {isLoading && (
              <span
                className="h-5 w-5 animate-spin rounded-full border-2 border-white border-t-transparent"
                aria-hidden="true"
              />
            )}
            {isLoading ? 'Finding ideas...' : 'Find ideas'}
          </button>
        </div>
      </form>
    </div>
  );
}
