import type { PathAdvice, PathGoal } from '../types';

export async function mockAdvisePaths(
  itemId: string,
  goal: PathGoal,
  _city?: string,
): Promise<PathAdvice> {
  if (itemId.toLowerCase().includes('block') || itemId.toLowerCase().includes('hazard')) {
    return {
      safe_mode: true,
      recommended: 'recycle',
      paths: [
        {
          path: 'recycle',
          score: 1.0,
          why: ['This item is flagged as hazardous. Only safe recycling/disposal is allowed.'],
          details: {
            stream: 'e-waste / hazardous collection center',
            prep: [
              'Do not disassemble or puncture',
              'Tape exposed terminals or seal in a sturdy container',
            ],
            guidance: [
              'Drop off at an authorised e-waste or hazardous waste collection point.',
            ],
          },
          est_value_inr: null,
          co2e_saved_kg: 1.0,
          co2_basis: 'Safe material recovery prevents toxic landfill contamination.',
        },
      ],
    };
  }

  const multMake = goal === 'creative' ? 1.3 : goal === 'eco' ? 1.15 : 1.0;
  const multDonate = goal === 'help' ? 1.3 : 1.0;
  const multSell = goal === 'money' ? 1.3 : 1.0;
  const multRecycle = goal === 'eco' ? 1.15 : 1.0;

  const cap = (v: number) => Math.min(1, Number(v.toFixed(2)));

  const paths: PathAdvice['paths'] = [
    {
      path: 'make',
      score: cap(0.72 * multMake),
      why: [
        'Structurally intact enough for a quick weekend repair or desk organiser build.',
        'Fits beginner-friendly hand tools.',
      ],
      details: {},
    },
    {
      path: 'donate',
      score: cap(0.81 * multDonate),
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
      score: cap(0.68 * multSell),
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
      score: cap(0.45 * multRecycle),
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
