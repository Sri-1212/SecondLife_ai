import { useState } from 'react';
import type { PlanStep } from '../types';

interface StepListProps {
  planId: string;
  steps?: PlanStep[];
}

function getStorageKey(planId: string): string {
  return `secondlife_plan_steps_${planId}`;
}

function loadCompletedSteps(planId: string): number[] {
  try {
    const raw = window.localStorage.getItem(getStorageKey(planId));
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed.filter((n) => typeof n === 'number') : [];
  } catch {
    return [];
  }
}

function saveCompletedSteps(planId: string, completed: number[]): void {
  try {
    window.localStorage.setItem(getStorageKey(planId), JSON.stringify(completed));
  } catch {
    // Ignore localStorage quota or private-mode errors
  }
}

/** Numbered DIY step checklist with localStorage persistence per plan. */
export function StepList({ planId, steps }: StepListProps) {
  const safeSteps = Array.isArray(steps) ? steps : [];
  const [completed, setCompleted] = useState<number[]>(() => loadCompletedSteps(planId));

  function toggleStep(stepNumber: number) {
    setCompleted((prev) => {
      const next = prev.includes(stepNumber)
        ? prev.filter((n) => n !== stepNumber)
        : [...prev, stepNumber];
      saveCompletedSteps(planId, next);
      return next;
    });
  }

  const doneCount = safeSteps.filter((s, idx) =>
    completed.includes(typeof s.n === 'number' ? s.n : idx + 1),
  ).length;

  return (
    <section className="rounded-2xl border border-stone-200 bg-white p-4 shadow-sm sm:p-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-bold text-stone-900">Step-by-Step Guide</h2>
        <span className="text-xs font-semibold text-emerald-800">
          {doneCount} of {safeSteps.length} completed
        </span>
      </div>

      {safeSteps.length === 0 ? (
        <p className="mt-3 text-sm text-stone-600">No steps were provided for this plan.</p>
      ) : (
        <ol className="mt-4 space-y-3">
          {safeSteps.map((step, idx) => {
            const stepNum = typeof step.n === 'number' && Number.isFinite(step.n) ? step.n : idx + 1;
            const stepText = typeof step.text === 'string' ? step.text : '';
            const stepTools = Array.isArray(step.tools) ? step.tools.filter(Boolean) : [];
            const stepMinutes =
              typeof step.minutes === 'number' && Number.isFinite(step.minutes)
                ? step.minutes
                : 0;
            const stepSafety = typeof step.safety === 'string' ? step.safety.trim() : '';
            const isChecked = completed.includes(stepNum);

            return (
              <li
                key={stepNum}
                className={`rounded-xl border p-3.5 transition ${
                  isChecked
                    ? 'border-emerald-200 bg-emerald-50/60'
                    : 'border-stone-200 bg-stone-50/60'
                }`}
              >
                <label className="flex min-h-[44px] cursor-pointer items-start gap-3">
                  <input
                    type="checkbox"
                    checked={isChecked}
                    onChange={() => toggleStep(stepNum)}
                    className="mt-1 h-5 w-5 shrink-0 cursor-pointer rounded border-stone-300 accent-emerald-700"
                  />
                  <div className="min-w-0 flex-1 space-y-2">
                    <div className="flex flex-wrap items-baseline gap-2">
                      <span className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-emerald-700 text-xs font-bold text-white">
                        {stepNum}
                      </span>
                      <p
                        className={`text-sm font-medium leading-relaxed sm:text-base ${
                          isChecked ? 'text-stone-500 line-through' : 'text-stone-900'
                        }`}
                      >
                        {stepText}
                      </p>
                    </div>

                    <div className="flex flex-wrap items-center gap-2 text-xs text-stone-600">
                      <span className="inline-flex items-center rounded-md border border-stone-200 bg-white px-2 py-0.5 font-medium">
                        ⏱ {stepMinutes} min
                      </span>
                      {stepTools.map((tool) => (
                        <span
                          key={tool}
                          className="inline-flex items-center rounded-md border border-stone-200 bg-white px-2 py-0.5 capitalize"
                        >
                          {tool.replace(/_/g, ' ')}
                        </span>
                      ))}
                    </div>

                    {stepSafety && (
                      <p className="rounded-lg border border-amber-200 bg-amber-50 px-2.5 py-1.5 text-xs font-medium text-amber-900">
                        Safety: {stepSafety}
                      </p>
                    )}
                  </div>
                </label>
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}
