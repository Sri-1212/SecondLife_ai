import type { BomLine } from '../types';

interface CostBreakdownProps {
  bom?: BomLine[];
  costLo?: number;
  costHi?: number;
}

function safeNumber(value: unknown, fallback = 0): number {
  return typeof value === 'number' && Number.isFinite(value) ? value : fallback;
}

function formatInrRange(lo: number, hi: number): string {
  const loRound = Math.round(lo);
  const hiRound = Math.round(hi);
  if (loRound === hiRound) {
    return `Rs. ${loRound}`;
  }
  return `Rs. ${loRound} – ${hiRound}`;
}

/** Bill of materials table showing material quantities, INR cost ranges, and owned badges. */
export function CostBreakdown({ bom, costLo, costHi }: CostBreakdownProps) {
  const safeBom = Array.isArray(bom) ? bom : [];
  const totalLo = safeNumber(costLo, 0);
  const totalHi = safeNumber(costHi, totalLo);

  return (
    <section className="rounded-2xl border border-stone-200 bg-white p-4 shadow-sm sm:p-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-bold text-stone-900">Cost Breakdown</h2>
        <span className="text-sm font-semibold text-emerald-800">
          Total: {formatInrRange(totalLo, totalHi)}
        </span>
      </div>

      {safeBom.length === 0 ? (
        <p className="mt-3 text-sm text-stone-600">
          No extra materials need to be purchased for this plan.
        </p>
      ) : (
        <div className="mt-3 overflow-x-auto">
          <table className="w-full min-w-[320px] border-collapse text-left text-sm">
            <thead>
              <tr className="border-b border-stone-200 text-xs uppercase tracking-wide text-stone-500">
                <th className="py-2.5 pr-3 font-semibold">Material</th>
                <th className="px-2 py-2.5 text-right font-semibold">Qty</th>
                <th className="py-2.5 pl-3 text-right font-semibold">Cost</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-stone-100">
              {safeBom.map((line, index) => {
                const qty = Math.max(0, safeNumber(line.qty, 1));
                const unitLo = safeNumber(line.unit_cost_lo, 0);
                const unitHi = safeNumber(line.unit_cost_hi, unitLo);
                const isOwned = Boolean(line.owned);
                const lineLo = isOwned ? 0 : unitLo * qty;
                const lineHi = isOwned ? 0 : unitHi * qty;
                const displayName =
                  line.name ||
                  (line.material_id ? line.material_id.replace(/_/g, ' ') : `Item ${index + 1}`);

                return (
                  <tr key={`${line.material_id || displayName}-${index}`}>
                    <td className="py-3 pr-3">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-medium capitalize text-stone-900">
                          {displayName}
                        </span>
                        {isOwned && (
                          <span className="inline-flex items-center rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-xs font-semibold text-emerald-800">
                            you have it
                          </span>
                        )}
                      </div>
                      {!isOwned && qty !== 1 && (unitLo > 0 || unitHi > 0) && (
                        <p className="mt-0.5 text-xs text-stone-500">
                          {formatInrRange(unitLo, unitHi)} per unit
                        </p>
                      )}
                    </td>
                    <td className="px-2 py-3 text-right tabular-nums text-stone-700">{qty}</td>
                    <td className="py-3 pl-3 text-right font-medium tabular-nums text-stone-900">
                      {isOwned ? 'Rs. 0' : formatInrRange(lineLo, lineHi)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
            <tfoot>
              <tr className="border-t border-stone-300 font-bold text-stone-900">
                <td className="pt-3 pr-3" colSpan={2}>
                  Estimated Total
                </td>
                <td className="pt-3 pl-3 text-right tabular-nums text-emerald-800">
                  {formatInrRange(totalLo, totalHi)}
                </td>
              </tr>
            </tfoot>
          </table>
        </div>
      )}
    </section>
  );
}
