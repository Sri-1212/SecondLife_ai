import type { BomLine } from '../types';

interface CostBreakdownProps {
  bom: BomLine[];
  costLo: number;
  costHi: number;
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
  return (
    <section className="rounded-2xl border border-stone-200 bg-white p-4 shadow-sm sm:p-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-bold text-stone-900">Cost Breakdown</h2>
        <span className="text-sm font-semibold text-emerald-800">
          Total: {formatInrRange(costLo, costHi)}
        </span>
      </div>

      {bom.length === 0 ? (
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
              {bom.map((line, index) => {
                const lineLo = line.owned ? 0 : line.unit_cost_lo * line.qty;
                const lineHi = line.owned ? 0 : line.unit_cost_hi * line.qty;
                return (
                  <tr key={`${line.material_id}-${index}`}>
                    <td className="py-3 pr-3">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-medium capitalize text-stone-900">
                          {line.name || line.material_id.replace(/_/g, ' ')}
                        </span>
                        {line.owned && (
                          <span className="inline-flex items-center rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-xs font-semibold text-emerald-800">
                            you have it
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="px-2 py-3 text-right tabular-nums text-stone-700">
                      {line.qty}
                    </td>
                    <td className="py-3 pl-3 text-right font-medium tabular-nums text-stone-900">
                      {line.owned ? 'Rs. 0' : formatInrRange(lineLo, lineHi)}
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
                  {formatInrRange(costLo, costHi)}
                </td>
              </tr>
            </tfoot>
          </table>
        </div>
      )}
    </section>
  );
}
