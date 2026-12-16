#!/usr/bin/env bash
# Reproduces docs/stt-evaluation.md: synthesises two utterances with espeak-ng
# and sends them to Sarvam Saaras v4 in each output mode.
#
# Requires: espeak-ng, ffmpeg, curl, python3, and SARVAM_API_KEY in the
# environment. Audio is written to a temporary directory and deleted on exit;
# nothing is saved in the repository.
set -euo pipefail

: "${SARVAM_API_KEY:?Set SARVAM_API_KEY}"
MODEL="${SARVAM_STT_MODEL:-saaras:v4}"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
cd "$WORK"

espeak-ng -v en-us -s 140 -w a_raw.wav \
  "Hello, my name is Priya. I am belong to Delhi. I completed my graduation last year. I am interested in software development."
ffmpeg -loglevel error -y -i a_raw.wav -ar 16000 -ac 1 a.wav

espeak-ng -v hi -s 130 -w b1.wav "मेरा नाम प्रिया है।"
espeak-ng -v en-us -s 140 -w b2.wav "I am from Delhi."
espeak-ng -v hi -s 130 -w b3.wav "मैंने ग्रेजुएशन कंप्लीट किया है"
espeak-ng -v en-us -s 140 -w b4.wav "last year."
espeak-ng -v hi -s 130 -w b5.wav "मुझे सॉफ्टवेयर डेवलपमेंट पसंद है।"
: > list.txt
for part in b1 b2 b3 b4 b5; do
  ffmpeg -loglevel error -y -i "$part.wav" -ar 16000 -ac 1 "${part}_16k.wav"
  echo "file '${part}_16k.wav'" >> list.txt
done
ffmpeg -loglevel error -y -f concat -safe 0 -i list.txt -c copy b.wav

transcribe() {
  curl -sS --max-time 60 -X POST https://api.sarvam.ai/speech-to-text \
    -H "api-subscription-key: ${SARVAM_API_KEY}" \
    -F "file=@$1;type=audio/wav" -F "model=${MODEL}" -F "mode=$2" \
    -F language_code=unknown |
    python3 -c 'import json,sys; d=json.load(sys.stdin); print(d.get("transcript", d))'
}

for input in a b; do
  for mode in transcribe codemix verbatim translit; do
    printf '%s %-10s ' "$input" "$mode"
    transcribe "$input.wav" "$mode"
  done
done
