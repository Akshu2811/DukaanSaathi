"""Telugu reply templates (same names as en.py). Needs review by a native speaker before the demo."""

from collections.abc import Callable
from typing import Any

Rupees = Callable[[int], str]

HELP = (
    'నేను అమ్మకాలు, కస్టమర్ల చెల్లింపులు నమోదు చేయగలను. ఉదాహరణకు: "రమేష్ 500 సరుకులు తీసుకున్నాడు, '
    '200 నగదు ఇచ్చాడు", "రమేష్‌కి 500 సరుకులు ఇచ్చాను, మొత్తం అప్పు", "నగదు అమ్మకం 120" లేదా "రమేష్ 300 కట్టాడు". "రమేష్ బాకీ ఎంత?", "రమేష్ లావాదేవీలు చూపించు", "ఈరోజు అమ్మకాలు ఎంత?" అని అడగవచ్చు, లేదా "కొత్త కస్టమర్ సురేష్ రెడ్డి" అనవచ్చు. '
    'UPI కూడా: "రవి 1000 సరుకులు తీసుకున్నాడు, 400 UPI ద్వారా, 300 నగదు ఇచ్చాడు".'
)
ASK_CUSTOMER = 'కస్టమర్ ఎవరు? వారి పేరు చెప్పండి, లేదా కస్టమర్ లేని నగదు అమ్మకానికి "కౌంటర్" అని చెప్పండి.'
ASK_PAYER = "ఏ కస్టమర్ చెల్లించారు? పేరు చెప్పండి."
PAYMENT_NEEDS_CUSTOMER = "చెల్లింపుకు కస్టమర్ తప్పనిసరి. ఏ కస్టమర్ చెల్లించారు?"
ASK_TOTAL = "మొత్తం అమ్మకం ఎంత?"
ASK_TOTAL_UNCLEAR = "ఏ మొత్తం దేనికో నాకు ఖచ్చితంగా తెలియలేదు. మొత్తం అమ్మకం ఎంత?"
ASK_PAID = "ఇప్పుడు ఎంత ఇచ్చారు, నగదా లేక UPI ద్వారానా? మొత్తం అప్పు అయితే 0 అని చెప్పండి."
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
FIELD = {
    "total": "మొత్తం",
    "cash": "ఇచ్చిన నగదు",
    "upi": "UPI ద్వారా ఇచ్చింది",
    "credit": "అప్పు",
    "repayment": "నగదుగా వచ్చింది",
    "repayment_upi": "UPI ద్వారా వచ్చింది",
}
FORMULAS = {
    "total − cash": "మొత్తం − నగదు",
    "total − credit": "మొత్తం − అప్పు",
    "cash + credit": "నగదు + అప్పు",
    "total − cash − UPI": "మొత్తం − నగదు − UPI",
    "cash + UPI + credit": "నగదు + UPI + అప్పు",
    "not mentioned": "చెప్పలేదు",
}


def from_words(text: str) -> str:
    return f'"{text}" నుండి'


def understood(text: str) -> str:
    return f'"{text}" నుండి అర్థం చేసుకున్నాను'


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


def saved_payment(rupees: Rupees, full: str, balance: int | None, method: str | None = None) -> str:
    how = "UPI " if method == "upi" else "నగదు " if method == "cash" else ""
    return f"{how}చెల్లింపు సేవ్ అయింది. {full} బకాయి ఇప్పుడు {rupees(balance or 0)}."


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
        f"నగదు {r(d.get('cash', 0))}, UPI {r(d.get('upi', 0))}, అప్పు {r(d.get('credit', 0))} కలిపితే మొత్తం "
        f"{r(d.get('total', 0))} రావడం లేదు. దయచేసి అమ్మకాన్ని మళ్ళీ చెప్పండి."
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
    "UPI_EXCEEDS_TOTAL": lambda r, d: (
        f"UPI ({r(d.get('upi_paise', 0))}) మొత్తం ({r(d.get('total_paise', 0))}) కంటే ఎక్కువ ఉండకూడదు. "
        "దయచేసి అమ్మకాన్ని మళ్ళీ చెప్పండి."
    ),
    "PAID_EXCEEDS_TOTAL": lambda r, d: (
        f"ఇచ్చిన మొత్తం ({r(d.get('paid_paise', 0))}) అమ్మకం మొత్తం ({r(d.get('total_paise', 0))}) కంటే ఎక్కువ "
        "ఉండకూడదు. దయచేసి అమ్మకాన్ని మళ్ళీ చెప్పండి."
    ),
    "INVALID_PAYMENT_METHOD": lambda r, d: "చెల్లింపు నగదు లేదా UPI మాత్రమే.",
    "INVALID_MOBILE": lambda r, d: "ఇది సరైన 10 అంకెల మొబైల్ నంబర్‌లా లేదు. దయచేసి మళ్ళీ చెప్పండి.",
    "MOBILE_ALREADY_REGISTERED": lambda r, d: "ఈ మొబైల్ నంబర్ ఇప్పటికే వేరే కస్టమర్ పేరున నమోదై ఉంది.",
    "MOBILE_REQUIRED_FOR_DUPLICATE_NAME": lambda r, d: "ఈ పేరుతో కస్టమర్ ఇప్పటికే ఉన్నారు, కాబట్టి వేరు చేయడానికి మొబైల్ నంబర్ కావాలి.",
    "NAME_REQUIRED": lambda r, d: "దయచేసి పేరు చెప్పండి.",
    "NAME_TOO_LONG": lambda r, d: "ఆ పేరు చాలా పెద్దది. దయచేసి చిన్న పేరు చెప్పండి.",
    "NAME_INVALID_CHARACTERS": lambda r, d: "పేరులో అక్షరాలు మాత్రమే ఉండాలి. దయచేసి మళ్ళీ చెప్పండి.",
    "CANONICAL_NAME_NOT_LATIN": lambda r, d: "సేవ్ చేసే పేరు ఇంగ్లీష్ అక్షరాల్లో ఉండాలి. దయచేసి మళ్ళీ చెప్పండి.",
    "ALIAS_ALREADY_EXISTS": lambda r, d: "ఈ స్పెల్లింగ్ ఇప్పటికే సేవ్ అయి ఉంది.",
    "ALIAS_MATCHES_CANONICAL": lambda r, d: "ఈ స్పెల్లింగ్ ఇప్పటికే కస్టమర్ సేవ్ చేసిన పేరు.",
}


def error(rupees: Rupees, code: str, details: dict[str, Any]) -> str:
    render = ERRORS.get(code)
    return render(rupees, details) if render else "క్షమించండి, అది కుదరలేదు. మళ్ళీ ప్రయత్నించండి."


# --- Milestone 2C: read-only answers, aliases and registration ---------------------------

ASK_WHICH_CUSTOMER = "ఏ కస్టమర్? వారి పేరు లేదా మొబైల్ నంబర్ చెప్పండి."
QUERY_BUSY = "ఇది పూర్తయిన తర్వాత దానికి జవాబు చెప్పగలను. ఆపడానికి రద్దు అనండి, లేదా పై ప్రశ్నకు జవాబు చెప్పండి."
STILL_WAITING = "ముందటి ఎంట్రీ ఇంకా మీ కోసం ఎదురుచూస్తోంది."
NO_HISTORY_SUFFIX = "ఇంకా లావాదేవీలు లేవు."
KIND = {"sale": "అమ్మకం", "repayment": "చెల్లింపు", "reversal": "రివర్సల్"}
LABEL = {"cash": "నగదు", "upi": "UPI", "credit": "అప్పు", "balance": "బకాయి"}


def mobile_not_found(mobile: str) -> str:
    return f"{mobile} మొబైల్ నంబర్ ఏ కస్టమర్‌దీ కాదు. దయచేసి నంబర్ సరిచూడండి లేదా పేరు చెప్పండి."


def balance_reply(rupees: Rupees, full: str, code: str, balance: int) -> str:
    if balance > 0:
        return f"{full} ({code}) మీకు {rupees(balance)} బాకీ ఉన్నారు."
    return f"{full} ({code}) కు బకాయి లేదు ({rupees(0)})."


def history_header(rupees: Rupees, full: str, code: str, shown: int, total: int, balance: int) -> str:
    if total == 0:
        return f"{full} ({code}) కు ఇంకా లావాదేవీలు లేవు. బకాయి {rupees(balance)}."
    more = f" ({total} లో చివరి {shown})" if total > shown else ""
    return f"{full} ({code}) లావాదేవీలు{more}. ఇప్పటి బకాయి {rupees(balance)}:"


def summary_reply(rupees: Rupees, day: str, s: dict) -> str:
    lines = [
        f"ఈరోజు ({day}):",
        f"అమ్మకాలు {rupees(s['sales_paise'])} ({s['sale_count']} అమ్మకాలు): నగదు {rupees(s['cash_sales_paise'])}, "
        f"UPI {rupees(s['upi_sales_paise'])}, అప్పు {rupees(s['credit_given_paise'])}",
        f"వచ్చిన చెల్లింపులు {rupees(s['repayments_paise'])} ({s['repayment_count']}): "
        f"నగదు {rupees(s['cash_repayments_paise'])}, UPI {rupees(s['upi_repayments_paise'])}",
        f"వసూలైన నగదు {rupees(s['cash_collected_paise'])}, UPI {rupees(s['upi_collected_paise'])}, "
        f"మొత్తం వసూలు {rupees(s['total_collected_paise'])}",
        f"మొత్తం బకాయిలు {rupees(s['current_outstanding_paise'])} ({s['customers_with_outstanding']} కస్టమర్లు)",
    ]
    if s["reversal_count"]:
        lines.append(f"ఈరోజు {s['reversal_count']} రివర్సల్‌లు ఇప్పటికే తీసివేయబడ్డాయి.")
    return "\n".join(lines)


# Aliases
ALIAS_WHO = 'మీరు ఏ కస్టమర్ గురించి అంటున్నారు? పూర్తి పేరు చెప్పండి, ఉదా: "రవి తేజ ని రవి అని పిలుస్తాం".'
NO_SPELLING_TO_REMEMBER = "ప్రస్తుతం గుర్తుంచుకోవడానికి కొత్త స్పెల్లింగ్ ఏదీ లేదు."
ALIAS_NOT_SAVED = "సరే, ఆ స్పెల్లింగ్ గుర్తుంచుకోను. ఏదీ సేవ్ కాలేదు."
ALIAS_REASK = 'ఈ స్పెల్లింగ్ గుర్తుంచుకోవడానికి "అవును" అనండి, వదిలేయడానికి "వద్దు" అనండి. మీరు నిర్ధారించే వరకు ఏదీ సేవ్ కాదు.'
ALIAS_INVALID = "ఆ స్పెల్లింగ్‌ను పేరుగా సేవ్ చేయలేను. దయచేసి మళ్ళీ చెప్పండి."


def ask_remember_alias(spellings: str, full: str, code: str) -> str:
    return f'"{spellings}" ను {full} ({code}) పేరుగా గుర్తుంచుకోనా? మీరు అవును అనే వరకు ఏదీ సేవ్ కాదు.'


def alias_shared(spelling: str, others: str) -> str:
    return f'గమనిక: "{spelling}" {others} పేరు కూడా, కాబట్టి "{spelling}" అన్నప్పుడు ఏ కస్టమరో ఇంకా అడుగుతాను.'


def alias_exists(spelling: str, full: str) -> str:
    return f'"{spelling}" ఇప్పటికే {full} కోసం సేవ్ అయి ఉంది. మార్చడానికి ఏమీ లేదు.'


def alias_saved(spellings: str, full: str) -> str:
    return f'సేవ్ అయింది. ఇప్పుడు "{spellings}" తో {full} దొరుకుతారు.'


def remember_hint(spelling: str) -> str:
    return f'మీరు ఈ కస్టమర్‌ను "{spelling}" అని పిలిస్తే, "ఈ పేరు గుర్తుపెట్టుకో" అనండి.'


# Registration
REG_ASK_NAME = "కొత్త కస్టమర్ పూర్తి పేరు (పేరు, ఇంటి పేరు) ఏమిటి?"
REG_ASK_MOBILE = 'వారి మొబైల్ నంబర్ ఏమిటి? ఆపడానికి "రద్దు" అనండి.'
REG_REASK = (
    'ఈ కస్టమర్‌ను నమోదు చేయడానికి "అవును" అనండి, రద్దు చేయడానికి "వద్దు" అనండి. సరిచేయడానికి మొబైల్ నంబర్, '
    '"ఇంటిపేరు రెడ్డి", లేదా పూర్తి పేరు మళ్ళీ చెప్పండి.'
)
REG_CANCELLED = "రద్దు చేశాను. ఏ కస్టమర్ నమోదు కాలేదు."


def reg_ask_surname(first: str) -> str:
    return f"{first} ఇంటి పేరు ఏమిటి?"


def reg_exists(full: str, existing: str) -> str:
    return (
        f"{full} ఇప్పటికే నమోదై ఉన్నారు: {existing}. ఇది వేరే వ్యక్తి అయితే, వేరు చేయడానికి వారి మొబైల్ నంబర్ "
        'చెప్పండి. లేకపోతే "రద్దు" అనండి.'
    )


def reg_mobile_taken(code: str, full: str) -> str:
    return f"ఆ మొబైల్ నంబర్ ఇప్పటికే {full} ({code}) ది. దయచేసి వేరే నంబర్ చెప్పండి."


def reg_confirm(first: str, last: str, mobile: str | None, native: str | None) -> str:
    lines = ["దయచేసి కొత్త కస్టమర్‌ను సరిచూడండి:", f"పేరు: {first} {last}"]
    if native:
        lines.append(f'("{native}" ఇంగ్లీష్ స్పెల్లింగ్. అసలు పేరు మరో పేరుగా సేవ్ అవుతుంది.)')
    lines.append(f"మొబైల్: {mobile or 'ఇవ్వలేదు'}")
    lines.append('నమోదు చేయడానికి "అవును" అనండి, రద్దు చేయడానికి "వద్దు" అనండి. మీరు నిర్ధారించే వరకు ఏదీ సేవ్ కాదు.')
    return "\n".join(lines)


def reg_saved(full: str, code: str) -> str:
    return f"{full} ను {code} గా నమోదు చేశాను."


def using_new_customer(full: str) -> str:
    return f"{full} తో కొనసాగుతున్నాను."


# --- Milestone 2U: UPI (declared by the shopkeeper, never verified) -----------------------

UPI_NOTE = "UPI మీరు చెప్పినట్లు నమోదు అవుతుంది. దీన్ని ఏ బ్యాంకు లేదా UPI యాప్‌తో సరిచూడలేదు."
CORRECTED = "మార్చాను. ముందటి ప్రివ్యూ సేవ్ కాలేదు."
CORRECTION_HINT = 'మొత్తంతో పాటు విధానం చెప్పండి, ఉదా: "UPI 400" లేదా "నగదు 300", లేదా రద్దు చేయడానికి "వద్దు" అనండి.'


def ask_remainder(rupees: Rupees, amount: int) -> str:
    return f'{rupees(amount)} ఇంకా రాలేదు. ఇది అప్పా, లేక నగదు లేదా UPI ద్వారా ఇచ్చారా? "అప్పు", "నగదు" లేదా "UPI" అని చెప్పండి.'


def ask_method(rupees: Rupees, amount: int) -> str:
    return f'{rupees(amount)} నగదుగా ఇచ్చారా, UPI ద్వారానా? "నగదు" లేదా "UPI" అని చెప్పండి.'
