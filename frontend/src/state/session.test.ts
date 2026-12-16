import { describe, expect, it } from "vitest";

import { analysis, evaluation, improvement, lesson } from "../test/builders";
import type { DemoScenario, Preferences } from "../types/api";
import {
  type SessionAction,
  type SessionState,
  activeImprovements,
  adaptationBetween,
  initialSession,
  nextImprovement,
  nextScriptedAttempt,
  revisionOf,
  savedForLater,
  sessionReducer,
} from "./session";

const GENTLE: Preferences = { feedback_depth: "gentle", explanation_language: "hinglish" };

function run(state: SessionState, ...actions: SessionAction[]): SessionState {
  return actions.reduce(sessionReducer, state);
}

function live(): SessionState {
  return run(initialSession(), { type: "begin", mode: { kind: "live" }, preferences: GENTLE, skills: {} });
}

function atFeedback(): SessionState {
  const state = live();
  return run(
    state,
    { type: "transcribed", sessionId: state.id, heard: "Hello, my name is Priya. I am belong to Delhi." },
    {
      type: "analyzed",
      sessionId: state.id,
      transcript: "Hello, my name is Priya. I am belong to Delhi.",
      analysis: analysis(),
    },
  );
}

const scenario: DemoScenario = {
  id: "beginner",
  title: "Beginner",
  description: "Scripted",
  preferences: GENTLE,
  question: "Tell me about yourself.",
  initial_transcript: "Mera naam Priya hai.",
  analysis_fixture_id: "beginner.analysis",
  attempts: [
    {
      label: "Still in Hindi",
      transcript: "Mujhe pasand hai",
      fixture_id: "beginner.a1",
      skill_id: "describing_location",
    },
    { label: "Graduated", transcript: "I graduated.", fixture_id: "beginner.b1", skill_id: "educational_background" },
    { label: "In parts", transcript: "I belong to Delhi.", fixture_id: "beginner.a2", skill_id: "describing_location" },
  ],
};

describe("session flow", () => {
  it("goes speak → review → feedback with the transcript kept separate from the edit", () => {
    let state = live();
    expect(state.phase).toEqual({ step: "speak" });
    state = run(state, { type: "transcribed", sessionId: state.id, heard: "I am belong to Delhi" });
    state = run(state, { type: "editDraft", draft: "I am belong to Delhi, India" });
    expect(state.phase).toEqual({
      step: "review",
      heard: "I am belong to Delhi",
      draft: "I am belong to Delhi, India",
      scripted: false,
    });
    state = run(state, {
      type: "analyzed",
      sessionId: state.id,
      transcript: "I am belong to Delhi, India",
      analysis: analysis(),
    });
    expect(state.phase.step).toBe("feedback");
    expect(state.transcript).toBe("I am belong to Delhi, India");
    expect(state.lesson?.lesson_id).toBe("imp-1-describing-location");
  });

  it("ignores responses from an earlier session", () => {
    const first = live();
    const restarted = run(
      first,
      { type: "restart" },
      { type: "begin", mode: { kind: "live" }, preferences: GENTLE, skills: {} },
    );
    const after = run(restarted, { type: "transcribed", sessionId: first.id, heard: "late" });
    expect(after).toBe(restarted);
  });

  it("changing preferences never discards the transcript or analysis", () => {
    const state = atFeedback();
    const changed = run(state, {
      type: "setPreferences",
      preferences: { feedback_depth: "detailed", explanation_language: "hi" },
    });
    expect(changed.analysis).toBe(state.analysis);
    expect(changed.transcript).toBe(state.transcript);
    expect(changed.lesson).toBe(state.lesson);
    expect(activeImprovements(changed).map((i) => i.id)).toEqual(["imp-1", "imp-2"]);
  });

  it("feedback depth decides which improvements are active", () => {
    const state = atFeedback();
    expect(activeImprovements(state).map((i) => i.id)).toEqual(["imp-1"]);
    expect(savedForLater(state).map((i) => i.id)).toEqual(["imp-2"]);
  });
});

describe("practice", () => {
  function practising(): SessionState {
    const state = atFeedback();
    return run(state, { type: "startPractice" });
  }

  it("records, reviews and evaluates an attempt", () => {
    let state = practising();
    const id = state.id;
    const basedOn = revisionOf(state.lesson!);
    state = run(state, { type: "attemptTranscribed", sessionId: id, heard: "I belong to Delhi." });
    expect(state.phase).toMatchObject({ step: "practice", attempt: { stage: "review", draft: "I belong to Delhi." } });
    const result = evaluation();
    state = run(state, { type: "evaluated", sessionId: id, basedOn, attempt: "I belong to Delhi.", result });
    expect(state.phase).toMatchObject({ step: "practice", attempt: { stage: "result", result } });
    expect(state.lesson).toBe(result.lesson);
    expect(state.skills.describing_location).toEqual(result.skill_state);
    state = run(state, { type: "nextAttempt" });
    expect(state.phase).toEqual({ step: "practice", attempt: { stage: "record" } });
  });

  it("drops an evaluation for an older lesson revision", () => {
    let state = practising();
    const stale = revisionOf(state.lesson!);
    const adjusted = lesson({ level: "hint", attempts: 0, lesson_id: "imp-1-describing-location" });
    state = run(state, { type: "lessonAdjusted", sessionId: state.id, basedOn: stale, lesson: adjusted });
    expect(state.lesson).toBe(adjusted);
    // A response for a different lesson (e.g. one the learner already left) is ignored.
    const older = { lessonId: "imp-9-other", attempts: 0 };
    const after = run(state, {
      type: "evaluated",
      sessionId: state.id,
      basedOn: older,
      attempt: "x",
      result: evaluation(),
    });
    expect(after).toBe(state);
  });

  it("drops an adjustment once an attempt has been evaluated", () => {
    let state = practising();
    const before = revisionOf(state.lesson!);
    state = run(state, {
      type: "evaluated",
      sessionId: state.id,
      basedOn: before,
      attempt: "I belong to Delhi.",
      result: evaluation(),
    });
    const late = run(state, {
      type: "lessonAdjusted",
      sessionId: state.id,
      basedOn: before,
      lesson: lesson({ level: "independent" }),
    });
    expect(late).toBe(state);
  });

  it("marks finished lessons and offers the next improvement", () => {
    let state = run(
      atFeedback(),
      { type: "setPreferences", preferences: { ...GENTLE, feedback_depth: "detailed" } },
      { type: "startPractice" },
    );
    const done = evaluation({
      lesson: lesson({ status: "completed", level: "independent", attempts: 3 }),
      next_step: "lesson_complete",
    });
    state = run(state, {
      type: "evaluated",
      sessionId: state.id,
      basedOn: revisionOf(state.lesson!),
      attempt: "x",
      result: done,
    });
    expect(state.finishedIds).toEqual(["imp-1"]);
    expect(nextImprovement(state)).toEqual({ improvement: state.analysis!.improvements[1], fromSaved: false });
    expect(run(state, { type: "nextAttempt" })).toBe(state); // finished lessons take no more attempts
  });

  it("offers saved improvements only after the active ones", () => {
    let state = run(atFeedback(), { type: "startPractice" });
    const done = evaluation({ lesson: lesson({ status: "parked", attempts: 3 }), next_step: "parked" });
    state = run(state, {
      type: "evaluated",
      sessionId: state.id,
      basedOn: revisionOf(state.lesson!),
      attempt: "x",
      result: done,
    });
    expect(nextImprovement(state)).toEqual({
      improvement: improvement({ id: "imp-2", category: "natural_expression", skill_id: "educational_background" }),
      fromSaved: true,
    });
  });
});

describe("demo sessions", () => {
  it("start from the scripted answer, which can't be edited", () => {
    let state = run(initialSession(), {
      type: "begin",
      mode: { kind: "demo", scenario },
      preferences: GENTLE,
      skills: {},
    });
    expect(state.phase).toEqual({
      step: "review",
      heard: "Mera naam Priya hai.",
      draft: "Mera naam Priya hai.",
      scripted: true,
    });
    state = run(state, { type: "editDraft", draft: "changed" });
    expect(state.phase).toMatchObject({ draft: "Mera naam Priya hai." });
    expect(run(state, { type: "backToSpeak" })).toBe(state);
  });

  it("advance through the scripted attempts for the active lesson's skill", () => {
    let state = run(initialSession(), {
      type: "begin",
      mode: { kind: "demo", scenario },
      preferences: GENTLE,
      skills: {},
    });
    state = run(
      state,
      { type: "analyzed", sessionId: state.id, transcript: scenario.initial_transcript, analysis: analysis() },
      { type: "startPractice" },
    );
    expect(nextScriptedAttempt(state)?.fixture_id).toBe("beginner.a1");
    state = run(state, { type: "attemptScripted", transcript: "Mujhe pasand hai" });
    state = run(state, {
      type: "evaluated",
      sessionId: state.id,
      basedOn: revisionOf(state.lesson!),
      attempt: "Mujhe pasand hai",
      result: evaluation({ source: "demo_fixture" }),
    });
    expect(nextScriptedAttempt(state)?.fixture_id).toBe("beginner.a2");

    // Another improvement's lesson gets that skill's script, not the next one in the list.
    const other = improvement({ id: "imp-2", category: "natural_expression", skill_id: "educational_background" });
    state = run(state, {
      type: "lessonStarted",
      sessionId: state.id,
      lesson: lesson({ improvement: other, lesson_id: "imp-2-x" }),
    });
    expect(nextScriptedAttempt(state)?.fixture_id).toBe("beginner.b1");
  });

  it("offer no scripted attempt once a skill's script runs out", () => {
    let state = run(initialSession(), {
      type: "begin",
      mode: { kind: "demo", scenario: { ...scenario, attempts: scenario.attempts.slice(0, 1) } },
      preferences: GENTLE,
      skills: {},
    });
    state = run(
      state,
      { type: "analyzed", sessionId: state.id, transcript: scenario.initial_transcript, analysis: analysis() },
      { type: "startPractice" },
      { type: "attemptScripted", transcript: "Mujhe pasand hai" },
    );
    state = run(state, {
      type: "evaluated",
      sessionId: state.id,
      basedOn: revisionOf(state.lesson!),
      attempt: "Mujhe pasand hai",
      result: evaluation({ source: "demo_fixture" }),
    });
    expect(nextScriptedAttempt(state)).toBeNull();
  });
});

describe("clearing history", () => {
  it("forgets live session skills so old counts can't be saved again", () => {
    const state = run(initialSession(), {
      type: "begin",
      mode: { kind: "live" },
      preferences: GENTLE,
      skills: { describing_location: evaluation().skill_state },
    });
    expect(run(state, { type: "historyCleared" }).skills).toEqual({});
  });
});

describe("adaptationBetween", () => {
  it("describes how help changed", () => {
    const guided = lesson();
    expect(adaptationBetween(guided, lesson({ level: "hint" }))).toBe("lessHelp");
    expect(adaptationBetween(lesson({ level: "hint" }), guided)).toBe("moreHelp");
    expect(adaptationBetween(guided, lesson({ simplified: true }))).toBe("chunked");
    expect(adaptationBetween(guided, lesson({ offer_more_help: true }))).toBe("offerHelp");
    expect(adaptationBetween(guided, lesson())).toBe("same");
    expect(adaptationBetween(guided, lesson({ status: "completed" }))).toBeNull();
  });
});
