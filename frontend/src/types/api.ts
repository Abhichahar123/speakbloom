// Mirrors backend/app/schemas.py. Keep both files in step; the backend test
// `test_contract_parity.py` checks that every enum value and field name here
// matches the Pydantic models.

export type FeedbackDepth = "gentle" | "detailed";
export type ExplanationLanguage = "en" | "hi" | "hinglish";
export type ImprovementCategory = "grammar" | "natural_expression" | "language_bridge";
export type MeaningImpact = "blocks_meaning" | "noticeable" | "minor";
export type AssistanceLevel = "guided" | "hint" | "independent";
export type PracticeOutcome = "success" | "needs_help" | "uncertain";
export type Demonstrated = "guided_repetition" | "assisted_recall" | "independent_application" | "not_yet" | "unclear";
export type ProgressLabel = "practicing" | "completed_with_help" | "used_independently" | "needs_another_attempt";
export type LearnerRequest = "hint" | "easier" | "another_example" | "challenge";
export type ResultSource = "live" | "demo_fixture";

export type SkillId =
  | "self_introduction"
  | "describing_location"
  | "expressing_preferences"
  | "talking_about_interests"
  | "educational_background"
  | "describing_work"
  | "describing_family"
  | "simple_present"
  | "simple_past"
  | "present_perfect"
  | "future_goals"
  | "connecting_ideas";

export interface LocalizedText {
  en: string;
  hi: string;
  hinglish: string;
}

export interface Span {
  start: number;
  end: number;
}

export interface Preferences {
  feedback_depth: FeedbackDepth;
  explanation_language: ExplanationLanguage;
}

export interface SkillState {
  skill_id: SkillId;
  level: AssistanceLevel;
  guided_successes: number;
  independent_successes: number;
  recent_outcomes: PracticeOutcome[];
  needs_review: boolean;
  label: ProgressLabel;
  updated_at: string | null;
}

export interface Success {
  source_phrase: string;
  span: Span;
  message: LocalizedText;
}

export interface Improvement {
  id: string;
  source_phrase: string;
  span: Span;
  category: ImprovementCategory;
  meaning_impact: MeaningImpact;
  skill_id: SkillId;
  improved_expression: string;
  alternative_expressions: string[];
  reusable_pattern: string;
  pattern_chunks: string[];
  explanation: LocalizedText;
  hint: LocalizedText;
  hint_frame: string | null;
  new_context_question: string;
  new_context_example: string;
}

export type ExerciseKind = "listen_and_repeat" | "repeat_in_chunks" | "complete_the_frame" | "new_context";

export interface Exercise {
  kind: ExerciseKind;
  level: AssistanceLevel;
  instruction: LocalizedText;
  model_sentence: string | null;
  chunks: string[] | null;
  frame: string | null;
  question: string | null;
  hint: LocalizedText | null;
  /** Another sentence using the pattern, shown when the learner asks for one. */
  example: string | null;
  pattern: string;
  /** English text the learner may play with speech synthesis at this level. */
  speakable: string[];
  /** Learner controls that would change something right now; the UI shows only these. */
  available_requests: LearnerRequest[];
}

export type LessonStatus = "active" | "completed" | "parked";

export interface Lesson {
  lesson_id: string;
  improvement: Improvement;
  level: AssistanceLevel;
  simplified: boolean;
  example_index: number;
  /** The learner chose "Challenge me": struggling then offers help instead of adding it. */
  level_locked: boolean;
  hint_shown: boolean;
  attempts: number;
  consecutive_needs_help: number;
  consecutive_uncertain: number;
  status: LessonStatus;
  offer_more_help: boolean;
  exercise: Exercise;
}

export interface ProviderHealth {
  name: string;
  model: string;
  configured: boolean;
}

export interface HealthResponse {
  status: "ok";
  version: string;
  transcription: ProviderHealth;
  analysis: ProviderHealth;
  demo_fixtures_available: boolean;
}

export interface TranscribeResponse {
  source: "live";
  provider: string;
  model: string;
  mode: string;
  transcript: string;
  language_code: string | null;
  duration_seconds: number | null;
}

export interface AnalyzeRequest {
  transcript: string;
  question: string;
  preferences: Preferences;
  learning_context: SkillState[];
  demo_fixture_id: string | null;
}

/** Which ranked improvements are active for each feedback depth. */
export interface ActiveSelection {
  gentle: string[];
  detailed: string[];
}

export interface AnalyzeResponse {
  source: ResultSource;
  prompt_version: string;
  model: string | null;
  status: "ready" | "needs_clarification";
  clarification: LocalizedText | null;
  intent_summary: string | null;
  successes: Success[];
  /** Every validated improvement, ranked by the coaching engine (most useful first). */
  improvements: Improvement[];
  active_improvement_ids: ActiveSelection;
  deferred_count: number;
  /** AI suggestions dropped because they failed evidence or semantic checks. */
  rejected_count: number;
  lesson: Lesson | null;
}

export interface EvaluateRequest {
  attempt_transcript: string;
  lesson: Lesson;
  preferences: Preferences;
  skill_state: SkillState | null;
  demo_fixture_id: string | null;
}

export interface Evidence {
  attempt_phrase: string | null;
  span: Span | null;
}

export interface Comparison {
  skill_id: SkillId;
  before: string;
  after: string;
}

export type ReasonCode =
  | "concept_used"
  | "concept_partly_used"
  | "concept_missing"
  | "repeated_model_sentence"
  | "did_not_answer_question"
  | "unclear_transcript"
  | "evidence_not_found";

export type NextStep = "continue" | "lesson_complete" | "parked";

export interface EvaluateResponse {
  source: ResultSource;
  prompt_version: string;
  model: string | null;
  outcome: PracticeOutcome;
  demonstrated: Demonstrated;
  reason_code: ReasonCode;
  evidence: Evidence;
  feedback: LocalizedText;
  comparison: Comparison;
  lesson: Lesson;
  skill_state: SkillState;
  next_step: NextStep;
}

export interface LessonRequest {
  improvement: Improvement;
  preferences: Preferences;
}

export interface LessonResponse {
  lesson: Lesson;
}

export interface AdjustRequest {
  lesson: Lesson;
  request: LearnerRequest;
}

export interface AdjustResponse {
  lesson: Lesson;
  applied: boolean;
}

export interface DemoAttempt {
  label: string;
  transcript: string;
  fixture_id: string;
  skill_id: SkillId;
}

export interface DemoScenario {
  id: "confident" | "beginner";
  title: string;
  description: string;
  preferences: Preferences;
  question: string;
  initial_transcript: string;
  analysis_fixture_id: string;
  attempts: DemoAttempt[];
}

export interface DemoScenariosResponse {
  source: "demo_fixture";
  scenarios: DemoScenario[];
}

export type ErrorCode =
  | "validation_error"
  | "payload_too_large"
  | "unsupported_media_type"
  | "audio_empty"
  | "audio_too_long"
  | "audio_unreadable"
  | "no_speech_detected"
  | "rate_limited"
  | "server_busy"
  | "provider_not_configured"
  | "provider_unavailable"
  | "provider_timeout"
  | "provider_bad_output"
  | "demo_fixture_mismatch"
  | "not_found"
  | "internal_error";

export interface ErrorBody {
  error: { code: ErrorCode; message: string; retryable: boolean };
}
