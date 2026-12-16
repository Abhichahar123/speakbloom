import { useCallback, useEffect, useMemo, useRef, useState } from "react";

/** Speaking rates. "Slow" is for listening to each word, not a judgement of the learner. */
export const RATE_NORMAL = 0.95;
export const RATE_SLOW = 0.7;

export function speechSupported(): boolean {
  return (
    typeof window !== "undefined" &&
    "speechSynthesis" in window &&
    typeof window.SpeechSynthesisUtterance === "function"
  );
}

/** English voices, Indian English first (closest to what learners hear around them). */
export function englishVoices(all: SpeechSynthesisVoice[]): SpeechSynthesisVoice[] {
  const rank = (voice: SpeechSynthesisVoice) => {
    const lang = voice.lang.toLowerCase().replace("_", "-");
    if (lang === "en-in") return 0;
    if (lang.startsWith("en-gb")) return 1;
    if (lang.startsWith("en-us")) return 2;
    return 3;
  };
  return all
    .filter((voice) => voice.lang.toLowerCase().startsWith("en"))
    .sort((a, b) => rank(a) - rank(b) || a.name.localeCompare(b.name));
}

/**
 * Browser text-to-speech for listen-and-repeat. Only one sentence plays at a
 * time; `stop()` is called whenever recording starts so they never overlap.
 */
export function useSpeech() {
  const supported = speechSupported();
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>([]);
  const [voiceURI, setVoiceURI] = useState<string | null>(null);
  const [speaking, setSpeaking] = useState<{ text: string; rate: number } | null>(null);
  const current = useRef<SpeechSynthesisUtterance | null>(null);

  useEffect(() => {
    if (!supported) return;
    const synth = window.speechSynthesis;
    const load = () => setVoices(englishVoices(synth.getVoices()));
    load();
    synth.addEventListener?.("voiceschanged", load);
    return () => {
      synth.removeEventListener?.("voiceschanged", load);
      synth.cancel();
    };
  }, [supported]);

  const voice = useMemo(
    () => voices.find((candidate) => candidate.voiceURI === voiceURI) ?? voices[0] ?? null,
    [voices, voiceURI],
  );

  const stop = useCallback(() => {
    if (!supported) return;
    current.current = null;
    window.speechSynthesis.cancel();
    setSpeaking(null);
  }, [supported]);

  const speak = useCallback(
    (text: string, rate: number = RATE_NORMAL) => {
      if (!supported) return;
      const synth = window.speechSynthesis;
      synth.cancel();
      const utterance = new window.SpeechSynthesisUtterance(text);
      utterance.lang = voice?.lang ?? "en-IN";
      if (voice) utterance.voice = voice;
      utterance.rate = rate;
      const finish = () => {
        if (current.current === utterance) {
          current.current = null;
          setSpeaking(null);
        }
      };
      utterance.onend = finish;
      utterance.onerror = finish;
      current.current = utterance;
      setSpeaking({ text, rate });
      synth.speak(utterance);
    },
    [supported, voice],
  );

  return { supported, voices, voice, setVoiceURI, speak, stop, speaking };
}
