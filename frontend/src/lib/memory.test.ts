import { describe, expect, it } from "vitest";

import type { SkillState } from "../types/api";
import {
  MAX_CONTEXT_SKILLS,
  MEMORY_KEY,
  createMemoryStore,
  emptyMemory,
  learningContext,
  parseMemory,
  withPreferences,
  withSkill,
} from "./memory";
import { SKILL_IDS } from "./vocab";

const skill = (overrides: Partial<SkillState> = {}): SkillState => ({
  skill_id: "describing_location",
  level: "hint",
  guided_successes: 1,
  independent_successes: 0,
  recent_outcomes: ["needs_help", "success"],
  needs_review: false,
  label: "completed_with_help",
  updated_at: "2026-12-16T10:00:00+00:00",
  ...overrides,
});

const stored = (data: unknown) => JSON.stringify(data);

class MemoryStorage implements Storage {
  data = new Map<string, string>();
  failWrites = false;
  get length() {
    return this.data.size;
  }
  clear() {
    this.data.clear();
  }
  getItem(key: string) {
    return this.data.get(key) ?? null;
  }
  key(index: number) {
    return [...this.data.keys()][index] ?? null;
  }
  removeItem(key: string) {
    this.data.delete(key);
  }
  setItem(key: string, value: string) {
    if (this.failWrites) throw new DOMException("full", "QuotaExceededError");
    this.data.set(key, value);
  }
}

describe("parseMemory", () => {
  it("reads a valid record", () => {
    const memory = withPreferences(withSkill(emptyMemory(), skill()), {
      feedback_depth: "gentle",
      explanation_language: "hi",
    });
    const result = parseMemory(stored(memory));
    expect(result.status).toBe("ok");
    expect(result.memory).toEqual(memory);
  });

  it("treats nothing stored as empty", () => {
    expect(parseMemory(null)).toEqual({ memory: emptyMemory(), status: "empty" });
  });

  it.each([["{not json"], ["[]"], ["42"], [stored({ version: 99, skills: {} })], [stored({ skills: {} })]])(
    "recovers from unreadable data %s",
    (raw) => {
      expect(parseMemory(raw)).toEqual({ memory: emptyMemory(), status: "recovered" });
    },
  );

  it("drops only the malformed skills and keeps the rest", () => {
    const good = skill();
    const result = parseMemory(
      stored({
        version: 1,
        preferences: null,
        skills: {
          describing_location: good,
          simple_past: { ...skill({ skill_id: "simple_past" }), guided_successes: -1 },
          future_goals: { ...skill({ skill_id: "future_goals" }), label: "mastered" },
          describing_work: skill({ skill_id: "describing_family" }), // key mismatch
          made_up: skill(),
        },
      }),
    );
    expect(result.status).toBe("recovered");
    expect(result.memory.skills).toEqual({ describing_location: good });
  });

  it("drops invalid preferences but keeps skills", () => {
    const result = parseMemory(
      stored({ version: 1, preferences: { feedback_depth: "loud" }, skills: { describing_location: skill() } }),
    );
    expect(result.status).toBe("recovered");
    expect(result.memory.preferences).toBeNull();
    expect(Object.keys(result.memory.skills)).toEqual(["describing_location"]);
  });

  it("keeps only the last five outcomes", () => {
    const long = skill({ recent_outcomes: ["success", "success", "needs_help", "uncertain", "success", "needs_help"] });
    const result = parseMemory(stored({ version: 1, preferences: null, skills: { describing_location: long } }));
    expect(result.memory.skills.describing_location?.recent_outcomes).toHaveLength(5);
  });

  it("has no field for scores, audio or transcripts", () => {
    const withExtras = { ...skill(), score: 87, audio: "data:audio/webm;base64,AAAA", transcript: "I am belong" };
    const result = parseMemory(stored({ version: 1, preferences: null, skills: { describing_location: withExtras } }));
    expect(result.memory.skills.describing_location).toEqual(skill());
  });
});

describe("learningContext", () => {
  it("sends at most the most recent skills", () => {
    let memory = emptyMemory();
    SKILL_IDS.forEach((id, index) => {
      memory = withSkill(memory, skill({ skill_id: id, updated_at: `2026-12-${String(index + 1).padStart(2, "0")}` }));
    });
    const context = learningContext(memory);
    expect(context).toHaveLength(Math.min(MAX_CONTEXT_SKILLS, SKILL_IDS.length));
    expect(context[0]?.skill_id).toBe(SKILL_IDS.at(-1));
  });
});

describe("createMemoryStore", () => {
  it("round-trips and clears", () => {
    const storage = new MemoryStorage();
    const store = createMemoryStore(storage);
    const memory = withSkill(emptyMemory(), skill());
    expect(store.save(memory)).toBe(true);
    expect(store.load()).toEqual({ memory, status: "ok" });
    expect(store.clear()).toBe(true);
    expect(storage.getItem(MEMORY_KEY)).toBeNull();
  });

  it("keeps working when storage is unavailable or full", () => {
    const none = createMemoryStore(null);
    expect(none.available).toBe(false);
    expect(none.load().status).toBe("unavailable");
    expect(none.save(emptyMemory())).toBe(false);

    const storage = new MemoryStorage();
    storage.failWrites = true;
    expect(createMemoryStore(storage).save(emptyMemory())).toBe(false);
  });
});
