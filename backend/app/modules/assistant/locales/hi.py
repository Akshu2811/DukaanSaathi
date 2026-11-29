"""Hindi reply templates (same names as en.py). Needs review by a native speaker before the demo."""

from collections.abc import Callable
from typing import Any

Rupees = Callable[[int], str]

HELP = (
    'मैं बिक्री और ग्राहकों के भुगतान दर्ज कर सकता हूँ। जैसे: "रमेश ने 500 का सामान लिया, 200 नकद दिए", '
    '"रमेश ने 500 का सामान उधार पर लिया", "नकद बिक्री 120" या "रमेश ने 300 रुपये चुकाए"। आप यह भी पूछ सकते हैं: "रमेश का उधार कितना है?", "रमेश का हिसाब दिखाओ", "आज कितनी बिक्री हुई?", या कहिए "नया ग्राहक सुरेश रेड्डी जोड़ो"। '
    'UPI भी चलेगा: "रवि ने 1000 का सामान लिया, 400 UPI से दिए, 300 नकद दिए"।'
)
ASK_CUSTOMER = 'ग्राहक कौन है? उनका नाम बताइए, या बिना ग्राहक की नकद बिक्री के लिए "बिना ग्राहक" कहिए।'
ASK_PAYER = "किस ग्राहक ने भुगतान किया? नाम बताइए।"
PAYMENT_NEEDS_CUSTOMER = "भुगतान के लिए ग्राहक ज़रूरी है। किस ग्राहक ने भुगतान किया?"
ASK_TOTAL = "कुल बिक्री कितने की थी?"
ASK_TOTAL_UNCLEAR = "मुझे पक्का नहीं कि कौन-सी रकम किसकी है। कुल बिक्री कितने की थी?"
ASK_PAID = "अभी कितना मिला, और नकद मिला या UPI से? अगर पूरा उधार है तो 0 कहिए।"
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
FIELD = {
    "total": "कुल",
    "cash": "मिला नकद",
    "upi": "UPI से मिला",
    "credit": "उधार",
    "repayment": "नकद मिला",
    "repayment_upi": "UPI से मिला",
}
FORMULAS = {
    "total − cash": "कुल − नकद",
    "total − credit": "कुल − उधार",
    "cash + credit": "नकद + उधार",
    "total − cash − UPI": "कुल − नकद − UPI",
    "cash + UPI + credit": "नकद + UPI + उधार",
    "not mentioned": "बताया नहीं गया",
}


def from_words(text: str) -> str:
    return f'"{text}" से'


def understood(text: str) -> str:
    return f'"{text}" से समझा'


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


def saved_payment(rupees: Rupees, full: str, balance: int | None, method: str | None = None) -> str:
    how = "UPI " if method == "upi" else "नकद " if method == "cash" else ""
    return f"{how}भुगतान सेव हो गया। {full} का बकाया अब {rupees(balance or 0)} है।"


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
        f"नकद {r(d.get('cash', 0))}, UPI {r(d.get('upi', 0))} और उधार {r(d.get('credit', 0))} मिलाकर कुल "
        f"{r(d.get('total', 0))} नहीं बनते। कृपया बिक्री फिर से बताइए।"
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
    "UPI_EXCEEDS_TOTAL": lambda r, d: (
        f"UPI ({r(d.get('upi_paise', 0))}) कुल रकम ({r(d.get('total_paise', 0))}) से ज़्यादा नहीं हो सकता। "
        "कृपया बिक्री फिर से बताइए।"
    ),
    "PAID_EXCEEDS_TOTAL": lambda r, d: (
        f"मिली रकम ({r(d.get('paid_paise', 0))}) कुल रकम ({r(d.get('total_paise', 0))}) से ज़्यादा नहीं हो सकती। "
        "कृपया बिक्री फिर से बताइए।"
    ),
    "INVALID_PAYMENT_METHOD": lambda r, d: "भुगतान या तो नकद होता है या UPI।",
    "INVALID_MOBILE": lambda r, d: "यह सही 10 अंकों का मोबाइल नंबर नहीं लगता। कृपया फिर बताइए।",
    "MOBILE_ALREADY_REGISTERED": lambda r, d: "यह मोबाइल नंबर पहले से किसी दूसरे ग्राहक का है।",
    "MOBILE_REQUIRED_FOR_DUPLICATE_NAME": lambda r, d: "इस नाम का ग्राहक पहले से है, इसलिए फ़र्क करने के लिए मोबाइल नंबर चाहिए।",
    "NAME_REQUIRED": lambda r, d: "कृपया नाम बताइए।",
    "NAME_TOO_LONG": lambda r, d: "यह नाम बहुत लंबा है। कृपया छोटा नाम बताइए।",
    "NAME_INVALID_CHARACTERS": lambda r, d: "नाम में सिर्फ़ अक्षर हो सकते हैं। कृपया फिर से बताइए।",
    "CANONICAL_NAME_NOT_LATIN": lambda r, d: "सेव किया जाने वाला नाम अंग्रेज़ी अक्षरों में होना चाहिए। कृपया फिर बताइए।",
    "ALIAS_ALREADY_EXISTS": lambda r, d: "यह स्पेलिंग पहले से सेव है।",
    "ALIAS_MATCHES_CANONICAL": lambda r, d: "यह स्पेलिंग पहले से ग्राहक का सेव किया हुआ नाम है।",
}


def error(rupees: Rupees, code: str, details: dict[str, Any]) -> str:
    render = ERRORS.get(code)
    return render(rupees, details) if render else "माफ़ कीजिए, यह नहीं हो पाया। फिर कोशिश कीजिए।"


# --- Milestone 2C: read-only answers, aliases and registration ---------------------------

ASK_WHICH_CUSTOMER = "कौन-सा ग्राहक? उनका नाम या मोबाइल नंबर बताइए।"
QUERY_BUSY = "यह काम पूरा होने के बाद मैं इसका जवाब दे सकता हूँ। रोकने के लिए रद्द कहिए, या ऊपर का सवाल बताइए।"
STILL_WAITING = "पिछली एंट्री अभी भी आपका इंतज़ार कर रही है।"
NO_HISTORY_SUFFIX = "अभी कोई लेनदेन नहीं।"
KIND = {"sale": "बिक्री", "repayment": "भुगतान", "reversal": "रिवर्सल"}
LABEL = {"cash": "नकद", "upi": "UPI", "credit": "उधार", "balance": "बकाया"}


def mobile_not_found(mobile: str) -> str:
    return f"मोबाइल नंबर {mobile} किसी ग्राहक का नहीं है। कृपया नंबर जाँचें या नाम बताइए।"


def balance_reply(rupees: Rupees, full: str, code: str, balance: int) -> str:
    if balance > 0:
        return f"{full} ({code}) पर {rupees(balance)} बकाया है।"
    return f"{full} ({code}) पर कोई बकाया नहीं है ({rupees(0)})।"


def history_header(rupees: Rupees, full: str, code: str, shown: int, total: int, balance: int) -> str:
    if total == 0:
        return f"{full} ({code}) का अभी कोई लेनदेन नहीं है। बकाया {rupees(balance)}।"
    more = f" ({total} में से आख़िरी {shown})" if total > shown else ""
    return f"{full} ({code}) के लेनदेन{more}। अभी बकाया {rupees(balance)}:"


def summary_reply(rupees: Rupees, day: str, s: dict) -> str:
    lines = [
        f"आज ({day}):",
        f"बिक्री {rupees(s['sales_paise'])} ({s['sale_count']} बिक्री): नकद {rupees(s['cash_sales_paise'])}, "
        f"UPI {rupees(s['upi_sales_paise'])}, उधार {rupees(s['credit_given_paise'])}",
        f"मिले भुगतान {rupees(s['repayments_paise'])} ({s['repayment_count']}): "
        f"नकद {rupees(s['cash_repayments_paise'])}, UPI {rupees(s['upi_repayments_paise'])}",
        f"नकद वसूली {rupees(s['cash_collected_paise'])}, UPI वसूली {rupees(s['upi_collected_paise'])}, "
        f"कुल वसूली {rupees(s['total_collected_paise'])}",
        f"कुल बकाया {rupees(s['current_outstanding_paise'])} ({s['customers_with_outstanding']} ग्राहक)",
    ]
    if s["reversal_count"]:
        lines.append(f"आज के {s['reversal_count']} रिवर्सल पहले ही घटा दिए गए हैं।")
    return "\n".join(lines)


# Aliases
ALIAS_WHO = 'आप किस ग्राहक की बात कर रहे हैं? पूरा नाम बताइए, जैसे "रवि तेजा को रवि भी कहते हैं"।'
NO_SPELLING_TO_REMEMBER = "अभी याद रखने के लिए कोई नई स्पेलिंग नहीं है।"
ALIAS_NOT_SAVED = "ठीक है, मैं यह स्पेलिंग याद नहीं रखूँगा। कुछ भी सेव नहीं हुआ।"
ALIAS_REASK = 'यह स्पेलिंग याद रखने के लिए "हाँ" कहिए, छोड़ने के लिए "नहीं"। पक्का करने तक कुछ भी सेव नहीं होगा।'
ALIAS_INVALID = "यह स्पेलिंग नाम के रूप में सेव नहीं हो सकती। कृपया फिर से बताइए।"


def ask_remember_alias(spellings: str, full: str, code: str) -> str:
    return f'क्या मैं "{spellings}" को {full} ({code}) का नाम याद रखूँ? "हाँ" कहने तक कुछ भी सेव नहीं होगा।'


def alias_shared(spelling: str, others: str) -> str:
    return f'ध्यान दें: "{spelling}" {others} का भी नाम है, इसलिए "{spelling}" कहने पर मैं फिर भी पूछूँगा कि कौन-सा ग्राहक।'


def alias_exists(spelling: str, full: str) -> str:
    return f'"{spelling}" पहले से {full} के लिए सेव है। कुछ बदलने की ज़रूरत नहीं।'


def alias_saved(spellings: str, full: str) -> str:
    return f'सेव हो गया। अब "{spellings}" से {full} मिलेंगे।'


def remember_hint(spelling: str) -> str:
    return f'अगर आप इस ग्राहक को "{spelling}" कहते हैं, तो "यह स्पेलिंग याद रखो" कहिए।'


# Registration
REG_ASK_NAME = "नए ग्राहक का पूरा नाम (नाम और उपनाम) क्या है?"
REG_ASK_MOBILE = 'उनका मोबाइल नंबर क्या है? रोकने के लिए "रद्द" कहिए।'
REG_REASK = (
    'इस ग्राहक को रजिस्टर करने के लिए "हाँ" कहिए, रद्द करने के लिए "नहीं"। सुधारने के लिए मोबाइल नंबर, '
    '"उपनाम रेड्डी", या पूरा नाम फिर से बताइए।'
)
REG_CANCELLED = "रद्द कर दिया। कोई ग्राहक रजिस्टर नहीं हुआ।"


def reg_ask_surname(first: str) -> str:
    return f"{first} का उपनाम क्या है?"


def reg_exists(full: str, existing: str) -> str:
    return (
        f"{full} पहले से रजिस्टर हैं: {existing}। अगर यह कोई और व्यक्ति है, तो फ़र्क करने के लिए उनका "
        'मोबाइल नंबर बताइए। नहीं तो "रद्द" कहिए।'
    )


def reg_mobile_taken(code: str, full: str) -> str:
    return f"यह मोबाइल नंबर पहले से {full} ({code}) का है। कृपया दूसरा नंबर बताइए।"


def reg_confirm(first: str, last: str, mobile: str | None, native: str | None) -> str:
    lines = ["कृपया नया ग्राहक जाँचें:", f"नाम: {first} {last}"]
    if native:
        lines.append(f'("{native}" की अंग्रेज़ी स्पेलिंग। मूल नाम दूसरे नाम के रूप में सेव होगा।)')
    lines.append(f"मोबाइल: {mobile or 'नहीं दिया'}")
    lines.append('रजिस्टर करने के लिए "हाँ" कहिए, रद्द करने के लिए "नहीं"। पक्का करने तक कुछ भी सेव नहीं होगा।')
    return "\n".join(lines)


def reg_saved(full: str, code: str) -> str:
    return f"{full} को {code} के रूप में रजिस्टर कर दिया।"


def using_new_customer(full: str) -> str:
    return f"{full} के साथ आगे बढ़ते हैं।"


# --- Milestone 2U: UPI (declared by the shopkeeper, never verified) -----------------------

UPI_NOTE = "UPI आपके बताए अनुसार दर्ज होगा। इसे किसी बैंक या UPI ऐप से जाँचा नहीं गया है।"
CORRECTED = "बदल दिया। पिछला प्रीव्यू सेव नहीं हुआ।"
CORRECTION_HINT = 'रकम के साथ तरीका बताइए, जैसे "UPI 400" या "नकद 300", या रद्द करने के लिए "नहीं" कहिए।'


def ask_remainder(rupees: Rupees, amount: int) -> str:
    return f'{rupees(amount)} अभी नहीं मिले। क्या यह उधार है, या नकद या UPI से मिले? "उधार", "नकद" या "UPI" कहिए।'


def ask_method(rupees: Rupees, amount: int) -> str:
    return f'{rupees(amount)} नकद मिले या UPI से? "नकद" या "UPI" कहिए।'
