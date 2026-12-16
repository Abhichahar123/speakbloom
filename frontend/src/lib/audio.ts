// Pure audio helpers, kept free of React so they are easy to test.

/** Recording stops here. Sarvam's REST API rejects anything over 30.0 s, and
 *  MediaRecorder needs a moment after stop() to flush, so leave a margin. */
export const MAX_RECORDING_MS = 29_500;
export const MAX_RECORDING_LABEL_SECONDS = 30;
export const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;
export const MIN_RECORDING_MS = 500;

/** Preferred formats in order. Opus in WebM/Ogg is what Chrome/Firefox/Edge
 *  record; Safari records AAC in MP4. */
export const MIME_CANDIDATES = [
  "audio/webm;codecs=opus",
  "audio/webm",
  "audio/ogg;codecs=opus",
  "audio/ogg",
  "audio/mp4;codecs=mp4a.40.2",
  "audio/mp4",
  "audio/aac",
] as const;

export function pickMimeType(isTypeSupported: (type: string) => boolean): string | undefined {
  return MIME_CANDIDATES.find((type) => {
    try {
      return isTypeSupported(type);
    } catch {
      return false;
    }
  });
}

const EXTENSIONS: Record<string, string> = {
  "audio/webm": "webm",
  "video/webm": "webm",
  "audio/ogg": "ogg",
  "audio/mp4": "m4a",
  "video/mp4": "m4a",
  "audio/x-m4a": "m4a",
  "audio/aac": "aac",
  "audio/mpeg": "mp3",
  "audio/mp3": "mp3",
  "audio/wav": "wav",
  "audio/x-wav": "wav",
  "audio/wave": "wav",
  "audio/flac": "flac",
  "audio/x-flac": "flac",
};

/** Base MIME type without codec parameters, lower-cased. */
export function baseMime(mimeType: string): string {
  return mimeType.split(";")[0]?.trim().toLowerCase() ?? "";
}

export function extensionForMime(mimeType: string): string | null {
  return EXTENSIONS[baseMime(mimeType)] ?? null;
}

export function recordingFilename(mimeType: string): string {
  return `recording.${extensionForMime(mimeType) ?? "webm"}`;
}

const ACCEPTED_EXTENSIONS = new Set(["webm", "ogg", "oga", "opus", "m4a", "mp4", "aac", "mp3", "wav", "flac"]);

export type UploadProblem = "not_audio" | "too_large" | "empty";

/** Quick client-side check so learners get instant feedback. The server
 *  re-validates the actual bytes. */
export function checkUploadFile(file: { name: string; type: string; size: number }): UploadProblem | null {
  if (file.size === 0) return "empty";
  if (file.size > MAX_UPLOAD_BYTES) return "too_large";
  const extension = file.name.split(".").pop()?.toLowerCase() ?? "";
  const looksLikeAudio =
    file.type.startsWith("audio/") || extensionForMime(file.type) !== null || ACCEPTED_EXTENSIONS.has(extension);
  return looksLikeAudio ? null : "not_audio";
}

export function formatClock(ms: number): string {
  const totalSeconds = Math.max(0, Math.floor(ms / 1000));
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = totalSeconds % 60;
  return `${minutes}:${seconds.toString().padStart(2, "0")}`;
}

/** Root-mean-square level of a time-domain buffer, scaled to 0..1 for display. */
export function rmsLevel(samples: Float32Array): number {
  if (samples.length === 0) return 0;
  let sum = 0;
  for (const sample of samples) sum += sample * sample;
  const rms = Math.sqrt(sum / samples.length);
  // Speech RMS is usually 0.01-0.3; a gentle curve makes quiet speech visible.
  return Math.min(1, Math.sqrt(rms) * 1.6);
}
