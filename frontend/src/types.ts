/** TypeScript types mirroring SecondLife AI backend Pydantic schemas. */

export type ImageQuality = 'good' | 'blurry' | 'dark' | 'no_object';

export type HazardLevel = 'none' | 'warn' | 'block';

export type LadderLevel = 'repair' | 'reuse' | 'repurpose' | 'upcycle';

export interface Defect {
  type: string;
  severity: number;
  location: string;
}

export interface ConditionReport {
  object: string;
  category: string;
  materials: string[];
  defects: Defect[];
  damage_score: number;
  confidence: number;
  image_quality: ImageQuality;
  hazard_hints: string[];
}

export interface HazardResult {
  level: HazardLevel;
  matches: string[];
  messages: string[];
  guidance: string[];
}

export interface UserProfile {
  budget_inr: number;
  tools: string[];
  skill: number; // 0 = Beginner, 1 = Intermediate, 2 = Advanced
  time_hours: number;
  preferences: string[];
  owned_materials: string[];
  forbidden_tools: string[];
}

export interface MaterialQty {
  material_id: string;
  qty: number;
}

export interface Idea {
  id: string;
  title: string;
  summary: string;
  ladder_level: LadderLevel;
  tools_needed: string[];
  skill_level: number;
  materials: MaterialQty[];
  est_hours: number;
  tags: string[];
  source_card_ids: string[];
  quality: number;
  cost_lo?: number;
  cost_hi?: number;
}

export interface RankedIdea {
  idea: Idea;
  score: number;
  feature_scores: Record<string, number>;
  why: string[];
  cost_lo?: number;
  cost_hi?: number;
}

export interface RejectedIdea {
  id?: string;
  title?: string;
  idea?: Partial<Idea>;
  reason?: string;
  reasons?: string[];
}

export interface PlanStep {
  n: number;
  text: string;
  tools: string[];
  minutes: number;
  safety: string;
}

export interface BomLine {
  material_id: string;
  name: string;
  qty: number;
  unit_cost_lo: number;
  unit_cost_hi: number;
  owned: boolean;
}

export interface Plan {
  idea_id: string;
  title?: string;
  steps: PlanStep[];
  bom: BomLine[];
  cost_lo: number;
  cost_hi: number;
  co2e_saved_kg: number;
  co2_basis?: string;
  difficulty: string;
  total_hours: number;
  safety_notes: string[];
  disclaimer: string;
}

export interface AnalyzeResponse {
  item_id: string;
  session_id: string;
  condition: ConditionReport;
  hazard: HazardResult;
  retake?: boolean;
}

export interface IdeasResponse {
  ideas: RankedIdea[];
  rejected?: RejectedIdea[];
  rejected_ideas?: RejectedIdea[];
}

export interface PlanResponse {
  plan_id: string;
  plan: Plan;
}

export interface RefineResponse {
  profile: UserProfile;
  reply: string;
  ranked: RankedIdea[];
  rejected?: RejectedIdea[];
  message?: string | null;
}

export interface FeedbackResponse {
  status: string;
  session_id?: string;
  mean_rating?: number;
  weights?: Record<string, number>;
  updated_weights?: Record<string, number> | number[];
}

export interface HistoryItem {
  id: string;
  item_id?: string;
  plan_id?: string;
  idea_id?: string;
  session_id?: string;
  image_path?: string;
  object?: string;
  idea_title?: string;
  title?: string;
  condition?: ConditionReport;
  hazard?: HazardResult;
  cost_lo?: number;
  cost_hi?: number;
  co2e_saved_kg?: number;
  created_at: string;
}

export interface HistoryTotals {
  plans_made?: number;
  co2e_saved_kg?: number;
  max_spent_inr?: number;
  rs_max_spent?: number;
}

export interface HistoryResponse {
  items: HistoryItem[];
  totals?: HistoryTotals;
}
