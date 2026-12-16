# Assignment: SpeakBloom (Seekho take-home)

Submission deadline: **December 18, 2026, 10:00 AM IST**.

## Original brief

> A 22-year-old learner from a small Indian town is learning spoken English on
> Seekho. She records a 30-second voice note answering "Tell me about
> yourself." She mixes Hindi and English and makes a few grammar mistakes.
>
> Build an AI that helps her understand what went wrong in her answer and
> express herself better, without making her feel judged or wanting to quit.
>
> Be creative. Existing conventional solutions are insufficient.

The prototype must demonstrate:

1. A confident learner who improves quickly.
2. A nervous beginner who keeps switching to Hindi and requires additional
   guidance.

Seekho values thoughtful reasoning, creativity, deliberate choices, and honesty
about limitations over unnecessary polish.

## Product requirements (condensed from the build brief)

**Central idea: adaptive scaffolding.** The app changes the amount and kind of
help according to learner preferences and observed practice outcomes.

Loop: Speak → Understand → Teach → Practice → Evaluate → Adapt.

Principles:

- Communication before grammatical perfection.
- Hindi is a bridge to English, not a failure.
- Never equate Hindi use with nervousness or low proficiency.
- Never infer confidence, intelligence or emotion from accent, pauses, grammar
  or language choice.
- Name specific things the learner communicated; no generic praise, shame or
  arbitrary proficiency scores.
- Teach reusable patterns, not memorised sentences.
- Preserve the learner's meaning and personal details.
- The learner controls feedback depth and explanation language.

### Core journey

1. Welcome.
2. Feedback depth: "One step at a time" or "Challenge me".
3. Explanation language (independent): English, Hindi, Hinglish.
4. Question: "Tell me about yourself."
5. Record up to 30 s.
6. Play back, re-record, or upload a file.
7. Transcribe.
8. Review and edit the raw transcript.
9. Analyse the learner-confirmed transcript.
10. Present an achievable personalised improvement.
11. Targeted speaking exercise.
12. Record and evaluate another attempt.
13. Adapt the assistance level.
14. Show meaningful before/after progress.

### Features

1. **Audio recording**: reusable hook; timer; max duration; stop early;
   playback; re-record; upload fallback; real level meter if any;
   `MediaRecorder.isTypeSupported()`; real MIME type and filename; handle denied
   mic, unsupported browsers, empty/interrupted recordings, unmount, duplicate
   submissions, upload failures; wait for the final data event; stop all tracks;
   revoke object URLs; keep the recording when processing fails.
2. **Multilingual STT**: preserve code-switching and mistakes; no automatic
   translation; Devanagari and Romanised Hindi; validate size, real format and
   duration; handle empty/silent/corrupt/unclear audio; keep the provider
   transcript separate from the confirmed transcript; no invented confidence or
   timestamps; evaluate whether the provider silently fixes grammar.
3. **Evidence-grounded analysis** (Gemini): intent, specific successes, real
   grammar errors, optional natural phrasing, Hindi-to-English bridges,
   reusable concepts. Each improvement: exact source phrase, category
   (`grammar` | `natural_expression` | `language_bridge`), improved English,
   short explanation, stable skill id, practice exercise. Validate grounding
   with Unicode-normalised matching; reject fabricated items; allow an empty
   list; ask for clarification when unclear; treat the transcript as untrusted.
4. **Deterministic adaptive coaching engine**: GUIDED / HINT / INDEPENDENT;
   outcomes success / needs_help / uncertain; gentle = at most 1 active
   improvement, detailed = up to 3; explicit preferences override inferred
   difficulty; no emotional inference; no mastery after one success.
5. **Hindi Bridge**: communication success → English expression → reusable
   pattern → explanation in the chosen language → practice in a new context;
   simplify when the learner struggles.
6. **Adaptive practice**: evaluate against the target skill; accept valid
   alternatives; distinguish guided repetition, assisted recall, independent
   application, needs help, uncertain; repetition ≠ independent application.
7. **Learning memory**: versioned LocalStorage; per-skill level, guided and
   independent successes, recent outcomes, review flag; preferences; graceful
   handling of bad data; no raw audio; clear-history option; no numeric scores.
8. **Listen and repeat**: SpeechSynthesis normal/slow/replay; voice selection;
   graceful fallback; no overlap with recording; no pronunciation scoring claims.
9. **Before/after progress**: original vs new expression, the changes, the
   skill; labels Practicing / Completed with help / Used independently / Needs
   another practice attempt; only evidence-backed claims.
10. **Learner-controlled feedback**: Explain in Hindi / English, Give me a hint,
    Make it easier, Show another example, Challenge me. No re-transcription when
    preferences change. No decorative controls.

### Demo scenarios (required)

- **A, confident learner**: "Hello, my name is Priya. I am belong to Delhi. I
  completed my graduation last year. I am interested in software development."
  Recognise success; find the real grammar error; separate optional phrasing;
  hint instead of answer; self-correction; new independent question; evaluate;
  update memory.
- **B, nervous beginner**: "Mera naam Priya hai. I am from Delhi. Maine
  graduation complete kiya hai last year. Mujhe software development pasand
  hai." Recognise ideas; never shame Hindi; one manageable expression; explain
  in Hindi/Hinglish; guided listen-and-repeat. If the next attempt still
  switches to Hindi: more help, simpler expression, smaller parts, easier
  exercise, encouragement without negative scoring.

Both must show adaptation across multiple attempts. Fixtures must work without
credentials, be visibly and technically distinguishable from live AI, and never
be presented as live output.

### API

- `GET /health`: no secrets.
- `POST /api/transcribe`: multipart audio → raw transcript + real metadata.
- `POST /api/analyze`: confirmed transcript, question, preferences, explanation
  language, bounded learning context → validated feedback + coaching decision.
- `POST /api/evaluate`: attempt transcript, target skill, exercise, level,
  preferences → outcome, grounded evidence, new assistance level, next step.
- Pydantic schemas everywhere; matching TypeScript types; predictable errors.
- No backend progress endpoint (progress lives on the client).

### Stack

React + Vite + TypeScript + Tailwind + Lucide; MediaRecorder; SpeechSynthesis.
Python 3.11+, FastAPI, Pydantic v2, Uvicorn, async HTTP. Sarvam Saaras for STT;
Gemini Flash for analysis and evaluation; custom deterministic Python coaching
engine. LocalStorage for memory. Pytest and Vitest. No LangChain, RAG, vector
DBs, Redis, fine-tuning, multi-agent systems or auth.

### Non-functional

Secrets server-side only; `.env.example`; size/format/duration validation;
timeouts; no event-loop blocking; bounded retries; explicit CORS; rate and
concurrency limits; temp-file cleanup; no leaked internals; no logging of
secrets or transcripts; bounded history sent to AI; transcripts never trusted as
instructions. Frontend: duplicate-submit guards, offline/API-down handling,
friendly retries, recordings survive recoverable failures, stale responses
ignored, LocalStorage failures tolerated. Privacy notice before external
processing.

### Final acceptance criteria

1. Frontend and backend run.
2. Learner can record or upload audio.
3. Transcript can be reviewed and edited.
4. Feedback is validated and grounded in the transcript.
5. Feedback depth and explanation language are independently configurable.
6. Hindi Bridge gives a reusable English pattern.
7. Learner can practise the target concept again.
8. Coaching policy adapts to the outcome.
9. History reflects demonstrated results.
10. Both demo journeys work.
11. Demo fixtures are clearly distinguished from live processing.
12. Important automated tests pass.
13. Production frontend build succeeds.
14. No secrets or sensitive data committed.
15. Setup and deployment instructions complete.
16. Known limitations honestly documented.

Any criterion that cannot be verified must be reported as such.
