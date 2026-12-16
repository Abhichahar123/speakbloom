import type {
  AnalyzeResponse,
  DemoAttempt,
  DemoScenario,
  EvaluateResponse,
  Improvement,
  Lesson,
  Preferences,
  SkillId,
  SkillState,
} from "../types/api";

/**
 * The coaching session as a pure state machine.
 *
 *   welcome → speak → review → feedback → practice (record → review → result) → …
 *
 * Every action that completes an async request carries the `sessionId` it was
 * started in, and lesson updates carry the lesson revision they were based on,
 * so a late response can never overwrite newer state.
 */

export const QUESTION = "Tell me about yourself.";

export type Mode = { kind: "live" } | { kind: "demo"; scenario: DemoScenario };

export type AttemptStage =
  | { stage: "record" }
  | { stage: "review"; heard: string | null; draft: string; scripted: boolean }
  | { stage: "result"; result: EvaluateResponse; previous: Lesson };

export type Phase =
  | { step: "welcome" }
  | { step: "speak" }
  | { step: "review"; heard: string | null; draft: string; scripted: boolean }
  | { step: "feedback" }
  | { step: "practice"; attempt: AttemptStage };

export interface SessionState {
  id: number;
  mode: Mode;
  preferences: Preferences;
  phase: Phase;
  /** The learner-confirmed answer that was analysed. */
  transcript: string | null;
  analysis: AnalyzeResponse | null;
  lesson: Lesson | null;
  /** Ids of improvements whose lesson finished or was parked in this session. */
  finishedIds: string[];
  /** Skill history for this session. Live sessions start from saved memory; demos start empty. */
  skills: Partial<Record<SkillId, SkillState>>;
  /** Scripted demo attempts already checked, by fixture id. */
  demoUsed: string[];
}

export type SessionAction =
  | { type: "begin"; mode: Mode; preferences: Preferences; skills: Partial<Record<SkillId, SkillState>> }
  | { type: "restart" }
  | { type: "setPreferences"; preferences: Preferences }
  | { type: "transcribed"; sessionId: number; heard: string }
  | { type: "typeInstead" }
  | { type: "editDraft"; draft: string }
  | { type: "backToSpeak" }
  | { type: "analyzed"; sessionId: number; transcript: string; analysis: AnalyzeResponse }
  | { type: "startPractice" }
  | { type: "lessonStarted"; sessionId: number; lesson: Lesson }
  | { type: "lessonAdjusted"; sessionId: number; basedOn: LessonRevision; lesson: Lesson }
  | { type: "attemptTranscribed"; sessionId: number; heard: string }
  | { type: "attemptScripted"; transcript: string }
  | { type: "attemptTypeInstead" }
  | { type: "attemptBack" }
  | { type: "evaluated"; sessionId: number; basedOn: LessonRevision; attempt: string; result: EvaluateResponse }
  | { type: "nextAttempt" }
  | { type: "backToFeedback" }
  | { type: "answerAgain" }
  | { type: "historyCleared" };

export interface LessonRevision {
  lessonId: string;
  attempts: number;
}

export function revisionOf(lesson: Lesson): LessonRevision {
  return { lessonId: lesson.lesson_id, attempts: lesson.attempts };
}

const DEFAULT_PREFERENCES: Preferences = { feedback_depth: "gentle", explanation_language: "en" };

export function initialSession(preferences: Preferences | null = null): SessionState {
  return {
    id: 0,
    mode: { kind: "live" },
    preferences: preferences ?? DEFAULT_PREFERENCES,
    phase: { step: "welcome" },
    transcript: null,
    analysis: null,
    lesson: null,
    finishedIds: [],
    skills: {},
    demoUsed: [],
  };
}

function sameRevision(lesson: Lesson | null, revision: LessonRevision): boolean {
  return lesson !== null && lesson.lesson_id === revision.lessonId && lesson.attempts === revision.attempts;
}

export function sessionReducer(state: SessionState, action: SessionAction): SessionState {
  if ("sessionId" in action && action.sessionId !== state.id) return state; // stale response

  switch (action.type) {
    case "begin": {
      const base = {
        ...initialSession(action.preferences),
        id: state.id + 1,
        mode: action.mode,
        skills: action.skills,
      };
      if (action.mode.kind === "demo") {
        const transcript = action.mode.scenario.initial_transcript;
        return { ...base, phase: { step: "review", heard: transcript, draft: transcript, scripted: true } };
      }
      return { ...base, phase: { step: "speak" } };
    }
    case "restart":
      return { ...initialSession(state.preferences), id: state.id + 1 };
    case "setPreferences":
      // Language and depth change what is shown, never what was heard or analysed.
      return { ...state, preferences: action.preferences };
    case "transcribed":
      if (state.phase.step !== "speak") return state;
      return { ...state, phase: { step: "review", heard: action.heard, draft: action.heard, scripted: false } };
    case "typeInstead":
      if (state.phase.step !== "speak") return state;
      return { ...state, phase: { step: "review", heard: null, draft: "", scripted: false } };
    case "editDraft": {
      const { phase } = state;
      if (phase.step === "review" && !phase.scripted) return { ...state, phase: { ...phase, draft: action.draft } };
      if (phase.step === "practice" && phase.attempt.stage === "review" && !phase.attempt.scripted) {
        return { ...state, phase: { step: "practice", attempt: { ...phase.attempt, draft: action.draft } } };
      }
      return state;
    }
    case "backToSpeak":
      if (state.phase.step !== "review" || state.mode.kind === "demo") return state;
      return { ...state, phase: { step: "speak" } };
    case "analyzed":
      if (state.phase.step !== "review") return state;
      return {
        ...state,
        phase: { step: "feedback" },
        transcript: action.transcript,
        analysis: action.analysis,
        lesson: action.analysis.lesson,
        finishedIds: [],
      };
    case "startPractice":
      if (!state.lesson || state.lesson.status !== "active") return state;
      return { ...state, phase: { step: "practice", attempt: { stage: "record" } } };
    case "lessonStarted":
      return { ...state, lesson: action.lesson, phase: { step: "practice", attempt: { stage: "record" } } };
    case "lessonAdjusted":
      if (!sameRevision(state.lesson, action.basedOn)) return state;
      return { ...state, lesson: action.lesson };
    case "attemptTranscribed":
      if (state.phase.step !== "practice" || state.phase.attempt.stage !== "record") return state;
      return {
        ...state,
        phase: {
          step: "practice",
          attempt: { stage: "review", heard: action.heard, draft: action.heard, scripted: false },
        },
      };
    case "attemptScripted":
      if (state.phase.step !== "practice" || state.phase.attempt.stage !== "record") return state;
      return {
        ...state,
        phase: {
          step: "practice",
          attempt: { stage: "review", heard: action.transcript, draft: action.transcript, scripted: true },
        },
      };
    case "attemptTypeInstead":
      if (state.phase.step !== "practice" || state.phase.attempt.stage !== "record") return state;
      return {
        ...state,
        phase: { step: "practice", attempt: { stage: "review", heard: null, draft: "", scripted: false } },
      };
    case "attemptBack":
      if (state.phase.step !== "practice" || state.phase.attempt.stage !== "review") return state;
      return { ...state, phase: { step: "practice", attempt: { stage: "record" } } };
    case "evaluated": {
      if (state.phase.step !== "practice" || !state.lesson || !sameRevision(state.lesson, action.basedOn)) return state;
      const { result } = action;
      const finished = result.lesson.status !== "active";
      const improvementId = result.lesson.improvement.id;
      const scripted =
        state.phase.attempt.stage === "review" && state.phase.attempt.scripted ? nextScriptedAttempt(state) : null;
      return {
        ...state,
        lesson: result.lesson,
        skills: { ...state.skills, [result.skill_state.skill_id]: result.skill_state },
        finishedIds:
          finished && !state.finishedIds.includes(improvementId)
            ? [...state.finishedIds, improvementId]
            : state.finishedIds,
        demoUsed: scripted ? [...state.demoUsed, scripted.fixture_id] : state.demoUsed,
        phase: { step: "practice", attempt: { stage: "result", result, previous: state.lesson } },
      };
    }
    case "nextAttempt":
      if (!state.lesson || state.lesson.status !== "active" || state.phase.step !== "practice") return state;
      return { ...state, phase: { step: "practice", attempt: { stage: "record" } } };
    case "backToFeedback":
      if (!state.analysis) return state;
      return { ...state, phase: { step: "feedback" } };
    case "historyCleared":
      // Demo history was never saved, so only a live session forgets its skills.
      return state.mode.kind === "live" ? { ...state, skills: {} } : state;
    case "answerAgain":
      if (state.mode.kind === "demo") return state;
      return { ...state, phase: { step: "speak" }, analysis: null, lesson: null, transcript: null, finishedIds: [] };
  }
}

// --- selectors -----------------------------------------------------------------------------

export function activeImprovements(state: SessionState): Improvement[] {
  const analysis = state.analysis;
  if (!analysis) return [];
  const ids = analysis.active_improvement_ids[state.preferences.feedback_depth];
  return ids.flatMap((id) => analysis.improvements.filter((improvement) => improvement.id === id));
}

export function savedForLater(state: SessionState): Improvement[] {
  const active = new Set(activeImprovements(state).map((improvement) => improvement.id));
  return (state.analysis?.improvements ?? []).filter((improvement) => !active.has(improvement.id));
}

/** The next improvement to offer once a lesson ends: active ones first, then saved ones. */
export function nextImprovement(state: SessionState): { improvement: Improvement; fromSaved: boolean } | null {
  const current = state.lesson?.improvement.id;
  const open = (improvement: Improvement) => improvement.id !== current && !state.finishedIds.includes(improvement.id);
  const active = activeImprovements(state).find(open);
  if (active) return { improvement: active, fromSaved: false };
  const saved = savedForLater(state).find(open);
  return saved ? { improvement: saved, fromSaved: true } : null;
}

/** The next unused scripted attempt for the active lesson's skill, so learner controls or moving to another
 * improvement never pair an attempt with the wrong lesson. */
export function nextScriptedAttempt(state: SessionState): DemoAttempt | null {
  if (state.mode.kind !== "demo" || !state.lesson) return null;
  const skill = state.lesson.improvement.skill_id;
  return (
    state.mode.scenario.attempts.find(
      (attempt) => attempt.skill_id === skill && !state.demoUsed.includes(attempt.fixture_id),
    ) ?? null
  );
}

export type Adaptation = "lessHelp" | "moreHelp" | "chunked" | "same" | "offerHelp" | null;

/** How the lesson changed after an attempt, for a one-line explanation. */
export function adaptationBetween(before: Lesson, after: Lesson): Adaptation {
  if (after.status !== "active") return null;
  if (after.offer_more_help) return "offerHelp";
  const order = { guided: 0, hint: 1, independent: 2 } as const;
  if (order[after.level] > order[before.level]) return "lessHelp";
  if (order[after.level] < order[before.level]) return "moreHelp";
  if (after.simplified && !before.simplified) return "chunked";
  return "same";
}
