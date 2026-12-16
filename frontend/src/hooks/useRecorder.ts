import { useCallback, useEffect, useRef, useState } from "react";

import {
  MAX_RECORDING_LABEL_SECONDS,
  MAX_RECORDING_MS,
  MIN_RECORDING_MS,
  checkUploadFile,
  extensionForMime,
  pickMimeType,
  recordingFilename,
  rmsLevel,
} from "../lib/audio";

export type RecorderErrorCode =
  | "unsupported"
  | "permission_denied"
  | "no_microphone"
  | "mic_busy"
  | "recorder_failed"
  | "empty_recording"
  | "interrupted"
  | "upload_not_audio"
  | "upload_too_large"
  | "upload_empty"
  | "upload_too_long";

export interface Recording {
  blob: Blob;
  url: string;
  mimeType: string;
  filename: string;
  durationMs: number | null;
  origin: "microphone" | "upload";
}

export type RecorderStatus = "idle" | "requesting" | "recording" | "stopping" | "ready" | "error";

export interface RecorderState {
  status: RecorderStatus;
  elapsedMs: number;
  /** Real microphone level (0..1) from an AnalyserNode, only while recording. */
  level: number;
  recording: Recording | null;
  error: RecorderErrorCode | null;
  stoppedBecause: "max_duration" | "interrupted" | null;
}

const INITIAL: RecorderState = {
  status: "idle",
  elapsedMs: 0,
  level: 0,
  recording: null,
  error: null,
  stoppedBecause: null,
};

export function isRecordingSupported(): boolean {
  return (
    typeof window !== "undefined" &&
    typeof window.MediaRecorder !== "undefined" &&
    typeof navigator.mediaDevices?.getUserMedia === "function"
  );
}

function classifyMediaError(error: unknown): RecorderErrorCode {
  const name = (error as { name?: string } | null)?.name;
  if (name === "NotAllowedError" || name === "SecurityError" || name === "PermissionDeniedError") {
    return "permission_denied";
  }
  if (name === "NotFoundError" || name === "DevicesNotFoundError" || name === "OverconstrainedError") {
    return "no_microphone";
  }
  if (name === "NotReadableError" || name === "TrackStartError") return "mic_busy";
  return "recorder_failed";
}

/** Best-effort duration of an uploaded file. Returns null when the browser
 *  can't tell (WebM often reports Infinity); the server measures it properly. */
function probeDuration(url: string): Promise<number | null> {
  return new Promise((resolve) => {
    const element = document.createElement("audio");
    const done = (value: number | null) => {
      window.clearTimeout(timer);
      element.removeAttribute("src");
      resolve(value);
    };
    const timer = window.setTimeout(() => done(null), 3000);
    element.preload = "metadata";
    element.onloadedmetadata = () =>
      done(Number.isFinite(element.duration) ? element.duration * 1000 : null);
    element.onerror = () => done(null);
    element.src = url;
  });
}

export interface UseRecorderOptions {
  maxMs?: number;
}

export function useRecorder({ maxMs = MAX_RECORDING_MS }: UseRecorderOptions = {}) {
  const [state, setState] = useState<RecorderState>(INITIAL);

  const mounted = useRef(true);
  // Synchronous guard: a double click must not open two microphones.
  const busy = useRef(false);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const timerRef = useRef<number | null>(null);
  const rafRef = useRef<number | null>(null);
  const audioContextRef = useRef<AudioContext | null>(null);
  const urlRef = useRef<string | null>(null);
  const startedAtRef = useRef(0);
  const stopReasonRef = useRef<RecorderState["stoppedBecause"]>(null);

  const releaseDevices = useCallback(() => {
    if (timerRef.current !== null) window.clearInterval(timerRef.current);
    timerRef.current = null;
    if (rafRef.current !== null) cancelAnimationFrame(rafRef.current);
    rafRef.current = null;
    void audioContextRef.current?.close().catch(() => undefined);
    audioContextRef.current = null;
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
  }, []);

  const revokeUrl = useCallback(() => {
    if (urlRef.current) URL.revokeObjectURL(urlRef.current);
    urlRef.current = null;
  }, []);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      const recorder = recorderRef.current;
      if (recorder && recorder.state !== "inactive") {
        recorder.ondataavailable = null;
        recorder.onstop = null;
        try {
          recorder.stop();
        } catch {
          // already stopping
        }
      }
      recorderRef.current = null;
      busy.current = false;
      releaseDevices();
      revokeUrl();
    };
  }, [releaseDevices, revokeUrl]);

  const startLevelMeter = useCallback((stream: MediaStream) => {
    const AudioContextClass =
      window.AudioContext ??
      (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    if (!AudioContextClass) return;
    try {
      const context = new AudioContextClass();
      const analyser = context.createAnalyser();
      analyser.fftSize = 1024;
      // Not connected to the speakers: no echo.
      context.createMediaStreamSource(stream).connect(analyser);
      audioContextRef.current = context;
      const samples = new Float32Array(analyser.fftSize);
      let lastUpdate = 0;
      const tick = (time: number) => {
        analyser.getFloatTimeDomainData(samples);
        if (time - lastUpdate > 60) {
          lastUpdate = time;
          const level = rmsLevel(samples);
          setState((s) => (s.status === "recording" ? { ...s, level } : s));
        }
        rafRef.current = requestAnimationFrame(tick);
      };
      rafRef.current = requestAnimationFrame(tick);
    } catch {
      // The meter is a nicety; recording works without it.
    }
  }, []);

  const stop = useCallback(() => {
    const recorder = recorderRef.current;
    if (recorder && recorder.state === "recording") {
      setState((s) => ({ ...s, status: "stopping", level: 0 }));
      recorder.stop(); // fires the final dataavailable, then onstop
    }
  }, []);

  const start = useCallback(async () => {
    if (busy.current) return;
    if (!isRecordingSupported()) {
      setState({ ...INITIAL, status: "error", error: "unsupported" });
      return;
    }
    busy.current = true;
    // Never record over our own speech playback.
    window.speechSynthesis?.cancel();
    revokeUrl();
    setState({ ...INITIAL, status: "requesting" });

    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true },
      });
    } catch (error) {
      busy.current = false;
      if (mounted.current) setState({ ...INITIAL, status: "error", error: classifyMediaError(error) });
      return;
    }
    if (!mounted.current) {
      stream.getTracks().forEach((track) => track.stop());
      busy.current = false;
      return;
    }
    streamRef.current = stream;

    const chosenType = pickMimeType((type) => MediaRecorder.isTypeSupported(type));
    let recorder: MediaRecorder;
    try {
      recorder = new MediaRecorder(stream, {
        ...(chosenType ? { mimeType: chosenType } : {}),
        audioBitsPerSecond: 128_000,
      });
    } catch {
      releaseDevices();
      busy.current = false;
      setState({ ...INITIAL, status: "error", error: "recorder_failed" });
      return;
    }

    recorderRef.current = recorder;
    chunksRef.current = [];
    stopReasonRef.current = null;

    recorder.ondataavailable = (event: BlobEvent) => {
      if (event.data && event.data.size > 0) chunksRef.current.push(event.data);
    };
    recorder.onerror = () => {
      stopReasonRef.current = "interrupted";
      if (recorder.state !== "inactive") recorder.stop();
    };
    recorder.onstop = () => {
      const durationMs = performance.now() - startedAtRef.current;
      releaseDevices();
      recorderRef.current = null;
      busy.current = false;
      if (!mounted.current) return;

      const type = recorder.mimeType || chosenType || chunksRef.current[0]?.type || "audio/webm";
      const blob = new Blob(chunksRef.current, { type });
      chunksRef.current = [];
      if (blob.size === 0 || durationMs < MIN_RECORDING_MS) {
        setState({
          ...INITIAL,
          status: "error",
          error: stopReasonRef.current === "interrupted" ? "interrupted" : "empty_recording",
        });
        return;
      }
      const url = URL.createObjectURL(blob);
      urlRef.current = url;
      setState({
        status: "ready",
        elapsedMs: Math.min(durationMs, maxMs),
        level: 0,
        recording: {
          blob,
          url,
          mimeType: type,
          filename: recordingFilename(type),
          durationMs: Math.min(durationMs, maxMs),
          origin: "microphone",
        },
        error: null,
        stoppedBecause: stopReasonRef.current,
      });
    };

    // A microphone unplugged or permission revoked mid-recording ends the track.
    stream.getAudioTracks().forEach((track) => {
      track.onended = () => {
        if (recorder.state === "recording") {
          stopReasonRef.current = "interrupted";
          recorder.stop();
        }
      };
    });

    try {
      recorder.start();
    } catch {
      recorderRef.current = null;
      releaseDevices();
      busy.current = false;
      setState({ ...INITIAL, status: "error", error: "recorder_failed" });
      return;
    }

    // One clock drives both the display and the auto-stop.
    startedAtRef.current = performance.now();
    setState({ ...INITIAL, status: "recording" });
    timerRef.current = window.setInterval(() => {
      const elapsed = performance.now() - startedAtRef.current;
      if (elapsed >= maxMs) {
        stopReasonRef.current = "max_duration";
        stop();
        return;
      }
      setState((s) => (s.status === "recording" ? { ...s, elapsedMs: elapsed } : s));
    }, 100);
    startLevelMeter(stream);
  }, [maxMs, releaseDevices, revokeUrl, startLevelMeter, stop]);

  const discard = useCallback(() => {
    if (busy.current) return;
    revokeUrl();
    setState(INITIAL);
  }, [revokeUrl]);

  const loadFile = useCallback(
    async (file: File) => {
      if (busy.current) return;
      const problem = checkUploadFile(file);
      if (problem) {
        const code: RecorderErrorCode =
          problem === "too_large" ? "upload_too_large" : problem === "empty" ? "upload_empty" : "upload_not_audio";
        setState({ ...INITIAL, status: "error", error: code });
        return;
      }
      const url = URL.createObjectURL(file);
      const durationMs = await probeDuration(url);
      if (!mounted.current) {
        URL.revokeObjectURL(url);
        return;
      }
      if (durationMs !== null && durationMs > MAX_RECORDING_LABEL_SECONDS * 1000 + 500) {
        URL.revokeObjectURL(url);
        setState({ ...INITIAL, status: "error", error: "upload_too_long" });
        return;
      }
      revokeUrl();
      urlRef.current = url;
      const extension = file.name.split(".").pop()?.toLowerCase() ?? "";
      const mimeType = file.type || "application/octet-stream";
      setState({
        ...INITIAL,
        status: "ready",
        elapsedMs: durationMs ?? 0,
        recording: {
          blob: file,
          url,
          mimeType,
          // Personal file names never leave the browser.
          filename: `recording.${extensionForMime(mimeType) ?? (extension || "audio")}`,
          durationMs,
          origin: "upload",
        },
      });
    },
    [revokeUrl],
  );

  return { state, start, stop, discard, loadFile, maxMs, supported: isRecordingSupported() };
}
