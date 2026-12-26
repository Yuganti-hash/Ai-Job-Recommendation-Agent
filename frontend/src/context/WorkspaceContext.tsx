import { createContext, useCallback, useMemo, useState, type ReactNode } from 'react';
import type {
  AIAnalysisResponse,
  RecommendationResponse,
  ResumeUploadResponse,
} from '../types/api';

const STORAGE_KEYS = {
  resumeId: 'careerlens_active_resume_id',
  resumeFilename: 'careerlens_active_resume_filename',
  skillCount: 'careerlens_active_skill_count',
  uploadedAt: 'careerlens_active_uploaded_at',
} as const;

function readStoredResumeId(): number | null {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEYS.resumeId);
    if (!raw) return null;
    const parsed = Number.parseInt(raw, 10);
    return Number.isInteger(parsed) && parsed > 0 ? parsed : null;
  } catch {
    return null;
  }
}

function readStoredString(key: string): string | null {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

function readStoredNumber(key: string): number | null {
  try {
    const raw = window.localStorage.getItem(key);
    if (!raw) return null;
    const parsed = Number(raw);
    return Number.isFinite(parsed) ? parsed : null;
  } catch {
    return null;
  }
}

export interface WorkspaceContextValue {
  activeResumeId: number | null;
  activeResumeFilename: string | null;
  activeSkillCount: number | null;
  activeUploadedAt: string | null;
  lastUploadResult: ResumeUploadResponse | null;
  lastRecommendations: RecommendationResponse | null;
  lastAnalysis: AIAnalysisResponse | null;
  setActiveResumeFromUpload: (result: ResumeUploadResponse) => void;
  setActiveResumeIdManually: (resumeId: number | null) => void;
  setLastRecommendations: (data: RecommendationResponse | null) => void;
  setLastAnalysis: (data: AIAnalysisResponse | null) => void;
  clearWorkspace: () => void;
}

export const WorkspaceContext = createContext<WorkspaceContextValue | null>(null);

/**
 * Privacy-safe workspace state:
 * Persists ONLY non-sensitive resume session metadata (ID, safe generated UUID filename,
 * skill count, upload timestamp) in localStorage. Never stores candidate email,
 * candidate name, raw resume text, or API secrets.
 */
export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const [activeResumeId, setActiveResumeId] = useState<number | null>(() => readStoredResumeId());
  const [activeResumeFilename, setActiveResumeFilename] = useState<string | null>(() =>
    readStoredString(STORAGE_KEYS.resumeFilename),
  );
  const [activeSkillCount, setActiveSkillCount] = useState<number | null>(() =>
    readStoredNumber(STORAGE_KEYS.skillCount),
  );
  const [activeUploadedAt, setActiveUploadedAt] = useState<string | null>(() =>
    readStoredString(STORAGE_KEYS.uploadedAt),
  );

  // Kept strictly in React memory (never written to localStorage).
  const [lastUploadResult, setLastUploadResult] = useState<ResumeUploadResponse | null>(null);
  const [lastRecommendations, setLastRecommendations] = useState<RecommendationResponse | null>(
    null,
  );
  const [lastAnalysis, setLastAnalysis] = useState<AIAnalysisResponse | null>(null);

  const setActiveResumeFromUpload = useCallback((result: ResumeUploadResponse) => {
    const skillCount = result.extracted_skills.technical_skills.length;
    const nowIso = new Date().toISOString();

    setActiveResumeId(result.resume_id);
    setActiveResumeFilename(result.filename);
    setActiveSkillCount(skillCount);
    setActiveUploadedAt(nowIso);
    setLastUploadResult(result);
    setLastRecommendations(null);
    setLastAnalysis(null);

    try {
      window.localStorage.setItem(STORAGE_KEYS.resumeId, String(result.resume_id));
      window.localStorage.setItem(STORAGE_KEYS.resumeFilename, result.filename);
      window.localStorage.setItem(STORAGE_KEYS.skillCount, String(skillCount));
      window.localStorage.setItem(STORAGE_KEYS.uploadedAt, nowIso);
    } catch {
      // Ignore storage quota / privacy mode errors cleanly.
    }
  }, []);

  const setActiveResumeIdManually = useCallback((resumeId: number | null) => {
    setActiveResumeId(resumeId);
    setActiveResumeFilename(null);
    setActiveSkillCount(null);
    setActiveUploadedAt(null);
    setLastUploadResult(null);
    setLastRecommendations(null);
    setLastAnalysis(null);

    try {
      if (resumeId && resumeId > 0) {
        window.localStorage.setItem(STORAGE_KEYS.resumeId, String(resumeId));
      } else {
        window.localStorage.removeItem(STORAGE_KEYS.resumeId);
      }
      window.localStorage.removeItem(STORAGE_KEYS.resumeFilename);
      window.localStorage.removeItem(STORAGE_KEYS.skillCount);
      window.localStorage.removeItem(STORAGE_KEYS.uploadedAt);
    } catch {
      // Ignore storage errors cleanly.
    }
  }, []);

  const clearWorkspace = useCallback(() => {
    setActiveResumeId(null);
    setActiveResumeFilename(null);
    setActiveSkillCount(null);
    setActiveUploadedAt(null);
    setLastUploadResult(null);
    setLastRecommendations(null);
    setLastAnalysis(null);

    try {
      Object.values(STORAGE_KEYS).forEach((key) => window.localStorage.removeItem(key));
    } catch {
      // Ignore storage errors cleanly.
    }
  }, []);

  const value = useMemo<WorkspaceContextValue>(
    () => ({
      activeResumeId,
      activeResumeFilename,
      activeSkillCount,
      activeUploadedAt,
      lastUploadResult,
      lastRecommendations,
      lastAnalysis,
      setActiveResumeFromUpload,
      setActiveResumeIdManually,
      setLastRecommendations,
      setLastAnalysis,
      clearWorkspace,
    }),
    [
      activeResumeId,
      activeResumeFilename,
      activeSkillCount,
      activeUploadedAt,
      lastUploadResult,
      lastRecommendations,
      lastAnalysis,
      setActiveResumeFromUpload,
      setActiveResumeIdManually,
      clearWorkspace,
    ],
  );

  return <WorkspaceContext.Provider value={value}>{children}</WorkspaceContext.Provider>;
}
