import type { ConditionReport, Defect } from '../types';

interface ConditionCardProps {
  condition: ConditionReport;
}

function getSeverityBadgeClasses(severity: number): string {
  if (severity >= 0.7) {
    return 'border-red-200 bg-red-50 text-red-900';
  }
  if (severity >= 0.4) {
    return 'border-amber-200 bg-amber-50 text-amber-900';
  }
  return 'border-emerald-200 bg-emerald-50 text-emerald-900';
}

function getSeverityDotClasses(severity: number): string {
  if (severity >= 0.7) {
    return 'bg-red-600';
  }
  if (severity >= 0.4) {
    return 'bg-amber-500';
  }
  return 'bg-emerald-600';
}

function getDamageBarClasses(damageScore: number): string {
  if (damageScore >= 0.7) {
    return 'bg-red-600';
  }
  if (damageScore >= 0.4) {
    return 'bg-amber-500';
  }
  return 'bg-emerald-600';
}

function formatLabel(raw: string): string {
  return raw.replace(/_/g, ' ');
}

function DefectChip({ defect }: { defect: Defect }) {
  const severityPct = Math.round(Math.max(0, Math.min(1, defect.severity)) * 100);
  return (
    <span
      className={`inline-flex items-center gap-2 rounded-xl border px-3 py-2 text-sm font-medium ${getSeverityBadgeClasses(
        defect.severity,
      )}`}
    >
      <span
        className={`h-2.5 w-2.5 shrink-0 rounded-full ${getSeverityDotClasses(defect.severity)}`}
        aria-hidden="true"
      />
      <span className="capitalize">{formatLabel(defect.type)}</span>
      {defect.location && (
        <span className="text-xs opacity-75">({defect.location})</span>
      )}
      <span className="rounded-md bg-white/75 px-1.5 py-0.5 text-xs font-semibold">
        {severityPct}%
      </span>
    </span>
  );
}

/** Structured summary card of the inspected object, materials, defects, damage, and confidence. */
export function ConditionCard({ condition }: ConditionCardProps) {
  const damagePct = Math.round(Math.max(0, Math.min(1, condition.damage_score)) * 100);
  const confidencePct = Math.round(Math.max(0, Math.min(1, condition.confidence)) * 100);

  return (
    <section
      aria-label="Condition report"
      className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm sm:p-6"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-emerald-700">
            Detected Object
          </p>
          <h2 className="mt-0.5 text-2xl font-bold capitalize text-stone-900">
            {condition.object || 'Unknown item'}
          </h2>
          {condition.category && (
            <p className="mt-0.5 text-sm capitalize text-stone-600">
              Category: {formatLabel(condition.category)}
            </p>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span className="inline-flex items-center rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-900">
            Confidence: {confidencePct}%
          </span>
          <span className="inline-flex items-center rounded-full border border-stone-200 bg-stone-100 px-3 py-1 text-xs font-medium capitalize text-stone-700">
            Photo: {formatLabel(condition.image_quality)}
          </span>
        </div>
      </div>

      {/* Damage meter */}
      <div className="mt-5 rounded-xl bg-stone-50 p-3.5">
        <div className="flex items-center justify-between text-sm">
          <span className="font-semibold text-stone-800">Damage Meter</span>
          <span className="font-bold text-stone-900">{damagePct}%</span>
        </div>
        <div
          className="mt-2 h-3 w-full overflow-hidden rounded-full bg-stone-200"
          role="progressbar"
          aria-valuenow={damagePct}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-label="Damage score"
        >
          <div
            className={`h-full rounded-full transition-all ${getDamageBarClasses(
              condition.damage_score,
            )}`}
            style={{ width: `${damagePct}%` }}
          />
        </div>
      </div>

      {/* Materials */}
      <div className="mt-5">
        <h3 className="text-sm font-semibold text-stone-800">Materials</h3>
        {condition.materials.length > 0 ? (
          <div className="mt-2 flex flex-wrap gap-2">
            {condition.materials.map((material) => (
              <span
                key={material}
                className="inline-flex items-center rounded-lg border border-stone-200 bg-stone-100 px-3 py-1.5 text-sm font-medium capitalize text-stone-800"
              >
                {material}
              </span>
            ))}
          </div>
        ) : (
          <p className="mt-1.5 text-sm text-stone-500">No materials identified.</p>
        )}
      </div>

      {/* Defects */}
      <div className="mt-5">
        <h3 className="text-sm font-semibold text-stone-800">Defects</h3>
        {condition.defects.length > 0 ? (
          <div className="mt-2 flex flex-wrap gap-2">
            {condition.defects.map((defect, index) => (
              <DefectChip key={`${defect.type}-${defect.location}-${index}`} defect={defect} />
            ))}
          </div>
        ) : (
          <p className="mt-1.5 text-sm text-emerald-800">
            No major defects detected.
          </p>
        )}
      </div>
    </section>
  );
}
