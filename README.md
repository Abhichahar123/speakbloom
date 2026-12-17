# SpeakBloom

An adaptive, bilingual (Hindi / English) spoken-English coach, built for the Seekho take-home.

A learner answers "Tell me about yourself" out loud, in English, Hindi or both. SpeakBloom transcribes
the answer, names what came across, picks **one** reusable pattern to practise, and then changes how
much help it gives based on how each practice attempt actually goes.

The core idea is **adaptive scaffolding**: an LLM finds teachable moments and judges meaning, but a
small **deterministic Python engine** decides how much help to give, which point to teach first, and
when to step back or set a point aside. Those rules are plain code, unit-tested, and can be argued
with.

```
Speak → Understand → Teach → Practise → Evaluate → Adapt
```

## Status at a glance

What was verified in this build, and what was not. Details are in [`PROGRESS.md`](PROGRESS.md).

| Area | Status |
| --- | --- |
| Backend tests (`pytest`) | ✅ 239 passed; `ruff`, `ruff format --check`, `mypy --strict` (app) clean |
| Frontend tests (`vitest`) | ✅ 81 passed; `tsc`, `eslint`, `prettier --check` clean |
| Production frontend build | ✅ `npm run build` succeeds (JS 301.53 kB, gzip 93.66 kB) |
| Both demo journeys in a real browser | ✅ Playwright + Chromium against the real server, no AI keys |
| Live speech-to-text (Sarvam `saaras:v4`) | ✅ Synthetic audio (2026-12-16), then **one real speaker** on a laptop microphone (2026-12-17): several English answers and one Hindi–English answer, whose confirmed transcript kept Hindi in Devanagari and English in Latin script ("मेरा नाम अभिषेक है। I am from Delhi. मुझे software development पसंद है।") |
| Live analysis (Gemini) | ✅ **Verified on 2026-12-17** with `gemini-3.5-flash-lite`: three real recordings went Sarvam → Gemini → evidence validator → feedback, with nothing rejected. Google's "busy" replies (HTTP 503) were retried and recovered. `gemini-3.8-flash` and the other Flash models were overloaded that day, which is why the default changed. See [Troubleshooting live feedback](#troubleshooting-live-feedback). |
| Live practice evaluation (Gemini) | ✅ **Seen working (2026-12-17):** three new sentences ("I have not done my homework yet.", "I have not finished my homework yet.", "I like cricket.") were judged by `gemini-3.5-flash-lite` as successes, and help stepped down. A smoke test, not a measure of accuracy. |
| Both scenarios, live, with a real voice | ✅ **2026-12-17:** a grammar slip ("I have not studying anything yet") and a Hindi–English answer each went through feedback and practice. In the Hindi one, answering the practice in Hindi again gave "one more try" with no score, decided by rules with no AI call, then the same sentence in smaller parts; "I like cricket." then passed and help stepped down. The explanation language switched to Hinglish without a new request. |
| Windows one-click scripts | ✅ `start.bat` and `check-gemini.bat` ran on the owner's Windows PC (2026-12-17) |
| Docker image and deployment | ✅ **Deployed on Render (2026-12-17)** from the unmodified Dockerfile, `ffmpeg` included: the build succeeded, the app started with both providers configured on the port Render assigned, and Render's `/health` checks returned 200. Checked against the deployed app (2026-12-18): both demo journeys ran end to end in a browser, a synthetic clip got a live Sarvam transcript, and the scenario A answer got live Gemini feedback (HTTP 200, `source: live`). Practice evaluation and a microphone run on the deployed app were not exercised from here. The link is shared with reviewers rather than published here, because it runs on the owner's API keys. |
| Real learners, real accents | ⚠️ **One speaker only** (the owner, a handful of recordings), so no accuracy or latency figures are claimed. Seen so far: on the deployed app a 10-second clip was transcribed in 2.7 s, and four feedback requests took 3.4–9.5 s. When Google was busy, retries made some waits longer. On synthetic audio one phrase was misheard ("software development" as "soccer game बहुत"), which is why learners check the transcript before feedback. |

## Quick start: the demo journeys (no keys needed)

**Windows:** install Node.js 22 or newer from https://nodejs.org, then double-click `start.bat`. It
installs uv if needed, installs the packages, builds the website, starts the server and opens
http://localhost:8000. Keep its window open while you use the app.

**Any system:** needs Python 3.11+ with [uv](https://docs.astral.sh/uv/), Node 22 and (optionally)
ffmpeg.

```bash
cd frontend && npm ci && npm run build && cd ..
```

```bash
cd backend && uv sync && FRONTEND_DIST_DIR=../frontend/dist uv run uvicorn app.main:app --port 8000
```

Open http://localhost:8000 and pick a demo journey. Without keys, live sessions are switched off and
say so; the demos run the real coaching engine on scripted answers.

## Full setup (live sessions)

1. Copy `.env.example` to `.env` in the repository root and add your keys:
   - `SARVAM_API_KEY` from https://dashboard.sarvam.ai (speech-to-text)
   - `GEMINI_API_KEY` from https://aistudio.google.com/apikey (analysis and evaluation)
2. Start the backend:

   ```bash
   cd backend && uv sync && uv run uvicorn app.main:app --reload --port 8000
   ```

3. In another terminal, start the frontend dev server. It proxies `/api` and `/health` to port 8000,
   so the browser never sees a provider URL or key:

   ```bash
   cd frontend && npm ci && npm run dev
   ```

4. Open http://localhost:5173.

`ffmpeg` (for `ffprobe`) is used to check that recordings are at most 30 seconds. Without it, the
duration check is skipped and Sarvam's own 30-second limit still applies.

## Troubleshooting live feedback

If feedback fails ("Feedback is having trouble right now"), run the Gemini check. It sends a fixed
sample answer (none of your recordings), retries nothing, and never prints your key.

**Windows:** double-click `check-gemini.bat`. **Any system:**

```bash
cd backend && uv run python -m app.check_gemini
```

It sends four requests, from a one-word reply up to the real feedback request, and prints Google's
HTTP status, error code and message for the first one that fails. If your settings fail, it tries
each Flash model from Google's model list on both API versions (`v1`, `v1beta`), waiting at most
25 s for the one-word reply. For the first one that passes every step, it prints the `.env` lines
to add (`GEMINI_BASE_URL=...` and/or `GEMINI_MODEL=...`). If every failure was Google being busy
(HTTP 429/5xx or no answer), it says so.

The running server's `/health` page shows the model it is using (never a key). A malformed
`GEMINI_MODEL` value stops the server at startup with a message naming the line to fix. The server log also shows Google's error code and message for rate-limit and
server errors (HTTP 429 and 5xx).

"Feedback isn't working on this server right now" means Google refused the request (HTTP 400, 401,
403 or 404), so retrying won't help. For these the server logs only the error code, because the
message can quote the learner's text; run the check to see Google's message. If every model fails
with "API key not valid", the key itself is the problem (this happened on 2026-12-17): create a
new key in Google AI Studio, put it in `.env`, and on a host also in the host's environment
settings, then restart or redeploy. `.env` is never pushed, so a host doesn't see changes to it.

## The two demo journeys

Both journeys run the **real** evidence validator, coaching engine and attempt rules. Only the AI's
part is scripted: each AI response is a hand-written stand-in, written in the exact JSON shape Gemini
is asked to return (`demo/fixtures/*.json`). **No model produced them.** The UI says so in a banner
on every demo screen, every demo response is labelled `source: "demo_fixture"` with `model: null`,
and nothing from a demo is saved. A fixture is served only for its exact scripted transcript and
skill, so a demo can't be used to get canned feedback on other text.

### A: Confident learner ("Challenge me", explanations in English)

> "Hello, my name is Priya. I am belong to Delhi. I completed my graduation last year. I am
> interested in software development."

1. **What came across:** three specific things the learner said well, quoted from their answer.
2. **The real error first:** "I am belong to Delhi" (grammar). "I completed my graduation" →
   "I graduated" is kept separate and marked *Optional*.
3. **A hint, not the answer:** "Challenge me" starts at the hint step, so the corrected sentence
   is hidden; the learner sees a clue and a frame (`I ___ to Delhi.`).
4. **Self-correction:** "I belong to Delhi." → success with help → the engine steps back to
   *On your own*.
5. **A new question:** "Where is your best friend from?" → "My best friend belongs to Lucknow, but
   we studied together in Delhi." → *Used independently* (note "belongs": the pattern was
   applied, not copied).
6. **The optional point next**, with the same two steps.

<img src="docs/screenshots/a-feedback.jpg" alt="Feedback for the confident learner: three specific successes, then the grammar point shown as a hint without the answer" width="320">

### B: Beginner who keeps switching to Hindi ("One step at a time", Hinglish)

> "Mera naam Priya hai. I am from Delhi. Maine graduation complete kiya hai last year. Mujhe software
> development pasand hai."

1. **Every idea is recognised**, including those said in Hindi. Hindi is treated as a bridge, never
   as an error.
2. **One manageable expression:** `Mujhe ___ pasand hai` → `I like ___`, explained in Hinglish, as
   listen-and-repeat. The two other bridges are saved for later.
3. **Hindi again** ("Mujhe software development pasand hai.") → encouraging feedback, and the
   *same* sentence comes back **in smaller parts** (`I like` / `software development.`).
4. **Half English, half Hindi** ("I software development pasand.") → credit for starting in
   English, chunks kept, no negative score. The point is not set aside yet.
5. **Success in parts** → hint step → **success with a hint** → *On your own*.
6. **A new question:** "What food do you like?" → "I like aloo paratha. Mujhe bahut pasand hai." →
   *Used independently*. The Hindi afterwards is fine.

<p>
<img src="docs/screenshots/b-hindi-again.jpg" alt="After answering in Hindi again: encouraging feedback and a note that the next step uses smaller parts" width="260">
<img src="docs/screenshots/b-chunks.jpg" alt="The same sentence split into two parts, each with listen buttons" width="260">
<img src="docs/screenshots/b-new-question.jpg" alt="Final result: the new answer with 'I like aloo paratha' highlighted as evidence, marked as used independently" width="260">
</p>

## Architecture

```mermaid
flowchart LR
  subgraph Browser
    UI[React UI<br/>session state machine]
    MEM[(LocalStorage<br/>skill history, preferences)]
    REC[MediaRecorder]
    TTS[SpeechSynthesis]
  end
  subgraph Server["FastAPI (stateless)"]
    AUD[Audio checks<br/>size, real format, duration]
    VAL[Evidence validator]
    ENG[Coaching engine<br/>deterministic rules]
    RUL[Attempt rules]
    FIX[Demo fixtures]
  end
  STT[Sarvam saaras:v4]
  LLM[Gemini 3.5 Flash-Lite<br/>Interactions API, store:false]

  REC -->|audio| AUD --> STT
  UI -->|confirmed transcript| VAL
  LLM -->|proposed feedback| VAL --> ENG
  UI -->|attempt| RUL --> ENG
  LLM -->|observations| RUL
  FIX -.->|demo only, instead of Gemini| VAL
  FIX -.-> RUL
  ENG -->|lesson + skill state| UI
  UI <--> MEM
  UI --> TTS
```

- **One origin.** In production FastAPI also serves the built frontend, so there is one service,
  one URL and no CORS. In development Vite proxies the API.
- **Stateless server.** The client sends the current lesson back with each request, and the server
  re-renders the exercise from the lesson's state, so the exercise always matches the rules. A client
  could still edit its own lesson state; with no accounts or scores, that only affects its own
  practice.
- **Learning history lives in the browser** (versioned LocalStorage). There is no progress endpoint.
  The engine computes each skill-state update, so labels have one source of truth.

### Request flow

| Endpoint | What it does | AI call? |
| --- | --- | --- |
| `GET /health` | Version, whether each provider is configured, whether demos loaded. No secrets. Used by the host's and Docker's health checks. | No |
| `GET /api/status` | The same answer as `/health`. The website asks this one, because ad blockers (the EasyPrivacy list, on by default in uBlock Origin) block browser requests to `onrender.com/health`. | No |
| `POST /api/transcribe` | Multipart audio → raw transcript, provider, model, mode, measured duration. | Sarvam |
| `POST /api/analyze` | Confirmed transcript + preferences + bounded history → successes, ranked improvements, active ones per depth, first lesson. | Gemini (or a demo fixture) |
| `POST /api/evaluate` | Attempt + lesson + skill state → outcome, evidence, feedback, next lesson state, updated skill state. | Only if the rules can't decide |
| `POST /api/coach/lesson` | Start a lesson on another improvement. | No |
| `POST /api/coach/adjust` | Apply a learner control (hint, easier, another example, challenge). | No |
| `GET /api/demo/scenarios` | The two scripted journeys. | No |

Every error is `{"error": {"code", "message", "retryable"}}` with a learner-friendly message.
Pydantic models (`backend/app/schemas.py`) and TypeScript types (`frontend/src/types/api.ts`) are
kept in step by a test (`tests/test_contract_parity.py`). OpenAPI docs are at `/api/docs`.

## The adaptive coaching engine

All in `backend/app/coaching/policy.py`, pure functions, no AI.

**Starting point comes from the learner's explicit choice, never from inference.**

| Feedback depth | Active points | Starts at | When it gets hard |
| --- | --- | --- | --- |
| One step at a time (`gentle`) | 1 | GUIDED (listen and repeat) | Help is added automatically |
| Challenge me (`detailed`) | up to 3 | HINT, level locked | Help is **offered**, not imposed |

**Assistance levels:** GUIDED (model sentence, listen and repeat; simplified = in small parts) →
HINT (clue + frame, answer hidden) → INDEPENDENT (a new question in a new context).

**After each attempt:**

| Outcome | Effect |
| --- | --- |
| success | One step less help. Success at INDEPENDENT completes the lesson. |
| needs_help | One step more help (INDEPENDENT → HINT → GUIDED → GUIDED in parts). If the learner chose "Challenge me", the level stays and help is offered instead. Three in a row → the point is set aside and marked for review: no endless repetition. |
| uncertain | Nothing changes. Unclear evidence never reduces help and never sets a point aside. |

**What counts as what** (`backend/app/coaching/evaluation.py`):

- *Guided repetition*: success at GUIDED.
- *Assisted recall*: success at HINT, or at INDEPENDENT after asking for a hint or an example.
- *Independent application*: success on the new question without help.
- Repeating the practice sentence at INDEPENDENT is **not** independent application.
- One success is never "mastery". The engine tracks guided and independent successes separately
  and keeps the last five outcomes per skill.

**Progress labels:** *Practicing*, *Completed with help*, *Used independently*, *Needs another
practice attempt*. A label changes only on a decided outcome; *uncertain* changes nothing.

**Which point first** (ranking; ties go to the shorter sentence, then transcript order):

| Signal | Points |
| --- | --- |
| Meaning impact: blocks meaning / noticeable / minor | +3 / +2 / +1 |
| Category: grammar or Hindi bridge / more-natural phrasing | +2 / 0 |
| Skill marked for review | +2 |
| Skill already used independently at least twice (and not marked for review) | −3 |
| Last label was "needs another practice attempt" | +1 |

**Learner controls** are applied by the same rules (`/api/coach/adjust`), and each exercise lists
the controls that would change something right now (`available_requests`). The UI shows only
those, so no button is decorative. Changing explanation language or feedback depth never
re-transcribes or re-analyses: all three languages arrive in one response, and the engine returns
the active points for both depths.

## Evidence strategy

The model proposes; code decides what reaches the learner (`backend/app/coaching/validation.py`,
`evidence.py`).

- **Grounding.** Every success and improvement must quote the transcript. Matching uses NFKC,
  casefolding, unified quotes and punctuation-insensitive tokens (Devanagari-safe), and the span
  shown to the learner is cut from the transcript itself, not copied from the model.
- **Per-item rejection.** One bad suggestion is dropped, not the whole answer. Rejection reasons
  include: not in the transcript, no actual change, Hindi labelled as an English grammar error,
  a "bridge" with no Hindi in it, a suggestion that isn't English, overlap with an earlier item.
  The count of dropped items is reported (`rejected_count`).
- **Repairs, not inventions.** A missing pattern falls back to the improved sentence; a hint that
  gives away the answer is replaced with a neutral template.
- **An empty list is a valid answer** for correct English. An unclear transcript gets a
  clarification request instead of guesses.
- **Attempt evaluation** is checked the same way: a "yes, the pattern was used" verdict without a
  quote that is really in the attempt becomes *uncertain*, never success. Clear cases are decided by
  rules with no model call (`prompt_version: "rules-v1"`).
- **Transcripts are data, never instructions.** They go in the user turn inside delimiter tags
  (anything in the transcript that looks like one of those tags is removed first), never in the
  system instruction. Output is constrained by a JSON
  schema and then validated again with Pydantic, because Gemini ignores string-length limits.

## Key decisions and trade-offs

| Decision | Why | Cost |
| --- | --- | --- |
| Rules, not the LLM, choose help level and focus | Predictable, testable, explainable; no "the model felt like it" | Rules are coarse; tuning needs real learner data |
| Gemini Interactions API v1 over `generateContent` | Google's recommended path for new work; GA on v1 | Stores requests by default, so every call sends `store: false` |
| `gemini-3.5-flash-lite` as the default model | The only model that passed the full request live on 2026-12-17; `gemini-3.8-flash` and the other Flash models were overloaded or not answering | A smaller model, so feedback may be simpler; set `GEMINI_MODEL` to change it |
| Direct REST with httpx, no SDKs | Two small endpoints; explicit timeouts, retries, easy mocking | Hand-maintained request shapes |
| Sarvam `codemix` mode | On test audio it kept "I am belong" and kept English in Latin script ([evaluation](docs/stt-evaluation.md)) | Tested on synthetic audio and one real speaker |
| All three explanation languages in one call | Switching language never changes the lesson | Larger responses |
| Learner must confirm the transcript | STT can substitute fluent words (seen in testing: "software development" heard as "soccer game बहुत") | One extra step |
| Retries inside a 55 s budget | Never retry after the browser (70 s timeout) has given up | A slow provider fails sooner |
| History only used by ranking rules, never sent to the model | Less data to the model; history can't steer feedback text | The model can't refer to past sessions |
| Hand-written demo fixtures, real engine | Demos work without keys and show real adaptation | Fixtures show intended model behaviour, not measured behaviour |

## Privacy and safety

- **Before any recording**, the welcome screen says where the answer goes: audio to Sarvam for
  transcription; the confirmed text and practice tries to Google Gemini; SpeakBloom keeps no
  recordings.
- **No audio is stored.** Uploads go to a temporary file for format and duration checks and are
  deleted in a `finally` block. The browser keeps a recording only in memory, so the learner can
  retry after a failure.
- **Gemini requests send `store: false`.** Sarvam's data retention terms were **not** verified;
  each provider handles data under its own terms, and the UI says so.
- **Keys are server-side only**, read from the environment; `.env` is git-ignored and `.env.example`
  has none.
- **No transcripts in logs.** Logs carry counts, status codes and reason codes only.
- **Bounded history.** At most 12 skill states are sent, and only to the ranking rules.
- **Limits:** upload size (10 MiB), real format sniffing, 30 s audio, JSON body cap, per-IP rate
  limit, a provider concurrency cap with a queue timeout, bounded retries with backoff.
- **Local memory** holds skill states and preferences: no audio, no transcripts, no numeric
  scores. "Clear history" removes it; malformed or unavailable storage is tolerated.
- **Tone rules** in the prompt and the fixed copy: no inference of emotion, confidence or
  ability from accent, pauses, grammar or language choice; gender-neutral Hindi; no scores.

## Environment variables

All are documented in [`.env.example`](.env.example). Only the two keys lack working defaults.

| Variable | Default | Purpose |
| --- | --- | --- |
| `SARVAM_API_KEY` | — | Enables `/api/transcribe` |
| `GEMINI_API_KEY` | — | Enables live analysis and evaluation |
| `SARVAM_STT_MODEL`, `SARVAM_STT_MODE` | `saaras:v4`, `codemix` | STT model and output mode |
| `GEMINI_MODEL`, `GEMINI_THINKING_LEVEL` | `gemini-3.5-flash-lite`, `low` | Analysis model and thinking level |
| `GEMINI_BASE_URL` | `https://generativelanguage.googleapis.com/v1` | Gemini API version (`.../v1beta` also serves Interactions) |
| `STT_TIMEOUT_SECONDS`, `LLM_TIMEOUT_SECONDS` | `30`, `40` | Per-attempt timeouts |
| `PROVIDER_MAX_RETRIES`, `PROVIDER_BUDGET_SECONDS` | `2`, `55` | Retries and their total time budget |
| `MAX_UPLOAD_BYTES`, `MAX_AUDIO_SECONDS` | `10485760`, `30` | Upload limits |
| `RATE_LIMIT_PER_MINUTE`, `MAX_CONCURRENT_PROVIDER_CALLS` | `30`, `8` | Abuse and cost limits |
| `TRUST_PROXY_HEADERS` | `false` | Use `X-Forwarded-For` for rate limiting (only behind your own proxy) |
| `CORS_ALLOWED_ORIGINS` | Vite dev origins | Needed only when the frontend is on another origin |
| `FRONTEND_DIST_DIR` | unset | Serve the built frontend from the API |
| `DEMO_FIXTURES_DIR` | `demo/fixtures` | Where the demo journeys are read from |

## Testing

```bash
cd backend && uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy
```

```bash
cd frontend && npm test && npm run typecheck && npm run lint && npm run format:check && npm run build
```

What the suites cover, briefly:

- **Engine:** every transition in the brief, the "Challenge me" lock, parking after three misses,
  uncertain never reducing help, ranking with history, control availability.
- **Evidence:** fabricated phrases rejected, Unicode and whitespace variants accepted, empty lists
  allowed, Hindi-as-grammar rejected, malformed or blocked model output handled.
- **Evaluation:** alternatives accepted, repetition versus application, ungrounded "yes" verdicts,
  unclear attempts.
- **Providers:** Sarvam and Gemini clients against mocked HTTP (errors, timeouts, retries, budget).
- **Demos:** both journeys end to end through the API; fixtures refused for other text; broken
  fixture files turn demos off with a logged error.
- **Frontend:** memory parsing and recovery, the session state machine, stale-response handling,
  duplicate-submit guards, language switching without new requests, demo labelling.

Deliberate mutations were used to check that key tests can fail: treating *uncertain* as
*needs_help*, labelling demo results as live, letting saved history rank demo feedback, and
colouring a missed attempt green each made tests fail.

**Latest actual results (2026-12-18):** backend 239 passed; frontend 81 passed in 8 files; all
linters and type checks clean; production build succeeded. Browser run of both demo journeys (2026-12-16): 0
console errors, every response labelled `demo_fixture`, LocalStorage untouched.

## Deployment

One container serves everything:

```bash
docker build -t speakbloom .
```

```bash
docker run --rm -p 8000:8000 --env-file .env speakbloom
```

- Multi-stage: Node 22 builds the frontend; Python 3.12 slim with ffmpeg runs uvicorn as a non-root
  user. A `HEALTHCHECK` calls `/health`. `PORT` is honoured for hosts that assign one (Render,
  Railway, Fly, Cloud Run).
- Keys are passed at run time; none are baked into the image.
- If Docker Hub rate-limits, pass mirror images with `--build-arg NODE_IMAGE=...` and
  `--build-arg PYTHON_IMAGE=...`.
- Behind a reverse proxy you control, set `TRUST_PROXY_HEADERS=true` so rate limits use the real
  client address. On a managed host (Render and similar), leave it off: the first
  `X-Forwarded-For` entry can be forged, and with it off all visitors share one limit, which also
  caps what a public link can spend on your API keys.

**Verification status (2026-12-17):** built and run in the authoring sandbox with two sandbox-only
changes: the `ffmpeg` install step was skipped, because that sandbox blocks the Debian package
mirror, and the sandbox's TLS-intercepting certificate was trusted during the build. With
`PORT=10000` the container served the UI, `/health` and the demo journeys as the non-root user, and
Docker's `HEALTHCHECK` reported healthy. The unmodified Dockerfile, including the `ffmpeg` step,
then built and deployed on Render the same day (build about 1 minute; app listening on the assigned
port 10000; `/health` 200).

**Deploying on a Docker host such as Render** (its screens may differ from this outline):
1. Create a web service from this GitHub repository and choose the Docker runtime. The Dockerfile
   is at the repository root.
2. Add the environment variables `SARVAM_API_KEY` and `GEMINI_API_KEY`. Don't set `PORT`; the
   container reads whatever port the host assigns.
3. Set the health check path to `/health`.
4. Anyone with the link can use your keys, within the app's limits (30 requests a minute shared by
   all visitors, 8 AI calls at a time). Remove the service or rotate the keys when you're done.
5. A free plan may put the service to sleep when idle, and the next visit can take about a minute.
   The page is sent with `Cache-Control: no-cache`, so that visit reaches the server and wakes it,
   and the app keeps asking `/api/status` for about 70 seconds, showing "Connecting to the
   SpeakBloom server", before it says the server can't be reached.
6. Keep the host's health check on `/health`. The website itself never calls `/health`: on
   `onrender.com` that path is blocked by a common ad-block list, which made the app look unreachable.

Without Docker: build the frontend, set `FRONTEND_DIST_DIR`, and run uvicorn as in the quick start.

## Assumptions

- One question ("Tell me about yourself") and answers of at most 30 seconds, matching the brief and
  Sarvam's REST limit.
- Hindi in Devanagari or Roman script; English in Latin script. Other languages are out of scope.
- A single learner per browser; no accounts (the brief excludes auth).
- Browser speech synthesis voices vary by device; an English (India) voice is preferred when present.

## Known limitations

- **Live Gemini is lightly verified.** With `gemini-3.5-flash-lite` (2026-12-17), analysis worked
  on several real recordings from one speaker and three practice attempts were judged live. Google often answered
  HTTP 503 ("high demand") that day; retries recovered, but a longer spike shows learners a
  "try again in a moment" message.
- **The smaller model makes small teaching slips.** In one live run it explained "have not
  studied" as "past tense" (it is the past participle). The prompt now asks for correct terms
  (`analysis-v2`); in the one live run since, the explanation named the past participle.
- **Answers are checked for language, not relevance.** An answer that doesn't address the
  question (e.g. "Hello, how are you?" to "Tell me about yourself") can still be called well
  communicated.
- **Demo fixtures are hand-written,** so they show the intended model behaviour, not measured
  behaviour.
- **STT was checked on synthetic voices and one real speaker** on a laptop microphone, not on many
  learners, accents or phone microphones. It made fluent substitutions on lossy synthetic audio, so
  transcript confirmation is required.
- **No pronunciation assessment.** Listen-and-repeat uses the browser's voice; SpeakBloom checks
  words, not accent, and says so.
- **Roman Hindi detection** uses a word list. It can miss words outside the list or misread rare
  English words that collide with it.
- **The rules are a first version.** Thresholds (three misses to set aside, two independent
  successes to deprioritise) are reasoned defaults, not tuned on data.
- **In-memory rate limiting** is per process; use a shared limiter behind multiple replicas.
- **Docker image not built here** (see Deployment).

## Repository layout

```
backend/            FastAPI app (app/), tests (tests/), uv project and lockfile
  app/coaching/     engine (policy.py), evidence and validation, attempt rules, fixed copy
  app/services/     Sarvam, Gemini, audio checks, retries, demo fixtures
frontend/           React + Vite + TypeScript + Tailwind
  src/state/        session state machine (pure, tested)
  src/lib/          versioned memory, vocabulary, strings in three languages
demo/fixtures/      the two scripted journeys (hand-written stand-ins for AI output)
docs/               STT evaluation, screenshots
ASSIGNMENT.md       the brief, condensed
PLAN.md             milestones and decisions
PROGRESS.md         verified progress, decisions log, actual test runs
```
