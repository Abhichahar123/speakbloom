import { History as HistoryIcon, Trash2, X } from "lucide-react";
import { useState } from "react";

import { SKILL_TITLES, type Strings, langAttr, pick } from "../lib/i18n";
import type { ExplanationLanguage, ProgressLabel, SkillState } from "../types/api";
import { Button, Card, Chip, Notice } from "./ui";

const LABEL_TONE: Record<ProgressLabel, "lavender" | "leaf" | "teal" | "amber"> = {
  practicing: "lavender",
  completed_with_help: "teal",
  used_independently: "leaf",
  needs_another_attempt: "amber",
};

/** What the browser remembers, in words. No scores. */
export function History({
  s,
  language,
  skills,
  storageAvailable,
  demo,
  onClear,
  onClose,
}: {
  s: Strings;
  language: ExplanationLanguage;
  skills: SkillState[];
  storageAvailable: boolean;
  demo: boolean;
  onClear: () => void;
  onClose: () => void;
}) {
  const [confirming, setConfirming] = useState(false);
  const lang = langAttr(language);

  return (
    <Card className="flex flex-col gap-4">
      <div className="flex items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 text-lg font-semibold">
          <HistoryIcon aria-hidden className="size-5 text-teal-700" />
          Your practice history
        </h2>
        <Button variant="ghost" onClick={onClose} aria-label="Close history" className="min-h-10 px-3">
          <X aria-hidden className="size-5" />
        </Button>
      </div>

      {demo && <Notice tone="lavender">Demo journeys aren't saved. This is your history from live sessions.</Notice>}
      {!storageAvailable && (
        <Notice>
          This browser isn't letting SpeakBloom save anything, so progress lasts only until you close the page.
        </Notice>
      )}

      {skills.length === 0 ? (
        <p className="text-ink-soft">Nothing yet. After you practise, what you've shown will appear here.</p>
      ) : (
        <ul className="flex flex-col gap-3">
          {skills.map((skill) => (
            <li key={skill.skill_id} className="flex flex-col gap-1.5 rounded-2xl border border-line p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span lang={lang} className="font-medium">
                  {pick(SKILL_TITLES[skill.skill_id], language)}
                </span>
                <Chip tone={LABEL_TONE[skill.label]}>
                  <span lang={lang}>{s.progress[skill.label]}</span>
                </Chip>
              </div>
              <p className="text-sm text-ink-soft">
                On your own: {times(skill.independent_successes)} · With help: {times(skill.guided_successes)}
                {skill.needs_review && " · Saved for review"}
              </p>
            </li>
          ))}
        </ul>
      )}

      <p className="text-sm text-ink-soft">
        Saved only in this browser: skills, steps and preferences. No recordings, no transcripts, no scores.
      </p>

      {skills.length > 0 &&
        (confirming ? (
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-sm">Clear all saved history?</span>
            <Button
              variant="secondary"
              icon={<Trash2 aria-hidden className="size-4" />}
              onClick={() => {
                onClear();
                setConfirming(false);
              }}
            >
              Yes, clear it
            </Button>
            <Button variant="ghost" onClick={() => setConfirming(false)}>
              Keep it
            </Button>
          </div>
        ) : (
          <Button
            variant="ghost"
            icon={<Trash2 aria-hidden className="size-4" />}
            onClick={() => setConfirming(true)}
            className="self-start"
          >
            Clear history
          </Button>
        ))}
    </Card>
  );
}

function times(count: number): string {
  return count === 1 ? "once" : `${count} times`;
}
