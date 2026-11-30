"""Milestone 2E-2: spoken text built from stored assistant replies (pure, no provider)."""

import re

import pytest

from app.modules.assistant import replies
from app.modules.assistant.locales import en, hi, te
from app.modules.voice.speech_text import MAX_SPOKEN_CHARS, prepare

EVIDENCE = {
    "total": {"paise": 50000, "source": "model", "text": "500"},
    "cash": {"paise": 20000, "source": "answer", "text": "200; cash"},
    "upi": {"paise": 0, "source": "derived", "text": "not mentioned"},
    "credit": {"paise": 30000, "source": "derived", "text": "total − cash − UPI"},
}
PREVIEW = {
    "customer": {"full_name": "Ramesh Kumar", "code": "C-0001"},
    "balance_before_paise": 125050,
    "balance_after_paise": 155050,
    "upi_paise": 0,
}
SUMMARY = dict(
    sales_paise=12505050, sale_count=3, cash_sales_paise=50000, upi_sales_paise=150, credit_given_paise=100,
    repayments_paise=30000, repayment_count=1, cash_repayments_paise=30000, upi_repayments_paise=0,
    cash_collected_paise=80000, upi_collected_paise=150, total_collected_paise=80150,
    current_outstanding_paise=100, customers_with_outstanding=1, reversal_count=1,
)


def spoken(text: str, language: str = "en") -> str:
    result = prepare(text, language)
    assert result is not None
    return result.text


def amounts_in(text: str) -> list[str]:
    return re.findall(r"\d+", text)


# --- Whole replies in each language --------------------------------------------------------


def test_english_sale_preview() -> None:
    text = spoken(replies.preview("en", "sale", PREVIEW, EVIDENCE))
    assert text == (
        "Please check this sale. Customer: Ramesh Kumar. Total 500 rupees. Cash paid 200 rupees. "
        "UPI paid 0 rupees. Udhaar, credit, 300 rupees. "
        "Balance: 1250 rupees and 50 paise to 1550 rupees and 50 paise. "
        "Say yes to save this sale or no to cancel it. Nothing is saved until you confirm."
    )


def test_hindi_sale_preview() -> None:
    text = spoken(replies.preview("hi", "sale", PREVIEW, EVIDENCE), "hi")
    assert "कुल 500 रुपये।" in text and "मिला नकद 200 रुपये।" in text and "उधार 300 रुपये।" in text
    assert "बकाया: 1250 रुपये और 50 पैसे से 1550 रुपये और 50 पैसे।" in text
    assert "C-0001" not in text and "समझा" not in text and "गणना" not in text and '"' not in text
    assert text.endswith("पक्का करने तक कुछ भी सेव नहीं होगा।")


def test_telugu_sale_preview() -> None:
    text = spoken(replies.preview("te", "sale", PREVIEW, EVIDENCE), "te")
    assert "మొత్తం 500 రూపాయలు." in text and "అప్పు 300 రూపాయలు." in text
    assert "1250 రూపాయలు మరియు 50 పైసలు నుండి 1550 రూపాయలు మరియు 50 పైసలు" in text
    assert "C-0001" not in text and "అర్థం చేసుకున్నాను" not in text and "లెక్క" not in text
    assert "₹" not in text and "→" not in text


def test_upi_note_and_payment_preview_are_kept() -> None:
    preview = {"customer": {"full_name": "Suresh Rao", "code": "C-0002"}, "method": "upi",
               "balance_before_paise": 50000, "balance_after_paise": 20000}
    evidence = {"repayment": {"paise": 30000, "source": "explicit", "text": "300 UPI"}}
    text = spoken(replies.preview("en", "repayment", preview, evidence))
    assert "Received by UPI 300 rupees." in text
    assert "not checked" in text or "verified" in text  # the declared-UPI note is spoken
    assert "Balance: 500 rupees to 200 rupees." in text


@pytest.mark.parametrize(("language", "t"), [("en", en), ("hi", hi), ("te", te)])
def test_daily_summary_keeps_every_amount(language: str, t: object) -> None:
    visible = t.summary_reply(replies.rupees, "28/11/2026", SUMMARY)  # type: ignore[attr-defined]
    text = spoken(visible, language)
    # Every amount survives, without grouping commas: ₹1,25,050.50 -> 125050 ... 50.
    assert "125050" in text and "1,25,050" not in text and "₹" not in text
    for whole in ("500", "300", "800", "801"):
        assert whole in amounts_in(text)
    assert "28" in text and "2026" in text and "/" not in text


def test_daily_summary_wording_in_english() -> None:
    text = spoken(en.summary_reply(replies.rupees, "28/11/2026", SUMMARY))
    assert text.startswith("Today, 28 November 2026. Sales 125050 rupees and 50 paise, 3 sales: cash 500 rupees, ")
    assert "UPI 1 rupee and 50 paise, udhaar 1 rupee." in text
    assert "Cash collected 800 rupees, UPI collected 1 rupee and 50 paise, total collected 801 rupees and 50 paise." in text
    assert "1 reversal today are already subtracted." in text  # "(s)" is not read out


@pytest.mark.parametrize(("language", "month"), [("en", "November"), ("hi", "नवंबर"), ("te", "నవంబర్")])
def test_dates_use_month_names(language: str, month: str) -> None:
    assert f"28 {month} 2026" in spoken("Today (28/11/2026):", language)


# --- Amounts -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("visible", "language", "expected"),
    [
        ("Total ₹500", "en", "Total 500 rupees."),
        ("Total ₹1", "en", "Total 1 rupee."),
        ("Total ₹0.50", "en", "Total 50 paise."),
        ("Total ₹0.01", "en", "Total 1 paisa."),
        ("Total ₹1,25,050.50", "en", "Total 125050 rupees and 50 paise."),
        ("Total ₹12,345", "en", "Total 12345 rupees."),
        ("Total ₹2.5", "en", "Total 2 rupees and 50 paise."),
        ("Change −₹200", "en", "Change minus 200 rupees."),
        ("Rs. 450 paid", "en", "450 rupees paid."),
        ("कुल ₹1,250.75", "hi", "कुल 1250 रुपये और 75 पैसे।"),
        ("मिला ₹1", "hi", "मिला 1 रुपया।"),
        ("మొత్తం ₹2,000", "te", "మొత్తం 2000 రూపాయలు."),
        ("మొత్తం ₹1", "te", "మొత్తం 1 రూపాయి."),
        ("10% of 1,00,000 customers", "en", "10 percent of 100000 customers."),
        ("12.5% లాభం", "te", "12.5 శాతం లాభం."),
    ],
)
def test_amounts_and_numbers(visible: str, language: str, expected: str) -> None:
    assert spoken(visible, language) == expected


def test_a_list_of_amounts_is_not_merged() -> None:
    # "cash ₹200, UPI ₹300": the comma between amounts is a separator, not digit grouping.
    assert spoken("cash ₹200, UPI ₹300") == "cash 200 rupees, UPI 300 rupees."


# --- What is not spoken --------------------------------------------------------------------


def test_internal_ids_and_evidence_are_dropped() -> None:
    text = spoken('Ramesh Kumar (C-0042) owes you ₹300 (from "300 udhaar"). Reversal #17 done (calculated: a − b).')
    assert text == "Ramesh Kumar owes you 300 rupees. Reversal done."


def test_meaningful_brackets_are_kept_without_brackets() -> None:
    assert spoken("Transactions for Ravi (latest 5 of 12). Balance now ₹100:") == (
        "Transactions for Ravi, latest 5 of 12. Balance now 100 rupees."
    )


def test_bullets_headings_and_symbols() -> None:
    text = spoken("Summary:\n- Sales ₹500\n• UPI ₹200\n1. Cash ₹300\n**Total** → ₹500 · done")
    assert text == "Summary. Sales 500 rupees. UPI 200 rupees. Cash 300 rupees. Total to 500 rupees done."


def test_repeated_lines_are_spoken_once() -> None:
    assert spoken("Cancelled. Nothing was saved.\nCancelled. Nothing was saved.") == "Cancelled. Nothing was saved."


@pytest.mark.parametrize("text", ["", "   \n  ", '{"debug": true, "id": 5}', "[1, 2, 3]", "→ — ·", "(C-0001)", "#12"])
def test_nothing_to_say(text: str) -> None:
    assert prepare(text, "en") is None


def test_unknown_language_falls_back_to_english_words() -> None:
    result = prepare("Total ₹500", "ta")
    assert result is not None and result.language == "en" and result.text == "Total 500 rupees."


# --- Length ----------------------------------------------------------------------------------


def test_long_replies_are_cut_at_a_sentence_boundary() -> None:
    lines = [f"{d:02d}/11/2026: Sale ₹{d}50 (Cash ₹{d}00, Udhaar ₹50) → Balance ₹{d}75" for d in range(1, 21)]
    result = prepare("Transactions for Ravi (latest 20 of 30). Balance now ₹1,000:\n" + "\n".join(lines), "en")
    assert result is not None and result.truncated
    assert len(result.text) <= MAX_SPOKEN_CHARS
    assert result.text.endswith(".")
    # Every sentence that was kept is complete: its amounts match the source line exactly.
    kept = [s for s in result.text.split(". ") if s[:1].isdigit()]
    assert kept  # some history lines were kept
    for sentence in kept:
        day = int(sentence.split(" ", 1)[0])
        assert f"Sale {day}50 rupees" in sentence and f"Balance {day}75 rupees" in sentence


def test_one_very_long_sentence_is_cut_at_a_comma() -> None:
    parts = [f"item {i} ₹{i}00" for i in range(1, 80)]
    result = prepare(", ".join(parts), "en")
    assert result is not None and result.truncated and len(result.text) <= MAX_SPOKEN_CHARS
    for part in result.text.rstrip(".").split(", "):
        i = int(part.split()[1])
        assert part == f"item {i} {i}00 rupees"  # no amount cut in half


def test_short_replies_are_not_truncated() -> None:
    result = prepare("Cancelled. Nothing was saved.", "en")
    assert result is not None and not result.truncated
