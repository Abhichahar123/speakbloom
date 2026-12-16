import type { Preferences, SkillId, SkillState } from "../types/api";
import {
  ASSISTANCE_LEVELS,
  EXPLANATION_LANGUAGES,
  FEEDBACK_DEPTHS,
  PRACTICE_OUTCOMES,
  PROGRESS_LABELS,
  SKILL_IDS,
  isOneOf,
} from "./vocab";

/**
 * Learning memory, kept only in this browser.
 *
 * Holds preferences and per-skill history (assistance level, success counts,
 * last five outcomes, review flag, label). Never audio, never transcripts,
 * never scores. Everything read back is validated; anything malformed is
 * dropped rather than trusted, and storage failures never break the app.
 */

export const MEMORY_KEY = "speakbloom.memory";
export const MEMORY_VERSION = 1;
/** At most this many skills are sent with an analysis request (most recent first). */
export const MAX_CONTEXT_SKILLS = 12;

export interface Memory {
  version: typeof MEMORY_VERSION;
  preferences: Preferences | null;
  skills: Partial<Record<SkillId, SkillState>>;
}

/** ok: read cleanly; empty: nothing stored; recovered: some data was unreadable and dropped. */
export type ParseStatus = "ok" | "empty" | "recovered";
export type LoadStatus = ParseStatus | "unavailable";

export function emptyMemory(): Memory {
  return { version: MEMORY_VERSION, preferences: null, skills: {} };
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isCount(value: unknown): value is number {
  return typeof value === "number" && Number.isInteger(value) && value >= 0 && value <= 10_000;
}

export function sanitizePreferences(value: unknown): Preferences | null {
  if (!isRecord(value)) return null;
  const { feedback_depth, explanation_language } = value;
  if (!isOneOf(FEEDBACK_DEPTHS, feedback_depth) || !isOneOf(EXPLANATION_LANGUAGES, explanation_language)) {
    return null;
  }
  return { feedback_depth, explanation_language };
}

export function sanitizeSkill(value: unknown): SkillState | null {
  if (!isRecord(value)) return null;
  const { skill_id, level, guided_successes, independent_successes, recent_outcomes, needs_review, label, updated_at } =
    value;
  if (!isOneOf(SKILL_IDS, skill_id) || !isOneOf(ASSISTANCE_LEVELS, level)) return null;
  if (!isCount(guided_successes) || !isCount(independent_successes)) return null;
  if (!Array.isArray(recent_outcomes) || !recent_outcomes.every((o) => isOneOf(PRACTICE_OUTCOMES, o))) return null;
  if (typeof needs_review !== "boolean" || !isOneOf(PROGRESS_LABELS, label)) return null;
  if (updated_at !== null && updated_at !== undefined && (typeof updated_at !== "string" || updated_at.length > 40)) {
    return null;
  }
  return {
    skill_id,
    level,
    guided_successes,
    independent_successes,
    recent_outcomes: recent_outcomes.slice(-5),
    needs_review,
    label,
    updated_at: updated_at ?? null,
  };
}

/** Upgrade older stored shapes here. Version 1 is the first, so there is nothing to migrate yet. */
function migrate(data: Record<string, unknown>): Record<string, unknown> | null {
  return data.version === MEMORY_VERSION ? data : null;
}

export function parseMemory(raw: string | null): { memory: Memory; status: ParseStatus } {
  if (raw === null || raw === "") return { memory: emptyMemory(), status: "empty" };
  let data: unknown;
  try {
    data = JSON.parse(raw);
  } catch {
    return { memory: emptyMemory(), status: "recovered" };
  }
  const current = isRecord(data) ? migrate(data) : null;
  if (!current) return { memory: emptyMemory(), status: "recovered" };

  let status: ParseStatus = "ok";
  const preferences = current.preferences == null ? null : sanitizePreferences(current.preferences);
  if (current.preferences != null && !preferences) status = "recovered";

  const skills: Memory["skills"] = {};
  if (isRecord(current.skills)) {
    for (const [key, value] of Object.entries(current.skills)) {
      const skill = sanitizeSkill(value);
      if (skill && skill.skill_id === key) skills[skill.skill_id] = skill;
      else status = "recovered";
    }
  } else if (current.skills !== undefined) {
    status = "recovered";
  }
  return { memory: { version: MEMORY_VERSION, preferences, skills }, status };
}

export function withSkill(memory: Memory, skill: SkillState): Memory {
  return { ...memory, skills: { ...memory.skills, [skill.skill_id]: skill } };
}

export function withPreferences(memory: Memory, preferences: Preferences): Memory {
  return { ...memory, preferences };
}

/** The bounded slice of history the coaching engine may use, most recent first. */
export function learningContext(memory: Memory): SkillState[] {
  return Object.values(memory.skills)
    .filter((skill): skill is SkillState => skill !== undefined)
    .sort((a, b) => (b.updated_at ?? "").localeCompare(a.updated_at ?? ""))
    .slice(0, MAX_CONTEXT_SKILLS);
}

export interface MemoryStore {
  readonly available: boolean;
  load(): { memory: Memory; status: LoadStatus };
  save(memory: Memory): boolean;
  clear(): boolean;
}

/** localStorage if it can actually be written (private modes and policies can block it). */
export function browserStorage(): Storage | null {
  try {
    const storage = window.localStorage;
    const probe = `${MEMORY_KEY}.probe`;
    storage.setItem(probe, "1");
    storage.removeItem(probe);
    return storage;
  } catch {
    return null;
  }
}

export function createMemoryStore(storage: Storage | null = browserStorage()): MemoryStore {
  return {
    available: storage !== null,
    load() {
      if (!storage) return { memory: emptyMemory(), status: "unavailable" };
      try {
        return parseMemory(storage.getItem(MEMORY_KEY));
      } catch {
        return { memory: emptyMemory(), status: "unavailable" };
      }
    },
    save(memory) {
      if (!storage) return false;
      try {
        storage.setItem(MEMORY_KEY, JSON.stringify(memory));
        return true;
      } catch {
        return false; // quota or policy: keep working in memory
      }
    },
    clear() {
      if (!storage) return false;
      try {
        storage.removeItem(MEMORY_KEY);
        return true;
      } catch {
        return false;
      }
    },
  };
}
