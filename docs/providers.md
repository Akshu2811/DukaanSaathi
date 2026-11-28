# Voice and AI Providers

## Verified Sarvam AI support (checked against docs.sarvam.ai on 2026-11-28)

Check these details again before Phase 3/4 starts, because Sarvam changes model names often.

| Capability | Model(s) | Telugu | Hindi | English | Notes |
|---|---|---|---|---|---|
| Speech-to-text | `saaras:v4` (default/recommended); v3 legacy; v2.5 deprecated | te-IN ✔ | hi-IN ✔ | en-IN ✔ | `POST https://api.sarvam.ai/speech-to-text`, multipart. Auto-detect: omit `language_code` or send `"unknown"`. The response includes `language_code` (may be null) and `language_probability`. Sync REST limit: **30 s** of audio. Accepts WAV, MP3, AAC, FLAC, OGG/Opus, M4A, **WebM** (format auto-detected). |
| Text-to-speech | `bulbul:v3` (default), `bulbul:v4-flash` (latest) | te-IN ✔ | hi-IN ✔ | en-IN ✔ | `POST https://api.sarvam.ai/text-to-speech`. Max 2,500 characters per REST call. Returns base64 audio (WAV by default). Speaker names differ between v3 and v4: v3 names are not valid on v4. |
| Chat / LLM | `sarvam-105b`, `sarvam-105b-conversations` (`sarvam-m` is **deprecated**) | — | — | — | OpenAI-compatible `POST https://api.sarvam.ai/v1/chat/completions`. `response_format` supports `json_schema` (strict) and `json_object`. Support for structured output per model on the V2 endpoint is **unconfirmed**. |

- Auth header for all endpoints: `api-subscription-key: <key>`.
- Credits: ₹100 of free credits on signup. HTTP 402 means credits are exhausted, which is
  different from 429 (rate limit). Both must fall back gracefully.

Still to verify by a live call in Phase 4:
- the quality of auto-detection on short Telugu utterances;
- how TTS speaks amounts in Telugu and Hindi;
- end-to-end latency.

## Provider selection

The `STT_PROVIDER`, `TTS_PROVIDER` and `LLM_PROVIDER` environment variables choose the
provider. Only `mock` is implemented in Phase 0. If a provider is unknown, not yet
implemented, or missing its key, the backend falls back to `mock` and reports the reason
at `GET /api/capabilities`. The app never fails to start because of provider
configuration.

The mock providers report `available: false`. Calls to them raise
`ProviderUnavailableError`, and the frontend then uses typed input (and, optionally,
browser speech).
