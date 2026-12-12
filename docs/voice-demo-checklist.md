# Voice demo checklist

Synthetic data only (for example "Ramesh bought goods for 500, paid 200 cash").

Before the demo
- [ ] Sarvam workspace retention checked and set to 0 days (Settings → Workspace → Data policy).
      Sarvam's written ZDR confirmation was RECEIVED (effective 9 December 2026); the dashboard
      setting itself has not been checked by the project.
- [ ] `.env`: `STT_PROVIDER=sarvam`, `TTS_PROVIDER=sarvam`, key set (never shown on screen).
      Speech uses Bulbul v4 Flash (`bulbul:v4-flash`) with `aparna_en_companion`,
      `aparna_hi_customer` and `kavitha_te_conversation`; listen to one reply per language first.
- [ ] Backend restarted; `http://localhost:8000/api/capabilities` shows stt and tts available.
- [ ] Open `http://localhost:5173` (HTTPS needed for a phone).
- [ ] Spoken replies switch shows **Off**.

Voice in
- [ ] Tap the mic, allow the microphone, speak (under 28 s), tap Stop.
- [ ] The transcript appears with "Check before sending". Correct an amount, then tap Send.
- [ ] The preview shows the corrected amount. Nothing is saved yet.

Confirm
- [ ] Tap Confirm yourself. The sale is saved once; the dashboard updates.

Voice out
- [ ] Tap Play on the "Saved" reply; Stop; Replay.
- [ ] Turn Spoken replies **On**; ask "How much does Ramesh owe me?"; the answer is read.
- [ ] A new preview is **not** read aloud; old messages are not read.
- [ ] Turn Spoken replies **Off** again.

If something fails
- [ ] Typing and reading always still work; say so and carry on in text.
