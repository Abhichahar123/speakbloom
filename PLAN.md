# SpeakBloom implementation plan

Ordered milestones with acceptance criteria. Status lives in `PROGRESS.md`.

## Guiding decisions

| Decision | Choice | Why |
| --- | --- | --- |
| Who decides what to teach | Deterministic Python engine (`backend/app/coaching/policy.py`) | The LLM finds teachable concepts and judges meaning. Selection, assistance level, simplification and moving on are rules that can be read, unit-tested and argued about. |
| STT provider | Sarvam `saaras:v4`, `mode=codemix` (configurable) | Verified 2026-12-16 on synthetic audio: `codemix` kept "I am belong to Delhi" and kept English in Latin script with Hindi in Devanagari. `transcribe`/`verbatim` turned English words into Devanagari; `translit` hallucinated. See `docs/stt-evaluation.md`. |
| STT alternatives | Not implemented | The brief says not to build multiple providers for the sake of abstraction. The `Transcriber` protocol has one method, so adding one is a single class. |
| LLM API | Gemini **Interactions API v1** (`POST /v1/interactions`), model `gemini-3.8-flash` (default changed to `gemini-3.5-flash-lite` on 2026-12-17: see PROGRESS), `store: false` | Google recommends Interactions for new work, and it is GA in `v1`. It **stores requests by default** (1 day free tier, 55 days paid), so every call sends `store: false`. Structured output via `response_format` with a JSON schema. |
| HTTP clients | `httpx.AsyncClient` against REST, no vendor SDKs | Two small, documented endpoints. Explicit timeouts and retries, easy to mock with `httpx.MockTransport`, fewer dependencies. |
| Explanation languages | The LLM writes every explanation in English, Hindi (Devanagari) and Hinglish (Roman) in one call | Switching language is instant and client-side. Re-calling the LLM could pick a *different* improvement, which would feel arbitrary. |
| Learner controls | `POST /api/coach/adjust`: deterministic, no AI | Keeps all policy logic in Python (no duplicated TS logic). Lesson materials (example, alternatives, hint, chunks, new-context question) come from the analysis, so controls need no new AI call. |
| Memory | Versioned LocalStorage on the client; engine returns the updated skill state | No backend progress endpoint, per the brief. Engine computes the update so labels have one source of truth. |
| Demo fixtures | Real backend, real evidence validator and real engine; only the AI provider output comes from `demo/fixtures` | Shows the adaptive engine working without keys. Responses carry `source: "demo_fixture"` and the UI shows a persistent banner. The fixture is only served if the request transcript matches the scripted one. |
| Deployment | One container: FastAPI serves the API and the built frontend | One service, one URL, no CORS in production. ffmpeg is installed for duration checks. |

## Milestones

### M0: Research and planning ✅
- Verify Sarvam and Gemini docs; record model IDs, parameters, limits.
- Run a small STT behaviour check (synthetic audio).
- Write ASSIGNMENT.md, PLAN.md, PROGRESS.md.

**Accept:** docs exist; every provider parameter in code traces to docs.

### M1: Project setup and API contracts
- `backend/`: FastAPI app factory, `Settings` (pydantic-settings), Pydantic
  schemas for all endpoints, error model `{error: {code, message, retryable}}`,
  `GET /health` (no secrets, booleans for configured providers), CORS from env,
  body-size guard, per-IP rate limiting, provider concurrency semaphore.
- `frontend/`: Vite + React + TS (strict) + Tailwind v4 + Lucide; API client
  with typed errors; TS types mirroring the schemas.
- Tooling: ruff, mypy, pytest; eslint, tsc, vitest.

**Accept:** `/health` works; bad bodies return 422 in the standard error shape;
lint, typecheck and tests pass on both sides.

### M2: Audio recording and transcription
- Backend `audio.py`: streaming size cap, magic-byte sniffing (WebM, Ogg, WAV,
  MP3, MP4/M4A, FLAC, AAC), ffprobe duration (packet fallback for browser WebM
  that has no duration header), temp file always removed.
- Backend `transcription.py`: Sarvam client; retry 429/5xx/timeouts (bounded,
  backoff, capped `Retry-After`); map 400 duration and unreadable-file errors to
  friendly codes; empty transcript → `no_speech_detected`.
- Frontend `useRecorder`: MIME negotiation, timer from one clock, 29.5 s
  auto-stop (Sarvam rejects > 30.0 s), real RMS level meter, waits for
  `onstop` after the final `dataavailable`, stops tracks, revokes URLs, handles
  unmount and denied mic. Upload fallback with client-side type/size checks.
- Transcript review screen: provider transcript kept read-only; learner edits a
  copy; analysis uses only the confirmed copy.

**Accept:** pytest covers empty, too-large, wrong-format, too-long, silent,
provider-down, timeout; vitest covers the recorder state machine; a real
Sarvam call succeeds through the API.

### M3: Language analysis and evidence validation
- `prompts.py`: shared principles block plus task blocks, versioned
  (`analysis-v1`, `evaluation-v1`; analysis is `analysis-v2` since 2026-12-17).
- `gemini.py`: Interactions client, `store: false`, `thinking_level` from env,
  parses `steps[type=model_output]`, handles non-`completed` statuses, retries.
- `evidence.py`: NFKC + casefold + quote unification + punctuation-insensitive
  token matching (Devanagari-safe tokeniser); returns spans. Semantic checks:
  grounded source phrase, improvement differs from source, `grammar` cannot
  target Hindi text, `language_bridge` must contain Hindi, no duplicates,
  grounded successes, length limits.
- Transcript passed as delimited data in the user turn, never in the system
  instruction; delimiter collisions escaped.

**Accept:** tests reject fabricated phrases, accept Unicode/whitespace variants,
allow an empty list for correct English, reject Hindi marked as grammar, and
handle invalid, incomplete or blocked provider output without crashing.

### M4: Adaptive coaching engine and practice evaluation
- `policy.py` (pure functions):
  - `select_improvements(analysis, prefs, history)`: gentle = 1, detailed = 3,
    scored by category, meaning impact, review need, past independent success,
    simplicity; ties by transcript order.
  - `start_lesson`: gentle → GUIDED, detailed → HINT.
  - `apply_outcome(lesson, outcome)`: GUIDED✓→HINT, HINT✓→INDEPENDENT,
    INDEPENDENT✓→complete; needs_help → one step more help; at GUIDED → chunked
    simplification; 3 consecutive needs_help → park the skill for review and
    move on (no endless repetition); uncertain → unchanged.
  - `apply_learner_request(lesson, request)`: hint / easier / another example
    / challenge; explicit requests lock the level so inferred difficulty does
    not override them (the engine then *offers* help instead).
  - `update_skill(state, outcome, demonstrated)`: counters, recent outcomes
    (last 5), review flag, label. Never "mastered" after one success.
- `evaluation.py`: Gemini judges whether the concept was used and returns an
  exact evidence phrase; deterministic code maps that to outcome (ungrounded
  evidence → uncertain). Near-copy of the model sentence in an INDEPENDENT task
  → repetition, not independent application.
- Endpoints: `/api/analyze`, `/api/evaluate`, `/api/coach/lesson` (start a
  lesson on another improvement), `/api/coach/adjust`. Each exercise lists
  `available_requests` so the UI shows only controls that apply.

**Accept:** policy tests cover every transition listed in the brief; the
evaluation tests cover alternative expressions, repetition vs application, and
unclear transcripts.

### M5: Learning memory and frontend experience
- `memory.ts`: versioned schema, validation on read, migration hook,
  malformed/unavailable storage tolerated, clear history.
- Session reducer (pure, tested): welcome → speak → review → feedback →
  practice → result, with request tokens so stale responses are dropped.
- Views: preferences, speaking, transcript review, feedback (successes, focus
  improvement, Hindi Bridge card), practice (level-specific exercise, listen &
  repeat), result (before/after, label, next step), history.
- Controls wired to `/api/coach/adjust`; language switch is local.
- Mobile-first, warm neutrals with lavender, teal and green; reduced motion;
  focus management; no red error lists.

**Accept:** vitest covers memory parsing, reducer transitions, preference
effects, retry exposure, duplicate-submit guard; build passes.

### M6: Demo scenarios and integration testing
- `demo/fixtures/a-confident.json`, `b-beginner.json`: scenario A
  (confident, challenge, English) and B (beginner, one step, Hinglish), each
  with an analysis fixture and scripted attempts keyed by skill.
- Backend fixture provider replaces only the AI calls; `GET
  /api/demo/scenarios` lists the journeys.
- Playwright run of both journeys against the real servers; screenshots.
- Live Sarvam check through `/api/transcribe`.

**Accept:** both journeys show adaptation across ≥ 2 attempts; banner visible;
responses carry `source: "demo_fixture"`.

### M7: Final review and deployment readiness
- Dockerfile (multi-stage), deployment notes, README with architecture
  diagram, decisions, limitations, privacy and real test results.
- Review pass over the checklist in the brief; fix and re-test.

**Accept:** all 16 acceptance criteria reported, each verified or explicitly not.
