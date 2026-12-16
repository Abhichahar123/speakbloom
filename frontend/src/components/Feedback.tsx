import { ArrowRight, Languages, MessageCircleHeart, RotateCcw, Sparkles } from "lucide-react";

import type { RequestError } from "../hooks/useRequest";
import { type Strings, langAttr, pick } from "../lib/i18n";
import type { AnalyzeResponse, ExplanationLanguage, Improvement, Lesson } from "../types/api";
import { Highlight, type Mark } from "./Highlight";
import { Button, Card, Chip, Eyebrow, Notice } from "./ui";

export function Feedback({
  s,
  language,
  transcript,
  analysis,
  lesson,
  active,
  saved,
  onPractise,
  onPractiseOther,
  onAnswerAgain,
  canAnswerAgain,
  busy,
  error,
}: {
  s: Strings;
  language: ExplanationLanguage;
  transcript: string;
  analysis: AnalyzeResponse;
  lesson: Lesson | null;
  active: Improvement[];
  saved: Improvement[];
  onPractise: () => void;
  onPractiseOther: (improvement: Improvement) => void;
  onAnswerAgain: () => void;
  canAnswerAgain: boolean;
  busy: boolean;
  error: RequestError | null;
}) {
  const lang = langAttr(language);
  const focus = lesson?.improvement ?? null;
  const others = active.filter((improvement) => improvement.id !== focus?.id);
  const marks: Mark[] = [
    ...analysis.successes.map((success) => ({ span: success.span, tone: "success" as const })),
    ...(focus ? [{ span: focus.span, tone: "focus" as const }] : []),
  ];

  return (
    <div className="flex flex-col gap-5">
      <Card>
        <Eyebrow>Your answer</Eyebrow>
        <div className="mt-2">
          <Highlight text={transcript} marks={marks} />
        </div>
      </Card>

      {analysis.successes.length > 0 && (
        <Card>
          <h2 className="flex items-center gap-2 text-lg font-semibold">
            <MessageCircleHeart aria-hidden className="size-5 text-leaf-600" />
            <span lang={lang}>{s.whatCameAcross}</span>
          </h2>
          <ul className="mt-3 flex flex-col gap-3">
            {analysis.successes.map((success) => (
              <li key={`${success.span.start}-${success.span.end}`} className="rounded-2xl bg-leaf-50 p-3">
                <p className="text-sm text-leaf-700">“{success.source_phrase}”</p>
                <p lang={lang} className="mt-1">
                  {pick(success.message, language)}
                </p>
              </li>
            ))}
          </ul>
        </Card>
      )}

      {analysis.status === "needs_clarification" && analysis.clarification && (
        <Notice tone="lavender" onRetry={canAnswerAgain ? onAnswerAgain : undefined} retryLabel={s.answerAgain}>
          <span lang={lang}>{pick(analysis.clarification, language)}</span>
        </Notice>
      )}

      {analysis.status === "ready" && !focus && (
        <Card>
          <p lang={lang} className="text-lg">
            {s.nothingToFix}
          </p>
          {canAnswerAgain && (
            <Button
              variant="secondary"
              className="mt-4"
              icon={<RotateCcw aria-hidden className="size-4" />}
              onClick={onAnswerAgain}
            >
              {s.answerAgain}
            </Button>
          )}
        </Card>
      )}

      {focus && lesson && (
        <Card className="border-2 border-lavender-200">
          <Eyebrow>{s.nextStep}</Eyebrow>
          <ImprovementDetail improvement={focus} s={s} language={language} reveal={lesson.level === "guided"} />
          {error && (
            <div className="mt-4">
              <Notice onRetry={error.retryable ? onPractise : undefined}>{error.message}</Notice>
            </div>
          )}
          <Button
            className="mt-5"
            onClick={onPractise}
            busy={busy}
            disabled={lesson.status !== "active"}
            icon={<ArrowRight aria-hidden className="size-5" />}
          >
            <span lang={lang}>{s.practiseThis}</span>
          </Button>
        </Card>
      )}

      {others.length > 0 && (
        <Card>
          <h2 lang={lang} className="text-lg font-semibold">
            {s.alsoWorthPractising}
          </h2>
          <ul className="mt-3 flex flex-col gap-4">
            {others.map((improvement) => (
              <li key={improvement.id} className="rounded-2xl border border-line p-4">
                <ImprovementDetail improvement={improvement} s={s} language={language} reveal={false} />
                <Button
                  variant="secondary"
                  className="mt-3"
                  disabled={busy}
                  onClick={() => onPractiseOther(improvement)}
                >
                  <span lang={lang}>{s.practiseThis}</span>
                </Button>
              </li>
            ))}
          </ul>
        </Card>
      )}

      {(saved.length > 0 || analysis.rejected_count > 0) && (
        <div lang={lang} className="flex flex-col gap-1 px-1 text-sm text-ink-soft">
          {saved.length > 0 && <p>{s.savedForLater(saved.length)}</p>}
          {analysis.rejected_count > 0 && <p>{s.rejectedNote(analysis.rejected_count)}</p>}
        </div>
      )}
    </div>
  );
}

/**
 * One teaching point. With `reveal` false (the lesson starts from a hint), the
 * corrected sentence, pattern and explanation stay hidden so the learner gets
 * the chance to correct it themselves; only their words and a clue are shown.
 */
function ImprovementDetail({
  improvement,
  s,
  language,
  reveal,
}: {
  improvement: Improvement;
  s: Strings;
  language: ExplanationLanguage;
  reveal: boolean;
}) {
  const lang = langAttr(language);
  const bridge = improvement.category === "language_bridge";

  return (
    <div className="mt-2 flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2">
        <Chip
          tone={bridge ? "teal" : "lavender"}
          icon={bridge ? <Languages aria-hidden className="size-3.5" /> : undefined}
        >
          <span lang={lang}>{bridge ? s.bridgeTitle : s.categories[improvement.category]}</span>
        </Chip>
        {improvement.category === "natural_expression" && (
          <Chip>
            <span lang={lang}>{s.optional}</span>
          </Chip>
        )}
      </div>

      {bridge && (
        <p lang={lang} className="text-ink-soft">
          {s.bridgeIntro}
        </p>
      )}

      {!reveal && (
        <div className="flex flex-col gap-3">
          <div className="rounded-2xl bg-surface-muted p-3">
            <p lang={lang} className="text-xs font-medium uppercase tracking-wide text-ink-soft">
              {s.youSaid}
            </p>
            <p className="mt-1 text-lg">{improvement.source_phrase}</p>
          </div>
          <div className="rounded-2xl bg-lavender-50 p-3">
            <p lang={lang} className="text-xs font-medium uppercase tracking-wide text-lavender-700">
              {s.hint}
            </p>
            <p lang={lang} className="mt-1">
              {pick(improvement.hint, language)}
            </p>
          </div>
        </div>
      )}

      {reveal && (
        <>
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="rounded-2xl bg-surface-muted p-3">
              <p lang={lang} className="text-xs font-medium uppercase tracking-wide text-ink-soft">
                {s.youSaid}
              </p>
              <p className="mt-1 text-lg">{improvement.source_phrase}</p>
            </div>
            <div className="rounded-2xl bg-lavender-50 p-3">
              <p lang={lang} className="text-xs font-medium uppercase tracking-wide text-lavender-700">
                {s.tryThis}
              </p>
              <p lang="en" className="mt-1 text-lg font-semibold text-lavender-800">
                {improvement.improved_expression}
              </p>
            </div>
          </div>

          <div className="flex flex-col gap-1">
            <p lang={lang} className="flex items-center gap-1.5 text-sm font-medium text-teal-700">
              <Sparkles aria-hidden className="size-4" />
              {s.pattern}
            </p>
            <p lang="en" className="font-mono text-lg text-ink">
              {improvement.reusable_pattern}
            </p>
          </div>

          <div>
            <p lang={lang} className="text-sm font-medium text-ink-soft">
              {s.why}
            </p>
            <p lang={lang} className="mt-0.5">
              {pick(improvement.explanation, language)}
            </p>
          </div>

          {improvement.alternative_expressions.length > 0 && (
            <div>
              <p lang={lang} className="text-sm font-medium text-ink-soft">
                {s.otherWays}
              </p>
              <ul lang="en" className="mt-1 flex flex-wrap gap-2">
                {improvement.alternative_expressions.map((alternative) => (
                  <li key={alternative} className="rounded-full bg-surface-muted px-3 py-1 text-sm">
                    {alternative}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </>
      )}
    </div>
  );
}
