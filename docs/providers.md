# Voice and AI Providers

## Verified Sarvam AI support (checked against docs.sarvam.ai on 2026-11-28)

Check these details again before Phase 3/4 starts, because Sarvam changes model names often.

| Capability | Model(s) | Telugu | Hindi | English | Notes |
|---|---|---|---|---|---|
| Speech-to-text | `saaras:v4` (default/recommended); v3 legacy; v2.5 deprecated | te-IN ✔ | hi-IN ✔ | en-IN ✔ | `POST https://api.sarvam.ai/speech-to-text`, multipart. Auto-detect: omit `language_code` or send `"unknown"`. The response includes `language_code` (may be null) and `language_probability`. Sync REST limit: **30 s** of audio. Accepts WAV, MP3, AAC, FLAC, OGG/Opus, M4A, **WebM** (format auto-detected). |
| Text-to-speech | `bulbul:v3` (default), `bulbul:v4-flash` (latest) | te-IN ✔ | hi-IN ✔ | en-IN ✔ | `POST https://api.sarvam.ai/text-to-speech`. Max 2,500 characters per REST call. Returns base64 audio (WAV by default). Speaker names differ between v3 and v4: v3 names are not valid on v4. |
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

Still to verify by a live call in Phase 4:
- the quality of auto-detection on short Telugu utterances;
- how TTS speaks amounts in Telugu and Hindi;
- end-to-end latency.

## Provider selection

The `STT_PROVIDER`, `TTS_PROVIDER` and `LLM_PROVIDER` environment variables choose the
provider. `mock` is the default; `LLM_PROVIDER=sarvam` is implemented since milestone 2D
(speech providers come in 2E). If a provider is unknown, not yet
implemented, or missing its key, the backend falls back to `mock` and reports the reason
at `GET /api/capabilities`. The app never fails to start because of provider
configuration.

The mock providers report `available: false`. Calls to them raise
`ProviderUnavailableError`, and the frontend then uses typed input (and, optionally,
browser speech).
