import { Link } from 'react-router-dom';

const FLOW_CHAIN = [
  'Photo',
  'Condition',
  'Safety',
  'Knowledge Search',
  'Ideas',
  'Personalised Ranking',
  'Plan',
];

const PIPELINE_STEPS = [
  {
    step: 1,
    title: 'Condition Inspection',
    stage: 'Photo → Condition',
    line: 'Gemini Vision detects the object, materials, and defects, then computes a Noisy-OR damage score.',
  },
  {
    step: 2,
    title: 'Safety Gate',
    stage: 'Safety',
    line: 'Rule-based checks against hazards.json warn on cautions or block dangerous items before any DIY advice.',
  },
  {
    step: 3,
    title: 'Hybrid Knowledge Search',
    stage: 'Knowledge Search',
    line: 'BM25 keyword matching and Gemini embeddings merge via Reciprocal Rank Fusion over ~50 project cards.',
  },
  {
    step: 4,
    title: 'Grounded Ideation',
    stage: 'Ideas',
    line: 'The AI proposes repair, reuse, repurpose, and upcycle ideas grounded in the retrieved project cards.',
  },
  {
    step: 5,
    title: 'Personalised Ranking (PFAR)',
    stage: 'Personalised Ranking',
    line: 'Hard constraints filter impossible projects, 7 features score fit, and MMR picks 3 diverse top ideas.',
  },
  {
    step: 6,
    title: 'Step-by-Step Plan & Grounded Math',
    stage: 'Plan',
    line: 'Generates actionable steps and computes exact INR costs and kg CO2e savings from CSV lookup tables.',
  },
];

/** About / How it works page explaining the 6-step SecondLife AI pipeline. */
export function About() {
  return (
    <div className="space-y-6">
      <div className="space-y-1">
        <h1 className="text-2xl font-bold tracking-tight text-stone-900 sm:text-3xl">
          How SecondLife AI works
        </h1>
        <p className="text-sm text-stone-600 sm:text-base">
          From a photo of an old household item to a safe, personalised, and cost-grounded DIY
          plan in 6 pipeline steps.
        </p>
      </div>

      {/* End-to-end visual flow strip */}
      <section
        aria-label="Pipeline flow summary"
        className="rounded-2xl border border-emerald-200 bg-emerald-50/70 p-4 shadow-sm"
      >
        <p className="text-xs font-bold uppercase tracking-wider text-emerald-800">
          End-to-End Flow
        </p>
        <div className="mt-3 flex flex-wrap items-center gap-2">
          {FLOW_CHAIN.map((label, index) => (
            <div key={label} className="flex items-center gap-2">
              <span className="inline-flex items-center rounded-xl border border-emerald-200 bg-white px-3 py-1.5 text-xs font-bold text-emerald-950 shadow-xs sm:text-sm">
                {label}
              </span>
              {index < FLOW_CHAIN.length - 1 && (
                <span aria-hidden="true" className="font-bold text-emerald-700">
                  →
                </span>
              )}
            </div>
          ))}
        </div>
      </section>

      {/* 6 pipeline step cards */}
      <section aria-label="6 pipeline steps" className="space-y-3">
        {PIPELINE_STEPS.map((item) => (
          <article
            key={item.step}
            className="flex items-start gap-4 rounded-2xl border border-stone-200 bg-white p-4 shadow-sm sm:p-5"
          >
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-emerald-700 text-base font-extrabold text-white shadow-xs">
              {item.step}
            </div>
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-base font-bold text-stone-900 sm:text-lg">{item.title}</h2>
                <span className="rounded-full bg-stone-100 px-2.5 py-0.5 text-xs font-semibold text-stone-600">
                  {item.stage}
                </span>
              </div>
              <p className="mt-1 text-sm leading-relaxed text-stone-600">{item.line}</p>
            </div>
          </article>
        ))}
      </section>

      {/* Project info & CTA */}
      <section className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
        <h2 className="text-base font-bold text-stone-900">About the Project</h2>
        <p className="mt-1 text-sm text-stone-600">
          Built as a mini project at <strong>BMS Institute of Technology and Management</strong>{' '}
          under the guidance of <strong>Prof. Soujanya S. D.</strong>
        </p>
        <p className="mt-2 text-xs text-stone-500">
          Team: Ujwal U, Srilakshmi, Suman S Anand, Sharika Raj Lakshmi Varma K R
        </p>

        <div className="mt-4">
          <Link
            to="/"
            className="inline-flex min-h-[44px] items-center rounded-xl bg-emerald-700 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-emerald-800"
          >
            Try it on an item →
          </Link>
        </div>
      </section>
    </div>
  );
}
