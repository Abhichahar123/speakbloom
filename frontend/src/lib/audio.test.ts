import { describe, expect, it } from "vitest";

import {
  MAX_UPLOAD_BYTES,
  checkUploadFile,
  formatClock,
  pickMimeType,
  recordingFilename,
  rmsLevel,
} from "./audio";

describe("pickMimeType", () => {
  it("prefers WebM/Opus when available", () => {
    expect(pickMimeType(() => true)).toBe("audio/webm;codecs=opus");
  });

  it("falls back to what the browser actually supports (Safari: MP4)", () => {
    expect(pickMimeType((t) => t.startsWith("audio/mp4"))).toBe("audio/mp4;codecs=mp4a.40.2");
  });

  it("returns undefined when nothing is supported, and survives throwing checks", () => {
    expect(pickMimeType(() => false)).toBeUndefined();
    expect(
      pickMimeType(() => {
        throw new Error("boom");
      }),
    ).toBeUndefined();
  });
});

describe("recordingFilename", () => {
  it.each([
    ["audio/webm;codecs=opus", "recording.webm"],
    ["audio/ogg;codecs=opus", "recording.ogg"],
    ["audio/mp4", "recording.m4a"],
    ["audio/aac", "recording.aac"],
    ["AUDIO/WAV", "recording.wav"],
  ])("%s -> %s", (mime, name) => {
    expect(recordingFilename(mime)).toBe(name);
  });
});

describe("checkUploadFile", () => {
  it("accepts audio by MIME type or extension", () => {
    expect(checkUploadFile({ name: "a.bin", type: "audio/mpeg", size: 10 })).toBeNull();
    expect(checkUploadFile({ name: "voice-note.m4a", type: "", size: 10 })).toBeNull();
  });

  it("rejects empty, oversized and non-audio files", () => {
    expect(checkUploadFile({ name: "a.mp3", type: "audio/mpeg", size: 0 })).toBe("empty");
    expect(checkUploadFile({ name: "a.mp3", type: "audio/mpeg", size: MAX_UPLOAD_BYTES + 1 })).toBe(
      "too_large",
    );
    expect(checkUploadFile({ name: "photo.png", type: "image/png", size: 10 })).toBe("not_audio");
  });
});

describe("formatClock / rmsLevel", () => {
  it("formats elapsed time", () => {
    expect(formatClock(0)).toBe("0:00");
    expect(formatClock(29_500)).toBe("0:29");
    expect(formatClock(61_000)).toBe("1:01");
  });

  it("reports silence as zero and loud signals as at most one", () => {
    expect(rmsLevel(new Float32Array(128))).toBe(0);
    expect(rmsLevel(new Float32Array(128).fill(1))).toBe(1);
  });
});
