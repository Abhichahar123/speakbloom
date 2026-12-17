# Progress

Read with `ASSIGNMENT.md` and `PLAN.md`. Only verified facts go here.

## Status

| Milestone | Status |
| --- | --- |
| M0 Research and planning | ✅ done |
| M1 Setup and API contracts | ✅ done |
| M2 Audio and transcription | ✅ done |
| M3 Analysis and evidence | ✅ done (live analysis and one live evaluation seen 2026-12-17) |
| M4 Coaching engine and evaluation | ✅ done |
| M5 Memory and frontend | ✅ done |
| M6 Demo and integration tests | ✅ done |
| M7 Review, docs, deployment | ✅ done (Docker image not built: see below) |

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
- 2026-12-16: "Challenge me" locks the assistance level: on difficulty the
  engine offers help instead of imposing it. "One step at a time" adapts
  automatically.
- 2026-12-16: Analysis returns every validated improvement ranked, plus the
  active ids for each depth, so switching depth needs no new AI call.
  `POST /api/coach/lesson` starts a lesson on another improvement.
- 2026-12-16: Some practice attempts are decided by rules alone (exact
  repeat at GUIDED/HINT, copy at INDEPENDENT, unchanged original). These
  report `prompt_version: "rules-v1"` and `model: null`.
- 2026-12-16: Learning history is used only by the ranking rules; it is not
  sent to Gemini.
- 2026-12-16: Each exercise lists `available_requests`, the learner controls
  that would change something right now. The UI shows only those, so no
  control is decorative.
- 2026-12-16: At the HINT step the model answer is hidden in the feedback
  view; the learner sees the hint and frame, not the sentence to copy.
- 2026-12-16: Provider retries run inside a total budget
  (`PROVIDER_BUDGET_SECONDS`, default 55 s) so the server never keeps
  retrying after the browser (70 s timeout) has given up.
- 2026-12-16: Prettier (print width 120) for the frontend.
- 2026-12-16: Demo fixtures are hand-written stand-ins in the model's output
  shape (no Gemini key here, so nothing could be recorded). The UI says so
  in those words. Real validator, engine and attempt rules run on them;
  responses carry `source: "demo_fixture"`, `model: null`,
  `prompt_version: "demo-fixture-v1"` (or `rules-v1` when rules decided).
  A fixture is served only for its exact scripted transcript and skill.
- 2026-12-16: Scripted demo attempts carry a skill id and the UI offers the
  next unused one for the active lesson, so learner controls or moving to
  another improvement never pair an attempt with the wrong lesson.
- 2026-12-16: Practice-step indicator shows position only (no ticks):
  lessons can start at HINT or step back, so a lower step isn't evidence
  it was done. Result evidence is green only for a success.
- 2026-12-17: Default model `gemini-3.5-flash-lite` (was `gemini-3.8-flash`),
  agreed with the owner: it was the only model that passed the full live
  request, while 3.8 and the other Flash models were overloaded. Smaller
  model, so feedback may be simpler. `check-gemini` still tries 3.8 first
  among the alternatives.

## Limitations (running list)

- 2026-12-17: Docker Hub pulls worked. The image was built with two
  sandbox-only changes (a scratch copy of the Dockerfile): the `ffmpeg`
  apt step removed, because the proxy answers apt's plain-HTTP requests
  to deb.debian.org with 405, and the sandbox CA trusted via
  `SSL_CERT_FILE`/`PIP_CERT`/`NODE_EXTRA_CA_CERTS`, because the proxy
  re-terminates TLS. All other steps ran unchanged (npm ci and build, pip
  install uv, uv sync --frozen --no-dev, copies, useradd). `docker run -e
  PORT=10000`: `/health` 200 with both providers unconfigured, `/` served
  the SpeakBloom page, `/api/demo/scenarios` returned both scenarios with
  `source: demo_fixture`, process uid 10001, `HEALTHCHECK` healthy.
- 2026-12-17 22:03–22:05 IST (times as shown by Render): the owner
  deployed commit `bdf5cd8` on Render's free plan with the Docker runtime.
  The unmodified Dockerfile built, including the `ffmpeg` apt step; the
  log showed "SpeakBloom 0.1.0 started (transcription configured=True,
  analysis configured=True)", "Uvicorn running on http://0.0.0.0:10000",
  and repeated `GET /health` 200 from Render's checker. Client addresses
  in the log are Render-internal (10.x), which confirms that with
  `TRUST_PROXY_HEADERS` off all visitors share the rate limit. The public
  URL is kept out of the repository because it runs on the owner's keys.
- 2026-12-17/18: the deployed app checked from the sandbox (its host
  allowed in this session's network settings). `/health`, `/` and
  `/api/demo/scenarios` returned 200; both demo journeys clicked through
  end to end in headless Chromium with no browser errors; `/api/transcribe`
  with a synthetic 10 s clip returned the correct live Sarvam transcript
  in 2.7 s. **`/api/analyze` failed:** 503 `provider_unavailable`, not
  retryable, on every try that evening (the last at 22:42 IST) and again
  at 00:55 and 00:57 IST. At 00:30 IST the owner's local run failed the
  same way (`Gemini error http=400 code=INVALID_ARGUMENT`), and
  `check-gemini` showed Google's message, "API key not valid. Please pass
  a valid API key.", for every model on both API versions. The key used on
  the laptop and on Render was no longer valid; the code had not changed
  since the last live success. The server logs only the code for these
  4xx errors (the message can quote learner text), so the check command
  was what found the cause. The owner created a new key: `check-gemini`
  then passed all four steps locally (real request 3.9 s). The new key
  was then set on Render (environment-triggered redeploy, live at 01:01
  IST), and `/api/analyze` with the scenario A answer returned 200 in
  9.5 s: `source: live`, `gemini-3.5-flash-lite`, `analysis-v2`, "I am
  belong to Delhi" → "I belong to Delhi." with a hint and a new-context
  question. Not exercised on the deployed app: `/api/evaluate` and a
  microphone run.
- 2026-12-18 ~01:06 IST: on the deployed app the owner saw "We can't reach
  the SpeakBloom server right now" on the welcome screen, though `/health`
  answered 200 in under 0.5 s from the sandbox a minute later. The exact
  cause wasn't captured. Two candidates, both real: the page had no
  `Cache-Control` (only `ETag`/`Last-Modified`), so a browser could show a
  cached page whose `/health` call then met a sleeping free instance; and
  a push had just started a redeploy. The app gave `/health` one 10 s try.
  Fixed by sending the page with `Cache-Control: no-cache` and retrying
  `/health` for about 70 s with a "Connecting" notice.
- 2026-12-18, after 01:15 IST: with that fix deployed the owner still saw the
  message. Their browser console showed `net::ERR_BLOCKED_BY_CLIENT` for
  all six `/health` tries, while opening `/health` directly in a tab
  worked. Disabling their ad-block extension made the app work. Cause:
  EasyPrivacy has the rule `||onrender.com/health`
  (`easyprivacy_thirdparty.txt`), so every onrender.com app's `/health`
  call from a page is blocked; the list ships with uBlock Origin 1.77.4
  and is on by default. Checked with `@ghostery/adblocker` 2.20.3 loaded
  with uBlock Origin 1.77.4's bundled default lists (EasyList,
  EasyPrivacy, the uBlock lists, URLhaus): a known tracker and `/health`
  were blocked; the page, its assets, `/api/status` and every other
  `/api/...` call the app makes were allowed. An attempt to load the
  extension itself in headless Chromium did not load it, so no browser
  run with the real extension was made. Fixed by serving the same answer
  at `/api/status` and pointing the website there; `/health` stays for
  the host's and Docker's health checks.
- Timings seen on the deployed app, single requests from the sandbox (not
  a measurement): `/api/transcribe` with a 10.12 s synthetic clip took
  2.7 s; four successful `/api/analyze` calls with the scenario A answer
  took 9.5 s (01:02 IST), 7.4 s (01:05), 4.4 s (01:13) and 3.4 s (01:24)
  on 2026-12-18.
- Earlier note, kept for history (superseded by the entries above):
  Docker image not built in this sandbox: Docker Hub returned 429 for
  anonymous pulls, ECR Public returned 429 and serves layers from a host
  this network blocks, and ghcr.io layers are blocked too. The runtime
  stage was reproduced outside Docker (frozen `--no-dev` install, `/app`
  layout, the exact `CMD`, the `HEALTHCHECK` command): UI, health and demos
  served, missing keys gave friendly errors. The Node build stage ran only
  as the same `npm ci` / `npm run build` on the host.

- Live Gemini integration unverified (no key in this session). Demo
  fixtures were written by hand, not recorded from Gemini.
- First live Gemini run (2026-12-17, the owner's Windows machine, own
  key): `POST /v1/interactions` returned HTTP 503 on all three tries, on
  repeated attempts minutes apart. Sarvam worked in the same run. Cause
  not known yet: the old log printed `status=unknown` and dropped
  Google's message. `app.check_gemini` was added to find out.
- First run of `check-gemini` on that machine (2026-12-17): `v1` gave no
  answer within 60 s to a one-word request for `gemini-3.8-flash`,
  `gemini-3.7-flash` and `gemini-3.5-flash`; `v1beta` answered in 2.7 s
  with HTTP 503 `service_unavailable`: "gemini-3.8-flash is currently
  experiencing high demand, spikes in demand are usually temporary". So
  the failure is Google's capacity, not the key or the request. Other
  models were not tried on `v1beta` in that run; the check now tries
  every documented Flash model on both versions.
- Second run of the check (2026-12-17): `gemini-3.5-flash-lite` on `v1`
  passed all four steps, including the real analysis request (HTTP 200,
  `completed`, JSON starting `{"transcript_clarity": "clear", ...` in
  6.2 s). This is the first verified live Gemini call. `gemini-3.6-flash`
  on `v1beta` answered plain requests (14–20 s) but not the JSON one
  within 60 s; the rest gave no answer within 25 s or HTTP 503 "high
  demand". Whether the app's validator accepts real model output has not
  been seen yet.
- The app then said feedback "isn't working on this server": `/health`
  showed the model as `GEMINI_MODEL=gemini-3.5-flash-lite`, i.e. the
  `.env` line had the name written twice. Settings now reject a model
  name that isn't a plain id, at startup, without echoing the value.
- With the line fixed (2026-12-17, 12:45–12:49 machine time): three real
  recordings went Sarvam → Gemini (`gemini-3.5-flash-lite`, `v1`) →
  validator → `POST /api/analyze` 200. Validator log for each:
  `clarity=clear`, improvements 0/1/1, successes 1/1/1, `rejected={}`,
  `repaired={}`. Two of the three needed retries after HTTP 503 (one and
  two retries), which recovered. No `/api/evaluate` call yet.
- Live practice (2026-12-17, same machine): analysis of "I have not
  studying anything yet" gave grammar → "I have not studied anything yet",
  pattern "I have not ____ yet.". At the listen-and-repeat step the
  learner said a new sentence, "I have not done my homework yet."; the UI
  showed "Checked with AI (gemini-3.5-flash-lite)", success, "Completed
  with help", "Next: a little less help". First live evaluation seen.
  Three defects showed up and were fixed the same day:
  1. The result said "You repeated it after the model" for any success at
     the guided step, though nothing checks that; it now describes the
     step instead (all three languages).
  2. No skill fitted have + past participle, so the model filed it under
     `simple_present` ("Present-tense verbs"). Added `present_perfect`
     (a new id; existing ids are never renamed).
  3. The explanation called "studied" after "have not" the past tense.
     The analysis prompt (`analysis-v2`) now names the past participle.
  All three were then seen working live (same day, after `git pull`): the
  explanation read "After have/has/had, use the third form of the verb
  (past participle like studied), not the '-ing' form."; a new practice
  sentence, "I have not finished my homework yet.", was judged live as a
  success under "Have + past participle"; and the result said "This was
  the listen-and-repeat step, so it counts as practice with help, not yet
  on your own." One run each, so a smoke test only.
- Scenario B shape, live (2026-12-17, same machine, Hinglish
  explanations): confirmed transcript "मेरा नाम अभिषेक है। I am from Delhi.
  मुझे software development पसंद है।" (Hindi in Devanagari, English in
  Latin script). Successes for the Hindi name and the English sentence;
  one bridge, "मुझे software development पसंद है" → "I like software
  development.", pattern "I like ____.". Switching to Hinglish changed the
  UI and the model's messages with no new request. Practice: answering in
  Hindi again → "Checked by rules (no AI call)", "Ek aur koshish karni
  hai", no score, "Agla step: wahi sentence, chhote parts mein"; the
  chunked step showed "I like" / "software development" with listen
  buttons; "I like cricket." → "Checked with AI (gemini-3.5-flash-lite)",
  "Madad ke saath poora kiya", "Agla step: thodi kam madad".
- `start.bat` and `check-gemini.bat` ran on the owner's Windows PC.
- Observed, not fixed: an answer that ignores the question ("Hello, how
  are you?" to "Tell me about yourself") got no improvements and "Well
  communicated"; relevance isn't judged.
- STT check used synthetic audio, not real learners.
- No pronunciation assessment (by design: nothing validated exists here).
- Roman Hindi detection uses a word list: it can miss words outside the
  list or misread rare English words that collide with it.
- Rate limiting is in memory, per process; several replicas would need a
  shared limiter.
- README shortened on 2026-12-18 for reviewers: these two points, the
  smaller model's teaching slip (above), the incidents and the sandbox
  Docker details are kept here rather than in the README.

## Test results

Actual runs, newest first.

- 2026-12-18 after moving the website to `/api/status`: backend `pytest`
  239 passed; `ruff`, `ruff format --check`, `mypy` clean. Frontend
  `vitest` 81 passed (8 files); typecheck and lint exit 0; `prettier
  --check` clean; build succeeded (JS 301.53 kB, gzip 93.66 kB). Built app
  in Chromium with every `/health` request aborted as `blockedbyclient`:
  the page never asked `/health`, `/api/status` and `/api/demo/scenarios`
  returned, the demo cards showed and no error notice appeared. Mutation
  checks: pointing the website back at `/health` made 12 frontend tests
  fail; removing the `/api/status` route made the backend test fail.

- 2026-12-18 after the waking-server fix: backend `pytest` 238 passed;
  `ruff`, `ruff format --check`, `mypy` clean. Frontend `vitest` 80
  passed (8 files); typecheck and lint exit 0; `prettier --check` clean;
  build succeeded (JS 301.52 kB, gzip 93.66 kB). Built app served locally
  by uvicorn: `/` sent `Cache-Control: no-cache`, the hashed JS file kept
  default caching. In Chromium with the first two `/health` calls forced
  to 502, "Connecting to the SpeakBloom server" showed after 161 ms and
  the demo cards after 4.5 s, with no "can't reach" message. Mutation
  checks: serving the site with plain `StaticFiles`, or asking `/health`
  once as before, each made the new tests fail.

- 2026-12-17 after the live-practice fixes: backend `pytest` 237 passed;
  `ruff`, `ruff format --check`, `mypy` clean. Frontend `vitest` 75
  passed (8 files); typecheck and lint exit 0; `prettier --check` clean;
  build succeeded (JS 300.88 kB, gzip 93.45 kB). Contract parity test
  confirms both sides list the same 12 skills.

- 2026-12-17 after changing the default model: backend `pytest` 237
  passed; `ruff`, `ruff format --check`, `mypy` clean.

- 2026-12-17 after validating `GEMINI_MODEL`: backend `pytest` 236
  passed; `ruff`, `ruff format --check`, `mypy` clean. Importing the app
  with `GEMINI_MODEL=GEMINI_MODEL=...` failed at startup with the fix in
  the message and no `input_value`. Mutation check: turning off
  `hide_input_in_errors` made 3 tests fail.

- 2026-12-17 after widening the check: backend `pytest` 231 passed;
  `ruff`, `ruff format --check`, `mypy` clean. Check run live with a fake
  key: all 12 model/version pairs answered HTTP 400 `INVALID_ARGUMENT`,
  reported as refused, not busy. Mutation check: calling every failure
  "busy" made a test fail.

- 2026-12-17 after the Gemini error fix: backend `pytest` 228 passed;
  `ruff`, `ruff format --check`, `mypy` clean. Frontend not changed.
  Unauthenticated `POST` to `v1/interactions` and `v1beta/interactions`
  from this sandbox: HTTP 403 with the body wrapped in a list,
  `[{"error": {"code": 403, "message": ..., "status": "PERMISSION_DENIED"}}]`.
  The parser expected a bare object, which is why the 503 was logged as
  `status=unknown`. `python -m app.check_gemini` with a fake key against
  the live endpoint printed `HTTP 400; code=INVALID_ARGUMENT; message=API
  key not valid...` for each candidate, and the key was never printed. With
  no key it exits 1 with a plain message. Mutation checks: dropping key
  redaction or the `code` fallback each made tests fail.

- 2026-12-16 after M7 (README, Dockerfile, `.env.example`): backend
  `pytest` 218 passed; `ruff`, `ruff format --check`, `mypy` clean.
  Frontend `vitest` 75 passed; typecheck and lint exit 0; `prettier
  --check` clean; build succeeded (JS 300.66 kB, gzip 93.37 kB). Secret
  scan of tracked and to-be-committed files: no keys, no recordings, no
  `.env`, no build output.

- 2026-12-16 after M6: backend `pytest` 218 passed; `ruff`, `ruff format
  --check` and `mypy` (app) clean. Frontend `vitest` 75 passed (8 files);
  `tsc -b`, `eslint`, `prettier --check` clean; build succeeded (JS
  300.66 kB, gzip 93.37 kB).
  Browser run (Playwright Chromium, 430×932) against uvicorn serving the
  built frontend, no Gemini key: confident journey 4 scripted attempts over
  2 lessons (hint → independent → complete, twice); beginner journey 5
  attempts (Hindi again → chunks; partly Hindi → chunks kept; chunks ✓ →
  hint; hint ✓ → independent; new question ✓ → complete). Every analyze and
  evaluate response had `source: "demo_fixture"`; 0 console errors;
  LocalStorage untouched. Mutation checks: reporting demo results as
  `live`, or using saved history in demo ranking, each made tests fail.
  Live Sarvam through `/api/transcribe`: scenario A audio returned the
  transcript verbatim with "I am belong"; scenario B webm kept the
  code-switching but heard "software development" as "soccer game बहुत",
  a fluent substitution (synthetic audio), which is why learners confirm
  the transcript. Empty and corrupt files returned `audio_empty` and
  `unsupported_media_type`.

- 2026-12-16 after M5: backend `pytest` 202 passed, `ruff` and `mypy`
  clean. Frontend `vitest` 72 passed (8 files); `tsc -b`, `eslint` and
  `prettier --check` clean; `npm run build` succeeded (JS 300.75 kB, gzip
  93.32 kB). The new UI has not yet been checked in a real browser.

- 2026-12-16 after M4: backend `pytest` 197 passed; `ruff check` clean;
  `mypy --strict` (app) clean. Frontend `tsc -b` and `eslint` clean.
  A deliberate mutation (treating `uncertain` as `needs_help`) made 4 policy
  tests fail, confirming they guard that rule.
- 2026-12-16 after M2: backend 45 passed; frontend vitest 33 passed; live
  `/api/transcribe` through Sarvam returned the codemix transcript for
  both scenario recordings (synthetic audio); real-browser recording via
  Playwright with a fake microphone produced a webm/opus upload that Sarvam
  transcribed.
