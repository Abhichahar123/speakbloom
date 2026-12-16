import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { useRecorder } from "./useRecorder";

class FakeTrack {
  kind = "audio";
  stop = vi.fn();
  onended: (() => void) | null = null;
}

class FakeStream {
  track = new FakeTrack();
  getTracks() {
    return [this.track];
  }
  getAudioTracks() {
    return [this.track];
  }
}

class FakeMediaRecorder {
  static supported = (type: string) => type.startsWith("audio/ogg");
  static isTypeSupported = (type: string) => FakeMediaRecorder.supported(type);
  static instances: FakeMediaRecorder[] = [];
  static payload: string = "opus-bytes";

  state: "inactive" | "recording" = "inactive";
  mimeType: string;
  ondataavailable: ((event: { data: Blob }) => void) | null = null;
  onstop: (() => void) | null = null;
  onerror: (() => void) | null = null;

  constructor(
    public stream: FakeStream,
    options?: { mimeType?: string },
  ) {
    this.mimeType = options?.mimeType ?? "";
    FakeMediaRecorder.instances.push(this);
  }

  start() {
    this.state = "recording";
  }

  stop() {
    this.state = "inactive";
    // Real browsers deliver the final chunk asynchronously, then fire stop.
    queueMicrotask(() => {
      this.ondataavailable?.({ data: new Blob([FakeMediaRecorder.payload], { type: this.mimeType }) });
      this.onstop?.();
    });
  }
}

let stream: FakeStream;
let getUserMedia: ReturnType<typeof vi.fn>;

beforeEach(() => {
  vi.useFakeTimers({
    toFake: ["setTimeout", "clearTimeout", "setInterval", "clearInterval", "performance", "Date"],
  });
  FakeMediaRecorder.instances = [];
  FakeMediaRecorder.payload = "opus-bytes";
  stream = new FakeStream();
  getUserMedia = vi.fn(async () => stream);
  vi.stubGlobal("MediaRecorder", FakeMediaRecorder);
  Object.defineProperty(navigator, "mediaDevices", { value: { getUserMedia }, configurable: true });
  URL.createObjectURL = vi.fn(() => "blob:recording");
  URL.revokeObjectURL = vi.fn();
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

async function startRecording(result: { current: ReturnType<typeof useRecorder> }) {
  await act(async () => {
    await result.current.start();
  });
}

async function advance(ms: number) {
  await act(async () => {
    vi.advanceTimersByTime(ms);
    await Promise.resolve();
  });
}

describe("useRecorder", () => {
  it("records with a supported MIME type and waits for the final chunk", async () => {
    const { result } = renderHook(() => useRecorder());
    await startRecording(result);
    expect(result.current.state.status).toBe("recording");
    expect(FakeMediaRecorder.instances[0]?.mimeType).toBe("audio/ogg;codecs=opus");

    await advance(2000);
    expect(result.current.state.elapsedMs).toBeGreaterThanOrEqual(1900);

    await act(async () => {
      result.current.stop();
      await Promise.resolve();
    });

    const { state } = result.current;
    expect(state.status).toBe("ready");
    expect(state.recording?.blob.size).toBeGreaterThan(0);
    expect(state.recording?.mimeType).toBe("audio/ogg;codecs=opus");
    expect(state.recording?.filename).toBe("recording.ogg");
    expect(stream.track.stop).toHaveBeenCalled();
  });

  it("opens the microphone only once on a double click", async () => {
    const { result } = renderHook(() => useRecorder());
    await act(async () => {
      void result.current.start();
      void result.current.start();
      await Promise.resolve();
    });
    expect(getUserMedia).toHaveBeenCalledTimes(1);
  });

  it("explains a denied microphone without creating a recorder", async () => {
    getUserMedia.mockRejectedValueOnce(Object.assign(new Error("denied"), { name: "NotAllowedError" }));
    const { result } = renderHook(() => useRecorder());
    await startRecording(result);
    expect(result.current.state).toMatchObject({ status: "error", error: "permission_denied" });
    expect(FakeMediaRecorder.instances).toHaveLength(0);
  });

  it("reports an empty recording instead of uploading nothing", async () => {
    FakeMediaRecorder.payload = "";
    const { result } = renderHook(() => useRecorder());
    await startRecording(result);
    await advance(1500);
    await act(async () => {
      result.current.stop();
      await Promise.resolve();
    });
    expect(result.current.state).toMatchObject({ status: "error", error: "empty_recording" });
  });

  it("stops automatically at the maximum duration and keeps the audio", async () => {
    const { result } = renderHook(() => useRecorder({ maxMs: 3000 }));
    await startRecording(result);
    await advance(3200);
    await act(async () => {
      await Promise.resolve();
    });
    expect(result.current.state.status).toBe("ready");
    expect(result.current.state.stoppedBecause).toBe("max_duration");
    expect(result.current.state.recording?.durationMs).toBeLessThanOrEqual(3000);
  });

  it("keeps a partial recording when the microphone disconnects", async () => {
    const { result } = renderHook(() => useRecorder());
    await startRecording(result);
    await advance(2000);
    await act(async () => {
      stream.track.onended?.();
      await Promise.resolve();
    });
    expect(result.current.state.status).toBe("ready");
    expect(result.current.state.stoppedBecause).toBe("interrupted");
  });

  it("releases the microphone when the component unmounts mid-recording", async () => {
    const { result, unmount } = renderHook(() => useRecorder());
    await startRecording(result);
    unmount();
    expect(stream.track.stop).toHaveBeenCalled();
    expect(FakeMediaRecorder.instances[0]?.state).toBe("inactive");
  });

  it("releases a microphone granted after unmount", async () => {
    let grant: (value: FakeStream) => void = () => undefined;
    getUserMedia.mockImplementationOnce(() => new Promise((resolve) => (grant = resolve)));
    const { result, unmount } = renderHook(() => useRecorder());
    let pending: Promise<void> = Promise.resolve();
    act(() => {
      pending = result.current.start();
    });
    unmount();
    grant(stream);
    await pending;
    expect(stream.track.stop).toHaveBeenCalled();
    expect(FakeMediaRecorder.instances).toHaveLength(0);
  });

  it("revokes the object URL when the recording is discarded", async () => {
    const { result } = renderHook(() => useRecorder());
    await startRecording(result);
    await advance(1500);
    await act(async () => {
      result.current.stop();
      await Promise.resolve();
    });
    act(() => result.current.discard());
    expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:recording");
    expect(result.current.state.status).toBe("idle");
  });

  it("stops our own speech playback before recording", async () => {
    const cancel = vi.fn();
    vi.stubGlobal("speechSynthesis", { cancel });
    const { result } = renderHook(() => useRecorder());
    await startRecording(result);
    expect(cancel).toHaveBeenCalled();
  });

  it("reports unsupported browsers instead of throwing", async () => {
    vi.stubGlobal("MediaRecorder", undefined);
    const { result } = renderHook(() => useRecorder());
    expect(result.current.supported).toBe(false);
    await startRecording(result);
    expect(result.current.state.error).toBe("unsupported");
  });

  it("rejects non-audio uploads before reading them", async () => {
    const { result } = renderHook(() => useRecorder());
    await act(async () => {
      await result.current.loadFile(new File(["x"], "notes.txt", { type: "text/plain" }));
    });
    expect(result.current.state.error).toBe("upload_not_audio");
  });
});
