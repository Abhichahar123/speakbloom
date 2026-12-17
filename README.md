# SpeakBloom

An adaptive, bilingual (Hindi / English) English-speaking coach, built for the Seekho take-home.

A learner answers "Tell me about yourself" out loud, in English, Hindi or a mix of both. SpeakBloom
transcribes the answer, shows what came across well, picks **one** reusable pattern to practise, and
then gives more or less help depending on how each practice try actually goes.

```
Speak → Understand → Teach → Practise → Evaluate → Adapt
```

The core idea is **adaptive scaffolding**: an LLM finds teachable moments and judges meaning, while a
small, unit-tested **Python rules engine** decides how much help to give, what to teach first, and
when to step back. The rules are plain code, so every decision can be explained.

## For reviewers

- **Demo video and live link:** in the submission email. The live app runs on a free plan, so the
  first visit can take about a minute while the server wakes up.
- **Try it without any keys:** double-click `start.bat` on Windows (or see [Quick start](#quick-start))
  and pick a demo journey. The demos run the real coaching engine on scripted answers.
- **The two learners from the brief:** [a confident learner who improves quickly](#a-confident-learner)
  and [a nervous beginner who keeps switching to Hindi](#b-beginner-who-keeps-switching-to-hindi).

## What it does

- **Hindi is a bridge, not a mistake.** Ideas said in Hindi count as communicated, and SpeakBloom
  shows how to say them in English with a reusable pattern (`Mujhe ___ pasand hai` → `I like ___`).
- **Real errors come first.** A grammar slip ("I am belong to Delhi") is kept separate from
  optional, more natural phrasing.
- **Three levels of help:** listen and repeat → say it with a hint → use it on your own in answer to
  a new question. Help goes up or down after every try.
- **The learner chooses the pace:** *One step at a time* (one point, full help) or *Challenge me*
  (up to three points, starting with a hint; more help is offered, never forced).
- **Explanations in English, Hindi or Hinglish**, switchable at any time without a new request.
- **Visible progress:** a before-and-after view puts the learner's original sentence next to their
  new one, and History keeps skills, steps and preferences in the browser.
- **Clear about AI:** every live practice result says whether it was checked by simple rules (no
  AI call) or by Gemini, and every demo screen is labelled as scripted.

## Quick start

**Windows:** install Node.js 22 or newer from https://nodejs.org, then double-click `start.bat`. It
installs what's needed, builds the website, starts the server and opens http://localhost:8000. Keep
its window open while you use the app.

**Any system** (Python 3.11+ with [uv](https://docs.astral.sh/uv/), Node 22, optionally ffmpeg):

```bash
cd frontend && npm ci && npm run build && cd ..
```

```bash
cd backend && uv sync && FRONTEND_DIST_DIR=../frontend/dist uv run uvicorn app.main:app --port 8000
```

Open http://localhost:8000. Without keys, live sessions are switched off and say so; the demo
journeys still work.

**Live sessions:** copy `.env.example` to `.env` in the repository root, add `SARVAM_API_KEY`
(https://dashboard.sarvam.ai) and `GEMINI_API_KEY` (https://aistudio.google.com/apikey), and start
again. For frontend development, run the backend with `--reload`, run `npm run dev` in `frontend`
(it proxies the API to port 8000) and open http://localhost:5173.

## The two demo journeys

Both journeys run the real evidence checks, coaching engine and attempt rules. Only the AI's part is
scripted: hand-written stand-ins in the exact JSON shape Gemini is asked to return
(`demo/fixtures/*.json`). Every demo screen says so, and nothing from a demo is saved.

### A: Confident learner

*"Challenge me", explanations in English.*

> "Hello, my name is Priya. I am belong to Delhi. I completed my graduation last year. I am
> interested in software development."

1. **What came across:** specific things said well, quoted from the answer.
2. **The real error first:** "I am belong to Delhi". "I completed my graduation" → "I graduated" is
   marked *Optional*.
3. **A hint, not the answer:** a clue and a frame (`I ___ to Delhi.`).
4. **Self-correction:** "I belong to Delhi." → the engine steps back to *On your own*.
5. **A new question:** "Where is your best friend from?" → "My best friend belongs to Lucknow, but
   we studied together in Delhi." → *Used independently* ("belongs" shows the pattern was applied,
   not copied).

<img src="docs/screenshots/a-feedback.jpg" alt="Feedback for the confident learner: three specific successes, then the grammar point shown as a hint without the answer" width="320">

### B: Beginner who keeps switching to Hindi

*"One step at a time", explanations in Hinglish.*

> "Mera naam Priya hai. I am from Delhi. Maine graduation complete kiya hai last year. Mujhe software
> development pasand hai."

1. **Every idea is recognised**, including the ones said in Hindi.
2. **One manageable expression:** `Mujhe ___ pasand hai` → `I like ___`, as listen-and-repeat.
3. **Hindi again** → encouraging feedback, and the same sentence comes back **in smaller parts**.
4. **Half English, half Hindi** → credit for starting in English, no negative score.
5. **Success in parts** → a hint → *On your own*.
6. **A new question:** "What food do you like?" → "I like aloo paratha. Mujhe bahut pasand hai." →
   *Used independently*. Adding Hindi afterwards is fine.

<p>
<img src="docs/screenshots/b-hindi-again.jpg" alt="After answering in Hindi again: encouraging feedback and a note that the next step uses smaller parts" width="260">
<img src="docs/screenshots/b-chunks.jpg" alt="The same sentence split into two parts, each with listen buttons" width="260">
<img src="docs/screenshots/b-new-question.jpg" alt="Final result: the new answer with 'I like aloo paratha' highlighted as evidence, marked as used independently" width="260">
</p>

## How it works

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

- **One service:** FastAPI serves both the API and the built React app, so there is one URL and API
  keys never reach the browser.
- **Stateless server:** the client sends the current lesson with each request; learning history
  lives in versioned LocalStorage.

| Endpoint | What it does | AI call? |
| --- | --- | --- |
| `GET /api/status` (and `/health`) | Version and which providers are configured, no secrets. The website uses `/api/status`; `/health` is for health checks. | No |
| `POST /api/transcribe` | Audio → transcript | Sarvam |
| `POST /api/analyze` | Confirmed transcript → successes, ranked improvements, first lesson | Gemini (or a demo fixture) |
| `POST /api/evaluate` | Practice try → outcome, evidence, next step | Only if the rules can't decide |
| `POST /api/coach/lesson`, `/api/coach/adjust` | Next point; learner controls (hint, easier, another example) | No |
| `GET /api/demo/scenarios` | The two scripted journeys | No |

Pydantic models and TypeScript types are kept in step by a test (`tests/test_contract_parity.py`).
OpenAPI docs are at `/api/docs`.

## The adaptive coaching engine

All in `backend/app/coaching/policy.py`: pure functions, no AI. The starting point comes from the
learner's own choice, never from guessing.

| Mode | Active points | Starts at | When it gets hard |
| --- | --- | --- | --- |
| One step at a time | 1 | Listen and repeat | Help is added automatically |
| Challenge me | up to 3 | Hint | Help is **offered**, not imposed |

| Outcome of a try | What happens |
| --- | --- |
| success | One step less help. Success on the new question completes the lesson. |
| needs_help | One step more help, down to the same sentence in small parts. After three misses in a row the point is set aside for review, so there is no endless repetition. |
| uncertain | Nothing changes: unclear evidence never reduces help. |

- **Repeating is not applying.** Saying the model sentence again at the last step doesn't count as
  using it independently; the learner has to answer a new question.
- **One success is never "mastery".** Guided and independent successes are tracked separately.
- **Which point first:** points are ranked by how much they affect meaning, grammar and Hindi
  bridges before optional phrasing, and the learner's history (skills marked for review come first;
  skills already used independently go later).
- **Learner controls** (a hint, easier, another example, challenge me) go through the same rules,
  and only the controls that would change something are shown.

## Evidence and safety

The model proposes; code decides what reaches the learner.

- **Grounded feedback:** every success and improvement must quote the learner's transcript, or it
  is dropped. One bad suggestion is dropped on its own, not the whole answer.
- **Rules first:** clear practice tries are decided by rules with no AI call; an AI "yes" without a
  quote that is really in the try becomes *uncertain*, never success.
- **Transcripts are data, never instructions:** they are sent inside delimiters, and the output is
  constrained by a JSON schema and validated again with Pydantic.
- **Consent first:** before any recording, the app says where the answer goes (Sarvam for speech,
  Gemini for feedback).
- **No audio kept:** uploads are checked and deleted; Gemini requests send `store: false`. Sarvam
  handles data under its own terms.
- **Keys stay on the server**, logs carry no transcripts, and at most 12 skill states are used, only
  by the ranking rules.
- **Limits:** upload size, real format checks, 30 s audio, a rate limit and a cap on concurrent AI
  calls.
- **Tone:** no guesses about emotion or ability from accent, pauses or language choice;
  gender-neutral Hindi; no scores.

## Key decisions

| Decision | Why |
| --- | --- |
| Rules, not the LLM, choose the help level and focus | Predictable, testable and explainable |
| Gemini Interactions API with `store: false` | Google's recommended API for new work; requests aren't stored |
| `gemini-3.5-flash-lite` as the default model | Passed the full request live when the other Flash models were overloaded; `GEMINI_MODEL` changes it |
| Sarvam `codemix` mode, and the learner confirms the transcript | Keeps Hindi in Devanagari and English in Latin script; confirming catches misheard words |
| All three explanation languages in one call | Switching language never changes the lesson or costs a new request |
| Hand-written demo fixtures with the real engine | Demos work without keys and still show real adaptation |

## Testing and verification

```bash
cd backend && uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy
```

```bash
cd frontend && npm test && npm run typecheck && npm run lint && npm run format:check && npm run build
```

| Check | Result |
| --- | --- |
| Backend tests | ✅ 239 passed; `ruff` and `mypy --strict` clean |
| Frontend tests | ✅ 81 passed; `tsc`, `eslint`, `prettier` clean; production build succeeds |
| Both demo journeys in a real browser | ✅ end to end, no console errors |
| Live speech-to-text (Sarvam `saaras:v4`) | ✅ with a real voice; Hindi kept in Devanagari, English in Latin script |
| Live feedback and practice checks (Gemini) | ✅ both scenarios with a real voice |
| Deployment (Docker on Render) | ✅ live; demos, transcription and feedback checked on the deployed app |

Status as of 2026-12-18. On the deployed app, a 10-second clip was transcribed in 2.7 s and feedback requests took 3.4–9.5 s.
Key tests were checked by deliberately breaking the code (for example, treating *uncertain* as
*needs_help*, or labelling demo results as live) and confirming they fail. Full logs are in
[`PROGRESS.md`](PROGRESS.md).

## Deployment

One container serves everything:

```bash
docker build -t speakbloom .
```

```bash
docker run --rm -p 8000:8000 --env-file .env speakbloom
```

The image builds the frontend with Node 22 and serves everything from Python 3.12 as a non-root
user, with ffmpeg and a `HEALTHCHECK`. Keys are passed at run time, never baked in. On a host such as Render:

1. Create a web service from this repository with the Docker runtime.
2. Add `SARVAM_API_KEY` and `GEMINI_API_KEY`. Don't set `PORT`; the app uses the port the host gives.
3. Use `/health` as the health check path.
4. Anyone with the link can use your keys within the app's limits (30 requests a minute, 8 AI calls
   at a time), so remove the service or rotate the keys when you're done.

On a free plan the server sleeps when idle; the app shows "Connecting to the SpeakBloom server" for
up to about a minute while it wakes. Behind a reverse proxy you control, set
`TRUST_PROXY_HEADERS=true` so rate limits use the real client address; leave it off on managed
hosts.

## Troubleshooting

- **Feedback isn't working:** run `check-gemini.bat` (Windows) or
  `cd backend && uv run python -m app.check_gemini`. It sends a fixed sample answer, never prints
  your key, and tells you whether the key is rejected, Google is busy, or another model works.
- **"API key not valid":** create a new key in Google AI Studio and put it in `.env`. On a host,
  update the key in the host's settings and redeploy, because `.env` is never pushed.
- **A typo in `GEMINI_MODEL`** stops the server at startup with a message naming the line to fix.

## Configuration

All settings are listed in [`.env.example`](.env.example). Only the two API keys have no working
default.

| Variable | Default | Purpose |
| --- | --- | --- |
| `SARVAM_API_KEY`, `GEMINI_API_KEY` | — | Enable live transcription and feedback |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Feedback model |
| `SARVAM_STT_MODE` | `codemix` | Speech-to-text output mode |
| `LLM_TIMEOUT_SECONDS`, `PROVIDER_MAX_RETRIES`, `PROVIDER_BUDGET_SECONDS` | `40`, `2`, `55` | Timeouts and retries |
| `RATE_LIMIT_PER_MINUTE`, `MAX_CONCURRENT_PROVIDER_CALLS` | `30`, `8` | Abuse and cost limits |
| `FRONTEND_DIST_DIR` | unset | Serve the built frontend from the API |

## Assumptions

- One question ("Tell me about yourself") and answers of up to 30 seconds, matching the brief and
  Sarvam's limit.
- Hindi in Devanagari or Roman script, English in Latin script.
- One learner per browser, no accounts (the brief excludes auth).
- Browser voices vary by device; an English (India) voice is used when available.

## Limitations and next steps

- **Tested with one speaker so far.** Next: real learners, different accents and phone microphones.
- **Answers are checked for language, not relevance** to the question.
- **Demo responses are hand-written**, so they show the intended model behaviour.
- **No pronunciation scoring:** listen-and-repeat uses the browser's voice, and SpeakBloom checks
  words, not accent.
- **The rule thresholds are first-version defaults** (for example, three misses before a point is
  set aside), to be tuned with real learner data.

## Repository layout

```
backend/            FastAPI app (app/), tests (tests/), uv project and lockfile
  app/coaching/     engine (policy.py), evidence and validation, attempt rules, fixed copy
  app/services/     Sarvam, Gemini, audio checks, retries, demo fixtures
frontend/           React + Vite + TypeScript + Tailwind
  src/state/        session state machine (pure, tested)
  src/lib/          versioned memory, vocabulary, strings in three languages
demo/fixtures/      the two scripted journeys (hand-written stand-ins for AI output)
docs/               speech-to-text evaluation, screenshots
ASSIGNMENT.md       the brief, condensed
PLAN.md             milestones and decisions
PROGRESS.md         verified progress, decisions log, actual test runs
```
