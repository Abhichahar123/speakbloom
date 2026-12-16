import { Sprout } from "lucide-react";
import { useState } from "react";

import { RecorderPanel } from "./components/RecorderPanel";
import { TranscriptReview } from "./components/TranscriptReview";
import { Card, Eyebrow } from "./components/ui";
import type { Recording } from "./hooks/useRecorder";
import { useRequest } from "./hooks/useRequest";
import { api } from "./services/api";

const QUESTION = "Tell me about yourself.";

type Step = { name: "speak" } | { name: "review"; heard: string | null };

export default function App() {
  const [step, setStep] = useState<Step>({ name: "speak" });
  const [draft, setDraft] = useState("");
  const transcribe = useRequest();

  async function submitRecording(recording: Recording) {
    const result = await transcribe.run((signal) => api.transcribe(recording.blob, recording.filename, signal));
    if (result.ok) {
      setDraft(result.value.transcript);
      setStep({ name: "review", heard: result.value.transcript });
    }
  }

  return (
    <main className="mx-auto flex min-h-dvh max-w-xl flex-col gap-5 px-4 py-6">
      <header className="flex items-center gap-2">
        <Sprout aria-hidden className="size-7 text-lavender-600" />
        <span className="text-lg font-semibold">SpeakBloom</span>
      </header>
      <Card>
        <Eyebrow>Your question</Eyebrow>
        <h1 className="mt-1 text-2xl font-semibold">{QUESTION}</h1>
      </Card>
      <Card>
        {step.name === "speak" ? (
          <RecorderPanel
            submitLabel="Use this recording"
            submit={{ pending: transcribe.pending, error: transcribe.error }}
            onSubmit={(recording) => void submitRecording(recording)}
            onTypeInstead={() => {
              setDraft("");
              setStep({ name: "review", heard: null });
            }}
          />
        ) : (
          <TranscriptReview
            heard={step.heard}
            value={draft}
            onChange={setDraft}
            onConfirm={() => undefined}
            onBack={() => setStep({ name: "speak" })}
            confirmLabel="Looks right"
            pending={false}
            error={null}
          />
        )}
      </Card>
    </main>
  );
}
