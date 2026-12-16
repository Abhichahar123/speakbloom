import { Keyboard, Mic, RotateCcw, Square, Upload } from "lucide-react";
import { useEffect, useRef } from "react";

import { type RecorderErrorCode, type Recording, useRecorder } from "../hooks/useRecorder";
import { MAX_RECORDING_LABEL_SECONDS, formatClock } from "../lib/audio";
import { Button, Notice } from "./ui";

const RECORDER_ERRORS: Record<RecorderErrorCode, string> = {
  permission_denied:
    "SpeakBloom needs your microphone to hear you. Allow microphone access in your browser settings, or upload a recording or type your answer.",
  no_microphone: "We couldn't find a microphone. You can upload a recording or type your answer instead.",
  mic_busy: "Another app is using your microphone. Close it and try again.",
  unsupported: "This browser can't record audio here. You can upload a recording or type your answer instead.",
  recorder_failed: "Recording didn't start. Please try again.",
  empty_recording: "That recording came out empty. Let's try once more.",
  interrupted: "The recording stopped unexpectedly. Please try again.",
  upload_not_audio: "That file isn't an audio recording. Please choose a voice note or audio file.",
  upload_too_large: "That file is too big. Please choose a recording under 30 seconds.",
  upload_empty: "That file is empty. Please choose another one.",
  upload_too_long: "That recording is longer than 30 seconds. Please choose a shorter one.",
};

export interface SubmitState {
  pending: boolean;
  error: { message: string; retryable: boolean } | null;
}

export function RecorderPanel({
  submitLabel,
  submit,
  onSubmit,
  onTypeInstead,
  allowUpload = true,
  onActiveChange,
}: {
  submitLabel: string;
  submit: SubmitState;
  onSubmit: (recording: Recording) => void;
  onTypeInstead?: () => void;
  allowUpload?: boolean;
  /** Called when the microphone becomes busy or free, so playback can be paused. */
  onActiveChange?: (active: boolean) => void;
}) {
  const recorder = useRecorder();
  const { state } = recorder;
  const micActive = state.status === "requesting" || state.status === "recording" || state.status === "stopping";
  useEffect(() => {
    onActiveChange?.(micActive);
  }, [micActive, onActiveChange]);
  useEffect(() => () => onActiveChange?.(false), [onActiveChange]);
  const fileInput = useRef<HTMLInputElement>(null);
  const recording = state.recording;
  const locked = submit.pending;

  return (
    <div className="flex flex-col gap-4">
      {state.status === "recording" || state.status === "stopping" ? (
        <div className="flex flex-col items-center gap-4 rounded-3xl bg-teal-50 p-5">
          <p className="text-sm font-medium text-teal-700" aria-live="polite">
            {state.status === "stopping" ? "Finishing…" : "Recording. Speak naturally."}
          </p>
          <p className="font-mono text-3xl tabular-nums text-ink" aria-label="Recording time">
            {formatClock(state.elapsedMs)}
            <span className="text-lg text-ink-soft"> / 0:{MAX_RECORDING_LABEL_SECONDS}</span>
          </p>
          <div className="w-full max-w-xs" aria-hidden>
            <div className="h-2.5 overflow-hidden rounded-full bg-teal-100">
              <div
                className="h-full rounded-full bg-teal-600 transition-[width] duration-75"
                style={{ width: `${Math.round(state.level * 100)}%` }}
              />
            </div>
            <p className="mt-1 text-center text-xs text-ink-soft">Microphone level</p>
          </div>
          <Button
            variant="teal"
            icon={<Square aria-hidden className="size-4 fill-current" />}
            onClick={recorder.stop}
            disabled={state.status === "stopping"}
          >
            Stop
          </Button>
        </div>
      ) : recording && state.status === "ready" ? (
        <div className="flex flex-col gap-3 rounded-3xl bg-surface-muted p-4">
          <audio controls src={recording.url} className="w-full" aria-label="Your recording">
            Your browser can't play this recording.
          </audio>
          {state.stoppedBecause === "max_duration" && (
            <p className="text-sm text-ink-soft">We stopped at {MAX_RECORDING_LABEL_SECONDS} seconds. That's plenty!</p>
          )}
          {state.stoppedBecause === "interrupted" && (
            <p className="text-sm text-ink-soft">The microphone disconnected, so we kept what you recorded.</p>
          )}
          <div className="flex flex-wrap gap-2">
            <Button busy={locked} onClick={() => onSubmit(recording)}>
              {submitLabel}
            </Button>
            <Button
              variant="secondary"
              icon={<RotateCcw aria-hidden className="size-4" />}
              onClick={recorder.discard}
              disabled={locked}
            >
              Record again
            </Button>
          </div>
        </div>
      ) : (
        <div className="flex flex-col items-center gap-3 py-2">
          <button
            type="button"
            onClick={() => void recorder.start()}
            disabled={state.status === "requesting"}
            className="flex size-24 items-center justify-center rounded-full bg-lavender-600 text-white shadow-lg shadow-lavender-200 transition-transform hover:scale-[1.03] hover:bg-lavender-700 disabled:opacity-60 motion-reduce:hover:scale-100"
            aria-label="Start recording"
          >
            <Mic aria-hidden className="size-10" />
          </button>
          <p className="text-sm text-ink-soft">
            {state.status === "requesting"
              ? "Waiting for microphone permission…"
              : `Tap to record, up to ${MAX_RECORDING_LABEL_SECONDS} seconds`}
          </p>
        </div>
      )}

      {state.status === "error" && state.error && <Notice>{RECORDER_ERRORS[state.error]}</Notice>}

      {submit.error && recording && (
        <Notice onRetry={submit.error.retryable ? () => onSubmit(recording) : undefined}>{submit.error.message}</Notice>
      )}

      {(state.status === "idle" || state.status === "error") && (
        <div className="flex flex-wrap justify-center gap-2">
          {allowUpload && (
            <>
              <input
                ref={fileInput}
                type="file"
                accept="audio/*,.m4a,.mp3,.wav,.ogg,.webm,.aac,.flac"
                className="sr-only"
                tabIndex={-1}
                aria-hidden
                onChange={(event) => {
                  const file = event.target.files?.[0];
                  event.target.value = "";
                  if (file) void recorder.loadFile(file);
                }}
              />
              <Button
                variant="ghost"
                icon={<Upload aria-hidden className="size-4" />}
                onClick={() => fileInput.current?.click()}
              >
                Upload a recording
              </Button>
            </>
          )}
          {onTypeInstead && (
            <Button variant="ghost" icon={<Keyboard aria-hidden className="size-4" />} onClick={onTypeInstead}>
              Type instead
            </Button>
          )}
        </div>
      )}
    </div>
  );
}
