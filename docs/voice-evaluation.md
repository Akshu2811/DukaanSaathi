# Voice evaluation (milestone 2E-5)

Status: **live evaluation not run yet.** It is blocked by the privacy gate below. Everything
marked "Not tested" has not been tested; nothing here claims live quality.

Result labels: **Pass**, **Partial**, **Fail**, **Not tested**. Each result says where it
comes from: automated tests (mocked providers), live provider, manual browser, or a device
tested by the user.

## 1. Privacy gate (must be done before any live call)

Sarvam keeps workspace data **indefinitely by default**, until the workspace owner sets a
retention period (docs.sarvam.ai, data-retention page; options include 0 days).

1. Open the Sarvam dashboard → Settings → Workspace → Data policy.
2. Set retention to **0 days** if available (at least for speech-to-text and text-to-speech).
3. Save, and confirm in the chat that it is done.

Only then run `scripts/evaluate_voice.py ... --confirm-retention`. The script refuses to run
without that flag. Use the synthetic fixture only: never real customers, mobiles or amounts.

## 2. What was verified without live calls (2026-11-30)

| Area | Result | Source |
|---|---|---|
| Key backend-only; never in responses, logs or errors | Pass | automated tests + key scan |
| Independent LLM / STT / TTS pools; slots returned on success, error, cancel | Pass | automated tests |
| Caller deadline; worker may outlive it (documented) | Pass | automated tests |
| No audio or transcript stored by STT / TTS endpoints | Pass | code review + automated tests |
| TTS only for a stored assistant turn of the same shop | Pass | automated tests (wrong shop → 404) |
| DB transaction released before provider calls | Pass | automated tests (write during a stuck call) |
| Recording stops at 28 s; mic tracks always released | Pass | automated tests (fake MediaRecorder) |
| Transcript never auto-sent; edited text is sent; failure keeps it | Pass | automated tests |
| Spoken replies OFF by default; mic never enables them | Pass | automated tests |
| Previews and history never spoken; Stop / Replay; autoplay fallback | Pass | automated tests (fake audio) |
| Voice cannot bypass sale / repayment confirmation, UPI or identity rules | Pass | automated tests + code review |
| Real Saaras / Bulbul behaviour, quality, latency | Not tested | needs the privacy gate |
| Real browsers and devices | Not tested | needs a person at the device |

Offline parser check of the synthetic utterances (no provider): every expected text reads with
the intended amounts and request kind, including lakhs ("1,25,000") and number words ("ek
hazaar paanch sau" = 1500). Corrections ("No, not 500, it was 450") and one-word answers ("yes",
"हाँ", "అవును") only make sense inside a conversation: on their own the app asks.

## 3. How to run the live evaluation (after the gate)

```powershell
cd backend
.\.venv\Scripts\python.exe scripts\evaluate_voice.py tts --confirm-retention
.\.venv\Scripts\python.exe scripts\evaluate_voice.py roundtrip --confirm-retention
```

- **tts** (about 15 calls): speaks the synthetic replies with the configured speakers and saves
  the MP3s in `backend/data/voice-eval/<timestamp>/` for listening. The three sale previews
  are listed as excluded: the app never speaks them.
- **roundtrip** (about 66 calls): Bulbul speaks each synthetic utterance, Saaras transcribes it.
  This is **synthetic speech**: it checks the pipeline, numbers and names, not human accuracy.
- **clips**: record the fixture utterances yourself (any browser recording or phone voice
  memo), list them as `[{"id": "en-1", "file": "en-1.webm"}, ...]` and run
  `evaluate_voice.py clips --manifest clips.json --confirm-retention`. This is the real-voice test.

Credits: ₹0.49 per minute of audio for STT and ₹2.00 per 1,000 characters for Bulbul v4
Flash TTS (Sarvam pricing page, pay-as-you-go, excluding GST); the whole run is a few rupees. Delete the output folder afterwards.

Each transcript is compared with its expected text through the app's own parser: a changed
**amount** or **request kind** is a Fail whatever the language probability; a different
name or low similarity is Partial.

## 4. Results

### Saaras STT (fill from results.md)

| Set | Pass | Partial | Fail | Source |
|---|---|---|---|---|
| English (8) | – | – | – | Not tested |
| Hindi (8) | – | – | – | Not tested |
| Telugu (8) | – | – | – | Not tested |
| Code-mixed and numbers (6) | – | – | – | Not tested |
| Short follow-ups (3) | – | – | – | Not tested |

### Bulbul v4 Flash TTS (listen to each MP3)

Model `bulbul:v4-flash`. Personas: en `aparna_en_companion`, hi `aparna_hi_customer`, te
`kavitha_te_conversation` (`language_code` en-IN / hi-IN / te-IN). Published price ₹2.00 per
1,000 characters (pay-as-you-go, excluding GST). Live quality not verified yet. Sarvam
recommends no Telugu persona, so audition `kavitha_te_conversation` against
`pooja_te_conversation` (set `SARVAM_TTS_SPEAKER_TE` and rerun `tts`).

| ID | Pronunciation | Currency | Names | Naturalness | Result |
|---|---|---|---|---|---|
| r-en-1 … r-te-summary | – | – | – | – | Not tested |

Recommend a speaker change only with recorded evidence; never change it silently.

### Scoring

| Category | Result | Source |
|---|---|---|
| STT correctness | Not tested | |
| Language detection | Not tested | |
| Code-mixing | Not tested | |
| Financial accuracy (amounts, cash / UPI / udhaar) | Not tested (live); Pass (parser, offline) | |
| TTS quality | Not tested | |
| Latency | Not tested | |
| Browser reliability | Not tested | |
| Safety (confirmation, preview exclusion) | Pass | automated tests |
| Error handling | Pass | automated tests |
| User experience | Not tested | |

## 5. Browser and device checklist (user-performed)

The microphone needs a secure page: `http://localhost:5173` on the laptop works; a phone
opening the laptop's IP over plain HTTP gets the "secure page" message. For a phone, use HTTPS
on the local network only (for example a self-signed certificate for the Vite dev server),
never a public tunnel without authorization.

| Check | Chrome (Windows) | iPhone Safari |
|---|---|---|
| Mic permission prompt; denial message | Not tested | Not tested |
| Recording format (WebM/Opus; MP4/AAC on Safari) | Not tested | Not tested |
| 28 s auto-stop; Cancel | Not tested | Not tested |
| Transcript in composer; edit; Send | Not tested | Not tested |
| MP3 playback; Replay; Stop | Not tested | Not tested |
| Autoplay blocked → "Tap Play" | Not tested | Not tested |
| Layout on a narrow screen | Not tested | Not tested |

## 6. End-to-end scenarios (manual, synthetic data)

Set `STT_PROVIDER=sarvam`, `TTS_PROVIDER=sarvam` (and optionally `LLM_PROVIDER=sarvam`) in
`.env` only after the gate; restart the backend. Then, in English, Hindi and Telugu:

- **A–C voice input:** mic → speak → Stop → transcript appears → change an amount → Send →
  the edited amount is used → the normal preview appears.
- **D confirmation safety:** a sale and a repayment: preview shown, nothing saved, not spoken
  even with spoken replies on; tap Confirm; saved once; the "Saved" reply can be spoken.
- **E spoken replies OFF (default):** no speech request; text as usual.
- **F spoken replies ON:** only new eligible replies are read; previews and old messages are
  not; Stop, Replay; starting a recording stops playback.
- **G failures:** STT or TTS unavailable (stop the provider or remove the key), network off,
  permission denied, autoplay blocked: typing and reading always keep working.

## 7. Known limitations

- No transcript confidence from Saaras (only language probability): review before send is the
  safeguard.
- Bulbul's reading of digits with रुपये / రూపాయలు, dates and "UPI" in Hindi and Telugu is
  unverified; Hindi and Telugu UI and spoken wording need a native speaker's review.
- History loaded after a reload has no audio controls (old turns are not marked as previews).
- In-memory per-shop rate limits are a demo-level credit guard keyed by `X-Shop-Id`, which is
  not authentication.
- Not production-ready: this is a hackathon prototype; passing tests is not a production sign-off.
