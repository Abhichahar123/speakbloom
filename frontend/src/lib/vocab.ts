import type {
  AssistanceLevel,
  ExplanationLanguage,
  FeedbackDepth,
  PracticeOutcome,
  ProgressLabel,
  SkillId,
} from "../types/api";

/**
 * Runtime lists of the API's string unions, for validating stored data.
 * `every<T>()` fails to compile if a list misses a member of the union.
 */
function every<T extends string>() {
  return <const A extends readonly T[]>(
    values: A & (Exclude<T, A[number]> extends never ? unknown : { missing: Exclude<T, A[number]> }),
  ): A => values;
}

export const SKILL_IDS = every<SkillId>()([
  "self_introduction",
  "describing_location",
  "expressing_preferences",
  "talking_about_interests",
  "educational_background",
  "describing_work",
  "describing_family",
  "simple_present",
  "simple_past",
  "present_perfect",
  "future_goals",
  "connecting_ideas",
]);

export const ASSISTANCE_LEVELS = every<AssistanceLevel>()(["guided", "hint", "independent"]);
export const PRACTICE_OUTCOMES = every<PracticeOutcome>()(["success", "needs_help", "uncertain"]);
export const PROGRESS_LABELS = every<ProgressLabel>()([
  "practicing",
  "completed_with_help",
  "used_independently",
  "needs_another_attempt",
]);
export const FEEDBACK_DEPTHS = every<FeedbackDepth>()(["gentle", "detailed"]);
export const EXPLANATION_LANGUAGES = every<ExplanationLanguage>()(["en", "hi", "hinglish"]);

export function isOneOf<T extends string>(values: readonly T[], value: unknown): value is T {
  return typeof value === "string" && (values as readonly string[]).includes(value);
}
