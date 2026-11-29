"""Telugu reply templates (same names as en.py). Needs review by a native speaker before the demo."""

from collections.abc import Callable
from typing import Any

Rupees = Callable[[int], str]

HELP = (
    'నేను అమ్మకాలు, కస్టమర్ల చెల్లింపులు నమోదు చేయగలను. ఉదాహరణకు: "రమేష్ 500 సరుకులు తీసుకున్నాడు, '
    '200 నగదు ఇచ్చాడు", "రమేష్‌కి 500 సరుకులు ఇచ్చాను, మొత్తం అప్పు", "నగదు అమ్మకం 120" లేదా "రమేష్ 300 కట్టాడు".'
)
QUERY_NOT_YET = "చాట్‌లో బకాయిలు, చరిత్ర, సారాంశం త్వరలో వస్తాయి. ప్రస్తుతానికి కస్టమర్లు, చరిత్ర లేదా హోమ్ స్క్రీన్ చూడండి."
UPI_NOT_SUPPORTED = "UPI చెల్లింపులకు ఇంకా మద్దతు లేదు, కాబట్టి UPI మొత్తాన్ని నమోదు చేయను. నగదు, అప్పు మాత్రమే నమోదు చేస్తాను."
UPI_NOT_SUPPORTED_PAYMENT = "UPI చెల్లింపులకు ఇంకా మద్దతు లేదు, కాబట్టి UPI చెల్లింపును నమోదు చేయను. కస్టమర్ నగదు ఇచ్చి ఉంటే, నగదు మొత్తం చెప్పండి."
ASK_CUSTOMER = 'కస్టమర్ ఎవరు? వారి పేరు చెప్పండి, లేదా కస్టమర్ లేని నగదు అమ్మకానికి "కౌంటర్" అని చెప్పండి.'
ASK_PAYER = "ఏ కస్టమర్ చెల్లించారు? పేరు చెప్పండి."
PAYMENT_NEEDS_CUSTOMER = "చెల్లింపుకు కస్టమర్ తప్పనిసరి. ఏ కస్టమర్ చెల్లించారు?"
ASK_TOTAL = "మొత్తం అమ్మకం ఎంత?"
ASK_TOTAL_UNCLEAR = "ఏ మొత్తం దేనికో నాకు ఖచ్చితంగా తెలియలేదు. మొత్తం అమ్మకం ఎంత?"
ASK_CASH = "ఇప్పుడు నగదు ఎంత ఇచ్చారు? మొత్తం అప్పు అయితే 0 అని చెప్పండి."
ASK_REPAYMENT = "కస్టమర్ నగదు ఎంత చెల్లించారు?"
ASK_REPAYMENT_UNCLEAR = "ఎంత చెల్లించారో నాకు ఖచ్చితంగా తెలియలేదు. కస్టమర్ నగదు ఎంత చెల్లించారు?"
CONFIRM_REASK = 'ఈ అమ్మకాన్ని సేవ్ చేయడానికి "అవును" అనండి, రద్దు చేయడానికి "వద్దు" అనండి. మీరు నిర్ధారించే వరకు ఏదీ సేవ్ కాదు.'
CONFIRM_REASK_PAYMENT = 'ఈ చెల్లింపును సేవ్ చేయడానికి "అవును" అనండి, రద్దు చేయడానికి "వద్దు" అనండి. మీరు నిర్ధారించే వరకు ఏదీ సేవ్ కాదు.'
CANCELLED = "రద్దు చేశాను. ఏదీ సేవ్ కాలేదు."
NOTHING_TO_CANCEL = "రద్దు చేయడానికి ఏమీ లేదు."
EXPIRED = "ఈ ప్రివ్యూ గడువు ముగిసింది, కాబట్టి ఏదీ సేవ్ కాలేదు. దయచేసి మళ్ళీ చెప్పండి."
NOTHING_TO_CONFIRM = "నిర్ధారించడానికి ప్రస్తుతం ఏమీ లేదు."
SUPERSEDED = "పాత ప్రివ్యూ స్థానంలో ఈ కొత్తది వచ్చింది. పాత దాని నుండి ఏదీ సేవ్ కాలేదు."
START_OVER = "మళ్ళీ మొదటి నుండి చేద్దాం. మళ్ళీ చెప్పండి, లేదా అమ్మకం, చెల్లింపు స్క్రీన్‌లు ఉపయోగించండి."
DIDNT_UNDERSTAND = "క్షమించండి, నాకు అర్థం కాలేదు."
ALREADY_SAVED = "ఇది ఇప్పటికే సేవ్ అయింది."

CHECK_SALE = "దయచేసి ఈ అమ్మకాన్ని సరిచూడండి:"
CHECK_PAYMENT = "దయచేసి ఈ చెల్లింపును సరిచూడండి:"
CUSTOMER = "కస్టమర్"
WALK_IN = "కస్టమర్ లేకుండా"
BALANCE = "బకాయి"
FIELD = {"total": "మొత్తం", "cash": "ఇచ్చిన నగదు", "credit": "అప్పు", "repayment": "నగదుగా వచ్చింది"}
FORMULAS = {"total − cash": "మొత్తం − నగదు", "total − credit": "మొత్తం − అప్పు", "cash + credit": "నగదు + అప్పు"}


def from_words(text: str) -> str:
    return f'"{text}" నుండి'


def your_answer(text: str) -> str:
    return f'మీ సమాధానం: "{text}"'


def calculated(text: str) -> str:
    return f"లెక్క: {text}"


def ask_surname(first: str, count: int) -> str:
    return f"{first} పేరుతో {count} మంది కస్టమర్లు ఉన్నారు. ఇంటి పేరు ఏమిటి? కింద నుండి కూడా ఎంచుకోవచ్చు."


def ask_mobile(full: str) -> str:
    return f"{full} పేరుతో ఒకరి కంటే ఎక్కువ మంది ఉన్నారు. వారి నమోదైన మొబైల్ నంబర్ ఏమిటి? కింద నుండి కూడా ఎంచుకోవచ్చు."


def pick_from_list(full: str) -> str:
    return f"{full} పేరుతో ఉన్న ఈ కస్టమర్లను మొబైల్ నంబర్‌తో వేరు చేయలేము. దయచేసి సరైన వారిని ఎంచుకోండి."


def not_found(detail: str, first: str, last: str | None) -> str:
    if detail == "last_name":
        return f"{first} {last} కనిపించలేదు. ఇంటి పేరు సరిచూసి మళ్ళీ చెప్పండి, లేదా కస్టమర్లు స్క్రీన్‌లో నమోదు చేయండి."
    if detail == "mobile":
        return "ఈ పేరుతో ఉన్న ఏ కస్టమర్‌కూ ఈ మొబైల్ నంబర్ లేదు. దయచేసి నంబర్ సరిచూడండి."
    return (
        f'{first} పేరుతో కస్టమర్ కనిపించలేదు. స్పెల్లింగ్ సరిచూసి పేరు మళ్ళీ చెప్పండి, "కౌంటర్" అనండి, '
        "లేదా కస్టమర్లు స్క్రీన్‌లో నమోదు చేయండి."
    )


def suggestions(first: str) -> str:
    return f"{first} పేరుతో కస్టమర్ కనిపించలేదు. వీరిలో ఒకరా? అదే వ్యక్తి అని ఖచ్చితంగా తెలిస్తేనే ఎంచుకోండి, లేదా పేరు మళ్ళీ చెప్పండి."


def verify_namesake(full: str, code: str, mobile: str | None) -> str:
    return (
        f"{full} పేరుతో ఒకరి కంటే ఎక్కువ కస్టమర్లు ఉన్నారు. వీరేనా: {full}, {code}, "
        f"మొబైల్ {mobile or 'లేదు'}? ముందుకు వెళ్లే ముందు నిర్ధారించండి."
    )


def saved(rupees: Rupees, full: str | None, balance: int | None) -> str:
    if full is None:
        return "కస్టమర్ లేని అమ్మకం సేవ్ అయింది."
    return f"సేవ్ అయింది. {full} బకాయి ఇప్పుడు {rupees(balance or 0)}."


def saved_payment(rupees: Rupees, full: str, balance: int | None) -> str:
    return f"చెల్లింపు సేవ్ అయింది. {full} బకాయి ఇప్పుడు {rupees(balance or 0)}."


ERRORS: dict[str, Callable[[Rupees, dict[str, Any]], str]] = {
    "CASH_EXCEEDS_TOTAL": lambda r, d: (
        f"ఇచ్చిన నగదు ({r(d.get('cash_paise', 0))}) మొత్తం ({r(d.get('total_paise', 0))}) కంటే ఎక్కువ ఉండకూడదు. "
        "దయచేసి అమ్మకాన్ని మళ్ళీ చెప్పండి."
    ),
    "CREDIT_EXCEEDS_TOTAL": lambda r, d: (
        f"అప్పు ({r(d.get('credit_paise', 0))}) మొత్తం ({r(d.get('total_paise', 0))}) కంటే ఎక్కువ ఉండకూడదు. "
        "దయచేసి అమ్మకాన్ని మళ్ళీ చెప్పండి."
    ),
    "AMOUNTS_DONT_ADD_UP": lambda r, d: (
        f"నగదు {r(d.get('cash', 0))}, అప్పు {r(d.get('credit', 0))} కలిపితే మొత్తం {r(d.get('total', 0))} రావడం లేదు. "
        "దయచేసి అమ్మకాన్ని మళ్ళీ చెప్పండి."
    ),
    "UNEXPLAINED_AMOUNT": lambda r, d: (
        f"{r(d.get('amount_paise', 0))} దేనికో నాకు ఖచ్చితంగా తెలియలేదు. ప్రతి మొత్తాన్ని స్పష్టంగా మళ్ళీ చెప్పండి."
    ),
    "CREDIT_REQUIRES_CUSTOMER": lambda r, d: "కస్టమర్ లేని అమ్మకం పూర్తిగా నగదు అయి ఉండాలి. అప్పుకు కస్టమర్ పేరు చెప్పండి.",
    "SALE_TOTAL_NOT_POSITIVE": lambda r, d: "అమ్మకం మొత్తం సున్నా కంటే ఎక్కువ ఉండాలి.",
    "REPAYMENT_NOT_POSITIVE": lambda r, d: "చెల్లింపు సున్నా కంటే ఎక్కువ ఉండాలి.",
    "REPAYMENT_EXCEEDS_BALANCE": lambda r, d: (
        f"కస్టమర్ బకాయి {r(d.get('balance_paise', 0))} మాత్రమే, కాబట్టి {r(d.get('amount_paise', 0))} నమోదు చేయలేను. "
        "సరైన మొత్తం చెప్పండి, లేదా రద్దు అనండి."
    ),
    "NO_OUTSTANDING_BALANCE": lambda r, d: "ఈ కస్టమర్‌కు బకాయి లేదు, కాబట్టి నమోదు చేయడానికి చెల్లింపు లేదు.",
    "CUSTOMER_INACTIVE": lambda r, d: "ఈ కస్టమర్ నిష్క్రియంగా ఉన్నారు, కాబట్టి ఏదీ నమోదు చేయలేను.",
    "CUSTOMER_NOT_FOUND": lambda r, d: "కస్టమర్ కనిపించలేదు.",
    "CUSTOMER_VERIFICATION_REQUIRED": lambda r, d: "ఈ పేరుతో ఒకరి కంటే ఎక్కువ కస్టమర్లు ఉన్నారు. ముందుగా కస్టమర్‌ను నిర్ధారించండి.",
    "CREDIT_MISMATCH": lambda r, d: "అప్పు = మొత్తం − నగదు అయి ఉండాలి.",
    "INVALID_MOBILE": lambda r, d: "ఇది సరైన 10 అంకెల మొబైల్ నంబర్‌లా లేదు. దయచేసి మళ్ళీ చెప్పండి.",
}


def error(rupees: Rupees, code: str, details: dict[str, Any]) -> str:
    render = ERRORS.get(code)
    return render(rupees, details) if render else "క్షమించండి, అది కుదరలేదు. మళ్ళీ ప్రయత్నించండి."
