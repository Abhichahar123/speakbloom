import { act, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { RATE_SLOW, englishVoices, useSpeech } from "./useSpeech";

const voice = (name: string, lang: string) => ({ name, lang, voiceURI: name }) as SpeechSynthesisVoice;

class FakeUtterance {
  lang = "";
  rate = 1;
  voice: SpeechSynthesisVoice | null = null;
  onend: (() => void) | null = null;
  onerror: (() => void) | null = null;
  constructor(public text: string) {}
}

function installSpeech(voices: SpeechSynthesisVoice[]) {
  const spoken: FakeUtterance[] = [];
  const synth = {
    getVoices: () => voices,
    speak: vi.fn((u: FakeUtterance) => spoken.push(u)),
    cancel: vi.fn(),
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
  };
  vi.stubGlobal("speechSynthesis", synth);
  vi.stubGlobal("SpeechSynthesisUtterance", FakeUtterance);
  return { synth, spoken };
}

afterEach(() => vi.unstubAllGlobals());

describe("englishVoices", () => {
  it("keeps English voices with Indian English first", () => {
    const sorted = englishVoices([
      voice("Hindi", "hi-IN"),
      voice("US", "en-US"),
      voice("India", "en-IN"),
      voice("UK", "en-GB"),
    ]);
    expect(sorted.map((v) => v.name)).toEqual(["India", "UK", "US"]);
  });
});

describe("useSpeech", () => {
  it("speaks one sentence at a time with the chosen rate and voice", () => {
    const { synth, spoken } = installSpeech([voice("US", "en-US"), voice("India", "en-IN")]);
    const { result } = renderHook(() => useSpeech());
    expect(result.current.supported).toBe(true);
    expect(result.current.voice?.name).toBe("India");

    act(() => result.current.speak("I belong to Delhi.", RATE_SLOW));
    expect(synth.cancel).toHaveBeenCalled(); // anything playing is stopped first
    expect(spoken[0]).toMatchObject({ text: "I belong to Delhi.", rate: RATE_SLOW, lang: "en-IN" });
    expect(result.current.speaking).toEqual({ text: "I belong to Delhi.", rate: RATE_SLOW });

    act(() => spoken[0]?.onend?.());
    expect(result.current.speaking).toBeNull();
  });

  it("lets the learner pick another voice", () => {
    const { spoken } = installSpeech([voice("India", "en-IN"), voice("UK", "en-GB")]);
    const { result } = renderHook(() => useSpeech());
    act(() => result.current.setVoiceURI("UK"));
    act(() => result.current.speak("Hello."));
    expect(spoken[0]?.voice?.name).toBe("UK");
  });

  it("stop cancels playback", () => {
    const { synth } = installSpeech([]);
    const { result } = renderHook(() => useSpeech());
    act(() => result.current.speak("Hello."));
    act(() => result.current.stop());
    expect(synth.cancel).toHaveBeenCalledTimes(2);
    expect(result.current.speaking).toBeNull();
  });

  it("reports unsupported browsers instead of failing", () => {
    vi.stubGlobal("SpeechSynthesisUtterance", undefined);
    const { result } = renderHook(() => useSpeech());
    expect(result.current.supported).toBe(false);
    expect(result.current.voices).toEqual([]);
    expect(() => result.current.speak("Hello.")).not.toThrow();
    expect(result.current.speaking).toBeNull();
  });
});
