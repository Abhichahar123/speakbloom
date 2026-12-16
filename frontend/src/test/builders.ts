import type {
  AnalyzeResponse,
  EvaluateResponse,
  Exercise,
  Improvement,
  Lesson,
  LocalizedText,
  SkillState,
} from "../types/api";

export const text = (en: string): LocalizedText => ({ en, hi: `हिंदी: ${en}`, hinglish: `Hinglish: ${en}` });

export function improvement(overrides: Partial<Improvement> = {}): Improvement {
  return {
    id: "imp-1",
    source_phrase: "I am belong to Delhi",
    span: { start: 25, end: 45 },
    category: "grammar",
    meaning_impact: "noticeable",
    skill_id: "describing_location",
    improved_expression: "I belong to Delhi.",
    alternative_expressions: ["I'm from Delhi."],
    reusable_pattern: "I belong to ____.",
    pattern_chunks: ["I belong", "to Delhi."],
    explanation: text("'Belong' is already a verb."),
    hint: text("Do you need 'am' before 'belong'?"),
    hint_frame: "I ___ to Delhi.",
    new_context_question: "Where is your best friend from?",
    new_context_example: "My best friend belongs to Jaipur.",
    ...overrides,
  };
}

export function exercise(overrides: Partial<Exercise> = {}): Exercise {
  return {
    kind: "listen_and_repeat",
    level: "guided",
    instruction: text("Listen, then say it."),
    model_sentence: "I belong to Delhi.",
    chunks: null,
    frame: null,
    question: null,
    hint: null,
    example: null,
    pattern: "I belong to ____.",
    speakable: ["I belong to Delhi."],
    available_requests: ["easier", "another_example", "challenge"],
    ...overrides,
  };
}

export function lesson(overrides: Partial<Lesson> = {}): Lesson {
  return {
    lesson_id: "imp-1-describing-location",
    improvement: improvement(),
    level: "guided",
    simplified: false,
    example_index: 0,
    level_locked: false,
    hint_shown: false,
    attempts: 0,
    consecutive_needs_help: 0,
    consecutive_uncertain: 0,
    status: "active",
    offer_more_help: false,
    exercise: exercise(),
    ...overrides,
  };
}

export function analysis(overrides: Partial<AnalyzeResponse> = {}): AnalyzeResponse {
  const first = improvement();
  const second = improvement({ id: "imp-2", category: "natural_expression", skill_id: "educational_background" });
  return {
    source: "live",
    prompt_version: "analysis-v1",
    model: "test-model",
    status: "ready",
    clarification: null,
    intent_summary: "Introduces themselves.",
    successes: [
      { source_phrase: "my name is Priya", span: { start: 7, end: 23 }, message: text("You told me your name.") },
    ],
    improvements: [first, second],
    active_improvement_ids: { gentle: ["imp-1"], detailed: ["imp-1", "imp-2"] },
    deferred_count: 1,
    rejected_count: 0,
    lesson: lesson(),
    ...overrides,
  };
}

export function skillState(overrides: Partial<SkillState> = {}): SkillState {
  return {
    skill_id: "describing_location",
    level: "hint",
    guided_successes: 1,
    independent_successes: 0,
    recent_outcomes: ["success"],
    needs_review: false,
    label: "completed_with_help",
    updated_at: "2026-12-16T12:00:00+00:00",
    ...overrides,
  };
}

export function evaluation(overrides: Partial<EvaluateResponse> = {}): EvaluateResponse {
  return {
    source: "live",
    prompt_version: "rules-v1",
    model: null,
    outcome: "success",
    demonstrated: "guided_repetition",
    reason_code: "concept_used",
    evidence: { attempt_phrase: "I belong to Delhi", span: { start: 0, end: 17 } },
    feedback: text("You said it correctly."),
    comparison: { skill_id: "describing_location", before: "I am belong to Delhi", after: "I belong to Delhi." },
    lesson: lesson({ level: "hint", attempts: 1, exercise: exercise({ kind: "complete_the_frame", level: "hint" }) }),
    skill_state: skillState(),
    next_step: "continue",
    ...overrides,
  };
}
