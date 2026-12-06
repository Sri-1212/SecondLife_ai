import type { PathName } from '../types';

export interface PathVisualMeta {
  title: string;
  subtitle: string;
  ctaLabel: string;
  accentBg: string;
  accentText: string;
  barColor: string;
  badgeClasses: string;
}

export const PATH_META: Record<PathName, PathVisualMeta> = {
  make: {
    title: 'Make it',
    subtitle: 'Repair, reuse, or upcycle yourself',
    ctaLabel: 'Continue to Profile →',
    accentBg: 'bg-emerald-100',
    accentText: 'text-emerald-800',
    barColor: 'bg-emerald-600',
    badgeClasses: 'border-emerald-300 bg-emerald-50 text-emerald-900',
  },
  donate: {
    title: 'Donate it',
    subtitle: 'Give to a local school, shelter, or NGO',
    ctaLabel: 'View Donate details →',
    accentBg: 'bg-teal-100',
    accentText: 'text-teal-800',
    barColor: 'bg-teal-600',
    badgeClasses: 'border-teal-300 bg-teal-50 text-teal-900',
  },
  sell: {
    title: 'Sell it',
    subtitle: 'List for local buyers or refurbishers',
    ctaLabel: 'View Sell details →',
    accentBg: 'bg-amber-100',
    accentText: 'text-amber-800',
    barColor: 'bg-amber-600',
    badgeClasses: 'border-amber-300 bg-amber-50 text-amber-900',
  },
  recycle: {
    title: 'Recycle it',
    subtitle: 'Send to the right material recovery stream',
    ctaLabel: 'View Recycle details →',
    accentBg: 'bg-sky-100',
    accentText: 'text-sky-800',
    barColor: 'bg-sky-600',
    badgeClasses: 'border-sky-300 bg-sky-50 text-sky-900',
  },
};

export function formatInrRange(range?: [number, number] | number[] | null): string | null {
  if (!Array.isArray(range) || range.length === 0) {
    return null;
  }
  const lo = Math.round(range[0]);
  const hi = typeof range[1] === 'number' ? Math.round(range[1]) : lo;
  if (!Number.isFinite(lo) || !Number.isFinite(hi)) {
    return null;
  }
  return lo === hi ? `Rs. ${lo}` : `Rs. ${lo} – ${hi}`;
}
