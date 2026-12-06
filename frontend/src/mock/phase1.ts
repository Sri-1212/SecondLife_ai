import type {
  AnalyzeResponse,
  FeedbackResponse,
  HistoryResponse,
  IdeasResponse,
  Plan,
  RankedIdea,
  RefineResponse,
  UserProfile,
} from '../types';

const MOCK_RANKED_IDEAS: RankedIdea[] = [
  {
    idea: {
      id: 'idea-desk-organiser',
      title: 'Sanded Desk Caddy & Book Box',
      summary:
        'Sand rough edges, tighten the corner joint, and finish with a natural beeswax or water-based seal for desk storage.',
      ladder_level: 'repair',
      tools_needed: ['hammer', 'sandpaper'],
      skill_level: 0,
      materials: [
        { material_id: 'sandpaper_sheet', qty: 2 },
        { material_id: 'wood_glue', qty: 1 },
      ],
      est_hours: 1.5,
      tags: ['storage', 'minimal', 'functional'],
      source_card_ids: ['kb-wood-01'],
      quality: 0.9,
      cost_lo: 60,
      cost_hi: 140,
    },
    score: 0.89,
    feature_scores: { f_b: 1, f_t: 0.9, f_s: 1, f_p: 0.8, f_r: 1, f_e: 0.7, f_q: 0.9 },
    why: [
      'Fits comfortably within your Rs. 300 budget.',
      'Beginner-friendly repair keeping the original structure intact.',
      'High reuse-ladder priority with minimal extra materials.',
    ],
    cost_lo: 60,
    cost_hi: 140,
  },
  {
    idea: {
      id: 'idea-herb-planter',
      title: 'Balcony Herb Planter Box',
      summary:
        'Line the inside with breathable garden fabric or reused plastic sheet and use it for kitchen herbs.',
      ladder_level: 'repurpose',
      tools_needed: ['scissors', 'sandpaper'],
      skill_level: 0,
      materials: [{ material_id: 'sandpaper_sheet', qty: 1 }],
      est_hours: 1.0,
      tags: ['plants', 'decor'],
      source_card_ids: ['kb-wood-04'],
      quality: 0.82,
      cost_lo: 40,
      cost_hi: 110,
    },
    score: 0.81,
    feature_scores: { f_b: 1, f_t: 0.8, f_s: 1, f_p: 0.75, f_r: 0.8, f_e: 0.75, f_q: 0.82 },
    why: [
      'Quick 1-hour project using simple household tools.',
      'Low material cost and great for balconies or windowsills.',
    ],
    cost_lo: 40,
    cost_hi: 110,
  },
  {
    idea: {
      id: 'idea-wall-shelf',
      title: 'Entryway Key & Mail Shelf',
      summary:
        'Mount the crate horizontally on a wall and add two small screw hooks underneath for keys and tote bags.',
      ladder_level: 'upcycle',
      tools_needed: ['screwdriver', 'sandpaper'],
      skill_level: 1,
      materials: [
        { material_id: 'wood_screws', qty: 4 },
        { material_id: 'sandpaper_sheet', qty: 1 },
      ],
      est_hours: 2.0,
      tags: ['storage', 'decor', 'functional'],
      source_card_ids: ['kb-wood-09'],
      quality: 0.78,
      cost_lo: 90,
      cost_hi: 180,
    },
    score: 0.74,
    feature_scores: { f_b: 0.9, f_t: 0.7, f_s: 0.8, f_p: 0.7, f_r: 0.7, f_e: 0.7, f_q: 0.78 },
    why: [
      'Turns an unused crate into practical wall storage.',
      'Distinct from floor/tabletop storage options.',
    ],
    cost_lo: 90,
    cost_hi: 180,
  },
];

export async function mockAnalyze(file: File, sessionId: string): Promise<AnalyzeResponse> {
  const name = file.name.toLowerCase();

  if (
    name.includes('battery') ||
    name.includes('power') ||
    name.includes('bank') ||
    name.includes('hazard') ||
    name.includes('block') ||
    name.includes('chemical') ||
    name.includes('crt')
  ) {
    return {
      item_id: 'item-hazard-block-1',
      session_id: sessionId,
      condition: {
        object: 'swollen lithium power bank',
        category: 'electronics',
        materials: ['lithium-ion battery', 'abs plastic'],
        defects: [{ type: 'swelling', severity: 0.9, location: 'outer casing' }],
        damage_score: 0.9,
        confidence: 0.95,
        image_quality: 'good',
        hazard_hints: ['lithium-ion cell', 'swollen battery'],
      },
      hazard: {
        level: 'block',
        matches: ['lithium-ion battery'],
        messages: [
          'Damaged lithium-ion batteries carry fire and toxic chemical risks.',
          'DIY disassembly, donation, and resale are unsafe for this item.',
        ],
        guidance: [
          'Do not puncture, crush, or attempt to open the casing.',
          'Tape over exposed USB ports and store in a cool, dry non-flammable container.',
          'Drop off at an authorised e-waste or hazardous waste collection point.',
        ],
      },
      retake: false,
    };
  }

  if (name.includes('glass') || name.includes('jar')) {
    return {
      item_id: 'item-glass-jar-1',
      session_id: sessionId,
      condition: {
        object: 'glass mason jar',
        category: 'glassware',
        materials: ['clear glass', 'tinplate lid'],
        defects: [{ type: 'stain', severity: 0.22, location: 'label residue on side' }],
        damage_score: 0.08,
        confidence: 0.92,
        image_quality: 'good',
        hazard_hints: [],
      },
      hazard: {
        level: 'none',
        matches: [],
        messages: [],
        guidance: [],
      },
      retake: false,
    };
  }

  if (name.includes('plastic') || name.includes('bottle')) {
    return {
      item_id: 'item-plastic-bottle-1',
      session_id: sessionId,
      condition: {
        object: 'clear PET plastic bottle',
        category: 'plastic',
        materials: ['PET plastic', 'HDPE cap'],
        defects: [{ type: 'dent', severity: 0.3, location: 'middle wall' }],
        damage_score: 0.12,
        confidence: 0.9,
        image_quality: 'good',
        hazard_hints: [],
      },
      hazard: {
        level: 'none',
        matches: [],
        messages: [],
        guidance: [],
      },
      retake: false,
    };
  }

  return {
    item_id: 'item-wooden-crate-1',
    session_id: sessionId,
    condition: {
      object: 'wooden storage crate',
      category: 'wood',
      materials: ['pine wood', 'steel nails'],
      defects: [
        { type: 'scratch', severity: 0.35, location: 'top slats' },
        { type: 'loose_joint', severity: 0.25, location: 'right corner' },
      ],
      damage_score: 0.22,
      confidence: 0.93,
      image_quality: 'good',
      hazard_hints: [],
    },
    hazard: {
      level: 'none',
      matches: [],
      messages: [],
      guidance: [],
    },
    retake: false,
  };
}

export async function mockGetIdeas(
  _itemId: string,
  _profile: UserProfile,
): Promise<IdeasResponse> {
  return {
    ideas: MOCK_RANKED_IDEAS,
    rejected: [
      {
        id: 'idea-lathe-bowl',
        title: 'Turned Wood Decorative Bowl',
        reasons: ['Requires advanced woodworking lathe outside your tool list.'],
      },
    ],
  };
}

export async function mockGetPlan(
  _itemId: string,
  ideaId: string,
  _profile: UserProfile,
): Promise<Plan> {
  const chosen =
    MOCK_RANKED_IDEAS.find((item) => item.idea.id === ideaId)?.idea ?? MOCK_RANKED_IDEAS[0].idea;
  return {
    idea_id: chosen.id,
    steps: [
      {
        n: 1,
        text: 'Brush away dust and inspect for any loose or protruding nails.',
        tools: ['hammer'],
        minutes: 15,
        safety: 'Wear sturdy gloves when checking corners.',
      },
      {
        n: 2,
        text: 'Sand rough wood surfaces along the grain until smooth.',
        tools: ['sandpaper'],
        minutes: 30,
        safety: 'Wear a dust mask in a ventilated area.',
      },
      {
        n: 3,
        text: 'Apply wood glue to the loose corner joint and wipe away excess.',
        tools: [],
        minutes: 25,
        safety: 'Allow glue to cure fully before loading heavy items.',
      },
    ],
    bom: [
      {
        material_id: 'sandpaper_sheet',
        name: 'Medium grit sandpaper (2 sheets)',
        qty: 2,
        unit_cost_lo: 15,
        unit_cost_hi: 30,
        owned: false,
      },
      {
        material_id: 'wood_glue',
        name: 'Wood glue (small bottle)',
        qty: 1,
        unit_cost_lo: 45,
        unit_cost_hi: 80,
        owned: false,
      },
    ],
    cost_lo: chosen.cost_lo ?? 60,
    cost_hi: chosen.cost_hi ?? 140,
    co2e_saved_kg: 2.4,
    difficulty: chosen.skill_level === 0 ? 'Beginner' : 'Intermediate',
    total_hours: chosen.est_hours,
    safety_notes: ['Sand in a well-ventilated spot and keep nails away from edges.'],
    disclaimer: 'Costs are indicative local hardware estimates; always inspect structural joints.',
  };
}

export async function mockRefine(
  itemId: string,
  message: string,
  profile: UserProfile,
): Promise<RefineResponse> {
  const ideasResp = await mockGetIdeas(itemId, profile);
  return {
    profile,
    reply: `Adjusted recommendations for "${message}".`,
    ranked: ideasResp.ideas,
    rejected: ideasResp.rejected,
  };
}

export async function mockSendFeedback(): Promise<FeedbackResponse> {
  return {
    status: 'ok',
    mean_rating: 4.5,
  };
}

export async function mockGetHistory(sessionId: string): Promise<HistoryResponse> {
  return {
    items: [
      {
        id: 'hist-1',
        item_id: 'item-wooden-crate-1',
        plan_id: 'plan-demo-1',
        idea_id: 'idea-desk-organiser',
        session_id: sessionId,
        object: 'wooden storage crate',
        idea_title: 'Sanded Desk Caddy & Book Box',
        cost_lo: 60,
        cost_hi: 140,
        co2e_saved_kg: 2.4,
        created_at: new Date().toISOString(),
      },
    ],
    totals: {
      plans_made: 1,
      co2e_saved_kg: 2.4,
      max_spent_inr: 140,
    },
  };
}
