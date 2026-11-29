"""Hindi reply templates (same names as en.py). Needs review by a native speaker before the demo."""

from collections.abc import Callable
from typing import Any

Rupees = Callable[[int], str]

HELP = (
    'मैं बिक्री और ग्राहकों के भुगतान दर्ज कर सकता हूँ। जैसे: "रमेश ने 500 का सामान लिया, 200 नकद दिए", '
    '"रमेश ने 500 का सामान उधार पर लिया", "नकद बिक्री 120" या "रमेश ने 300 रुपये चुकाए"।'
)
QUERY_NOT_YET = "चैट में बकाया, इतिहास और सारांश जल्द आ रहे हैं। अभी के लिए ग्राहक, इतिहास या होम स्क्रीन देखें।"
UPI_NOT_SUPPORTED = "UPI भुगतान अभी समर्थित नहीं है, इसलिए मैं कोई UPI रकम दर्ज नहीं करूँगा। मैं सिर्फ़ नकद और उधार दर्ज करूँगा।"
UPI_NOT_SUPPORTED_PAYMENT = "UPI भुगतान अभी समर्थित नहीं है, इसलिए मैं UPI भुगतान दर्ज नहीं करूँगा। अगर ग्राहक ने नकद दिया है, तो नकद रकम बताइए।"
ASK_CUSTOMER = 'ग्राहक कौन है? उनका नाम बताइए, या बिना ग्राहक की नकद बिक्री के लिए "बिना ग्राहक" कहिए।'
ASK_PAYER = "किस ग्राहक ने भुगतान किया? नाम बताइए।"
PAYMENT_NEEDS_CUSTOMER = "भुगतान के लिए ग्राहक ज़रूरी है। किस ग्राहक ने भुगतान किया?"
ASK_TOTAL = "कुल बिक्री कितने की थी?"
ASK_TOTAL_UNCLEAR = "मुझे पक्का नहीं कि कौन-सी रकम किसकी है। कुल बिक्री कितने की थी?"
ASK_CASH = "अभी नकद कितना मिला? अगर पूरा उधार है तो 0 कहिए।"
ASK_REPAYMENT = "ग्राहक ने नकद कितना दिया?"
ASK_REPAYMENT_UNCLEAR = "मुझे पक्का नहीं कि कितना भुगतान हुआ। ग्राहक ने नकद कितना दिया?"
CONFIRM_REASK = 'यह बिक्री सेव करने के लिए "हाँ" कहिए, रद्द करने के लिए "नहीं"। पक्का करने तक कुछ भी सेव नहीं होगा।'
CONFIRM_REASK_PAYMENT = 'यह भुगतान सेव करने के लिए "हाँ" कहिए, रद्द करने के लिए "नहीं"। पक्का करने तक कुछ भी सेव नहीं होगा।'
CANCELLED = "रद्द कर दिया। कुछ भी सेव नहीं हुआ।"
NOTHING_TO_CANCEL = "रद्द करने के लिए कुछ नहीं है।"
EXPIRED = "यह प्रीव्यू समाप्त हो गया, इसलिए कुछ भी सेव नहीं हुआ। कृपया फिर से बताइए।"
NOTHING_TO_CONFIRM = "पक्का करने के लिए अभी कुछ नहीं है।"
SUPERSEDED = "पिछले प्रीव्यू की जगह यह नया है। उससे कुछ भी सेव नहीं हुआ।"
START_OVER = "चलिए फिर से शुरू करते हैं। दोबारा बताइए, या बिक्री और भुगतान स्क्रीन इस्तेमाल कीजिए।"
DIDNT_UNDERSTAND = "माफ़ कीजिए, मैं समझ नहीं पाया।"
ALREADY_SAVED = "यह पहले ही सेव हो चुका है।"

CHECK_SALE = "कृपया यह बिक्री जाँचें:"
CHECK_PAYMENT = "कृपया यह भुगतान जाँचें:"
CUSTOMER = "ग्राहक"
WALK_IN = "बिना ग्राहक"
BALANCE = "बकाया"
FIELD = {"total": "कुल", "cash": "मिला नकद", "credit": "उधार", "repayment": "नकद मिला"}
FORMULAS = {"total − cash": "कुल − नकद", "total − credit": "कुल − उधार", "cash + credit": "नकद + उधार"}


def from_words(text: str) -> str:
    return f'"{text}" से'


def your_answer(text: str) -> str:
    return f'आपका जवाब: "{text}"'


def calculated(text: str) -> str:
    return f"गणना: {text}"


def ask_surname(first: str, count: int) -> str:
    return f"{first} नाम के {count} ग्राहक हैं। उपनाम क्या है? आप नीचे से भी चुन सकते हैं।"


def ask_mobile(full: str) -> str:
    return f"{full} नाम के एक से ज़्यादा ग्राहक हैं। उनका रजिस्टर्ड मोबाइल नंबर क्या है? आप नीचे से भी चुन सकते हैं।"


def pick_from_list(full: str) -> str:
    return f"{full} नाम के इन ग्राहकों में मोबाइल नंबर से फ़र्क नहीं हो सकता। कृपया सही ग्राहक चुनें।"


def not_found(detail: str, first: str, last: str | None) -> str:
    if detail == "last_name":
        return f"{first} {last} नहीं मिला। उपनाम जाँचकर फिर बताइए, या ग्राहक स्क्रीन पर रजिस्टर कीजिए।"
    if detail == "mobile":
        return "इस नाम के किसी ग्राहक का यह मोबाइल नंबर नहीं है। कृपया नंबर जाँचें।"
    return (
        f'{first} नाम का कोई ग्राहक नहीं मिला। स्पेलिंग जाँचकर नाम फिर बताइए, "बिना ग्राहक" कहिए, '
        "या ग्राहक स्क्रीन पर रजिस्टर कीजिए।"
    )


def suggestions(first: str) -> str:
    return f"{first} नाम का कोई ग्राहक नहीं मिला। क्या यह इनमें से कोई है? तभी चुनें जब पक्का हो, या नाम फिर बताइए।"


def verify_namesake(full: str, code: str, mobile: str | None) -> str:
    return (
        f"{full} नाम के एक से ज़्यादा ग्राहक हैं। क्या यही सही हैं: {full}, {code}, "
        f"मोबाइल {mobile or 'सेव नहीं'}? आगे बढ़ने से पहले पुष्टि कीजिए।"
    )


def saved(rupees: Rupees, full: str | None, balance: int | None) -> str:
    if full is None:
        return "बिना ग्राहक की बिक्री सेव हो गई।"
    return f"सेव हो गया। {full} का बकाया अब {rupees(balance or 0)} है।"


def saved_payment(rupees: Rupees, full: str, balance: int | None) -> str:
    return f"भुगतान सेव हो गया। {full} का बकाया अब {rupees(balance or 0)} है।"


ERRORS: dict[str, Callable[[Rupees, dict[str, Any]], str]] = {
    "CASH_EXCEEDS_TOTAL": lambda r, d: (
        f"मिला नकद ({r(d.get('cash_paise', 0))}) कुल रकम ({r(d.get('total_paise', 0))}) से ज़्यादा नहीं हो सकता। "
        "कृपया बिक्री फिर से बताइए।"
    ),
    "CREDIT_EXCEEDS_TOTAL": lambda r, d: (
        f"उधार ({r(d.get('credit_paise', 0))}) कुल रकम ({r(d.get('total_paise', 0))}) से ज़्यादा नहीं हो सकता। "
        "कृपया बिक्री फिर से बताइए।"
    ),
    "AMOUNTS_DONT_ADD_UP": lambda r, d: (
        f"नकद {r(d.get('cash', 0))} और उधार {r(d.get('credit', 0))} मिलाकर कुल {r(d.get('total', 0))} नहीं बनते। "
        "कृपया बिक्री फिर से बताइए।"
    ),
    "UNEXPLAINED_AMOUNT": lambda r, d: (
        f"मुझे पक्का नहीं कि {r(d.get('amount_paise', 0))} किसलिए था। कृपया हर रकम साफ़-साफ़ फिर बताइए।"
    ),
    "CREDIT_REQUIRES_CUSTOMER": lambda r, d: "बिना ग्राहक की बिक्री पूरी नकद होनी चाहिए। उधार के लिए ग्राहक का नाम बताइए।",
    "SALE_TOTAL_NOT_POSITIVE": lambda r, d: "बिक्री की रकम शून्य से ज़्यादा होनी चाहिए।",
    "REPAYMENT_NOT_POSITIVE": lambda r, d: "भुगतान शून्य से ज़्यादा होना चाहिए।",
    "REPAYMENT_EXCEEDS_BALANCE": lambda r, d: (
        f"ग्राहक पर सिर्फ़ {r(d.get('balance_paise', 0))} बकाया है, इसलिए {r(d.get('amount_paise', 0))} "
        "दर्ज नहीं हो सकता। सही रकम बताइए, या रद्द कहिए।"
    ),
    "NO_OUTSTANDING_BALANCE": lambda r, d: "इस ग्राहक पर कोई बकाया नहीं है, इसलिए भुगतान दर्ज करने को कुछ नहीं है।",
    "CUSTOMER_INACTIVE": lambda r, d: "यह ग्राहक निष्क्रिय है, इसलिए कुछ दर्ज नहीं हो सकता।",
    "CUSTOMER_NOT_FOUND": lambda r, d: "ग्राहक नहीं मिला।",
    "CUSTOMER_VERIFICATION_REQUIRED": lambda r, d: "इस नाम के एक से ज़्यादा ग्राहक हैं। पहले ग्राहक की पुष्टि कीजिए।",
    "CREDIT_MISMATCH": lambda r, d: "उधार = कुल रकम − नकद होना चाहिए।",
    "INVALID_MOBILE": lambda r, d: "यह सही 10 अंकों का मोबाइल नंबर नहीं लगता। कृपया फिर बताइए।",
}


def error(rupees: Rupees, code: str, details: dict[str, Any]) -> str:
    render = ERRORS.get(code)
    return render(rupees, details) if render else "माफ़ कीजिए, यह नहीं हो पाया। फिर कोशिश कीजिए।"
