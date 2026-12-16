import { ArrowRight, Bot, Check, FlaskConical, Lightbulb, ListChecks, RotateCcw, Scale, Undo2 } from "lucide-react";

import type { Recording } from "../hooks/useRecorder";
import type { RequestError } from "../hooks/useRequest";
import type { useSpeech } from "../hooks/useSpeech";
import { SKILL_TITLES, type Strings, langAttr, pick } from "../lib/i18n";
import { type AttemptStage, adaptationBetween } from "../state/session";
import type {
  DemoAttempt,
  EvaluateResponse,
  ExplanationLanguage,
  Improvement,
  LearnerRequest,
  Lesson,
  ProgressLabel,
} from "../types/api";
import { Highlight } from "./Highlight";
import { ListenPanel } from "./ListenPanel";
import { RecorderPanel } from "./RecorderPanel";
import { TranscriptReview } from "./TranscriptReview";
import { Button, Card, Chip, Eyebrow, Notice } from "./ui";

type Speech = ReturnType<typeof useSpeech>;

const LEVEL_ORDER = ["guided", "hint", "independent"] as const;

export interface PracticeProps {
  s: Strings;
  language: ExplanationLanguage;
  lesson: Lesson;
  attempt: AttemptStage;
  demo: boolean;
  scriptedAttempt: DemoAttempt | null;
  canRecord: boolean;
  speech: Speech;
  micActive: boolean;
  onMicActive: (active: boolean) => void;
  onAdjust: (request: LearnerRequest) => void;
  adjusting: boolean;
  adjustError: RequestError | null;
  onRecording: (recording: Recording) => void;
  transcribing: { pending: boolean; error: RequestError | null };
  onTypeInstead: () => void;
  onScripted: () => void;
  onEditDraft: (draft: string) => void;
  onBack: () => void;
  onCheck: () => void;
  checking: { pending: boolean; error: RequestError | null };
  onNextTry: () => void;
  next: { improvement: Improvement; fromSaved: boolean } | null;
  onNextImprovement: (improvement: Improvement) => void;
  onAnswerAgain: () => void;
  canAnswerAgain: boolean;
  onBackToFeedback: () => void;
}

export function Practice(props: PracticeProps) {
  const { s, language, lesson, attempt } = props;
  const lang = langAttr(language);
  const showingResult = attempt.stage === "result";

  return (
    <div className="flex flex-col gap-5">
      <LevelSteps s={s} lesson={showingResult ? attempt.previous : lesson} language={language} />
      <ExerciseCard {...props} lesson={showingResult ? attempt.previous : lesson} readOnly={showingResult} />

      {attempt.stage === "result" ? (
        <ResultCard {...props} result={attempt.result} previous={attempt.previous} />
      ) : (
        <Card>
          <Eyebrow>
            <span lang={lang}>{s.yourTry}</span>
          </Eyebrow>
          <div className="mt-3">
            {attempt.stage === "record" ? <AttemptInput {...props} /> : <AttemptReview {...props} attempt={attempt} />}
          </div>
        </Card>
      )}
    </div>
  );
}

function LevelSteps({ s, lesson, language }: { s: Strings; lesson: Lesson; language: ExplanationLanguage }) {
  const current = LEVEL_ORDER.indexOf(lesson.level);
  return (
    <ol lang={langAttr(language)} className="grid grid-cols-3 gap-2" aria-label="Practice steps">
      {LEVEL_ORDER.map((level, index) => {
        const state = index < current ? "done" : index === current ? "current" : "next";
        return (
          <li
            key={level}
            aria-current={state === "current" ? "step" : undefined}
            className={`flex flex-col gap-1 rounded-2xl px-3 py-2 text-xs font-medium ${
              state === "current"
                ? "bg-lavender-600 text-white"
                : state === "done"
                  ? "bg-leaf-50 text-leaf-700"
                  : "bg-surface text-ink-soft"
            }`}
          >
            <span className="flex items-center gap-1">
              {state === "done" && <Check aria-hidden className="size-3.5" />}
              {index + 1}
            </span>
            <span>
              {level === "guided" && lesson.simplified && state === "current" ? s.chunksStep : s.levels[level]}
            </span>
          </li>
        );
      })}
    </ol>
  );
}

function ExerciseCard({
  s,
  language,
  lesson,
  speech,
  micActive,
  onAdjust,
  adjusting,
  adjustError,
  readOnly,
  attempt,
}: PracticeProps & { readOnly: boolean }) {
  const lang = langAttr(language);
  const { exercise } = lesson;
  const controlsLocked = readOnly || adjusting || micActive || attempt.stage === "review";

  return (
    <Card className="flex flex-col gap-4">
      <p lang={lang} className="text-ink-soft">
        {pick(exercise.instruction, language)}
      </p>

      {exercise.kind === "listen_and_repeat" && exercise.model_sentence && (
        <div className="flex flex-col gap-1">
          <p lang={lang} className="text-xs font-medium uppercase tracking-wide text-lavender-700">
            {s.sayThis}
          </p>
          <p lang="en" className="text-2xl font-semibold text-lavender-800">
            {exercise.model_sentence}
          </p>
        </div>
      )}

      {exercise.kind === "repeat_in_chunks" && exercise.chunks && (
        <div className="flex flex-col gap-3">
          <p lang={lang} className="text-xs font-medium uppercase tracking-wide text-lavender-700">
            {s.parts}
          </p>
          <ol lang="en" className="flex flex-wrap items-center gap-2">
            {exercise.chunks.map((chunk, index) => (
              <li key={`${index}-${chunk}`} className="rounded-full bg-lavender-50 px-4 py-2 text-lg text-lavender-800">
                <span className="mr-1.5 text-sm text-lavender-700">{index + 1}</span>
                {chunk}
              </li>
            ))}
          </ol>
          <p lang="en" className="text-2xl font-semibold text-lavender-800">
            {exercise.model_sentence}
          </p>
        </div>
      )}

      {exercise.kind === "complete_the_frame" && exercise.frame && (
        <div className="flex flex-col gap-1">
          <p lang={lang} className="text-xs font-medium uppercase tracking-wide text-lavender-700">
            {s.frame}
          </p>
          <p lang="en" className="font-mono text-2xl text-lavender-800">
            {exercise.frame}
          </p>
        </div>
      )}

      {exercise.kind === "new_context" && exercise.question && (
        <div className="flex flex-col gap-1">
          <p lang={lang} className="text-xs font-medium uppercase tracking-wide text-teal-700">
            {s.newQuestion}
          </p>
          <p lang="en" className="text-2xl font-semibold">
            {exercise.question}
          </p>
          <p lang={lang} className="mt-2 text-sm text-ink-soft">
            {s.pattern}:{" "}
            <span lang="en" className="font-mono text-ink">
              {exercise.pattern}
            </span>
          </p>
        </div>
      )}

      {exercise.level === "guided" && (
        <p lang={lang} className="text-sm text-ink-soft">
          {s.pattern}:{" "}
          <span lang="en" className="font-mono text-ink">
            {exercise.pattern}
          </span>
        </p>
      )}

      {exercise.hint && (
        <div className="flex gap-2 rounded-2xl bg-lavender-50 p-3">
          <Lightbulb aria-hidden className="mt-0.5 size-5 shrink-0 text-lavender-600" />
          <p lang={lang}>{pick(exercise.hint, language)}</p>
        </div>
      )}

      {exercise.example && (
        <p lang={lang} className="text-sm text-ink-soft">
          {s.example}:{" "}
          <span lang="en" className="text-base text-ink">
            {exercise.example}
          </span>
        </p>
      )}

      <ListenPanel texts={exercise.speakable} speech={speech} disabled={micActive} s={s} />

      {!readOnly && lesson.offer_more_help && (
        <Notice tone="lavender">
          <span lang={lang}>{s.adapt.offerHelp}</span>
        </Notice>
      )}

      {!readOnly && exercise.available_requests.length > 0 && (
        <div className="flex flex-wrap gap-2" role="group" aria-label="Change the help you get">
          {exercise.available_requests.map((request) => (
            <Button
              key={request}
              variant={request === "easier" && lesson.offer_more_help ? "primary" : "secondary"}
              onClick={() => onAdjust(request)}
              disabled={controlsLocked}
              className="min-h-10 px-4 text-sm"
            >
              <span lang={lang}>{s.controls[request]}</span>
            </Button>
          ))}
        </div>
      )}
      {!readOnly && adjustError && <Notice>{adjustError.message}</Notice>}
    </Card>
  );
}

function AttemptInput({
  s,
  language,
  demo,
  scriptedAttempt,
  canRecord,
  speech,
  onMicActive,
  onRecording,
  transcribing,
  onTypeInstead,
  onScripted,
}: PracticeProps) {
  const lang = langAttr(language);
  if (demo) {
    return scriptedAttempt ? (
      <div className="flex flex-col gap-3">
        <p className="rounded-2xl bg-amber-50 p-3 text-amber-700" lang="en">
          “{scriptedAttempt.transcript}”
        </p>
        <Button onClick={onScripted} icon={<FlaskConical aria-hidden className="size-4" />} className="self-start">
          <span lang={lang}>{s.scriptedTry(scriptedAttempt.label)}</span>
        </Button>
      </div>
    ) : (
      <Notice tone="lavender">
        <span lang={lang}>{s.scriptEnded}</span>
      </Notice>
    );
  }
  if (!canRecord) {
    return (
      <Button variant="secondary" onClick={onTypeInstead}>
        Type your try
      </Button>
    );
  }
  return (
    <RecorderPanel
      submitLabel={s.recordTry}
      submit={transcribing}
      onSubmit={(recording) => {
        speech.stop();
        onRecording(recording);
      }}
      onTypeInstead={onTypeInstead}
      onActiveChange={(active) => {
        if (active) speech.stop();
        onMicActive(active);
      }}
    />
  );
}

function AttemptReview({
  s,
  attempt,
  onEditDraft,
  onBack,
  onCheck,
  checking,
}: PracticeProps & { attempt: Extract<AttemptStage, { stage: "review" }> }) {
  return (
    <TranscriptReview
      heard={attempt.heard}
      value={attempt.draft}
      onChange={onEditDraft}
      onConfirm={onCheck}
      onBack={onBack}
      confirmLabel={s.checkTry}
      backLabel={attempt.scripted ? "Back" : "Record again"}
      pending={checking.pending}
      error={checking.error}
      onRetry={onCheck}
      readOnly={attempt.scripted}
    />
  );
}

const LABEL_TONE: Record<ProgressLabel, "lavender" | "leaf" | "teal" | "amber"> = {
  practicing: "lavender",
  completed_with_help: "teal",
  used_independently: "leaf",
  needs_another_attempt: "amber",
};

function SourceChip({ result }: { result: EvaluateResponse }) {
  if (result.source === "demo_fixture") {
    return (
      <Chip tone="amber" icon={<FlaskConical aria-hidden className="size-3.5" />}>
        Scripted demo response
      </Chip>
    );
  }
  if (result.model === null) {
    return <Chip icon={<Scale aria-hidden className="size-3.5" />}>Checked by rules (no AI call)</Chip>;
  }
  return <Chip icon={<Bot aria-hidden className="size-3.5" />}>Checked with AI ({result.model})</Chip>;
}

function ResultCard({
  s,
  language,
  result,
  previous,
  onNextTry,
  onAdjust,
  adjusting,
  next,
  onNextImprovement,
  onAnswerAgain,
  canAnswerAgain,
  onBackToFeedback,
}: PracticeProps & { result: EvaluateResponse; previous: Lesson }) {
  const lang = langAttr(language);
  const adaptation = adaptationBetween(previous, result.lesson);
  const improvement = previous.improvement;
  const finished = result.next_step !== "continue";
  const label = result.skill_state.label;

  return (
    <Card className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2">
        <SourceChip result={result} />
        <Chip tone={LABEL_TONE[label]}>
          <span lang={lang}>{s.progress[label]}</span>
        </Chip>
      </div>

      <p lang={lang} className="text-lg">
        {pick(result.feedback, language)}
      </p>
      <p lang={lang} className="text-sm text-ink-soft">
        {s.demonstrated[result.demonstrated]}
      </p>

      <div className="flex flex-col gap-2 rounded-2xl bg-surface-muted p-4">
        <p lang={lang} className="text-xs font-medium uppercase tracking-wide text-ink-soft">
          {pick(SKILL_TITLES[result.comparison.skill_id], language)}
        </p>
        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <p lang={lang} className="text-xs text-ink-soft">
              {s.before}
            </p>
            <p className="text-ink-soft">{result.comparison.before}</p>
          </div>
          <div>
            <p lang={lang} className="text-xs text-leaf-700">
              {s.now}
            </p>
            <Highlight
              text={result.comparison.after}
              marks={
                result.evidence.span
                  ? // Green only for a success; otherwise the quote is the part still to work on.
                    [{ span: result.evidence.span, tone: result.outcome === "success" ? "evidence" : "focus" }]
                  : []
              }
            />
          </div>
        </div>
      </div>

      <details className="rounded-2xl border border-line p-3">
        <summary lang={lang} className="cursor-pointer font-medium">
          {s.pattern}
        </summary>
        <div className="mt-2 flex flex-col gap-1">
          <p lang="en" className="text-lg font-semibold text-lavender-800">
            {improvement.improved_expression}
          </p>
          <p lang="en" className="font-mono">
            {improvement.reusable_pattern}
          </p>
          <p lang={lang} className="text-ink-soft">
            {pick(improvement.explanation, language)}
          </p>
        </div>
      </details>

      {finished ? (
        <div className="flex flex-col gap-3">
          <p lang={lang} className="flex items-center gap-2 font-medium">
            <ListChecks aria-hidden className="size-5 text-leaf-600" />
            {result.next_step === "parked" ? s.parked : s.lessonComplete}
          </p>
          <div className="flex flex-wrap gap-2">
            {next && (
              <Button
                onClick={() => onNextImprovement(next.improvement)}
                icon={<ArrowRight aria-hidden className="size-4" />}
              >
                <span lang={lang}>{next.fromSaved ? s.anotherPoint : s.nextPoint}</span>
              </Button>
            )}
            {canAnswerAgain && (
              <Button variant="secondary" onClick={onAnswerAgain} icon={<RotateCcw aria-hidden className="size-4" />}>
                <span lang={lang}>{s.answerAgain}</span>
              </Button>
            )}
            <Button variant="ghost" onClick={onBackToFeedback} icon={<Undo2 aria-hidden className="size-4" />}>
              <span lang={lang}>{s.backToFeedback}</span>
            </Button>
          </div>
        </div>
      ) : (
        <div className="flex flex-col gap-3">
          {adaptation && (
            <p lang={lang} className="text-ink-soft">
              {s.adapt[adaptation]}
            </p>
          )}
          <div className="flex flex-wrap gap-2">
            <Button onClick={onNextTry} icon={<ArrowRight aria-hidden className="size-4" />}>
              <span lang={lang}>{s.nextTry}</span>
            </Button>
            {result.lesson.offer_more_help && result.lesson.exercise.available_requests.includes("easier") && (
              <Button variant="secondary" disabled={adjusting} onClick={() => onAdjust("easier")}>
                <span lang={lang}>{s.controls.easier}</span>
              </Button>
            )}
          </div>
        </div>
      )}
    </Card>
  );
}
