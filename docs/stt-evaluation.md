# Speech recognition check: Sarvam Saaras v4

Date: 2026-12-16. Endpoint: `POST https://api.sarvam.ai/speech-to-text`,
`model=saaras:v4`, `language_code=unknown` (auto-detect).

## What this is, and what it is not

A **small smoke test on synthetic audio** (espeak-ng voices), run to choose an
output mode and to look for the failure the brief warns about: an STT model
silently "fixing" the learner's grammar.

It is **not** a benchmark. Two utterances, robotic voices, no real learners.
Real Indian-accented speech from a phone microphone may behave quite
differently. Treat these results as reasons for design decisions, not as
accuracy claims.

Reproduce with `scripts/stt_smoke_test.sh` (needs `espeak-ng`, `ffmpeg` and a
Sarvam key).

## Inputs

- **A**: English voice: "Hello, my name is Priya. I am belong to Delhi. I
  completed my graduation last year. I am interested in software development."
- **B**: Hindi voice for the Hindi parts and English voice for the English
  parts, concatenated: "मेरा नाम प्रिया है। / I am from Delhi. / मैंने ग्रेजुएशन
  कंप्लीट किया है / last year. / मुझे सॉफ्टवेयर डेवलपमेंट पसंद है।"

Both as 16 kHz mono WAV.

## Results by mode

| Input | Mode | Transcript returned |
| --- | --- | --- |
| A | transcribe | Hello, my name is Priya. I am belong to Delhi. I completed my graduation last year. I am interested in software development. |
| A | codemix | *(identical to above)* |
| A | verbatim | *(identical to above)* |
| A | translit | *(identical to above)* |
| B | transcribe | मेरा नाम प्रिया है। आई एम फ्रॉम दिल्ली। मैंने ग्रेजुएशन कंप्लीट किया है लास्ट ईयर। मुझे सॉफ्टवेर डेवलपर पसंद है। |
| B | **codemix** | **मेरा नाम Priya है। I am from Delhi. मैंने graduation complete किया है last year. मुझे software development पसंद है।** |
| B | verbatim | मेरा नाम प्रिया है। आई एम फ्रॉम दिल्ली। मैंने ग्रेजुएशन कंप्लीट किया है लास्ट ईयर। मुझे सॉफ्टवेयर डेवलपर पसंद है। |
| B | translit | Mera naam Priya hai. I am from Delhi. Maine graduation complete kiya hai last year. Mujhe soft major mein marketing pasand hai. |

Observations:

1. **No silent grammar correction** in any mode for "I am belong to Delhi"
   (one sample).
2. `transcribe` and `verbatim` rendered the **English** words in Devanagari
   ("आई एम फ्रॉम दिल्ली"). An English coach can't see English grammar in that form.
3. `translit` produced a fluent but wrong phrase ("soft major mein marketing").
4. `codemix` matched what was spoken, word for word.

**Decision:** default `SARVAM_STT_MODE=codemix`, configurable.

## Lossy re-encoding

Input B, re-encoded from the WAV to WebM/Opus (the browser's usual recording
format), `codemix` mode:

| Encoding | Last sentence returned (two runs each) |
| --- | --- |
| WAV 16 kHz | मुझे software development पसंद है। |
| Opus 32 kbps | मुझे soccer game बहुत पसंद है। |
| Opus 64 kbps | मुझे soccer game बहुत पसंद है। |
| Opus 128 kbps | मुझे soccer, major, volleyball पसंद है। |

Each output repeated exactly across runs. Bitrate wasn't the cause: every
lossy version of this robotic Hindi pronunciation of English loanwords was
misheard. **Saaras can return fluent, plausible text that the learner never
said.** That is why SpeakBloom never analyses a transcript until the learner has
read and confirmed it, and why the review screen tells them they can fix
misheard words.

## Edge cases

| Input | HTTP | Body |
| --- | --- | --- |
| 3 s of digital silence (WebM) | 200 | `{"transcript": ""}`, no `language_code` |
| 2 KB of random bytes labelled WebM | 400 | `invalid_request_error`: "Failed to read the file, please check the audio format." |
| 29.9 s tone (WAV) | 200 | `{"transcript": ""}` |
| 30.3 s tone (WAV) | 400 | `invalid_request_error`: "Audio duration exceeds the maximum limit of 30 seconds…" |

Consequences in code:

- An empty transcript is reported as `no_speech_detected`, not as success.
- The browser recorder auto-stops at 29.5 s to leave room for MediaRecorder's
  stop latency, and the backend checks duration (≤ 30.0 s) before calling Sarvam.
- Sarvam returns no word confidence in REST responses unless timestamps are
  requested, and SpeakBloom shows none. `language_probability` is about
  language identification, not transcript accuracy, so it isn't shown as
  "confidence" either.
