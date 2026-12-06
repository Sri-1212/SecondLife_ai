import { useEffect, useState } from 'react';
import { getImpact } from '../api';
import type { FriendlyErrorInfo } from '../api';
import { ErrorState } from '../components/ErrorState';
import { useAppState } from '../context/AppContext';
import type { ImpactSummary } from '../types';
import { useApiErrorHandler } from '../utils/useApiErrorHandler';

interface ImpactTileDef {
  key: string;
  label: string;
  value: string;
  caption: string;
  highlight?: boolean;
}

/** Personal impact summary page showing 6 circular stat tiles with explanatory lines. */
export function Impact() {
  const { sessionId } = useAppState();
  const handleApiError = useApiErrorHandler();

  const [impact, setImpact] = useState<ImpactSummary | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [errorInfo, setErrorInfo] = useState<FriendlyErrorInfo | null>(null);

  useEffect(() => {
    let active = true;
    getImpact(sessionId)
      .then((res) => {
        if (active) {
          setImpact(res);
          setErrorInfo(null);
        }
      })
      .catch((err) => {
        if (active) {
          setErrorInfo(handleApiError(err, 'Unable to load impact summary.'));
        }
      })
      .finally(() => {
        if (active) setIsLoading(false);
      });
    return () => {
      active = false;
    };
  }, [sessionId, handleApiError]);

  const tiles: ImpactTileDef[] = [
    {
      key: 'co2',
      label: 'kg CO2e saved',
      value: `${(impact?.co2e_saved_kg_total ?? 0).toFixed(1)} kg`,
      caption: 'Estimated emissions avoided from your DIY plans and completed handovers.',
      highlight: true,
    },
    {
      key: 'inr',
      label: 'Rs. value',
      value: `Rs. ${Math.round(impact?.inr_value_total ?? 0)}`,
      caption: 'Indicative value recovered from completed second-hand sales.',
    },
    {
      key: 'plans',
      label: 'Plans made',
      value: String(impact?.plans_made ?? 0),
      caption: 'Step-by-step repair, reuse, and upcycling plans built via Make it.',
    },
    {
      key: 'donated',
      label: 'Donated',
      value: String(impact?.donated ?? 0),
      caption: 'Completed item handovers to verified NGOs, schools, and shelters.',
    },
    {
      key: 'sold',
      label: 'Sold',
      value: String(impact?.sold ?? 0),
      caption: 'Completed resales to local buyers and refurbishing partners.',
    },
    {
      key: 'marketplace',
      label: 'Marketplace',
      value: `${impact?.sold ?? 0} sold`,
      caption: 'Items kept in local use through citizen-to-citizen and partner sales.',
    },
    {
      key: 'recycled',
      label: 'Recycled',
      value: String(impact?.recycled ?? 0),
      caption: 'Completed pickups sent to dry-waste, metal, glass, or e-waste streams.',
    },
  ];

  return (
    <div className="space-y-6">
      <div className="space-y-1">
        <h1 className="text-2xl font-bold tracking-tight text-stone-900 sm:text-3xl">
          Your Impact
        </h1>
        <p className="text-sm text-stone-600 sm:text-base">
          Combined DIY plans, donations, resales, and recycling impact.
        </p>
      </div>

      {errorInfo && (
        <ErrorState title={errorInfo.title} message={errorInfo.message} kind={errorInfo.kind} />
      )}

      {isLoading ? (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {[1, 2, 3, 4, 5, 6].map((n) => (
            <div key={n} className="h-28 animate-pulse rounded-2xl bg-stone-200" />
          ))}
        </div>
      ) : (
        <section
          aria-label="Circular impact metrics"
          className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3"
        >
          {tiles.map((tile) => (
            <div
              key={tile.key}
              className={`rounded-2xl border p-4 shadow-sm ${
                tile.highlight
                  ? 'border-emerald-200 bg-emerald-50'
                  : 'border-stone-200 bg-white'
              }`}
            >
              <p
                className={`text-xs font-semibold uppercase tracking-wide ${
                  tile.highlight ? 'text-emerald-800' : 'text-stone-500'
                }`}
              >
                {tile.label}
              </p>
              <p
                className={`mt-1 text-2xl font-extrabold ${
                  tile.highlight ? 'text-emerald-950' : 'text-stone-900'
                }`}
              >
                {tile.value}
              </p>
              <p
                className={`mt-1.5 text-xs leading-snug ${
                  tile.highlight ? 'text-emerald-900/80' : 'text-stone-500'
                }`}
              >
                {tile.caption}
              </p>
            </div>
          ))}
        </section>
      )}
    </div>
  );
}
