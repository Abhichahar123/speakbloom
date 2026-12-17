import { Bot, FlaskConical, History as HistoryIcon, RotateCcw, Sprout } from "lucide-react";
import { useCallback, useEffect, useMemo, useReducer, useRef, useState } from "react";

import { Feedback } from "./components/Feedback";
import { History } from "./components/History";
import { Practice } from "./components/Practice";
import { RecorderPanel } from "./components/RecorderPanel";
import { TranscriptReview } from "./components/TranscriptReview";
import { Welcome } from "./components/Welcome";
import { Button, Card, Chip, Eyebrow, Notice, Segmented } from "./components/ui";
import type { Recording } from "./hooks/useRecorder";
import { useRequest } from "./hooks/useRequest";
import { useSpeech } from "./hooks/useSpeech";
import { langAttr, strings } from "./lib/i18n";
import {
  type LoadStatus,
  type Memory,
  createMemoryStore,
  emptyMemory,
  learningContext,
  withPreferences,
  withSkill,
} from "./lib/memory";
import { ApiError, api, healthWhenAwake } from "./services/api";
import {
  QUESTION,
  activeImprovements,
  initialSession,
  nextImprovement,
  nextScriptedAttempt,
  revisionOf,
  savedForLater,
  sessionReducer,
} from "./state/session";
import type {
  AnalyzeResponse,
  DemoScenario,
  ExplanationLanguage,
  FeedbackDepth,
  HealthResponse,
  Improvement,
  LearnerRequest,
  Preferences,
  SkillState,
} from "./types/api";

const LANGUAGE_OPTIONS: { value: ExplanationLanguage; label: string; lang: string }[] = [
  { value: "en", label: "English", lang: "en" },
  { value: "hi", label: "हिंदी", lang: "hi" },
  { value: "hinglish", label: "Hinglish", lang: "hi-Latn" },
];

export default function App() {
  const store = useMemo(() => createMemoryStore(), []);
  const initialLoad = useMemo(() => store.load(), [store]);
  const [memory, setMemory] = useState<Memory>(initialLoad.memory);
  const memoryRef = useRef(memory);
  const [memoryStatus] = useState<LoadStatus>(initialLoad.status);
  const [saveFailed, setSaveFailed] = useState(false);

  const [session, dispatch] = useReducer(sessionReducer, initialLoad.memory.preferences, initialSession);
  const [health, setHealth] = useState<HealthResponse | null | "unreachable">(null);
  const [serverWaking, setServerWaking] = useState(false);
  const [demos, setDemos] = useState<DemoScenario[]>([]);
  const [demosFailed, setDemosFailed] = useState(false);
  const [showHistory, setShowHistory] = useState(false);
  const [micActive, setMicActive] = useState(false);

  const speech = useSpeech();
  const transcribeRequest = useRequest();
  const analyzeRequest = useRequest();
  const evaluateRequest = useRequest();
  const coachRequest = useRequest();

  const demo = session.mode.kind === "demo";
  const language = session.preferences.explanation_language;
  const s = strings(language);
  const canRecord = health !== null && health !== "unreachable" && health.transcription.configured;

  useEffect(() => {
    const controller = new AbortController();
    healthWhenAwake(controller.signal, () => setServerWaking(true))
      .then(async (result) => {
        setHealth(result);
        if (!result.demo_fixtures_available) return;
        try {
          setDemos((await api.demoScenarios(controller.signal)).scenarios);
        } catch (error) {
          if (!(error instanceof ApiError && error.kind === "aborted")) setDemosFailed(true);
        }
      })
      .catch((error: unknown) => {
        if (!(error instanceof ApiError && error.kind === "aborted")) setHealth("unreachable");
      });
    return () => controller.abort();
  }, []);

  const persist = useCallback(
    (next: Memory) => {
      memoryRef.current = next;
      setMemory(next);
      setSaveFailed(store.available && !store.save(next));
    },
    [store],
  );

  const cancelRequests = useCallback(() => {
    for (const slot of [transcribeRequest, analyzeRequest, evaluateRequest, coachRequest]) slot.cancel();
  }, [transcribeRequest, analyzeRequest, evaluateRequest, coachRequest]);

  // --- preferences: change what is shown, never what was heard ---------------------------

  function updatePreferences(preferences: Preferences) {
    dispatch({ type: "setPreferences", preferences });
    if (!demo) persist(withPreferences(memoryRef.current, preferences));
  }

  // --- session lifecycle -----------------------------------------------------------------

  function beginLive() {
    cancelRequests();
    speech.stop();
    dispatch({
      type: "begin",
      mode: { kind: "live" },
      preferences: session.preferences,
      skills: memoryRef.current.skills,
    });
  }

  function beginDemo(scenario: DemoScenario) {
    cancelRequests();
    speech.stop();
    setShowHistory(false);
    dispatch({ type: "begin", mode: { kind: "demo", scenario }, preferences: scenario.preferences, skills: {} });
  }

  function restart() {
    cancelRequests();
    speech.stop();
    dispatch({ type: "restart" });
    if (session.mode.kind === "demo") {
      // Back to the learner's own preferences after a demo.
      dispatch({ type: "setPreferences", preferences: memoryRef.current.preferences ?? session.preferences });
    }
  }

  function clearHistory() {
    store.clear();
    const cleared = { ...emptyMemory(), preferences: memoryRef.current.preferences };
    persist(cleared);
    dispatch({ type: "historyCleared" });
  }

  // --- answer: record → review → analyse --------------------------------------------------

  async function submitAnswer(recording: Recording) {
    const sessionId = session.id;
    const result = await transcribeRequest.run((signal) => api.transcribe(recording.blob, recording.filename, signal));
    if (result.ok) dispatch({ type: "transcribed", sessionId, heard: result.value.transcript });
  }

  async function confirmAnswer() {
    if (session.phase.step !== "review") return;
    const transcript = session.phase.draft.trim();
    const sessionId = session.id;
    const mode = session.mode;
    const result = await analyzeRequest.run((signal) =>
      api.analyze(
        {
          transcript,
          question: mode.kind === "demo" ? mode.scenario.question : QUESTION,
          preferences: session.preferences,
          // Bounded history for the ranking rules; the server never forwards it to the AI.
          learning_context: mode.kind === "demo" ? [] : learningContext(memoryRef.current),
          demo_fixture_id: mode.kind === "demo" ? mode.scenario.analysis_fixture_id : null,
        },
        signal,
      ),
    );
    if (result.ok) dispatch({ type: "analyzed", sessionId, transcript, analysis: result.value });
  }

  // --- practice ---------------------------------------------------------------------------

  async function practiseImprovement(improvement: Improvement) {
    const sessionId = session.id;
    const result = await coachRequest.run((signal) =>
      api.lesson({ improvement, preferences: session.preferences }, signal),
    );
    if (result.ok) dispatch({ type: "lessonStarted", sessionId, lesson: result.value.lesson });
  }

  async function adjust(request: LearnerRequest) {
    const lesson = session.lesson;
    if (!lesson) return;
    const sessionId = session.id;
    const basedOn = revisionOf(lesson);
    const showingResult = session.phase.step === "practice" && session.phase.attempt.stage === "result";
    const result = await coachRequest.run((signal) => api.adjust({ lesson, request }, signal));
    if (!result.ok) return;
    dispatch({ type: "lessonAdjusted", sessionId, basedOn, lesson: result.value.lesson });
    if (showingResult) dispatch({ type: "nextAttempt" });
  }

  async function submitAttempt(recording: Recording) {
    const sessionId = session.id;
    const result = await transcribeRequest.run((signal) => api.transcribe(recording.blob, recording.filename, signal));
    if (result.ok) dispatch({ type: "attemptTranscribed", sessionId, heard: result.value.transcript });
  }

  async function checkAttempt() {
    const { phase, lesson } = session;
    if (phase.step !== "practice" || phase.attempt.stage !== "review" || !lesson) return;
    const attempt = phase.attempt.draft.trim();
    const scripted = phase.attempt.scripted ? nextScriptedAttempt(session) : null;
    const sessionId = session.id;
    const basedOn = revisionOf(lesson);
    const skillState: SkillState | null = session.skills[lesson.improvement.skill_id] ?? null;
    const result = await evaluateRequest.run((signal) =>
      api.evaluate(
        {
          attempt_transcript: attempt,
          lesson,
          preferences: session.preferences,
          skill_state: skillState,
          demo_fixture_id: scripted?.fixture_id ?? null,
        },
        signal,
      ),
    );
    if (!result.ok) return;
    dispatch({ type: "evaluated", sessionId, basedOn, attempt, result: result.value });
    if (session.mode.kind === "live") persist(withSkill(memoryRef.current, result.value.skill_state));
  }

  // --- render -----------------------------------------------------------------------------

  const savedSkills = Object.values(memory.skills).filter((skill): skill is SkillState => skill !== undefined);
  const { phase } = session;

  return (
    <div className="min-h-dvh">
      {session.mode.kind === "demo" && (
        <div role="note" className="sticky top-0 z-10 border-b border-amber-100 bg-amber-50 px-4 py-2.5 text-amber-700">
          <div className="mx-auto flex max-w-2xl flex-wrap items-center gap-x-3 gap-y-1 text-sm">
            <FlaskConical aria-hidden className="size-4 shrink-0" />
            <span className="font-semibold">Demo journey: {session.mode.scenario.title}.</span>
            <span>Scripted answers and hand-written stand-ins for the AI, not live AI. Nothing is saved.</span>
          </div>
        </div>
      )}

      <main className="mx-auto flex max-w-2xl flex-col gap-5 px-4 py-5">
        <header className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Sprout aria-hidden className="size-7 text-lavender-600" />
            <span className="text-lg font-semibold">SpeakBloom</span>
          </div>
          <div className="flex flex-wrap gap-1">
            <Button
              variant="ghost"
              icon={<HistoryIcon aria-hidden className="size-4" />}
              onClick={() => setShowHistory((open) => !open)}
              aria-expanded={showHistory}
              className="min-h-10 px-3 text-sm"
            >
              History
            </Button>
            {phase.step !== "welcome" && (
              <Button
                variant="ghost"
                icon={<RotateCcw aria-hidden className="size-4" />}
                onClick={restart}
                className="min-h-10 px-3 text-sm"
              >
                {demo ? "Leave demo" : "Start over"}
              </Button>
            )}
          </div>
        </header>

        {memoryStatus === "recovered" && (
          <Notice tone="lavender">
            Some saved progress couldn't be read, so that part was reset. Everything else is kept.
          </Notice>
        )}
        {saveFailed && !demo && (
          <Notice>
            This browser didn't let SpeakBloom save your progress. You can keep practising; it just won't be remembered.
          </Notice>
        )}
        {demosFailed && phase.step === "welcome" && (
          <Notice>The demo journeys couldn't be loaded. Please reload to try again.</Notice>
        )}

        {showHistory && (
          <History
            s={s}
            language={language}
            skills={savedSkills}
            storageAvailable={store.available}
            demo={demo}
            onClear={clearHistory}
            onClose={() => setShowHistory(false)}
          />
        )}

        {(phase.step === "feedback" || phase.step === "practice") && (
          <CoachBar
            language={language}
            depth={session.preferences.feedback_depth}
            onLanguage={(explanation_language) => updatePreferences({ ...session.preferences, explanation_language })}
            onDepth={(feedback_depth) => updatePreferences({ ...session.preferences, feedback_depth })}
            labels={s}
          />
        )}

        {phase.step === "welcome" && (
          <Welcome
            preferences={session.preferences}
            onPreferences={updatePreferences}
            onStart={beginLive}
            health={health}
            serverWaking={serverWaking}
            demos={demos}
            onDemo={beginDemo}
          />
        )}

        {(phase.step === "speak" || phase.step === "review") && (
          <Card>
            <Eyebrow>Your question</Eyebrow>
            <h1 className="mt-1 text-2xl font-semibold">
              {session.mode.kind === "demo" ? session.mode.scenario.question : QUESTION}
            </h1>
            <p className="mt-2 text-sm text-ink-soft">English, Hindi or both. Up to 30 seconds is plenty.</p>
          </Card>
        )}

        {phase.step === "speak" && (
          <Card>
            {canRecord ? (
              <RecorderPanel
                submitLabel="Use this recording"
                submit={{ pending: transcribeRequest.pending, error: transcribeRequest.error }}
                onSubmit={(recording) => void submitAnswer(recording)}
                onTypeInstead={() => dispatch({ type: "typeInstead" })}
                onActiveChange={setMicActive}
              />
            ) : (
              <div className="flex flex-col gap-3">
                <p className="text-ink-soft">
                  Speech recognition isn't available on this server, so please type your answer.
                </p>
                <Button onClick={() => dispatch({ type: "typeInstead" })} className="self-start">
                  Type my answer
                </Button>
              </div>
            )}
          </Card>
        )}

        {phase.step === "review" && (
          <Card>
            <TranscriptReview
              heard={phase.heard}
              value={phase.draft}
              onChange={(draft) => dispatch({ type: "editDraft", draft })}
              onConfirm={() => void confirmAnswer()}
              onBack={() => (demo ? restart() : dispatch({ type: "backToSpeak" }))}
              backLabel={demo ? "Leave demo" : "Record again"}
              confirmLabel="Get feedback"
              pending={analyzeRequest.pending}
              error={analyzeRequest.error}
              onRetry={() => void confirmAnswer()}
              readOnly={phase.scripted}
            />
          </Card>
        )}

        {phase.step === "feedback" && session.analysis && session.transcript && (
          <>
            <AnalysisSource analysis={session.analysis} />
            <Feedback
              s={s}
              language={language}
              transcript={session.transcript}
              analysis={session.analysis}
              lesson={session.lesson}
              active={activeImprovements(session)}
              saved={savedForLater(session)}
              onPractise={() => dispatch({ type: "startPractice" })}
              onPractiseOther={(improvement) => void practiseImprovement(improvement)}
              onAnswerAgain={() => dispatch({ type: "answerAgain" })}
              canAnswerAgain={!demo}
              busy={coachRequest.pending}
              error={coachRequest.error}
            />
          </>
        )}

        {phase.step === "practice" && session.lesson && (
          <Practice
            s={s}
            language={language}
            lesson={session.lesson}
            attempt={phase.attempt}
            demo={demo}
            scriptedAttempt={nextScriptedAttempt(session)}
            canRecord={canRecord}
            speech={speech}
            micActive={micActive}
            onMicActive={setMicActive}
            onAdjust={(request) => void adjust(request)}
            adjusting={coachRequest.pending}
            adjustError={coachRequest.error}
            onRecording={(recording) => void submitAttempt(recording)}
            transcribing={{ pending: transcribeRequest.pending, error: transcribeRequest.error }}
            onTypeInstead={() => dispatch({ type: "attemptTypeInstead" })}
            onScripted={() => {
              const next = nextScriptedAttempt(session);
              if (next) dispatch({ type: "attemptScripted", transcript: next.transcript });
            }}
            onEditDraft={(draft) => dispatch({ type: "editDraft", draft })}
            onBack={() => {
              evaluateRequest.clearError();
              dispatch({ type: "attemptBack" });
            }}
            onCheck={() => void checkAttempt()}
            checking={{ pending: evaluateRequest.pending, error: evaluateRequest.error }}
            onNextTry={() => dispatch({ type: "nextAttempt" })}
            next={nextImprovement(session)}
            onNextImprovement={(improvement) => void practiseImprovement(improvement)}
            onAnswerAgain={() => dispatch({ type: "answerAgain" })}
            canAnswerAgain={!demo}
            onBackToFeedback={() => dispatch({ type: "backToFeedback" })}
          />
        )}
      </main>
    </div>
  );
}

function CoachBar({
  language,
  depth,
  onLanguage,
  onDepth,
  labels,
}: {
  language: ExplanationLanguage;
  depth: FeedbackDepth;
  onLanguage: (language: ExplanationLanguage) => void;
  onDepth: (depth: FeedbackDepth) => void;
  labels: ReturnType<typeof strings>;
}) {
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
      <div className="flex items-center gap-2">
        <span lang={langAttr(language)} className="text-sm text-ink-soft">
          {labels.explainIn}
        </span>
        <Segmented label="Explanation language" options={LANGUAGE_OPTIONS} value={language} onChange={onLanguage} />
      </div>
      <Segmented
        label="Feedback depth"
        options={[
          { value: "gentle" as const, label: labels.depth.gentle, lang: langAttr(language) },
          { value: "detailed" as const, label: labels.depth.detailed, lang: langAttr(language) },
        ]}
        value={depth}
        onChange={onDepth}
      />
    </div>
  );
}

function AnalysisSource({ analysis }: { analysis: AnalyzeResponse }) {
  return (
    <div className="flex flex-wrap gap-2">
      {analysis.source === "demo_fixture" ? (
        <Chip tone="amber" icon={<FlaskConical aria-hidden className="size-3.5" />}>
          Scripted demo response
        </Chip>
      ) : (
        <Chip icon={<Bot aria-hidden className="size-3.5" />}>Live AI feedback ({analysis.model})</Chip>
      )}
    </div>
  );
}
