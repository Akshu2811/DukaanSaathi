# Voice and AI Providers

> **Update, 10 December 2026:** Sarvam's written ZDR confirmation was received, effective
> 9 December 2026, for Sarvam 105B chat completions, Saaras v4 and Bulbul v4 Flash. The
> retention notes below are kept as history; the current scope, its qualifications and what
> DukaanSaathi itself stores are in `docs/architecture.md`, "Sarvam Zero Data Retention".

## Verified Sarvam AI support (checked against docs.sarvam.ai on 2026-11-28)

Check these details again before Phase 3/4 starts, because Sarvam changes model names often.

| Capability | Model(s) | Telugu | Hindi | English | Notes |
|---|---|---|---|---|---|
| Speech-to-text | `saaras:v4` (default/recommended); v3 legacy; v2.5 deprecated | te-IN ✔ | hi-IN ✔ | en-IN ✔ | `POST https://api.sarvam.ai/speech-to-text`, multipart. Auto-detect: omit `language_code` or send `"unknown"`. The response includes `language_code` (may be null) and `language_probability`. Sync REST limit: **30 s** of audio. Accepts WAV, MP3, AAC, FLAC, OGG/Opus, M4A, **WebM** (format auto-detected). |
| Text-to-speech | `bulbul:v4-flash` (latest, used by the app), `bulbul:v3` (API default) | te-IN ✔ | hi-IN ✔ | en-IN ✔ | `POST https://api.sarvam.ai/text-to-speech`. Max 2,500 characters per REST call. Returns base64 audio (WAV by default). Speaker names differ between v3 and v4: v3 names are not valid on v4. |
| Chat / LLM | `sarvam-105b`, `sarvam-105b-conversations` (`sarvam-m` is **no longer available**; `sarvam-30b` deprecated) | ✔ | ✔ | ✔ | `POST https://api.sarvam.ai/v1/chat/completions`. **Re-checked 2026-11-29, docs and a live call:** `response_format` `{"type": "json_schema", "json_schema": {name, schema, strict: true}}` is honoured by `sarvam-105b`; `reasoning_effort: null` turns reasoning off (0 reasoning tokens); the answer is `choices[0].message.content` (reasoning, when on, is in `reasoning_content`); errors are `{"error": {message, code, request_id}}` with codes such as `insufficient_quota_error`, `rate_limit_exceeded_error`, `invalid_api_key_error`. 128K context; `max_tokens` defaults to 2048. |

- Auth header for all endpoints: `api-subscription-key: <key>`.
- Credits: ₹100 of free credits on signup. HTTP 402 means credits are exhausted, which is
  different from 429 (rate limit). Both must fall back gracefully.

### LLM extraction (milestone 2D), verified live on 2026-11-29

- `LLM_PROVIDER=sarvam` with `SARVAM_API_KEY` set uses `SarvamLLM` (`app/providers/sarvam.py`;
  standard-library HTTP, no new dependency). Without a key, or with the `.env.example`
  placeholder, the registry falls back to mock and `/api/capabilities` says why.
- Request: `model` from `SARVAM_LLM_MODEL`, temperature 0.2, `max_tokens` 400,
  `reasoning_effort: null`, strict `json_schema`.
- **Deadline** `SARVAM_TIMEOUT_SECONDS` (default 10 s): the chat waits at most this long
  (plus a fraction of a second of scheduling), then uses the rules. This bounds the
  shopkeeper's wait, not the background work.
- **Background worker:** the HTTP call runs on a dedicated pool of 4 threads, and the thread
  can keep running after the chat has moved on. Each socket operation times out after the
  deadline and the body is read in chunks with a deadline check, but a slow DNS lookup, or a
  server that sends its status line or headers slowly, keeps the thread busy longer (in a
  test, a 0.5 s deadline returned to the chat in 0.51 s while the thread ran 8.5 s). There is
  no strict limit on how long a thread runs. At most 4 can be busy at once: while all 4
  slots are taken, new messages skip Sarvam immediately and use the rules, so stuck calls
  cannot pile up. A slot is freed when its call finishes, fails, or is cancelled while still
  queued. Responses over 1 MB are refused.
- **Shutdown:** stopping the backend waits for busy Sarvam threads to finish (the pool's
  threads are joined at exit), so it can be delayed by a stuck call.
- Truncated or malformed responses, HTTP protocol errors and any other unexpected error in
  the provider or in the extraction step also fall back to the rules: the message is kept,
  the rules' reply is sent, and nothing is saved.
- Any failure (timeout, 4xx/5xx including credits and rate limits, unusable JSON) means the
  rule-based parser is used for that message. There is no retry or backoff yet (2F).
- **Privacy:** with the provider on, the text of chat messages the rules could not fully
  read (including customer names and amounts in them) is sent to Sarvam. Messages the rules
  read on their own, short answers, questions and record requests are not sent, and nothing
  from the database is sent. The key is sent only in the request header and is never logged
  or returned to the browser. This document makes no claim about Sarvam's own data
  retention; see Sarvam's terms.
- Evaluation (`backend/scripts/evaluate_llm.py`, 60 te/hi/en utterances in
  `tests/fixtures/llm_eval.json`), `sarvam-105b`, latest run 2026-11-29. Two different
  measurements; live model results vary slightly from run to run:
  - **Model alone** (the raw answer to every utterance, before any check; not what the app
    does): all 60 answers usable; intent 93%, customer name 100%, amount roles 83%, all three
    exact 78%; 4 answers contained an amount not in the message. These numbers measure the
    model, not the application's accuracy.
  - **The application** (rules first, the model only where the rules need help, its answer
    used only after the checks): fully and exactly understood **55/60**, with **0 wrong
    fields**; rules alone: 50/60, with 2 wrong fields. The 4 invented amounts were all
    rejected by grounding. An earlier run reported 56/60; one utterance whose unpaid rest
    was derived as udhaar is now asked about instead (the `remainder` question), as intended.
  - Latency (first full run): median 0.6 s, max 2.1 s.

### Speech-to-text (milestone 2E-1), checked against the docs on 2026-11-29; live spot checks passed on 2026-11-30 (synthetic data)

Sources: docs.sarvam.ai `api-reference-docs/speech-to-text/transcribe`, the Saaras model
page, the speech-to-text overview, the pricing page and the data-retention page.

- **Verified in the docs:** `POST /speech-to-text`, multipart, fields `file`, `model`
  (`saaras:v4` default and recommended, `saaras:v3` legacy), `mode` (`transcribe` default,
  `translate`, `verbatim`, `translit`, `codemix`), `language_code` (`te-IN`, `hi-IN`, `en-IN`,
  ...; `unknown` or omitted = detect). Formats include WebM, OGG, Opus, MP4/M4A, AAC, WAV and
  MP3, codec detected. **30 s** of audio per REST request. Answer: `request_id`,
  `transcript`, `language_code` (nullable), `language_probability` (when detected). Errors
  `{"error": {request_id, message, code}}`; 400, 403, 429, 500, 503, and 402 for credits.
  ₹0.49 per minute of audio, billed per second; 60 REST requests per minute.
- **Not documented (so not relied on):** a maximum file size, the exact error for audio over
  30 s, and any confidence for the transcript's words (`language_probability` is only about
  the language).
- `STT_PROVIDER=sarvam` with `SARVAM_API_KEY` uses `SarvamSpeechToText`
  (`app/providers/sarvam_speech.py`; standard-library HTTP and multipart, no new dependency).
  Settings: `SARVAM_STT_MODEL` (`saaras:v4`), `SARVAM_STT_MODE` (`transcribe`; `codemix`,
  `verbatim` or `translit` allowed, never `translate`, which answers in English),
  `SARVAM_STT_TIMEOUT_SECONDS` (15 s), `VOICE_STT_REQUESTS_PER_MINUTE` (20).
- **Endpoint** `POST /api/voice/transcriptions`: the raw audio is the request body (no form
  upload), `?language=te|hi|en` is an optional hint. It returns `{text, language,
  language_probability}` for the shopkeeper to review and send as a normal chat message. It
  never stores anything, never calls the assistant and never creates a transaction.
- **Checks before Sarvam is called:** `Content-Type` on an allowlist (`audio/webm`,
  `audio/ogg`, `audio/mp4`, `audio/x-m4a`, `audio/aac`, `audio/mpeg`, `audio/wav`, with
  `;codecs=` parameters and common aliases); at most **2 MiB** (refused from the declared
  length, and the streamed body is cut off past the limit); at least 1 KiB; the file's first
  bytes must match the declared container. The codec and the **duration are not checked**:
  that needs a decoder. The browser will keep recordings under 30 s (2E-3), and Sarvam
  rejects audio it cannot read.
- **Errors** (`{"error": {code, message, details}}`): 415 `AUDIO_FORMAT_UNSUPPORTED`, 413
  `AUDIO_TOO_LARGE`, 422 `AUDIO_EMPTY`, `AUDIO_MALFORMED`, `AUDIO_REJECTED` (Sarvam could not
  read it) and `NOTHING_HEARD`, 429 `VOICE_RATE_LIMITED` (`retry_after_seconds`), 503
  `VOICE_UNAVAILABLE` with `details.reason`: `not_configured`, `timeout`, `busy`, `quota`,
  `auth`, `rate_limited`, `provider_error`, `malformed`, `unreachable`, `unavailable`.
- **Capacity:** speech-to-text has its own pool of 4 threads (`STT_POOL`), separate from the
  LLM's (`app/providers/pool.py`), with the same guarantees: the request waits at most the
  deadline, a fifth concurrent call is refused at once (`busy`), slots are returned when a
  call finishes, fails or is cancelled while queued, a worker can outlive the request (DNS
  and slowly sent headers are not bounded), and shutdown waits for busy workers.
- **Rate limit:** at most `VOICE_STT_REQUESTS_PER_MINUTE` recordings that reach Sarvam per
  `X-Shop-Id`, in memory, per backend process. This is a demo-level guard on credits, not
  security: any client can send any shop id, and the counts reset on restart. *(Since Round 3
  Module 4 the key is the signed-in session's shop; the counts still reset on restart.)*
- **Privacy:** the recording is sent to Sarvam and held only in memory for the request; it
  is never written to disk, stored or logged, and neither is the transcript. The database
  lock is released before the upload is read. Sarvam keeps workspace data **indefinitely by
  default** until an owner sets a retention period (Settings → Workspace → Data policy;
  0 days is available). Set it to 0 days before live voice testing.

### Text-to-speech (milestone 2E-2), checked against the docs on 2026-11-30; live spot checks passed on 2026-11-30 (synthetic data)

Sources: docs.sarvam.ai `api-reference-docs/text-to-speech/convert`, the Bulbul model page,
the text-to-speech voices page, the REST guide, the pricing page and the best-practices page.

- **Verified in the docs:** `POST /text-to-speech`, JSON, header `api-subscription-key`.
  Required: `text` (one string, at most **2,500** characters on REST) and `language_code`
  (`en-IN`, `hi-IN`, `te-IN`, ...). The field is **`language_code`**; `target_language_code`
  does not appear in the docs. Optional: `model` (**`bulbul:v4-flash`**, "latest, recommended
  for new integrations", used by the app; `bulbul:v3` is the API default when omitted; "both
  models share the same request format, limits and parameters"), `speaker` (lowercase,
  case-sensitive; for v4-flash a persona `<name>_<language>_<style>`; a speaker of the other
  model is a 400), `output_audio_codec` (`mp3`, `wav` default, ...), `speech_sample_rate`
  (22050 default for both models), `enable_preprocessing` (normalizes numbers and dates;
  default false), `pace`, `pitch`, `loudness`, `temperature` (not sent: defaults). Answer:
  `{request_id, audios: [base64]}`. Errors `{"error": {request_id, message, code}}`: 400, 403,
  422, 429 (documented as "Quota Exceeded"; a rate limit is also 429, told apart by
  `insufficient_quota_error` against `rate_limit_exceeded_error`), 500.
- **Published price** (pricing page, re-checked 2026-11-30), per 1,000 characters, excluding
  GST: **Bulbul v4 Flash ₹2.00** pay-as-you-go (₹1.85 Pro, ₹1.70 Growth); Bulbul v3 ₹3.00.
  Limits are the same for both: 60 REST requests per minute on pay-as-you-go.
- **Personas per language** (v4-flash; IDs copied from Sarvam's voices page):

  | Language | App default | Why | Other documented options |
  |---|---|---|---|
  | en-IN | `aparna_en_companion` | Sarvam's first "customer care & empathetic support" pick for English | `sanchita_en_companion`, `ishita_en_customer`, `simran_en_customer`, `shalini_en_customer`, ... (62 English personas) |
  | hi-IN | `aparna_hi_customer` | Sarvam's first "customer care" pick for Hindi; same voice name as English | `aarti_hi_customer`, `shubh_hi_customer`, `ritu_hi_customer`, ... (116 Hindi, 13 Hindi-English) |
  | te-IN | `kavitha_te_conversation` | Sarvam recommends no Telugu persona; one of the two conversation-style ones | `pooja_te_conversation`, `kavitha_te_narration`, `tarun_te_narration` (4 Telugu personas in total) |

  Configurable: `SARVAM_TTS_SPEAKER_EN`, `_HI`, `_TE`. A v4 persona must carry its
  language's tag (`en` or `enhi` for English, `hi` or `enhi` for Hindi, `te` for Telugu): a
  mismatch is refused without a call, so one language is never read with another language's
  persona. (`bulbul:v3` with v3 speaker names, for example `ishita`, still works if
  `SARVAM_TTS_MODEL=bulbul:v3`.)
- **Not documented (so not relied on):** the HTTP status of an invalid key (401 or 403; both
  mean `auth`), persona gender, a recommended te-IN persona, and how Bulbul reads ₹ or digits
  inside Hindi and Telugu text. The app never sends ₹ (see "Spoken text" below);
  `SARVAM_TTS_PREPROCESSING` (default true) turns on Sarvam's documented number
  normalization. All three personas returned valid MP3 in live spot checks (2026-11-30); **pronunciation has not been rated by native speakers**.
- `TTS_PROVIDER=sarvam` with `SARVAM_API_KEY` uses `SarvamTextToSpeech`
  (`app/providers/sarvam_tts.py`, standard-library HTTP). Request: `model`
  (`SARVAM_TTS_MODEL`, `bulbul:v4-flash`), the language's persona, `output_audio_codec: mp3`,
  `speech_sample_rate: 22050`, `enable_preprocessing`. The answer must hold exactly one valid
  base64 audio that starts like an MP3 file; otherwise it is `malformed`. Speech answers may
  be up to 4 MB (the LLM and STT keep 1 MB). `SARVAM_TTS_TIMEOUT_SECONDS` (10 s),
  `VOICE_TTS_REQUESTS_PER_MINUTE` (30).
- **Capacity:** its own pool of 4 threads (`TTS_POOL`), independent of the LLM's and STT's,
  with the same guarantees and limits as the others (see 2E-1 above).
- **Endpoint** `POST /api/voice/speech` with `{"turn_id": <int>}` and nothing else (extra
  fields such as `text` are refused with 422). It reads that turn **only if it belongs to the
  requesting shop's conversation** (`X-Shop-Id`, demo-level, not authentication; since Round 3
  Module 4, the signed-in session's shop), refuses a
  user message, builds the spoken text on the backend, ends the database transaction, then
  calls Sarvam. Answer: the MP3 bytes, `Content-Type: audio/mpeg`, `Cache-Control: no-store`.
  The audio is generated on demand and never stored (no database row, no file). It is never
  called by the chat: the app asks for it explicitly, and only when the shopkeeper turns
  spoken replies on (2E-4, off by default).
- **Errors:** 404 `TURN_NOT_FOUND` (unknown or another shop's turn: the same answer, so
  nothing leaks), 422 `TURN_NOT_SPEAKABLE` (a user message), 422 `NOTHING_TO_SPEAK`, 422 for
  a malformed body, 429 `VOICE_RATE_LIMITED`, 503 `VOICE_UNAVAILABLE` with `details.reason`:
  `not_configured`, `timeout`, `busy`, `auth`, `quota`, `rate_limited`, `rejected`,
  `provider_error`, `malformed`, `unreachable`, `unavailable`. A failure never changes the
  stored reply, the preview or the ledger: the text reply stands as it is.
- **Spoken text** (`app/modules/voice/speech_text.py`): the full visible reply, without
  evidence brackets, customer codes and `#` references; `₹1,25,050.50` is read as
  "125050 rupees and 50 paise" (रुपये / पैसे, రూపాయలు / పైసలు) with the backend's own digits
  (number words are left to Bulbul, so no amount is re-spelled by hand), dates with localized
  month names, `%`, `→` and a minus sign as words; at most about 600 characters, cut only
  between sentences (or between comma-separated parts of one long sentence). Hindi and
  Telugu wording needs a native speaker's review.
- **Privacy:** with `TTS_PROVIDER=sarvam`, the spoken text of the replies the shopkeeper
  asks to hear (which can include customer names and amounts) is sent to Sarvam. The key
  stays on the backend; neither the key, the text nor the audio is logged. Sarvam's own
  retention follows the workspace's data policy (see 2E-1): set it to 0 days before live
  voice testing.

Live evaluation plan, script (`backend/scripts/evaluate_voice.py`, gated on the retention
check) and results: `docs/voice-evaluation.md`. Still to verify by a live call (2E-5):
- transcription quality for te / hi / en and code-mixed speech (names, amounts as digits or
  words), `transcribe` against `codemix` mode, and browser WebM / MP4 recordings;
- the quality of auto-detection on short Telugu utterances;
- how Bulbul v4 Flash speaks amounts (digits with रुपये / రూపాయలు), dates and "UPI" in Telugu and
  Hindi, with and without `enable_preprocessing`, and whether the chosen speakers sound right;
- end-to-end latency.

## Provider selection

The `STT_PROVIDER`, `TTS_PROVIDER` and `LLM_PROVIDER` environment variables choose the
provider. `mock` is the default; `LLM_PROVIDER=sarvam` is implemented since milestone 2D
`STT_PROVIDER=sarvam` since 2E-1 and `TTS_PROVIDER=sarvam` since 2E-2. If a provider is unknown, not yet
implemented, or missing its key, the backend falls back to `mock` and reports the reason
at `GET /api/capabilities`. The app never fails to start because of provider
configuration.

The mock providers report `available: false`. Calls to them raise
`ProviderUnavailableError`, and the frontend then uses typed input. (Browser speech
recognition is not used: in Chrome it sends audio to Google.)
