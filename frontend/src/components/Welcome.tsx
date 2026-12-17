import { FlaskConical, Footprints, Mountain, ShieldCheck } from "lucide-react";

import type { DemoScenario, ExplanationLanguage, FeedbackDepth, HealthResponse, Preferences } from "../types/api";
import { Button, Card, Chip, Eyebrow, Notice, Segmented } from "./ui";

const DEPTHS: { value: FeedbackDepth; title: string; hindi: string; body: string; icon: typeof Footprints }[] = [
  {
    value: "gentle",
    title: "One step at a time",
    hindi: "एक-एक कदम",
    body: "We pick one thing to practise and guide you closely, then step back as you get it.",
    icon: Footprints,
  },
  {
    value: "detailed",
    title: "Challenge me",
    hindi: "मुझे चुनौती दीजिए",
    body: "Up to three things, starting with less help. If it gets hard, help is offered, never forced.",
    icon: Mountain,
  },
];

const LANGUAGES: { value: ExplanationLanguage; label: string; lang: string }[] = [
  { value: "en", label: "English", lang: "en" },
  { value: "hi", label: "हिंदी", lang: "hi" },
  { value: "hinglish", label: "Hinglish", lang: "hi-Latn" },
];

export function Welcome({
  preferences,
  onPreferences,
  onStart,
  health,
  serverWaking,
  demos,
  onDemo,
}: {
  preferences: Preferences;
  onPreferences: (preferences: Preferences) => void;
  onStart: () => void;
  health: HealthResponse | null | "unreachable";
  serverWaking: boolean;
  demos: DemoScenario[];
  onDemo: (scenario: DemoScenario) => void;
}) {
  const ready = health !== null && health !== "unreachable";
  const liveAnalysis = ready && health.analysis.configured;
  const liveSpeech = ready && health.transcription.configured;

  return (
    <div className="flex flex-col gap-5">
      <Card>
        <h1 className="text-3xl font-semibold leading-tight">Speak a little. Learn a pattern. Try again.</h1>
        <p className="mt-3 text-ink-soft">
          Answer one question out loud, in English, Hindi or both. SpeakBloom notices what you got across, picks one
          small thing to practise, and adjusts how much help you get as you try again.
        </p>
        <p lang="hi" className="mt-2 text-ink-soft">
          हिंदी में बोलना गलती नहीं है। यह अंग्रेज़ी तक पहुँचने का पुल है।
        </p>
      </Card>

      <Card className="flex flex-col gap-5">
        <div className="flex flex-col gap-3">
          <Eyebrow>How much at once?</Eyebrow>
          <div role="radiogroup" aria-label="Feedback depth" className="grid gap-3 sm:grid-cols-2">
            {DEPTHS.map(({ value, title, hindi, body, icon: Icon }) => {
              const selected = preferences.feedback_depth === value;
              return (
                <button
                  key={value}
                  type="button"
                  role="radio"
                  aria-checked={selected}
                  onClick={() => onPreferences({ ...preferences, feedback_depth: value })}
                  className={`flex flex-col gap-1.5 rounded-2xl border-2 p-4 text-left transition-colors ${
                    selected ? "border-lavender-600 bg-lavender-50" : "border-line bg-surface hover:border-lavender-200"
                  }`}
                >
                  <span className="flex items-center gap-2 font-semibold">
                    <Icon aria-hidden className="size-5 text-lavender-600" />
                    {title}
                  </span>
                  <span lang="hi" className="text-sm text-ink-soft">
                    {hindi}
                  </span>
                  <span className="text-sm text-ink-soft">{body}</span>
                </button>
              );
            })}
          </div>
        </div>

        <div className="flex flex-col gap-2">
          <Eyebrow>Explanations in</Eyebrow>
          <Segmented
            label="Explanation language"
            options={LANGUAGES}
            value={preferences.explanation_language}
            onChange={(explanation_language) => onPreferences({ ...preferences, explanation_language })}
          />
          <p className="text-sm text-ink-soft">You can change both of these at any time.</p>
        </div>

        <div className="flex gap-3 rounded-2xl bg-surface-muted p-4 text-sm leading-relaxed text-ink-soft">
          <ShieldCheck aria-hidden className="mt-0.5 size-5 shrink-0 text-teal-700" />
          <div className="flex flex-col gap-1.5">
            <p className="font-medium text-ink">Before you speak: where your answer goes</p>
            <p>
              Your recording is sent to Sarvam AI, which turns speech into text. You check and edit that text first.
            </p>
            <p>
              The text you confirm, and each practice try, is sent to Google Gemini to find what to practise. SpeakBloom
              asks Gemini not to store these requests.
            </p>
            <p>
              SpeakBloom doesn't keep your recordings. Your progress is saved only in this browser, and you can clear it
              any time. Each AI service handles data under its own terms.
            </p>
          </div>
        </div>

        {health === null && serverWaking && (
          <Notice tone="lavender">
            Connecting to the SpeakBloom server. If nobody has used it for a while, it can take up to a minute to wake
            up.
          </Notice>
        )}
        {health === "unreachable" && (
          <Notice>We can't reach the SpeakBloom server right now. Please check your connection and reload.</Notice>
        )}
        {ready && !liveAnalysis && (
          <Notice tone="lavender">
            Live AI feedback isn't set up on this server, so live sessions are off. The demo journeys below show the
            full coaching flow with scripted answers.
          </Notice>
        )}
        {ready && liveAnalysis && !liveSpeech && (
          <Notice tone="lavender">Speech recognition isn't set up on this server, so you'll type your answers.</Notice>
        )}

        <Button onClick={onStart} disabled={!liveAnalysis} className="self-start">
          Start speaking
        </Button>
      </Card>

      {demos.length > 0 && (
        <Card className="flex flex-col gap-4">
          <div className="flex items-center gap-2">
            <FlaskConical aria-hidden className="size-5 text-amber-700" />
            <h2 className="text-lg font-semibold">Demo journeys</h2>
            <Chip tone="amber">Scripted, not live AI</Chip>
          </div>
          <p className="text-sm text-ink-soft">
            Two learners with scripted answers. The AI&apos;s part is played by stand-in responses we wrote by hand in
            the AI&apos;s output format; no AI model produced them. The coaching engine and the checks on every AI
            answer run for real, so you can see how help adapts across tries. No microphone or AI key needed.
          </p>
          <div className="grid gap-3 sm:grid-cols-2">
            {demos.map((scenario) => (
              <div key={scenario.id} className="flex flex-col gap-2 rounded-2xl border border-line p-4">
                <p className="font-semibold">{scenario.title}</p>
                <p className="flex-1 text-sm text-ink-soft">{scenario.description}</p>
                <Button variant="secondary" onClick={() => onDemo(scenario)} className="self-start">
                  Start this demo
                </Button>
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}
