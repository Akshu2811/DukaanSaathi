"""Language-specific word lists for English, Hindi and Telugu.

Each language has its own phrases, verbs, name markers, and yes/no words, in native script
and in common romanized spellings. The parser merges them, so code-mixed messages
("Ramesh ko 500 ka saman diya, 200 cash") work, while each list follows that language's
grammar:
- Hindi marks the customer with postpositions after the name (रमेश को / ने / जी), and
  "500 का सामान दिया" (gave goods worth 500) is a sale phrase, not a cash payment.
- Telugu attaches suffixes to the name (రమేష్‌కి, సురేష్ గారు). First-person verbs
  (ఇచ్చాను "I gave") describe the shop giving goods; third-person verbs (ఇచ్చాడు
  "he gave", కట్టాడు "he paid") describe the customer paying.
Longest phrases match first, so a phrase like "का सामान दिया" consumes its "दिया" before
"दिया" alone (a payment word) can match.
"""

from dataclasses import dataclass, field

Phrases = list[tuple[str, ...]]


def _p(*phrases: str) -> Phrases:
    return [tuple(p.split()) for p in phrases]


@dataclass(frozen=True)
class Lexicon:
    code: str
    roles: dict[str, Phrases]  # total / cash / credit / upi cue phrases
    modes: dict[str, Phrases]  # fully_paid / all_credit sale-wide phrases
    walk_in: Phrases
    sale_words: frozenset[str]
    repayment_words: frozenset[str]
    pay_words: frozenset[str]  # "paid / gave": a repayment when there is no sale wording
    query_words: frozenset[str]
    greeting_words: frozenset[str]
    name_markers: frozenset[str]  # words right after a name (Hindi को/ने, Telugu గారు, English verbs)
    name_suffixes: tuple[str, ...]  # suffixes attached to a name (Telugu కి)
    yes: frozenset[str]
    no: frozenset[str]
    cancel: frozenset[str]
    filler: frozenset[str]
    zero_words: frozenset[str]  # "nothing was paid"
    all_words: frozenset[str]  # "paid everything"
    stop: frozenset[str] = field(default_factory=frozenset)
    # Romanized words that point to this language when a message is in Latin script.
    hints: frozenset[str] = field(default_factory=frozenset)


EN = Lexicon(
    code="en",
    roles={
        "total": _p("total", "worth", "for", "of", "bill", "amount", "price", "cost", "costing",
                    "goods", "items", "saman", "saaman", "sale", "sold", "bought", "purchased",
                    "took"),
        "cash": _p("cash", "paid", "pay", "pays", "gave", "given", "received", "paying", "repaid",
                   "returned", "paid back", "gave back"),
        "credit": _p("on credit", "credit", "udhaar", "udhar", "udaar", "due", "balance", "baaki",
                     "baki", "pending", "later", "remaining", "rest", "owes", "owe"),
        "upi": _p("upi", "phonepe", "phone pe", "phonepay", "phone pay", "gpay", "g pay",
                  "google pay", "googlepay", "paytm", "bhim", "online", "qr"),
    },
    modes={
        "fully_paid": _p("fully paid", "paid in full", "paid full", "full payment", "full paid",
                         "paid fully", "cash sale", "all cash", "fully cash", "full cash",
                         "paid everything"),
        "all_credit": _p("fully on credit", "all on credit", "on credit", "all credit",
                         "full credit", "fully credit", "on udhaar", "nothing paid",
                         "paid nothing", "no cash", "zero cash", "not paid", "unpaid",
                         "full udhaar", "all udhaar"),
    },
    walk_in=_p("walk in", "walkin", "counter sale", "no customer", "cash sale"),
    sale_words=frozenset({"bought", "buy", "buys", "buying", "purchased", "purchase", "took", "take",
                          "takes", "taken", "sale", "sold", "sell", "goods", "items", "saman",
                          "saaman", "worth", "bill"}),
    repayment_words=frozenset({"repaid", "repay", "repays", "repayment", "returned", "settled",
                               "cleared", "payment"}),
    pay_words=frozenset({"paid", "pay", "pays", "gave", "given"}),
    query_words=frozenset({"balance", "owe", "owes", "outstanding", "history", "transactions",
                           "summary", "report", "statement", "ledger", "how", "much"}),
    greeting_words=frozenset({"hi", "hello", "hey", "help", "start", "good", "morning", "evening"}),
    name_markers=frozenset({"bought", "buys", "buy", "purchased", "took", "takes", "taken", "got",
                            "gets", "has", "have", "had", "paid", "repaid", "gave", "returned"}),
    name_suffixes=(),
    yes=frozenset({"yes", "y", "yeah", "yep", "yup", "ok", "okay", "confirm", "confirmed", "sure",
                   "correct", "right", "save", "done", "fine"}),
    no=frozenset({"no", "n", "nope", "nah", "wrong", "dont", "don't", "not"}),
    cancel=frozenset({"cancel", "stop", "abort", "nevermind", "forget"}),
    filler=frozenset({"please", "it", "this", "that", "the", "sale", "go", "ahead", "do", "now",
                      "thanks", "thank", "you", "mind", "never", "is", "its", "it's", "all",
                      "good", "looks", "a", "entry", "about", "just", "payment"}),
    zero_words=frozenset({"nothing", "none", "zero", "no", "nil"}),
    all_words=frozenset({"all", "full", "fully", "everything", "complete", "whole"}),
    stop=frozenset({"a", "an", "the", "to", "for", "of", "from", "by", "with", "and", "or", "but",
                    "then", "also", "today", "yesterday", "now", "just", "only", "is", "was", "he",
                    "she", "they", "it", "i", "we", "my", "our", "his", "her", "their", "sir",
                    "madam", "please", "customer", "name", "named", "some", "more", "rs", "rupees",
                    "rupee", "inr", "fully", "full", "all", "on", "in", "nothing", "not", "zero",
                    "walk", "walkin", "counter", "worth", "total", "bill", "amount", "price", "cost",
                    "costing", "phone", "pe", "google", "kg", "kgs", "rice", "sugar", "oil", "dal",
                    "milk", "atta", "soap", "tea", "record", "add", "new", "entry", "this", "that",
                    "rest", "later", "remaining", "everything", "items", "item", "goods", "back",
                    "money", "his", "dues", "via", "using", "through"}),
    hints=frozenset({"bought", "paid", "cash", "credit", "goods", "for", "the", "sale", "sold",
                     "took", "gave", "worth", "yes", "no", "balance", "customer", "rupees",
                     "today", "his", "her", "of", "on", "with", "and", "back", "returned"}),
)

HI = Lexicon(
    code="hi",
    roles={
        "total": _p(
            "का सामान", "का माल", "की चीज़ें", "का सामान दिया", "का सामान लिया", "का माल दिया",
            "का माल लिया", "सामान दिया", "सामान लिया", "माल दिया", "माल लिया", "सामान", "माल",
            "कुल", "बिल", "कीमत", "खरीदा", "ख़रीदा", "खरीदी", "लिया", "ली", "ले गया", "ले गई",
            "बिक्री", "बेचा",
            "ka saman", "ka saaman", "ka maal", "ka mal", "ka saman diya", "ka saaman diya",
            "ka saman liya", "ka maal diya", "ka maal liya", "saman diya", "saman liya",
            "maal diya", "maal liya", "maal", "kul", "kharida", "kharidi", "liya", "le gaya",
            "bikri", "becha",
        ),
        "cash": _p(
            "नकद", "नगद", "नक़द", "कैश", "दिए", "दिये", "दिया", "दे दिए", "दे दिया", "भरे",
            "पैसे दिए", "चुकाए", "चुकाया", "चुकाये", "लौटाए", "लौटाया", "वापस किए", "वापस दिए",
            "जमा किए", "nakad", "nagad", "naqad", "diye", "diya", "de diye", "de diya", "bhare",
            "paise diye", "chukaye", "chukaya", "lautaye", "lautaya", "wapas kiye", "wapas diye",
            "jama kiye",
        ),
        "credit": _p(
            "उधार", "उधारी", "बाकी", "बाक़ी", "बकाया", "खाते में", "बाद में", "उधार में",
            "उधार पर", "udhaari", "bakaya", "khate mein", "khate me", "khaate mein", "baad mein",
            "baad me",
        ),
        "upi": _p("यूपीआई", "फोनपे", "फ़ोनपे", "फोन पे", "गूगल पे", "पेटीएम", "जीपे", "ऑनलाइन"),
    },
    modes={
        "fully_paid": _p(
            "पूरे पैसे दिए", "पूरा पैसा दिया", "पूरा नकद", "पूरा भुगतान", "सब नकद", "नकद बिक्री",
            "पूरे पैसे", "poore paise diye", "pure paise diye", "pura paisa diya", "pura nakad",
            "poora nakad", "sab nakad", "nakad bikri", "poore paise", "pure paise",
        ),
        "all_credit": _p(
            "पूरा उधार", "सब उधार", "उधार पर", "उधार में", "पूरे उधार", "कुछ नहीं दिया",
            "पैसे नहीं दिए", "pura udhaar", "poora udhaar", "sab udhaar", "udhaar pe",
            "udhaar par", "udhaar mein", "udhar pe", "kuch nahi diya", "paise nahi diye",
        ),
    },
    walk_in=_p("बिना ग्राहक", "नकद बिक्री", "काउंटर", "कोई ग्राहक नहीं", "bina grahak", "nakad bikri"),
    sale_words=frozenset({"खरीदा", "ख़रीदा", "खरीदी", "लिया", "ली", "सामान", "माल", "बिक्री", "बेचा",
                          "kharida", "kharidi", "liya", "maal", "bikri", "becha"}),
    repayment_words=frozenset({"चुकाया", "चुकाए", "चुकाये", "चुका", "लौटाए", "लौटाया", "लौटाये",
                               "वापस", "जमा", "भुगतान", "chukaya", "chukaye", "chuka", "lautaye",
                               "lautaya", "wapas", "vapas", "jama", "bhugtan"}),
    pay_words=frozenset({"दिए", "दिये", "दिया", "भरे", "diye", "diya", "bhare"}),
    query_words=frozenset({"हिसाब", "कितना", "कितने", "इतिहास", "सारांश", "hisaab", "hisab",
                           "kitna", "kitne"}),
    greeting_words=frozenset({"नमस्ते", "नमस्कार", "हेलो", "namaste", "namaskar"}),
    name_markers=frozenset({"को", "ने", "से", "का", "की", "के", "जी", "भाई", "साहब", "ko", "ne",
                            "se", "ka", "ki", "ke", "ji", "bhai", "sahab", "खरीदा", "लिया", "kharida",
                            "liya"}),
    name_suffixes=(),
    yes=frozenset({"हाँ", "हां", "हा", "जी", "हाँजी", "हांजी", "ठीक", "सही", "बिल्कुल", "हो", "haan",
                   "han", "haa", "ha", "ji", "theek", "thik", "sahi", "bilkul", "hanji"}),
    no=frozenset({"नहीं", "नही", "ना", "मत", "nahi", "nahin", "na", "mat"}),
    cancel=frozenset({"रद्द", "कैंसल", "छोड़ो", "रहने", "radd", "chhodo", "chodo", "rehne"}),
    filler=frozenset({"है", "हैं", "करो", "कर", "दो", "दें", "कीजिए", "दीजिए", "भाई", "सेव", "ये", "यह",
                      "इसे", "karo", "kar", "de", "kijiye", "dijiye", "hai", "ye", "yeh", "ise"}),
    zero_words=frozenset({"कुछ", "नहीं", "शून्य", "ज़ीरो", "जीरो", "kuch", "nahi", "shunya"}),
    all_words=frozenset({"पूरा", "पूरे", "सब", "सारा", "सारे", "pura", "poora", "pure", "poore",
                         "sab", "saara", "sare"}),
    stop=frozenset({"और", "aur", "मैंने", "maine", "उसने", "usne", "आज", "aaj", "कल", "kal", "पैसे",
                    "paise", "रुपये", "रुपए", "rupaye", "rupay", "ने", "को", "से", "का", "की", "के",
                    "में", "mein", "me", "पर", "par", "pe", "दो", "ग्राहक", "grahak", "किलो", "चावल",
                    "चीनी", "तेल", "दाल", "दूध", "आटा", "chawal", "cheeni", "tel", "doodh", "aata",
                    "बाकी", "कुछ", "नहीं", "पूरा", "पूरे", "सब", "नकद", "उधार", "वापस", "wapas", "जमा",
                    "jama", "चुकाया", "dena", "देना", "दिया", "दिए", "लिया", "हैं", "है", "था", "थे"}),
    hints=frozenset({"ko", "ne", "ka", "ki", "ke", "hai", "diya", "diye", "liya", "saman", "saaman",
                     "maal", "udhaar", "udhar", "baaki", "nakad", "rupaye", "haan", "nahi", "aur",
                     "kitna", "chukaya", "wapas", "se", "ji", "mein", "par", "pe", "sab", "pura",
                     "poore", "paise", "sau", "hazaar", "kharida", "bhai", "dedh", "dhai", "lautaye"}),
)

TE = Lexicon(
    code="te",
    roles={
        "total": _p(
            "సరుకులు ఇచ్చాను", "సరుకు ఇచ్చాను", "సామాను ఇచ్చాను", "సరుకులు", "సరుకు", "సామాను",
            "సామాన్లు", "మొత్తం", "బిల్లు", "విలువ", "ధర", "కొన్నాడు", "కొనింది", "కొన్నారు",
            "తీసుకున్నాడు", "తీసుకుంది", "తీసుకున్నారు", "తీసుకెళ్లాడు", "అమ్మాను", "అమ్మకం",
            "sarukulu ichanu", "sarukulu icchanu", "saruku ichanu", "sarukulu", "saruku",
            "saamanu", "samanu", "motham", "mottham", "konnadu", "teesukunnadu", "tisukunnadu",
            "teeskunnadu", "ammanu", "ammakam",
        ),
        "cash": _p(
            "నగదు", "క్యాష్", "ఇచ్చాడు", "ఇచ్చింది", "ఇచ్చారు", "కట్టాడు", "కట్టింది", "కట్టారు",
            "చెల్లించాడు", "చెల్లించింది", "నగదు ఇచ్చాడు", "డబ్బులు ఇచ్చాడు", "తీర్చాడు", "తీర్చింది",
            "తిరిగి ఇచ్చాడు", "జమ చేశాడు", "nagadu", "ichadu", "icchadu", "ichindi", "icharu",
            "kattadu", "kattindi", "dabbulu ichadu", "teerchadu", "tirigi ichadu",
        ),
        "credit": _p(
            "అప్పు", "బాకీ", "బాకి", "ఉద్దెర", "మిగతా", "మిగిలింది", "మిగతాది", "తర్వాత", "అప్పుగా",
            "ఖాతాలో", "appu", "migata", "migatha", "taruvata", "tarvatha", "appuga", "khatalo",
        ),
        "upi": _p("యూపీఐ", "ఫోన్ పే", "ఫోన్పే", "గూగుల్ పే", "పేటీఎం", "జీపే", "ఆన్లైన్", "ఆన్ లైన్"),
    },
    modes={
        "fully_paid": _p(
            "మొత్తం ఇచ్చాడు", "పూర్తిగా ఇచ్చాడు", "పూర్తి డబ్బులు ఇచ్చాడు", "మొత్తం నగదు",
            "అంతా నగదు", "పూర్తిగా నగదు", "నగదు అమ్మకం", "పూర్తిగా కట్టాడు", "మొత్తం కట్టాడు",
            "full ga ichadu", "motham ichadu", "purtiga ichadu", "antha nagadu", "motham nagadu",
        ),
        "all_credit": _p(
            "మొత్తం అప్పు", "పూర్తిగా అప్పు", "అంతా అప్పు", "అప్పుగా", "అప్పు మీద", "ఏమీ ఇవ్వలేదు",
            "డబ్బులు ఇవ్వలేదు", "motham appu", "antha appu", "purtiga appu", "appuga",
            "emi ivvaledu", "dabbulu ivvaledu",
        ),
    },
    walk_in=_p("నగదు అమ్మకం", "కౌంటర్", "కస్టమర్ లేరు", "ఎవరూ లేరు", "nagadu ammakam"),
    sale_words=frozenset({"సరుకులు", "సరుకు", "సామాను", "కొన్నాడు", "కొనింది", "తీసుకున్నాడు",
                          "తీసుకుంది", "అమ్మకం", "అమ్మాను", "sarukulu", "saruku", "konnadu",
                          "teesukunnadu", "ammakam"}),
    repayment_words=frozenset({"తీర్చాడు", "తీర్చింది", "తిరిగి", "జమ", "teerchadu", "tirigi"}),
    pay_words=frozenset({"ఇచ్చాడు", "ఇచ్చింది", "ఇచ్చారు", "కట్టాడు", "కట్టింది", "కట్టారు",
                         "చెల్లించాడు", "చెల్లించింది", "ichadu", "icchadu", "ichindi", "kattadu",
                         "kattindi", "chellinchadu"}),
    query_words=frozenset({"ఎంత", "చరిత్ర", "లెక్క", "సారాంశం", "enta", "lekka"}),
    greeting_words=frozenset({"నమస్తే", "నమస్కారం", "హలో"}),
    name_markers=frozenset({"కి", "కు", "కీ", "గారు", "గారికి", "గారి", "ని", "తో", "అన్న", "అక్క",
                            "garu", "gariki", "anna", "akka", "ku", "కొన్నాడు", "తీసుకున్నాడు",
                            "konnadu", "teesukunnadu"}),
    name_suffixes=("గారికి", "గారు", "కి", "కు", "కీ"),
    yes=frozenset({"అవును", "అవునండి", "సరే", "సరేనండి", "ఓకే", "అలాగే", "ఔను", "హా", "avunu",
                   "sare", "alage", "avnu"}),
    no=frozenset({"కాదు", "వద్దు", "లేదు", "కాదండి", "వద్దండి", "kaadu", "vaddu", "ledu"}),
    cancel=frozenset({"రద్దు", "క్యాన్సిల్", "ఆపు", "ఆపేయ్", "raddu", "aapu"}),
    filler=frozenset({"చెయ్యి", "చేయండి", "చేయి", "చెయ్", "అండి", "సేవ్", "ఇది", "దీన్ని", "చేసెయ్",
                      "cheyyi", "cheyandi", "andi", "idi"}),
    zero_words=frozenset({"ఏమీ", "లేదు", "సున్నా", "ఇవ్వలేదు", "emi", "ledu", "sunna"}),
    all_words=frozenset({"మొత్తం", "పూర్తి", "పూర్తిగా", "అంతా", "motham", "purti", "purtiga",
                         "antha"}),
    stop=frozenset({"నేను", "అతను", "ఆమె", "ఈరోజు", "నిన్న", "డబ్బులు", "రూపాయలు", "రూపాయల",
                    "రూపాయి", "కి", "కు", "గారు", "గారికి", "మీద", "లో", "కస్టమర్", "బియ్యం", "చక్కెర",
                    "నూనె", "పప్పు", "పాలు", "కిలో", "కేజీ", "ఇచ్చాను", "ichanu", "nenu", "eeroju",
                    "dabbulu", "rupayalu", "mida", "lo", "ga"}),
    hints=frozenset({"ki", "ku", "garu", "ichadu", "icchadu", "kattadu", "appu", "sarukulu", "saruku",
                     "nagadu", "rupayalu", "avunu", "sare", "vaddu", "kaadu", "ledu", "motham",
                     "antha", "enta", "teesukunnadu", "konnadu", "migata", "andi", "ichanu",
                     "vandalu", "vanda", "veyyi", "dabbulu", "tirigi", "teerchadu", "appuga"}),
)

LEXICONS = {"en": EN, "hi": HI, "te": TE}


def _merge_phrases(attr: str, key: str) -> Phrases:
    out: Phrases = []
    for lex in LEXICONS.values():
        out.extend(getattr(lex, attr).get(key, []))
    return out


def _union(attr: str) -> frozenset[str]:
    out: set[str] = set()
    for lex in LEXICONS.values():
        out |= getattr(lex, attr)
    return frozenset(out)


ROLE_CUES: dict[str, Phrases] = {k: _merge_phrases("roles", k) for k in ("total", "cash", "credit", "upi")}
MODE_CUES: dict[str, Phrases] = {k: _merge_phrases("modes", k) for k in ("fully_paid", "all_credit")}
WALK_IN: Phrases = [p for lex in LEXICONS.values() for p in lex.walk_in]
SALE_WORDS = _union("sale_words")
REPAYMENT_WORDS = _union("repayment_words")
PAY_WORDS = _union("pay_words")
QUERY_WORDS = _union("query_words")
GREETING_WORDS = _union("greeting_words")
NAME_MARKERS = _union("name_markers")
NAME_SUFFIXES = tuple(sorted({s for lex in LEXICONS.values() for s in lex.name_suffixes}, key=len, reverse=True))
YES = _union("yes")
NO = _union("no")
CANCEL = _union("cancel")
FILLER = _union("filler")
ZERO_WORDS = _union("zero_words")
ALL_WORDS = _union("all_words")
STOP = _union("stop")
