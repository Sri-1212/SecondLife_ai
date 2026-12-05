import type { LadderLevel, RankedIdea } from '../types';

interface IdeaCardProps {
  rankedIdea: RankedIdea;
  ownedTools: string[];
  onMakePlan: (rankedIdea: RankedIdea) => void;
}

const LADDER_STYLES: Record<LadderLevel, { label: string; classes: string }> = {
  repair: { label: 'Repair', classes: 'border-emerald-300 bg-emerald-100 text-emerald-900' },
  reuse: { label: 'Reuse', classes: 'border-teal-300 bg-teal-100 text-teal-900' },
  repurpose: { label: 'Repurpose', classes: 'border-amber-300 bg-amber-100 text-amber-900' },
  upcycle: { label: 'Upcycle', classes: 'border-lime-300 bg-lime-100 text-lime-900' },
};

function formatDifficulty(skillLevel: number): string {
  if (skillLevel <= 0) return 'Beginner';
  if (skillLevel === 1) return 'Intermediate';
  return 'Advanced';
}

function normalizeToolKey(tool: string): string {
  return tool.trim().toLowerCase().replace(/[\s-]+/g, '_');
}

function formatToolLabel(tool: string): string {
  return tool.replace(/_/g, ' ');
}

function formatCostRange(rankedIdea: RankedIdea): string {
  const lo = rankedIdea.cost_lo ?? rankedIdea.idea.cost_lo;
  const hi = rankedIdea.cost_hi ?? rankedIdea.idea.cost_hi;
  if (typeof lo === 'number' && typeof hi === 'number') {
    const loRounded = Math.round(lo);
    const hiRounded = Math.round(hi);
    return loRounded === hiRounded ? `Rs. ${loRounded}` : `Rs. ${loRounded} – ${hiRounded}`;
  }
  if (typeof lo === 'number') {
    return `From Rs. ${Math.round(lo)}`;
  }
  return 'See plan BOM';
}

/** Card showing a PFAR-ranked idea with tools match, why bullets, score bar, and Make a plan CTA. */
export function IdeaCard({ rankedIdea, ownedTools, onMakePlan }: IdeaCardProps) {
  const { idea, score, why } = rankedIdea;
  const ladder = LADDER_STYLES[idea.ladder_level] ?? {
    label: idea.ladder_level,
    classes: 'border-stone-300 bg-stone-100 text-stone-800',
  };
  const ownedSet = new Set(ownedTools.map(normalizeToolKey));
  const scorePct = Math.round(Math.max(0, Math.min(1, score)) * 100);

  return (
    <article className="flex flex-col justify-between rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
      <div className="space-y-4">
        {/* Header & ladder badge */}
        <div className="flex flex-wrap items-start justify-between gap-2">
          <h2 className="text-xl font-bold leading-snug text-stone-900">{idea.title}</h2>
          <span
            className={`inline-flex shrink-0 items-center rounded-full border px-3 py-1 text-xs font-bold uppercase tracking-wide ${ladder.classes}`}
          >
            {ladder.label}
          </span>
        </div>

        <p className="text-sm leading-relaxed text-stone-600">{idea.summary}</p>

        {/* Key metrics */}
        <div className="grid grid-cols-3 gap-2 rounded-xl bg-stone-50 p-3 text-center">
          <div>
            <p className="text-[11px] font-medium uppercase tracking-wide text-stone-500">
              Est. Cost
            </p>
            <p className="mt-0.5 text-sm font-bold text-stone-900">
              {formatCostRange(rankedIdea)}
            </p>
          </div>
          <div>
            <p className="text-[11px] font-medium uppercase tracking-wide text-stone-500">Time</p>
            <p className="mt-0.5 text-sm font-bold text-stone-900">
              {idea.est_hours} {idea.est_hours === 1 ? 'hr' : 'hrs'}
            </p>
          </div>
          <div>
            <p className="text-[11px] font-medium uppercase tracking-wide text-stone-500">
              Difficulty
            </p>
            <p className="mt-0.5 text-sm font-bold text-stone-900">
              {formatDifficulty(idea.skill_level)}
            </p>
          </div>
        </div>

        {/* Tools needed */}
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-stone-500">
            Tools needed
          </p>
          {idea.tools_needed.length > 0 ? (
            <div className="mt-1.5 flex flex-wrap gap-1.5">
              {idea.tools_needed.map((tool) => {
                const isOwned = ownedSet.has(normalizeToolKey(tool));
                return (
                  <span
                    key={tool}
                    className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 text-xs font-medium capitalize ${
                      isOwned
                        ? 'border-emerald-200 bg-emerald-50 text-emerald-900'
                        : 'border-stone-200 bg-stone-100 text-stone-600'
                    }`}
                  >
                    <span
                      aria-hidden="true"
                      className={isOwned ? 'font-bold text-emerald-700' : 'text-stone-400'}
                    >
                      {isOwned ? '✓' : '○'}
                    </span>
                    {formatToolLabel(tool)}
                  </span>
                );
              })}
            </div>
          ) : (
            <p className="mt-1 text-xs text-emerald-800">No special tools required</p>
          )}
        </div>

        {/* Why this fits you */}
        {why.length > 0 && (
          <div>
            <p className="text-xs font-semibold uppercase tracking-wide text-stone-500">
              Why this fits you
            </p>
            <ul className="mt-1.5 space-y-1 text-sm text-stone-700">
              {why.map((reason, idx) => (
                <li key={`${reason}-${idx}`} className="flex items-start gap-2">
                  <span aria-hidden="true" className="mt-0.5 text-emerald-700">
                    •
                  </span>
                  <span>{reason}</span>
                </li>
              ))}
            </ul>
          </div>
        )}

        {/* Match score bar */}
        <div>
          <div className="flex items-center justify-between text-xs">
            <span className="font-medium text-stone-600">Personalised fit score</span>
            <span className="font-bold text-emerald-800">{scorePct}%</span>
          </div>
          <div
            className="mt-1 h-2 w-full overflow-hidden rounded-full bg-stone-200"
            role="progressbar"
            aria-valuenow={scorePct}
            aria-valuemin={0}
            aria-valuemax={100}
            aria-label={`Fit score ${scorePct} percent`}
          >
            <div
              className="h-full rounded-full bg-emerald-600 transition-all"
              style={{ width: `${scorePct}%` }}
            />
          </div>
        </div>
      </div>

      <button
        type="button"
        onClick={() => onMakePlan(rankedIdea)}
        className="mt-5 inline-flex min-h-[48px] w-full items-center justify-center rounded-xl bg-emerald-700 px-5 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-emerald-800 active:scale-[0.99]"
      >
        Make a plan →
      </button>
    </article>
  );
}
