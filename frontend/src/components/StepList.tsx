import { useState } from 'react';
import type { PlanStep } from '../types';

interface StepListProps {
  planId: string;
  steps: PlanStep[];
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

  const doneCount = steps.filter((s) => completed.includes(s.n)).length;

  return (
    <section className="rounded-2xl border border-stone-200 bg-white p-4 shadow-sm sm:p-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-bold text-stone-900">Step-by-Step Guide</h2>
        <span className="text-xs font-semibold text-emerald-800">
          {doneCount} of {steps.length} completed
        </span>
      </div>

      {steps.length === 0 ? (
        <p className="mt-3 text-sm text-stone-600">No steps were provided for this plan.</p>
      ) : (
        <ol className="mt-4 space-y-3">
          {steps.map((step) => {
            const isChecked = completed.includes(step.n);
            return (
              <li
                key={step.n}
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
                    onChange={() => toggleStep(step.n)}
                    className="mt-1 h-5 w-5 shrink-0 cursor-pointer rounded border-stone-300 accent-emerald-700"
                  />
                  <div className="min-w-0 flex-1 space-y-2">
                    <div className="flex flex-wrap items-baseline gap-2">
                      <span className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-emerald-700 text-xs font-bold text-white">
                        {step.n}
                      </span>
                      <p
                        className={`text-sm font-medium leading-relaxed sm:text-base ${
                          isChecked ? 'text-stone-500 line-through' : 'text-stone-900'
                        }`}
                      >
                        {step.text}
                      </p>
                    </div>

                    <div className="flex flex-wrap items-center gap-2 text-xs text-stone-600">
                      <span className="inline-flex items-center rounded-md border border-stone-200 bg-white px-2 py-0.5 font-medium">
                        ⏱ {step.minutes} min
                      </span>
                      {step.tools.map((tool) => (
                        <span
                          key={tool}
                          className="inline-flex items-center rounded-md border border-stone-200 bg-white px-2 py-0.5 capitalize"
                        >
                          {tool.replace(/_/g, ' ')}
                        </span>
                      ))}
                    </div>

                    {step.safety && (
                      <p className="rounded-lg border border-amber-200 bg-amber-50 px-2.5 py-1.5 text-xs font-medium text-amber-900">
                        Safety: {step.safety}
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
