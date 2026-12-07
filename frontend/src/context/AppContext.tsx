import { createContext, useContext, useState } from 'react';
import type { ReactNode } from 'react';
import { getSessionId } from '../api';
import type {
  AnalyzeResponse,
  ConditionReport,
  HazardResult,
  ListingPath,
  PathAdvice,
  PathGoal,
  Plan,
  RankedIdea,
  RejectedIdea,
  UserProfile,
} from '../types';

const ITEM_ID_STORAGE_KEY = 'secondlife_item_id';
const PATH_GOAL_STORAGE_KEY = 'secondlife_path_goal';
const VALID_PATH_GOALS: PathGoal[] = ['balanced', 'money', 'help', 'eco', 'creative'];

function readStoredItemId(): string | null {
  try {
    const raw = window.localStorage.getItem(ITEM_ID_STORAGE_KEY);
    return raw && raw.trim() ? raw.trim() : null;
  } catch {
    return null;
  }
}

function writeStoredItemId(id: string | null): void {
  try {
    if (id && id.trim()) {
      window.localStorage.setItem(ITEM_ID_STORAGE_KEY, id.trim());
    } else {
      window.localStorage.removeItem(ITEM_ID_STORAGE_KEY);
    }
  } catch {
    // Ignore localStorage failures in restricted environments
  }
}

function readStoredPathGoal(): PathGoal {
  try {
    const raw = window.localStorage.getItem(PATH_GOAL_STORAGE_KEY);
    if (raw && VALID_PATH_GOALS.includes(raw as PathGoal)) {
      return raw as PathGoal;
    }
  } catch {
    // Ignore localStorage failures
  }
  return 'balanced';
}

function writeStoredPathGoal(goal: PathGoal): void {
  try {
    window.localStorage.setItem(PATH_GOAL_STORAGE_KEY, goal);
  } catch {
    // Ignore localStorage failures
  }
}

export const DEFAULT_PROFILE: UserProfile = {
  budget_inr: 300,
  tools: [],
  skill: 0,
  time_hours: 2,
  preferences: [],
  owned_materials: [],
  forbidden_tools: [],
};

export interface ListingDraft {
  title: string;
  description: string;
  city?: string;
  priceExpectedInr: string;
}

interface AppContextValue {
  sessionId: string;
  itemId: string | null;
  selectedFile: File | null;
  imagePreviewUrl: string | null;
  condition: ConditionReport | null;
  hazard: HazardResult | null;
  retake: boolean;
  profile: UserProfile;
  rankedIdeas: RankedIdea[];
  rejectedIdeas: RejectedIdea[];
  selectedIdea: RankedIdea | null;
  selectedPlan: Plan | null;
  pathGoal: PathGoal;
  pathAdvice: PathAdvice | null;
  pathDrafts: Partial<Record<ListingPath, ListingDraft>>;
  setSelectedFile: (file: File | null) => void;
  setImagePreviewUrl: (url: string | null) => void;
  setAnalysisResult: (result: AnalyzeResponse) => void;
  clearAnalysis: () => void;
  setProfile: (profile: UserProfile) => void;
  setIdeasResult: (ideas: RankedIdea[], rejected?: RejectedIdea[]) => void;
  setRankedIdeas: (ideas: RankedIdea[]) => void;
  setSelectedIdea: (idea: RankedIdea | null) => void;
  setSelectedPlan: (plan: Plan | null) => void;
  setPathGoal: (goal: PathGoal) => void;
  setPathAdvice: (advice: PathAdvice | null) => void;
  setPathDraft: (path: ListingPath, draft: ListingDraft) => void;
  clearPathDraft: (path: ListingPath) => void;
}

const AppContext = createContext<AppContextValue | undefined>(undefined);

/** Shared state provider across Upload, Paths, Profile, Results, Plan, and History routes. */
export function AppProvider({ children }: { children: ReactNode }) {
  const [sessionId, setSessionId] = useState<string>(() => getSessionId());
  const [itemId, setItemIdState] = useState<string | null>(() => readStoredItemId());
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [imagePreviewUrl, setImagePreviewUrl] = useState<string | null>(null);
  const [condition, setCondition] = useState<ConditionReport | null>(null);
  const [hazard, setHazard] = useState<HazardResult | null>(null);
  const [retake, setRetake] = useState<boolean>(false);
  const [profile, setProfile] = useState<UserProfile>(DEFAULT_PROFILE);
  const [rankedIdeas, setRankedIdeas] = useState<RankedIdea[]>([]);
  const [rejectedIdeas, setRejectedIdeas] = useState<RejectedIdea[]>([]);
  const [selectedIdea, setSelectedIdea] = useState<RankedIdea | null>(null);
  const [selectedPlan, setSelectedPlan] = useState<Plan | null>(null);
  const [pathGoal, setPathGoalState] = useState<PathGoal>(() => readStoredPathGoal());
  const [pathAdvice, setPathAdvice] = useState<PathAdvice | null>(null);
  const [pathDrafts, setPathDrafts] = useState<Partial<Record<ListingPath, ListingDraft>>>({});

  function setItemId(nextId: string | null) {
    setItemIdState(nextId);
    writeStoredItemId(nextId);
  }

  function setPathGoal(goal: PathGoal) {
    setPathGoalState(goal);
    writeStoredPathGoal(goal);
  }

  function setAnalysisResult(result: AnalyzeResponse) {
    setSessionId(result.session_id || getSessionId());
    setItemId(result.item_id);
    setCondition(result.condition);
    setHazard(result.hazard);
    setRetake(Boolean(result.retake));
    setRankedIdeas([]);
    setRejectedIdeas([]);
    setSelectedIdea(null);
    setSelectedPlan(null);
    setPathGoal('balanced');
    setPathAdvice(null);
    setPathDrafts({});
  }

  function clearAnalysis() {
    setItemId(null);
    setCondition(null);
    setHazard(null);
    setRetake(false);
    setRankedIdeas([]);
    setRejectedIdeas([]);
    setSelectedIdea(null);
    setSelectedPlan(null);
    setPathGoal('balanced');
    setPathAdvice(null);
    setPathDrafts({});
  }

  function setIdeasResult(ideas: RankedIdea[], rejected: RejectedIdea[] = []) {
    setRankedIdeas(ideas);
    setRejectedIdeas(rejected);
    setSelectedIdea(null);
    setSelectedPlan(null);
  }

  function setPathDraft(path: ListingPath, draft: ListingDraft) {
    setPathDrafts((prev) => ({ ...prev, [path]: draft }));
  }

  function clearPathDraft(path: ListingPath) {
    setPathDrafts((prev) => {
      if (!(path in prev)) return prev;
      const next = { ...prev };
      delete next[path];
      return next;
    });
  }

  return (
    <AppContext.Provider
      value={{
        sessionId,
        itemId,
        selectedFile,
        imagePreviewUrl,
        condition,
        hazard,
        retake,
        profile,
        rankedIdeas,
        rejectedIdeas,
        selectedIdea,
        selectedPlan,
        pathGoal,
        pathAdvice,
        pathDrafts,
        setSelectedFile,
        setImagePreviewUrl,
        setAnalysisResult,
        clearAnalysis,
        setProfile,
        setIdeasResult,
        setRankedIdeas,
        setSelectedIdea,
        setSelectedPlan,
        setPathGoal,
        setPathAdvice,
        setPathDraft,
        clearPathDraft,
      }}
    >
      {children}
    </AppContext.Provider>
  );
}

/** Hook to read and update shared SecondLife AI workflow state. */
export function useAppState(): AppContextValue {
  const ctx = useContext(AppContext);
  if (!ctx) {
    throw new Error('useAppState must be used inside AppProvider.');
  }
  return ctx;
}
