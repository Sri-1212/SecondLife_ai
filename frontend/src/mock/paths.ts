import type { PathAdvice, PathGoal } from '../types';

export async function mockAdvisePaths(
  _itemId: string,
  goal: PathGoal,
  _city?: string,
): Promise<PathAdvice> {
  const makeScore = goal === 'creative' ? 0.92 : goal === 'eco' ? 0.85 : 0.72;
  const donateScore = goal === 'help' ? 0.91 : 0.81;
  const sellScore = goal === 'money' ? 0.89 : 0.68;
  const recycleScore = goal === 'eco' ? 0.62 : 0.45;

  const paths: PathAdvice['paths'] = [
    {
      path: 'make',
      score: makeScore,
      why: [
        'Structurally intact enough for a quick weekend repair or desk organiser build.',
        'Fits beginner-friendly hand tools.',
      ],
      details: {},
      co2e_saved_kg: 2.4,
      co2_basis: 'Avoids buying a new pine storage crate (object_mass.csv x emission_factors.csv).',
    },
    {
      path: 'donate',
      score: donateScore,
      why: [
        'Condition is good (78%), so donating to a local school or community shelf is a strong option.',
      ],
      details: {
        accepting_org_types: ['school', 'community library', 'shelter'],
        prep: ['Wipe away dust and dry thoroughly', 'Check for protruding nails or splinters'],
        not_if: ['Visible mould or active termite rot'],
      },
      est_value_inr: null,
      co2e_saved_kg: 2.4,
      co2_basis: 'Full reuse avoids virgin timber production (mass x emission factor).',
    },
    {
      path: 'sell',
      score: sellScore,
      why: ['Clean wooden crates have steady resale demand among local craft refurbishers.'],
      details: {
        tips: ['Photograph all four sides in daylight', 'Mention approximate dimensions'],
        suggested_title: 'Sturdy vintage pine wooden crate',
        suggested_description:
          'Lightly weathered wooden storage crate with solid slats, ready for shelving or decor.',
      },
      est_value_inr: [220, 360],
      co2e_saved_kg: 2.4,
      co2_basis: 'Resale extends product life and avoids manufacturing a replacement item.',
    },
    {
      path: 'recycle',
      score: recycleScore,
      why: ['Untreated wood and steel nails can be separated into dry wood/metal streams.'],
      details: {
        stream: 'dry waste / wood & scrap metal',
        prep: ['Keep wood dry', 'Pull or flatten any loose nails before drop-off'],
      },
      est_value_inr: [15, 30],
      co2e_saved_kg: 1.2,
      co2_basis: 'Material recycling recovers ~50% of virgin production emissions.',
    },
  ];

  paths.sort((a, b) => b.score - a.score);

  return {
    safe_mode: false,
    recommended: paths[0].path,
    paths,
  };
}
