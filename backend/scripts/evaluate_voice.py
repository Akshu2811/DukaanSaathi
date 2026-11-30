"""Manual LIVE evaluation of Saaras (STT) and Bulbul v3 (TTS) for milestone 2E-5.

PRIVACY GATE: this script sends synthetic text and audio to Sarvam. Before running it, the
workspace owner must check Sarvam's data-retention setting (Settings -> Workspace -> Data
policy; 0 days if available). The script refuses to run without --confirm-retention.

Synthetic data only (tests/fixtures/voice_eval.json): invented names and amounts. Uses the key
from .env (never printed). Not part of the automated tests. Calls run one at a time.

    cd backend
    .\\.venv\\Scripts\\python.exe scripts\\evaluate_voice.py tts --confirm-retention
    .\\.venv\\Scripts\\python.exe scripts\\evaluate_voice.py roundtrip --confirm-retention
    .\\.venv\\Scripts\\python.exe scripts\\evaluate_voice.py clips --manifest path\\to\\clips.json --confirm-retention

Modes:
- tts: speaks the synthetic assistant replies (the app's own spoken-text preparation, the
  configured bulbul:v4-flash persona per language) and saves each MP3 for LISTENING. A successful
  HTTP answer says nothing about pronunciation: listen and fill in the report.
- roundtrip: speaks each synthetic utterance with Bulbul, then transcribes that audio with
  Saaras (language detected, no hint). This is SYNTHETIC speech, not a human voice: it
  checks the pipeline and number / name handling, not real-world accuracy.
- clips: transcribes recordings you made of the fixture utterances (a manifest of
  {"id": "en-1", "file": "en-1.webm"}), for real-voice accuracy.

Output: backend/data/voice-eval/<timestamp>/ (ignored by git): results.json, results.md
and the MP3s. Delete the folder when you are done; the app itself never stores audio.

Each transcript is compared with its expected text through the app's own parser: same
amounts (in paise), same kind of request, same customer name. A changed amount or request
kind is a FAIL, whatever the language probability says.
"""

import argparse
import asyncio
import difflib
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import Settings  # noqa: E402
from app.modules.assistant import replies  # noqa: E402
from app.modules.assistant.locales import en, hi, te  # noqa: E402
from app.modules.assistant.nlu.requests import understand  # noqa: E402
from app.modules.assistant.nlu.tokens import normalize_text  # noqa: E402
from app.modules.voice.speech_text import prepare  # noqa: E402
from app.providers.base import ProviderUnavailableError  # noqa: E402
from app.providers.sarvam_speech import SarvamSpeechToText  # noqa: E402
from app.providers.sarvam_tts import SarvamTextToSpeech, looks_like_mp3  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]
FIXTURE = BACKEND / "tests" / "fixtures" / "voice_eval.json"
OUTPUT_ROOT = BACKEND / "data" / "voice-eval"
MIME_BY_EXTENSION = {".webm": "audio/webm", ".ogg": "audio/ogg", ".mp4": "audio/mp4", ".m4a": "audio/x-m4a",
                     ".aac": "audio/aac", ".mp3": "audio/mpeg", ".wav": "audio/wav"}
LOCALES = {"en": en, "hi": hi, "te": te}

SUMMARY = dict(
    sales_paise=245000, sale_count=6, cash_sales_paise=120000, upi_sales_paise=70000, credit_given_paise=55000,
    repayments_paise=30000, repayment_count=2, cash_repayments_paise=20000, upi_repayments_paise=10000,
    cash_collected_paise=140000, upi_collected_paise=80000, total_collected_paise=220000,
    current_outstanding_paise=1250550, customers_with_outstanding=12, reversal_count=0,
)


# --- Comparison (pure; tested in tests/test_voice_eval.py) ----------------------------------


def reading(text: str) -> dict[str, Any]:
    """What the app's parser reads in a text: request kind, amounts (paise), first name."""
    parsed = understand(text)
    request = parsed.request
    if request is None:
        kind = parsed.intent
    else:
        kind = type(request).__name__ + (f":{request.kind}" if hasattr(request, "kind") else "")
    return {
        "kind": kind,
        "amounts": sorted(m.paise for m in parsed.money),
        "name": normalize_text(parsed.first_name).casefold() if parsed.first_name else None,
    }


def similarity(a: str, b: str) -> float:
    norm = lambda s: " ".join(normalize_text(s).casefold().replace(",", " ").split())  # noqa: E731
    return round(difflib.SequenceMatcher(None, norm(a), norm(b)).ratio(), 2)


def compare(expected: str, actual: str) -> dict[str, Any]:
    want, got = reading(expected), reading(actual)
    problems = []
    if got["amounts"] != want["amounts"]:
        problems.append("AMOUNT CHANGED")
    if got["kind"] != want["kind"]:
        problems.append("request kind changed")
    if got["name"] != want["name"]:
        problems.append("name differs")
    score = similarity(expected, actual)
    if "AMOUNT CHANGED" in problems or "request kind changed" in problems:
        result = "fail"
    elif problems or score < 0.8:
        result = "partial"
    else:
        result = "pass"
    return {"result": result, "problems": problems, "similarity": score, "expected_reading": want, "actual_reading": got}


_BITRATES = {  # kbit/s by bitrate index, Layer III
    "mpeg1": [0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 0],
    "mpeg2": [0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160, 0],
}


def mp3_seconds(audio: bytes) -> float | None:
    """Approximate duration from the first frame's bitrate (assumes constant bitrate)."""
    offset = 0
    if audio.startswith(b"ID3") and len(audio) > 10:
        size = (audio[6] << 21) | (audio[7] << 14) | (audio[8] << 7) | audio[9]
        offset = 10 + size
    while offset + 4 <= len(audio):
        if audio[offset] == 0xFF and audio[offset + 1] & 0xE0 == 0xE0:
            version = (audio[offset + 1] >> 3) & 0x3  # 3 = MPEG1, 2 = MPEG2, 0 = MPEG2.5
            layer = (audio[offset + 1] >> 1) & 0x3  # 1 = Layer III
            index = audio[offset + 2] >> 4
            if layer == 1 and version in (0, 2, 3):
                kbps = _BITRATES["mpeg1" if version == 3 else "mpeg2"][index]
                if kbps:
                    return round((len(audio) - offset) * 8 / (kbps * 1000), 1)
            return None
        offset += 1
    return None


def template_replies() -> list[dict[str, Any]]:
    """The app's own reply templates: one daily summary per language (spoken), and one sale
    preview per language, which the app never speaks (recorded as excluded)."""
    rows: list[dict[str, Any]] = []
    evidence = {
        "total": {"paise": 120000, "source": "explicit", "text": "goods for 1200"},
        "cash": {"paise": 50000, "source": "explicit", "text": "500 cash"},
        "upi": {"paise": 70000, "source": "explicit", "text": "700 UPI"},
        "credit": {"paise": 0, "source": "derived", "text": "total − cash − UPI"},
    }
    preview = {"customer": {"full_name": "Ramesh Kumar", "code": "C-0001"}, "balance_before_paise": 0,
               "balance_after_paise": 0, "upi_paise": 70000}
    for lang, t in LOCALES.items():
        rows.append({"id": f"r-{lang}-summary", "lang": lang, "category": "daily summary",
                     "text": t.summary_reply(replies.rupees, "28/11/2026", SUMMARY)})
        rows.append({"id": f"r-{lang}-preview", "lang": lang, "category": "sale preview (never spoken by the app)",
                     "text": replies.preview(lang, "sale", preview, evidence), "excluded": True})
    return rows


# --- Live calls ----------------------------------------------------------------------------


def run_tts(settings: Settings, out: Path) -> list[dict[str, Any]]:
    tts = SarvamTextToSpeech(settings)
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    rows = []
    for item in fixture["replies"] + template_replies():
        row: dict[str, Any] = {"id": item["id"], "lang": item["lang"], "category": item["category"],
                               "speaker": tts.speaker(item["lang"]), "visible_text": item["text"]}
        if item.get("excluded"):
            row.update(result="excluded", note="financial preview: the app never requests speech for it")
            rows.append(row)
            continue
        spoken = prepare(item["text"], item["lang"])
        row["spoken_text"] = spoken.text if spoken else None
        if spoken is None:
            row.update(result="fail", note="nothing to speak")
            rows.append(row)
            continue
        started = time.monotonic()
        try:
            speech = asyncio.run(tts.synthesize(spoken.text, spoken.language))
        except ProviderUnavailableError as exc:
            row.update(result="fail", error=exc.reason, seconds=round(time.monotonic() - started, 2))
            rows.append(row)
            continue
        name = f"{item['id']}.mp3"
        (out / name).write_bytes(speech.audio)
        row.update(result="generated (listen to rate)", seconds=round(time.monotonic() - started, 2),
                   bytes=len(speech.audio), mp3_valid=looks_like_mp3(speech.audio),
                   approx_audio_seconds=mp3_seconds(speech.audio), file=name,
                   pronunciation="", currency="", names="", naturalness="")
        rows.append(row)
    return rows


def transcribe_row(stt: SarvamSpeechToText, item: dict[str, Any], audio: bytes, mime: str) -> dict[str, Any]:
    row: dict[str, Any] = {"id": item["id"], "lang": item["lang"], "category": item["category"], "expected": item["text"]}
    started = time.monotonic()
    try:
        heard = asyncio.run(stt.transcribe(audio, mime, None))  # no hint: detection is evaluated too
    except ProviderUnavailableError as exc:
        row.update(result="fail", error=exc.reason, seconds=round(time.monotonic() - started, 2))
        return row
    row.update(actual=heard.text, language=heard.language, language_probability=heard.language_probability,
               stt_seconds=round(time.monotonic() - started, 2))
    row.update(compare(item["text"], heard.text))
    row["language_ok"] = heard.language == item["lang"]
    return row


def run_roundtrip(settings: Settings, out: Path) -> list[dict[str, Any]]:
    tts, stt = SarvamTextToSpeech(settings), SarvamSpeechToText(settings)
    rows = []
    for item in json.loads(FIXTURE.read_text(encoding="utf-8"))["utterances"]:
        started = time.monotonic()
        try:
            speech = asyncio.run(tts.synthesize(item["text"], item["lang"]))
        except ProviderUnavailableError as exc:
            rows.append({"id": item["id"], "lang": item["lang"], "category": item["category"], "expected": item["text"],
                         "result": "fail", "error": f"tts: {exc.reason}"})
            continue
        tts_seconds = round(time.monotonic() - started, 2)
        (out / f"{item['id']}-synthetic.mp3").write_bytes(speech.audio)
        row = transcribe_row(stt, item, speech.audio, "audio/mpeg")
        row["tts_seconds"] = tts_seconds
        row["speech"] = "synthetic (Bulbul), not a human voice"
        rows.append(row)
    return rows


def run_clips(settings: Settings, manifest: Path) -> list[dict[str, Any]]:
    stt = SarvamSpeechToText(settings)
    by_id = {u["id"]: u for u in json.loads(FIXTURE.read_text(encoding="utf-8"))["utterances"]}
    rows = []
    for clip in json.loads(manifest.read_text(encoding="utf-8")):
        item = by_id[clip["id"]]
        path = (manifest.parent / clip["file"]).resolve()
        mime = clip.get("mime") or MIME_BY_EXTENSION[path.suffix.lower()]
        row = transcribe_row(stt, item, path.read_bytes(), mime)
        row["speech"] = "recorded by a person"
        rows.append(row)
    return rows


def markdown(mode: str, rows: list[dict[str, Any]]) -> str:
    if mode == "tts":
        lines = ["| ID | Lang | Speaker | Category | Result | Seconds | Approx. audio s | MP3 | File |", "|---|---|---|---|---|---|---|---|---|"]
        for r in rows:
            lines.append(f"| {r['id']} | {r['lang']} | {r['speaker']} | {r['category']} | {r['result']} | "
                         f"{r.get('seconds', '')} | {r.get('approx_audio_seconds', '')} | {r.get('mp3_valid', '')} | {r.get('file', '')} |")
        lines += ["", "Listen to every file and rate pronunciation, currency, names and naturalness in docs/voice-evaluation.md."]
    else:
        lines = ["| ID | Lang | Category | Expected | Actual | Detected (p) | Result | Problems | Similarity | STT s |",
                 "|---|---|---|---|---|---|---|---|---|---|"]
        for r in rows:
            detected = f"{r.get('language')} ({r.get('language_probability')})" if "actual" in r else r.get("error", "")
            lines.append(f"| {r['id']} | {r['lang']} | {r['category']} | {r['expected']} | {r.get('actual', '')} | {detected} | "
                         f"{r['result']} | {', '.join(r.get('problems', []))} | {r.get('similarity', '')} | {r.get('stt_seconds', '')} |")
        counts = {k: sum(r["result"] == k for r in rows) for k in ("pass", "partial", "fail")}
        lines += ["", f"pass {counts['pass']}, partial {counts['partial']}, fail {counts['fail']} of {len(rows)}"]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Live Sarvam voice evaluation (synthetic data only).")
    parser.add_argument("mode", choices=["tts", "roundtrip", "clips"])
    parser.add_argument("--manifest", type=Path, help="clips mode: JSON list of {id, file[, mime]}")
    parser.add_argument("--confirm-retention", action="store_true",
                        help="I have checked the Sarvam workspace data-retention setting (0 days if available).")
    args = parser.parse_args(argv)
    if not args.confirm_retention:
        print("Refusing to call Sarvam: check the workspace data-retention setting first, then pass "
              "--confirm-retention. Nothing was sent.")
        return 2
    if args.mode == "clips" and not args.manifest:
        print("clips mode needs --manifest.")
        return 2
    settings = Settings()
    if not settings.sarvam_api_key:
        print("SARVAM_API_KEY is not set in .env (or is still the placeholder). Nothing was sent.")
        return 2
    out = OUTPUT_ROOT / datetime.now().strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True, exist_ok=True)
    if args.mode == "tts":
        rows = run_tts(settings, out)
    elif args.mode == "roundtrip":
        rows = run_roundtrip(settings, out)
    else:
        rows = run_clips(settings, args.manifest)
    (out / "results.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "results.md").write_text(markdown(args.mode, rows), encoding="utf-8")
    print(markdown(args.mode, rows))
    print(f"Saved to {out} (synthetic data; delete it when done).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
