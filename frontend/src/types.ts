/** TypeScript types mirroring SecondLife AI backend Pydantic schemas (Phase 1 & Phase 2). */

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
  steps: PlanStep[];
  bom: BomLine[];
  cost_lo: number;
  cost_hi: number;
  co2e_saved_kg: number;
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

export type PlanResponse = Plan;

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

/* ---------------- Phase 2: Auth, Circular Path Advisor, Listings, Offers & Impact ---------------- */

export type UserRole = 'citizen' | 'partner' | 'admin';

export type OrgType = 'ngo' | 'recycler' | 'buyer';

export interface User {
  id: string;
  email: string;
  name?: string;
  role: UserRole;
  org_name?: string | null;
  org_type?: OrgType | null;
  city: string;
  verified: boolean;
  created_at?: string;
}

export interface AuthResponse {
  access_token: string;
  token_type?: string;
  token?: string;
  user: User;
}

export interface RegisterPayload {
  email: string;
  password: string;
  name: string;
  role: 'citizen' | 'partner';
  org_name?: string;
  org_type?: OrgType;
  city: string;
}

export interface LoginPayload {
  email: string;
  password: string;
}

export type PathName = 'make' | 'donate' | 'sell' | 'recycle';

export type PathGoal = 'money' | 'help' | 'eco' | 'creative' | 'balanced';

export interface PathDetails {
  accepting_org_types?: string[];
  prep?: string[];
  not_if?: string[];
  tips?: string[];
  suggested_title?: string;
  suggested_description?: string;
  stream?: string;
  guidance?: string[];
  hazard_guidance?: string[];
}

export interface PathGuidance {
  accepting_org_types: string[];
  donate_prep: string[];
  donate_not_if: string[];
  recycle_stream: string;
  recycle_prep: string[];
  sell_tips: string[];
}

export interface PathResult {
  path: PathName;
  score: number;
  recommended?: boolean;
  why: string[];
  value_band_inr?: [number, number] | number[] | null;
  co2e_saved_kg?: number;
  co2_basis?: string;
  /** Optional legacy/mock fallback container; backend returns guidance at top level. */
  details?: PathDetails;
  est_value_inr?: [number, number] | number[] | null;
}

export interface PathAdvice {
  item_id: string;
  goal: PathGoal;
  city?: string | null;
  category: string;
  condition_label: ConditionLabel;
  damage_score: number;
  safe_mode: boolean;
  hazard: HazardResult;
  hazard_guidance: string[];
  recommended_path: PathName;
  paths: PathResult[];
  suggested_title: string;
  suggested_description: string;
  guidance: PathGuidance;
}

export type ListingPath = 'donate' | 'sell' | 'recycle';

export type ConditionLabel = 'good' | 'fair' | 'poor';

export type ListingStatus = 'open' | 'claimed' | 'completed' | 'cancelled';

export interface CreateListingPayload {
  item_id: string;
  path: ListingPath;
  title: string;
  description: string;
  city: string;
  price_expected_inr?: number | null;
}

export interface Listing {
  id: string;
  user_id?: string;
  item_id: string;
  path: ListingPath;
  title: string;
  description: string;
  category: string;
  condition_label: ConditionLabel;
  city: string;
  price_expected_inr?: number | null;
  status: ListingStatus;
  claimed_offer_id?: string | null;
  offers_count?: number;
  created_at: string;
}

export type OfferStatus = 'pending' | 'accepted' | 'rejected';

export interface CreateOfferPayload {
  message: string;
  offer_price_inr?: number | null;
  contact_note: string;
}

export interface Offer {
  id: string;
  listing_id: string;
  listing_title?: string;
  listing_path?: ListingPath;
  listing_city?: string;
  listing_status?: ListingStatus | string;
  city?: string;
  partner_id?: string | null;
  buyer_first_name?: string | null;
  partner_name?: string;
  org_name?: string;
  org_type?: OrgType;
  message: string;
  offer_price_inr?: number | null;
  contact_note?: string | null;
  status: OfferStatus;
  created_at: string;
}

export interface ImpactSummary {
  plans_made: number;
  donated: number;
  sold: number;
  recycled: number;
  co2e_saved_kg_total: number;
  inr_value_total: number;
}

/* ---------------- Phase 3: Public Marketplace ---------------- */

export type FairPriceLabel = 'good_deal' | 'fair' | 'high';

export type MarketSort = 'new' | 'price_asc' | 'price_desc';

export interface MarketItem {
  id: string;
  title: string;
  description: string;
  category: string;
  condition_label: ConditionLabel;
  city: string;
  price_expected_inr: number | null;
  seller_first_name: string;
  created_at: string;
  image_url: string;
  fair_band: [number, number] | number[];
  fair_price_label: FairPriceLabel | null;
  already_requested?: boolean;
}

export interface MarketResponse {
  items: MarketItem[];
  total: number;
}

export interface MarketQueryParams {
  query?: string;
  category?: string;
  city?: string;
  max_price?: number;
  condition?: string;
  sort?: MarketSort;
  limit?: number;
  offset?: number;
}

export interface BuyRequestPayload {
  message: string;
  offer_price_inr?: number | null;
  contact_note: string;
}

export interface ChangePasswordPayload {
  current_password: string;
  new_password: string;
}

export interface ChangePasswordResponse {
  status: string;
  detail?: string;
  access_token?: string;
  token_type?: string;
}

export interface ForgotPasswordPayload {
  email: string;
}

export interface ForgotPasswordResponse {
  message: string;
}

export interface ResetPasswordPayload {
  token: string;
  new_password: string;
}

export interface ResetPasswordResponse {
  status: string;
  message: string;
}
