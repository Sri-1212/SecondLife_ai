import { createContext, useContext, useState } from 'react';
import type { ReactNode } from 'react';
import { getSessionId } from '../api';
import type {
  AnalyzeResponse,
  ConditionReport,
  HazardResult,
  PlanResponse,
  RankedIdea,
  UserProfile,
} from '../types';

export const DEFAULT_PROFILE: UserProfile = {
  budget_inr: 300,
  tools: [],
  skill: 0,
  time_hours: 2,
  preferences: [],
  owned_materials: [],
  forbidden_tools: [],
};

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
  selectedPlan: PlanResponse | null;
  setSelectedFile: (file: File | null) => void;
  setImagePreviewUrl: (url: string | null) => void;
  setAnalysisResult: (result: AnalyzeResponse) => void;
  clearAnalysis: () => void;
  setProfile: (profile: UserProfile) => void;
  setRankedIdeas: (ideas: RankedIdea[]) => void;
  setSelectedPlan: (plan: PlanResponse | null) => void;
}

const AppContext = createContext<AppContextValue | undefined>(undefined);

/** Shared state provider across Upload, Profile, Results, Plan, and History routes. */
export function AppProvider({ children }: { children: ReactNode }) {
  const [sessionId, setSessionId] = useState<string>(() => getSessionId());
  const [itemId, setItemId] = useState<string | null>(null);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [imagePreviewUrl, setImagePreviewUrl] = useState<string | null>(null);
  const [condition, setCondition] = useState<ConditionReport | null>(null);
  const [hazard, setHazard] = useState<HazardResult | null>(null);
  const [retake, setRetake] = useState<boolean>(false);
  const [profile, setProfile] = useState<UserProfile>(DEFAULT_PROFILE);
  const [rankedIdeas, setRankedIdeas] = useState<RankedIdea[]>([]);
  const [selectedPlan, setSelectedPlan] = useState<PlanResponse | null>(null);

  function setAnalysisResult(result: AnalyzeResponse) {
    setSessionId(result.session_id || getSessionId());
    setItemId(result.item_id);
    setCondition(result.condition);
    setHazard(result.hazard);
    setRetake(Boolean(result.retake));
    setRankedIdeas([]);
    setSelectedPlan(null);
  }

  function clearAnalysis() {
    setItemId(null);
    setCondition(null);
    setHazard(null);
    setRetake(false);
    setRankedIdeas([]);
    setSelectedPlan(null);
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
        selectedPlan,
        setSelectedFile,
        setImagePreviewUrl,
        setAnalysisResult,
        clearAnalysis,
        setProfile,
        setRankedIdeas,
        setSelectedPlan,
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
