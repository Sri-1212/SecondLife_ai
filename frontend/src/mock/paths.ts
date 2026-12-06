import type { PathAdvice, PathGoal } from '../types';

export async function mockAdvisePaths(
  itemId: string,
  goal: PathGoal,
  _city?: string,
): Promise<PathAdvice> {
  const key = itemId.toLowerCase();

  if (key.includes('block') || key.includes('hazard')) {
    return {
      safe_mode: true,
      recommended: 'recycle',
      paths: [
        {
          path: 'recycle',
          score: 1.0,
          why: [
            'This item is flagged as hazardous. Only safe recycling or disposal is allowed.',
            'Donating or selling damaged batteries/electronics poses fire and chemical risks.',
            'Certified e-waste recyclers safely recover metals and neutralise cells.',
          ],
          details: {
            stream: 'e-waste / hazardous collection center',
            prep: [
              'Do not disassemble, crush, or puncture the casing',
              'Tape exposed ports or terminals with electrical tape',
              'Place in a sturdy non-metal box before drop-off',
            ],
            guidance: [
              'Drop off at an authorised e-waste or hazardous waste collection point.',
              'Never place lithium batteries in household dry or wet waste bins.',
            ],
            hazard_guidance: [
              'Do not disassemble, crush, or puncture the casing.',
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

  if (key.includes('glass')) {
    const paths: PathAdvice['paths'] = [
      {
        path: 'make',
        score: cap(0.78 * multMake),
        why: [
          'Clear glass jar is intact (92% condition) and ideal for pantry or desk storage.',
          'Needs zero power tools—just a warm soak to remove label residue.',
          'Highest creative reuse potential at nearly zero cost.',
        ],
        details: {},
        co2e_saved_kg: 0.7,
        co2_basis: 'Reusing a glass container avoids energy-intensive glass remelting.',
      },
      {
        path: 'donate',
        score: cap(0.66 * multDonate),
        why: [
          'Condition is good (92%), making it useful for local zero-waste pantries or schools.',
          'Clean airtight jars are frequently requested for craft and art rooms.',
        ],
        details: {
          accepting_org_types: ['school', 'community pantry', 'art centre'],
          prep: [
            'Soak in warm soapy water to remove sticker glue',
            'Wash lid thoroughly and dry completely to avoid rust',
            'Wrap in newspaper if dropping off multiple jars',
          ],
          not_if: ['Cracked rim or chipped glass edge', 'Strong chemical odour inside'],
        },
        est_value_inr: null,
        co2e_saved_kg: 0.7,
        co2_basis: 'Direct reuse avoids manufacturing a new glass jar (mass x glass factor).',
      },
      {
        path: 'sell',
        score: cap(0.45 * multSell),
        why: [
          'Single glass jars fetch modest resale value unless bundled in sets.',
          'Local home bakers and candle makers occasionally buy clean mason jars.',
        ],
        details: {
          tips: [
            'Wash off label glue and photograph with the lid sealed',
            'Bundle with 2–4 similar jars if available for better value',
            'Mention jar capacity in millilitres',
          ],
          suggested_title: 'Clean clear glass mason jar with screw lid',
          suggested_description:
            'Intact clear glass storage jar with metal screw lid, clean and ready for pantry staples or DIY preserves.',
        },
        est_value_inr: [40, 80],
        co2e_saved_kg: 0.7,
        co2_basis: 'Resale keeps the jar in active household use and avoids new glass output.',
      },
      {
        path: 'recycle',
        score: cap(0.62 * multRecycle),
        why: [
          'Glass is endlessly recyclable when kept clean and colour-sorted.',
          'Scrap collectors accept dry glass bottles and jars in bulk.',
        ],
        details: {
          stream: 'glass',
          prep: [
            'Rinse out food residue and let dry',
            'Separate the metal lid from the glass body',
            'Do not shatter the glass before collection',
          ],
        },
        est_value_inr: [5, 15],
        co2e_saved_kg: 0.35,
        co2_basis: 'Glass recycling saves ~50% of furnace energy vs virgin silica melt.',
      },
    ];
    paths.sort((a, b) => b.score - a.score);
    return { safe_mode: false, recommended: paths[0].path, paths };
  }

  if (key.includes('plastic') || key.includes('bottle')) {
    const paths: PathAdvice['paths'] = [
      {
        path: 'make',
        score: cap(0.65 * multMake),
        why: [
          'Lightweight PET plastic can be cut into self-watering seedling planters.',
          'Only needs scissors and basic household supplies.',
        ],
        details: {},
        co2e_saved_kg: 0.3,
        co2_basis: 'Upcycling extends PET life before eventual disposal.',
      },
      {
        path: 'donate',
        score: cap(0.35 * multDonate),
        why: [
          'Single-use PET bottles have low donation demand except for school craft drives.',
          'Condition is fair with a minor side dent.',
        ],
        details: {
          accepting_org_types: ['school', 'community craft club'],
          prep: [
            'Rinse thoroughly with clean water and air dry',
            'Keep the cap screwed on so it stays dust-free',
          ],
          not_if: ['Previously held oils, chemicals, or pesticides', 'Strong lingering odour'],
        },
        est_value_inr: null,
        co2e_saved_kg: 0.3,
        co2_basis: 'Classroom reuse displaces buying plastic craft cups.',
      },
      {
        path: 'sell',
        score: cap(0.25 * multSell),
        why: [
          'Individual used PET bottles have negligible second-hand resale demand.',
          'Scrap recycling is usually more practical than listing for sale.',
        ],
        details: {
          tips: [
            'Only list in bulk bundles (20+ clean bottles) for craft projects',
            'Ensure bottles are crushed flat only if buyer requests scrap',
          ],
          suggested_title: 'Clean clear PET bottle for DIY or craft reuse',
          suggested_description:
            'Rinsed clear PET plastic bottle with cap intact, suitable for school science or garden crafts.',
        },
        est_value_inr: [10, 20],
        co2e_saved_kg: 0.3,
        co2_basis: 'Reuse avoids single-use container replacement.',
      },
      {
        path: 'recycle',
        score: cap(0.84 * multRecycle),
        why: [
          'Clear PET (#1) has the highest local recycler acceptance in dry waste streams.',
          'Condition is fair (88%) and clean enough for immediate material recovery.',
          'Recycling PET reduces virgin petroleum feedstock demand.',
        ],
        details: {
          stream: 'dry waste',
          prep: [
            'Empty and rinse briefly with water',
            'Crush the bottle flat to save collection space',
            'Keep the HDPE cap separate or loosely attached per local kabadiwala',
          ],
        },
        est_value_inr: [5, 15],
        co2e_saved_kg: 0.15,
        co2_basis: 'PET recycling saves ~50% of virgin resin production emissions.',
      },
    ];
    paths.sort((a, b) => b.score - a.score);
    return { safe_mode: false, recommended: paths[0].path, paths };
  }

  // Default: wooden storage crate
  const paths: PathAdvice['paths'] = [
    {
      path: 'make',
      score: cap(0.72 * multMake),
      why: [
        'Structurally intact (78% condition) for a quick weekend repair or desk organiser.',
        'Fits beginner-friendly hand tools like sandpaper and hammer.',
        'Keeps the crate out of waste while adding practical home storage.',
      ],
      details: {},
      co2e_saved_kg: 2.4,
      co2_basis: 'DIY repair avoids purchasing a new wooden storage box.',
    },
    {
      path: 'donate',
      score: cap(0.81 * multDonate),
      why: [
        'Condition is good (78%), so donating to a local school or community shelf is a strong option.',
        'Sturdy wooden crates are actively used by community libraries and shelters.',
        'Direct reuse avoids manufacturing replacement furniture.',
      ],
      details: {
        accepting_org_types: ['school', 'community library', 'shelter'],
        prep: [
          'Wipe away surface dust and let dry thoroughly',
          'Check for protruding nails or sharp splinters',
          'Tap any loose corner slat firmly into place',
        ],
        not_if: ['Visible mould or damp rot', 'Active termite bore holes'],
      },
      est_value_inr: null,
      co2e_saved_kg: 2.4,
      co2_basis: 'Full reuse avoids virgin timber production (mass x emission factor).',
    },
    {
      path: 'sell',
      score: cap(0.68 * multSell),
      why: [
        'Clean wooden crates have steady resale demand among local craft refurbishers.',
        'Good condition (78%) keeps resale value near the upper range.',
        'Approximate local second-hand value is Rs. 220 – 360.',
      ],
      details: {
        tips: [
          'Photograph all four sides in bright daylight',
          'Mention approximate length, width, and height in cm',
          'Note minor surface scratches honestly so buyers know what to expect',
        ],
        suggested_title: 'Sturdy vintage pine wooden crate',
        suggested_description:
          'Lightly weathered pine wooden storage crate with solid slats and minor surface scratches, ready for shelving, books, or decor.',
      },
      est_value_inr: [220, 360],
      co2e_saved_kg: 2.4,
      co2_basis: 'Resale extends product life and avoids manufacturing a replacement item.',
    },
    {
      path: 'recycle',
      score: cap(0.45 * multRecycle),
      why: [
        'Untreated pine wood and steel nails can be separated into dry wood and metal streams.',
        'Best saved as a fallback if structural joints deteriorate.',
      ],
      details: {
        stream: 'dry waste / wood & scrap metal',
        prep: [
          'Keep the crate dry and free of wet food waste',
          'Pull or flatten any loose nails before drop-off',
          'Break down bulky slats only if requested by your local collector',
        ],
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
