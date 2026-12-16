# Progress

Read with `ASSIGNMENT.md` and `PLAN.md`. Only verified facts go here.

## Status

| Milestone | Status |
| --- | --- |
| M0 Research and planning | ✅ done |
| M1 Setup and API contracts | ⏳ next |
| M2 Audio and transcription | ⬜ |
| M3 Analysis and evidence | ⬜ |
| M4 Coaching engine and evaluation | ⬜ |
| M5 Memory and frontend | ⬜ |
| M6 Demo and integration tests | ⬜ |
| M7 Review, docs, deployment | ⬜ |

## Environment facts (2026-12-16)

- Repository was empty (no commits, empty remote). Greenfield build.
- Python 3.12.3 and 3.11.18 available; Node 22; ffmpeg 6.1.1.
- **Sarvam key**: saved as a network secret on this cloud environment; the
  proxy injects it into requests to `api.sarvam.ai`. Live STT calls work.
- **Gemini key**: not available in this session. The credential form can only
  save `Authorization: Bearer` keys, and Gemini expects `x-goog-api-key`. Live
  Gemini analysis is **unverified**; everything Gemini-related is tested
  against mocked HTTP responses that follow the documented schema.

## Verified provider facts

Sarvam (docs.sarvam.ai, read 2026-12-16):
- `POST https://api.sarvam.ai/speech-to-text`, header `api-subscription-key`,
  multipart `file`, `model=saaras:v4` (latest; v3 legacy; v2.5 deprecated),
  `mode` ∈ transcribe|translate|verbatim|translit|codemix, `language_code`
  optional (`unknown` = auto-detect).
- REST limit 30 s per request (verified: 30.3 s rejected). Formats: WAV, MP3,
  AAC, M4A, AIFF, OGG, OPUS, FLAC, MP4, AMR, WMA, WebM (auto-detected).
- Response: `request_id`, `transcript`, `language_code`,
  `language_probability`; optional timestamps only when requested.
- Errors `{error: {message, code, request_id}}`. Retry 429/500/502/503 with
  backoff; never 400/402/403.

Gemini (aistudio.google.com, where ai.google.dev now redirects; read 2026-12-16):
- Interactions API is recommended for new work; `generateContent` is legacy
  but supported. Interactions is GA on `v1`.
- `POST https://generativelanguage.googleapis.com/v1/interactions`, header
  `x-goog-api-key`. Body: `model`, `input`, `system_instruction` (string),
  `response_format: {type: "text", mime_type: "application/json", schema}`,
  `generation_config: {thinking_level, max_output_tokens}`, `store`.
- **Interactions are stored by default** (1 day free, 55 days paid) unless
  `store: false`. SpeakBloom always sends `store: false`.
- Response: `status` ∈ in_progress|requires_action|completed|failed|cancelled|
  incomplete|requires_continuation; output in `steps[]` with
  `type: "model_output"` → `content[]` `{type: "text", text}`.
- `gemini-3.8-flash`: stable, structured output supported, thinking levels
  low/medium/high (`minimal` returns an error).
- The v1 `GenerationConfig` has no `temperature` field, so none is sent.
- Schema subset: `minLength`/`maxLength` are ignored by the API, so length
  limits are enforced in Pydantic; `minItems`/`maxItems` are enforced.

## STT behaviour check

See `docs/stt-evaluation.md`. Summary: `codemix` preserved code-switching and
the grammar mistake on synthetic audio; lossy encodings of one robotic phrase
produced fluent substitutions, which is why confirmation is mandatory.

## Decisions log

- 2026-12-16: Interactions API v1 with `store: false` over `generateContent`
  (recommended path; privacy default handled explicitly).
- 2026-12-16: Direct REST via httpx rather than vendor SDKs.
- 2026-12-16: Sarvam `codemix` mode default (evidence above).
- 2026-12-16: Recorder auto-stops at 29.5 s; backend rejects > 30.0 s.
- 2026-12-16: Explanations generated in all three languages in one call so
  that switching language never changes the lesson.

## Limitations (running list)

- Live Gemini integration unverified (no key in this session).
- STT check used synthetic audio, not real learners.
- No pronunciation assessment (by design: nothing validated exists here).

## Test results

None yet.
