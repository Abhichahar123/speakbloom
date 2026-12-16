import { Snail, Square, Volume2 } from "lucide-react";

import { RATE_NORMAL, RATE_SLOW, type useSpeech } from "../hooks/useSpeech";
import type { Strings } from "../lib/i18n";

type Speech = ReturnType<typeof useSpeech>;

/** Listen-and-repeat controls for English sentences: normal, slow, replay, voice. */
export function ListenPanel({
  texts,
  speech,
  disabled,
  s,
}: {
  texts: string[];
  speech: Speech;
  /** True while the microphone is busy: playback would end up in the recording. */
  disabled: boolean;
  s: Strings;
}) {
  if (texts.length === 0) return null;
  if (!speech.supported) return <p className="text-sm text-ink-soft">{s.noSpeech}</p>;

  return (
    <div className="flex flex-col gap-3 rounded-2xl bg-teal-50 p-3 sm:p-4">
      <ul className="flex flex-col gap-2">
        {texts.map((text, index) => (
          <li key={`${index}-${text}`} className="flex flex-wrap items-center gap-2">
            <span lang="en" className="min-w-40 flex-1 font-medium text-ink">
              {text}
            </span>
            <SpeakButton
              text={text}
              rate={RATE_NORMAL}
              label={s.listen}
              speech={speech}
              disabled={disabled}
              stopLabel={s.stop}
            />
            <SpeakButton
              text={text}
              rate={RATE_SLOW}
              label={s.slowly}
              speech={speech}
              disabled={disabled}
              stopLabel={s.stop}
              slow
            />
          </li>
        ))}
      </ul>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs text-teal-700">{s.accentNote}</p>
        {speech.voices.length > 1 && (
          <label className="flex items-center gap-2 text-xs text-teal-700">
            {s.voice}
            <select
              className="max-w-48 rounded-lg border border-teal-100 bg-surface px-2 py-1 text-sm text-ink"
              value={speech.voice?.voiceURI ?? ""}
              onChange={(event) => speech.setVoiceURI(event.target.value)}
            >
              {speech.voices.map((voice) => (
                <option key={voice.voiceURI} value={voice.voiceURI}>
                  {voice.name} ({voice.lang})
                </option>
              ))}
            </select>
          </label>
        )}
      </div>
    </div>
  );
}

function SpeakButton({
  text,
  rate,
  label,
  stopLabel,
  speech,
  disabled,
  slow = false,
}: {
  text: string;
  rate: number;
  label: string;
  stopLabel: string;
  speech: Speech;
  disabled: boolean;
  slow?: boolean;
}) {
  const playing = speech.speaking?.text === text && speech.speaking.rate === rate;
  const Icon = playing ? Square : slow ? Snail : Volume2;
  return (
    <button
      type="button"
      disabled={disabled}
      onClick={() => (playing ? speech.stop() : speech.speak(text, rate))}
      aria-label={`${playing ? stopLabel : label}: ${text}`}
      className="inline-flex min-h-10 items-center gap-1.5 rounded-full border border-teal-100 bg-surface px-3 text-sm font-medium text-teal-700 hover:bg-teal-100 disabled:opacity-50"
    >
      <Icon aria-hidden className="size-4" />
      {playing ? stopLabel : label}
    </button>
  );
}
