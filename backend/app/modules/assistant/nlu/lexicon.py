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
    # total / cash / upi / credit / paid cue phrases. "cash" and "upi" name HOW money was paid;
    # "paid" says only THAT it was paid ("paid", "दिए", "ఇచ్చాడు"), so its method is asked (2U).
    roles: dict[str, Phrases]
    # fully_paid (method not said) / fully_cash / fully_upi / all_credit sale-wide phrases
    modes: dict[str, Phrases]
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
    # --- milestone 2C: read-only questions and customer records ---
    question_words: frozenset[str] = field(default_factory=frozenset)  # how much / kitna / entha / show
    balance_words: frozenset[str] = field(default_factory=frozenset)  # owe / baaki / బాకీ
    history_words: frozenset[str] = field(default_factory=frozenset)  # history / लेनदेन / చరిత్ర
    summary_words: frozenset[str] = field(default_factory=frozenset)  # summary / report
    today_words: frozenset[str] = field(default_factory=frozenset)
    sales_topic_words: frozenset[str] = field(default_factory=frozenset)  # sales / collection
    took_words: frozenset[str] = field(default_factory=frozenset)  # "how much udhaar did he take"
    register_words: frozenset[str] = field(default_factory=frozenset)  # add / register / जोड़ो
    new_words: frozenset[str] = field(default_factory=frozenset)  # new / नया / కొత్త
    customer_words: frozenset[str] = field(default_factory=frozenset)
    surname_words: frozenset[str] = field(default_factory=frozenset)  # a registration correction
    # "we call him X" (phrase, then the alias) / "X bhi kehte hain", "X ani pilustam" (alias, then phrase)
    alias_before: Phrases = field(default_factory=list)
    alias_after: Phrases = field(default_factory=list)
    remember_words: frozenset[str] = field(default_factory=frozenset)
    spelling_words: frozenset[str] = field(default_factory=frozenset)
    honorifics: frozenset[str] = field(default_factory=frozenset)  # stripped from a spoken alias
    query_filler: frozenset[str] = field(default_factory=frozenset)  # never names in these requests
    # --- Round 3 Module 1: stock questions ("How many Maggi packets are left?") ---
    stock_words: frozenset[str] = field(default_factory=frozenset)  # stock / left / बचे / మిగిలాయి
    low_words: frozenset[str] = field(default_factory=frozenset)  # low / कम / తక్కువ
    product_words: frozenset[str] = field(default_factory=frozenset)  # products / सामान / సరుకులు
    stock_filler: frozenset[str] = field(default_factory=frozenset)  # never a product name here
    # --- Round 3 Module 2: purchases and expenses (L2) ---
    # A purchase needs explicit buying language from the shop's side. Round 2 sale words such as
    # "bought", "purchased" and "खरीदा" describe a CUSTOMER buying ("Ramesh bought goods"), so on
    # their own they stay sale words. A purchase is: a first-person word near a buy verb ("I
    # bought", "मैंने … खरीदे"), a word that is purchase-only ("restocked", "मंगाया", "కొన్నాను"), or
    # a supplier word together with a buy verb.
    first_person: frozenset[str] = field(default_factory=frozenset)
    buy_verbs: frozenset[str] = field(default_factory=frozenset)
    purchase_words: frozenset[str] = field(default_factory=frozenset)
    supplier_words: frozenset[str] = field(default_factory=frozenset)
    # The supplier's name: after "from" (English), or before "से" / "నుండి" (Hindi, Telugu).
    supplier_before: frozenset[str] = field(default_factory=frozenset)
    supplier_after: frozenset[str] = field(default_factory=frozenset)
    # Expenses are Module 3: these words get a "not supported yet" reply, never a sale.
    expense_words: frozenset[str] = field(default_factory=frozenset)
    # Words that clearly describe selling to a customer. With purchase or expense words in the
    # same message, the message is ambiguous and the assistant asks.
    strong_sale_words: frozenset[str] = field(default_factory=frozenset)
    # Day 2 (D-03): verbs where the speaker says they paid ("ఇచ్చాను", I gave). Hindi and English
    # carry the person in a separate word (FIRST_PERSON), so their lists stay empty.
    shop_pay_words: frozenset[str] = field(default_factory=frozenset)
    # Day 2 (D-03): "spent", only counted with a first-person word ("I spent 200 on transport").
    spend_verbs: frozenset[str] = field(default_factory=frozenset)
    # Day 2 (D-03): answers to "a sale, a repayment, or an expense?" ("customer" alone is unclear).
    expense_answer_words: frozenset[str] = field(default_factory=frozenset)
    customer_answer_words: frozenset[str] = field(default_factory=frozenset)
    # Answers to "a sale, a repayment, or an expense?" (clarification wording correction). A word
    # for "customer" alone fits both a sale and a repayment, so it is asked again, never guessed.
    sale_answer_words: frozenset[str] = field(default_factory=frozenset)
    repayment_answer_words: frozenset[str] = field(default_factory=frozenset)
    # Romanized words that point to this language when a message is in Latin script.
    hints: frozenset[str] = field(default_factory=frozenset)
    # Romanized words used only in this language (mostly question words, which come in short
    # messages such as "Ravi transactions chupinchu"). Each counts twice.
    strong_hints: frozenset[str] = field(default_factory=frozenset)


EN = Lexicon(
    code="en",
    roles={
        "total": _p("total", "worth", "for", "of", "bill", "amount", "price", "cost", "costing",
                    "goods", "items", "saman", "saaman", "sale", "sold", "bought", "purchased",
                    "took"),
        "cash": _p("cash", "in cash", "by cash"),
        "paid": _p("paid", "pay", "pays", "gave", "given", "received", "paying", "repaid",
                   "returned", "paid back", "gave back"),
        "credit": _p("on credit", "credit", "udhaar", "udhar", "udaar", "due", "balance", "baaki",
                     "baki", "pending", "later", "remaining", "rest", "owes", "owe"),
        "upi": _p("upi", "phonepe", "phone pe", "phonepay", "phone pay", "gpay", "g pay",
                  "google pay", "googlepay", "paytm", "bhim", "online", "qr", "by upi",
                  "through upi", "via upi", "on upi", "upi payment"),
    },
    modes={
        "fully_paid": _p("fully paid", "paid in full", "paid full", "full payment", "full paid",
                         "paid fully", "paid everything"),
        "fully_cash": _p("cash sale", "all cash", "fully cash", "full cash", "fully in cash",
                         "paid in cash", "full in cash"),
        "fully_upi": _p("upi sale", "all upi", "full upi", "fully upi", "fully by upi",
                        "paid by upi", "all by upi", "full by upi"),
        "all_credit": _p("fully on credit", "all on credit", "on credit", "all credit",
                         "full credit", "fully credit", "on udhaar", "nothing paid",
                         "paid nothing", "no cash", "zero cash", "not paid", "unpaid",
                         "full udhaar", "all udhaar"),
    },
    walk_in=_p("walk in", "walkin", "counter sale", "no customer", "cash sale", "upi sale"),
    sale_words=frozenset({"bought", "buy", "buys", "buying", "purchased", "purchase", "took", "take",
                          "takes", "taken", "sale", "sold", "sell", "goods", "items", "saman",
                          "saaman", "worth", "bill"}),
    repayment_words=frozenset({"repaid", "repay", "repays", "repayment", "returned", "settled",
                               "cleared", "payment", "towards", "dues"}),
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
    # "give" as in "Give me today's summary" (it was read as a customer named Give).
    # "which" as in "Which products are running low?" (it was read as a customer named Which).
    question_words=frozenset({"how", "much", "what", "whats", "what's", "show", "tell", "check",
                              "list", "see", "view", "give", "which"}),
    stock_words=frozenset({"stock", "stocks", "left", "inventory", "available"}),
    first_person=frozenset({"i", "i've", "ive", "we", "we've", "weve"}),
    buy_verbs=frozenset({"bought", "buy", "purchased", "purchase", "ordered", "got"}),
    purchase_words=frozenset({"restock", "restocked", "restocking", "replenished"}),
    supplier_words=frozenset({"supplier", "suppliers", "wholesaler", "wholesale", "distributor",
                              "stockist", "vendor", "dealer", "agency", "mandi"}),
    supplier_after=frozenset({"from"}),
    expense_words=frozenset({"expense", "expenses", "rent", "salary", "salaries", "wages",
                             "electricity", "kharcha", "kharch"}),
    spend_verbs=frozenset({"spent", "spend"}),
    expense_answer_words=frozenset({"expense", "expenses", "kharcha"}),
    customer_answer_words=frozenset({"customer", "customers"}),
    sale_answer_words=frozenset({"sale", "sales", "sold"}),
    repayment_answer_words=frozenset({"repayment", "repaid", "payment", "udhaar", "dues"}),
    strong_sale_words=frozenset({"sold", "sell", "sells", "selling", "sale", "took", "takes",
                                 "taken", "customer"}),
    low_words=frozenset({"low", "finishing", "reorder", "shortage"}),
    product_words=frozenset({"product", "products", "item", "items", "goods", "things", "stuff"}),
    stock_filler=frozenset({"running", "still", "any", "there", "our", "out", "many", "much",
                            "quantity", "level", "levels", "remaining", "we", "got"}),
    balance_words=frozenset({"balance", "owe", "owes", "owed", "owing", "outstanding", "dues",
                             "due", "udhaar", "udhar", "baaki", "baki", "pending"}),
    history_words=frozenset({"history", "transactions", "transaction", "statement", "ledger",
                             "entries", "khata", "account"}),
    # "daily" as in "Show me today's daily summary" (it was read as a customer named Daily).
    summary_words=frozenset({"summary", "report", "daily"}),
    today_words=frozenset({"today", "today's", "todays"}),
    sales_topic_words=frozenset({"sell", "sold", "sale", "sales", "selling", "collection",
                                 "collections", "collected", "collect", "earn", "earned", "earns",
                                 "earnings"}),
    took_words=frozenset({"took", "take", "taken", "borrowed"}),
    register_words=frozenset({"add", "register", "create"}),
    new_words=frozenset({"new"}),
    customer_words=frozenset({"customer", "customers"}),
    surname_words=frozenset({"surname", "lastname", "last"}),
    alias_before=_p("we call him", "we call her", "we call them", "call him", "call her",
                    "call them", "calls him", "calls her", "is called", "also called",
                    "known as", "also known as", "goes by", "nickname is", "we call"),
    remember_words=frozenset({"remember", "memorize", "memorise"}),
    spelling_words=frozenset({"spelling", "spell", "name", "spellings"}),
    honorifics=frozenset({"sir", "madam", "uncle", "aunty", "auntie", "bro", "brother", "mr",
                          "mrs", "ms", "anna", "akka", "garu", "gaaru", "bhai", "bhaiya",
                          "bhaiyya", "ji", "sahab", "saab", "didi", "dada"}),
    query_filler=frozenset({"does", "did", "do", "me", "us", "i", "is", "are", "the", "of", "for",
                            "all", "my", "today", "today's", "till", "so", "far", "has", "have",
                            "given", "much", "many", "total", "in", "on", "please", "him", "her",
                            "them", "named", "called", "a", "with", "number", "mobile", "phone",
                            "this", "that", "as", "save", "we", "he", "she", "also", "you", "can",
                            "could", "should", "will"}),
    stop=frozenset({"a", "an", "the", "to", "for", "of", "from", "by", "with", "and", "or", "but",
                    "then", "also", "today", "yesterday", "now", "just", "only", "is", "was", "he",
                    "she", "they", "it", "i", "we", "my", "our", "his", "her", "their", "sir",
                    "madam", "please", "customer", "name", "named", "some", "more", "rs", "rupees",
                    "rupee", "inr", "fully", "full", "all", "on", "in", "nothing", "not", "zero",
                    "walk", "walkin", "counter", "worth", "total", "bill", "amount", "price", "cost",
                    "costing", "phone", "pe", "google", "kg", "kgs", "rice", "sugar", "oil", "dal",
                    "milk", "atta", "soap", "tea", "record", "add", "new", "entry", "this", "that",
                    "rest", "later", "remaining", "everything", "items", "item", "goods", "back",
                    "money", "his", "dues", "via", "using", "through",
                    # corrections to a waiting preview (2U): "actually 300", "sorry, UPI 500"
                    "actually", "sorry", "wait", "correction", "instead", "change", "make", "oops"}),
    hints=frozenset({"bought", "paid", "cash", "credit", "goods", "for", "the", "sale", "sold",
                     "took", "gave", "worth", "yes", "no", "balance", "customer", "rupees",
                     "today", "his", "her", "of", "on", "with", "and", "back", "returned",
                     # 2C: questions and customer records
                     "how", "much", "does", "did", "owe", "owes", "what", "show", "history",
                     "transactions", "summary", "sell", "new", "add", "named", "call", "remember",
                     "spelling", "is", "me"}),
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
        "cash": _p("नकद", "नगद", "नक़द", "कैश", "nakad", "nagad", "naqad"),
        "paid": _p(
            "दिए", "दिये", "दिया", "दे दिए", "दे दिया", "भरे",
            "पैसे दिए", "चुकाए", "चुकाया", "चुकाये", "लौटाए", "लौटाया", "वापस किए", "वापस दिए",
            "जमा किए", "diye", "diya", "de diye", "de diya", "bhare",
            "paise diye", "chukaye", "chukaya", "lautaye", "lautaya", "wapas kiye", "wapas diye",
            "jama kiye",
        ),
        "credit": _p(
            "उधार", "उधारी", "बाकी", "बाक़ी", "बकाया", "खाते में", "बाद में", "उधार में",
            "उधार पर", "udhaari", "bakaya", "khate mein", "khate me", "khaate mein", "baad mein",
            "baad me",
        ),
        "upi": _p("यूपीआई", "फोनपे", "फ़ोनपे", "फोन पे", "गूगल पे", "पेटीएम", "जीपे", "ऑनलाइन",
                  "upi से", "यूपीआई से", "upi se", "online se"),
    },
    modes={
        "fully_paid": _p(
            "पूरे पैसे दिए", "पूरा पैसा दिया", "पूरा भुगतान", "पूरे पैसे", "poore paise diye",
            "pure paise diye", "pura paisa diya", "poore paise", "pure paise",
        ),
        "fully_cash": _p("पूरा नकद", "सब नकद", "नकद बिक्री", "pura nakad", "poora nakad", "sab nakad",
                         "nakad bikri"),
        "fully_upi": _p("पूरा यूपीआई", "सब यूपीआई", "पूरा upi", "सब upi", "pura upi", "poora upi",
                        "sab upi", "upi bikri"),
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
                               "lautaya", "wapas", "vapas", "jama", "bhugtan",
                               # "the old udhaar": paying off a debt, not buying (2U)
                               "पुराने", "पुराना", "पिछला", "पिछले", "purane", "purana", "pichla",
                               "pichle"}),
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
    question_words=frozenset({"कितना", "कितनी", "कितने", "क्या", "बताओ", "बताइए", "बताइये", "दिखाओ",
                              "दिखाइए", "kitna", "kitni", "kitne", "kya", "batao", "bataiye", "dikhao",
                              "dikhaiye", "कौन", "कौनसे", "कौनसा", "कौनसी", "kaun", "kaunse", "kaunsa",
                              "kaunsi"}),
    first_person=frozenset({"मैंने", "मैने", "हमने", "maine", "mainne", "humne", "hamne"}),
    buy_verbs=frozenset({"खरीदा", "ख़रीदा", "खरीदे", "ख़रीदे", "खरीदी", "ख़रीदी", "लिया", "लिए", "ली",
                         "kharida", "kharide", "kharidi", "liya", "liye"}),
    purchase_words=frozenset({"मंगाया", "मंगाए", "मंगाई", "मँगाया", "मंगवाया", "मंगवाए", "mangaya",
                              "mangaye", "mangai", "mangwaya", "mangwaye"}),
    supplier_words=frozenset({"सप्लायर", "होलसेल", "थोक", "थोकवाले", "डीलर", "मंडी", "supplier",
                              "wholesale", "wholesaler", "thok", "dealer", "mandi"}),
    supplier_before=frozenset({"से", "se"}),
    expense_words=frozenset({"खर्च", "खर्चा", "ख़र्च", "ख़र्चा", "किराया", "बिजली", "तनख्वाह",
                             "तनख़्वाह", "वेतन", "kharcha", "kharch", "kiraya", "bijli", "tankhwah",
                             "vetan", "इलेक्ट्रिसिटी"}),
    expense_answer_words=frozenset({"खर्च", "खर्चा", "ख़र्च", "ख़र्चा", "kharch", "kharcha"}),
    customer_answer_words=frozenset({"ग्राहक", "grahak"}),
    sale_answer_words=frozenset({"बिक्री", "bikri", "बेचा", "becha"}),
    repayment_answer_words=frozenset({"भुगतान", "bhugtan", "बकाया", "bakaya", "उधार", "udhaar"}),
    strong_sale_words=frozenset({"बेचा", "बेची", "बेचे", "बिक्री", "ग्राहक", "becha", "bechi", "beche",
                                 "bikri", "grahak"}),
    stock_words=frozenset({"स्टॉक", "बचा", "बचे", "बची", "मौजूद", "उपलब्ध", "stock", "bacha", "bache",
                           "bachi", "maujood", "uplabdh"}),
    low_words=frozenset({"कम", "ख़त्म", "खत्म", "ख़तम", "खतम", "kam", "khatam", "khatm"}),
    product_words=frozenset({"सामान", "माल", "चीज़ें", "चीजें", "आइटम", "saman", "saaman", "maal",
                             "cheezein", "cheezen", "items"}),
    stock_filler=frozenset({"रहा", "रहे", "रही", "हो", "गया", "गए", "गई", "अब", "अभी", "और", "कितना",
                            "raha", "rahe", "rahi", "ho", "gaya", "gaye", "gayi", "ab", "aur", "hone",
                            "होने", "वाला", "वाले", "wala", "wale", "सा", "से", "सी", "sa", "se", "si"}),
    balance_words=frozenset({"बकाया", "बाकी", "बाक़ी", "उधार", "उधारी", "बैलेंस", "bakaya", "baaki",
                             "baki", "udhaar", "udhar", "udhaari", "balance"}),
    history_words=frozenset({"इतिहास", "लेनदेन", "हिसाब", "खाता", "itihas", "lenden", "hisaab",
                             "hisab", "khata"}),
    summary_words=frozenset({"सारांश", "रिपोर्ट", "saransh", "report"}),
    today_words=frozenset({"आज", "aaj"}),
    sales_topic_words=frozenset({"बिक्री", "बेचा", "बिका", "कलेक्शन", "वसूली", "कमाई", "bikri", "becha",
                                 "bika", "collection", "vasooli", "kamai", "sale", "sales"}),
    took_words=frozenset({"लिया", "ली", "liya", "li"}),
    register_words=frozenset({"जोड़ो", "जोड़ें", "जोड़िए", "जोड़", "बनाओ", "बनाइए", "jodo", "jodiye",
                              "banao", "banaiye", "add"}),
    new_words=frozenset({"नया", "नए", "नई", "naya", "naye", "nayi"}),
    customer_words=frozenset({"ग्राहक", "कस्टमर", "grahak", "customer"}),
    surname_words=frozenset({"उपनाम", "सरनेम", "upnaam", "surname"}),
    alias_after=_p("भी कहते हैं", "भी कहते है", "भी बोलते हैं", "भी बोलते है", "कहते हैं", "बोलते हैं",
                   "bhi kehte hain", "bhi kehte hai", "bhi kahte hain", "bhi kahte hai",
                   "bhi bolte hain", "bhi bolte hai", "kehte hain", "kahte hain", "bolte hain"),
    strong_hints=frozenset({"kitna", "kitni", "kitne", "batao", "dikhao", "hui", "aaj", "kehte", "matlab", "bhool",
                            "kahte", "bolte", "yaad", "rakho", "naya", "jodo", "hisaab", "grahak"}),
    remember_words=frozenset({"याद", "yaad"}),
    spelling_words=frozenset({"स्पेलिंग", "नाम", "naam", "spelling"}),
    honorifics=frozenset({"भाई", "भैया", "जी", "साहब", "दीदी", "चाचा", "bhai", "bhaiya", "bhaiyya",
                          "ji", "sahab", "saab", "didi", "chacha"}),
    query_filler=frozenset({"ने", "का", "की", "के", "को", "है", "हैं", "हुई", "हुआ", "हुए", "था", "थी",
                            "पर", "में", "अभी", "तक", "कुल", "मुझे", "मेरा", "मेरी", "मैंने", "ne", "ka",
                            "ki", "ke", "ko", "hai", "hain", "hui", "hua", "hue", "tha", "thi",
                            "abhi", "tak", "kul", "mujhe", "mera", "meri", "maine", "inhe", "unhe",
                            "ise", "use", "isko", "usko", "इन्हें", "उन्हें", "इसे", "उसे", "इसको",
                            "उसको", "रखो", "rakho", "rakhna", "रखना", "karo", "करो", "नंबर", "मोबाइल",
                            "हम", "ham", "hum", "यह", "ये", "yeh", "ye", "भी", "bhi"}),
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
        "cash": _p("నగదు", "క్యాష్", "నగదు ఇచ్చాడు", "nagadu", "nagadu ichadu"),
        "paid": _p(
            "ఇచ్చాడు", "ఇచ్చింది", "ఇచ్చారు", "కట్టాడు", "కట్టింది", "కట్టారు",
            "చెల్లించాడు", "చెల్లించింది", "డబ్బులు ఇచ్చాడు", "తీర్చాడు", "తీర్చింది",
            "తిరిగి ఇచ్చాడు", "జమ చేశాడు", "ichadu", "icchadu", "ichindi", "icharu",
            "kattadu", "kattindi", "dabbulu ichadu", "teerchadu", "tirigi ichadu", "chellinchadu",
        ),
        "credit": _p(
            "అప్పు", "బాకీ", "బాకి", "ఉద్దెర", "మిగతా", "మిగిలింది", "మిగతాది", "తర్వాత", "అప్పుగా",
            "ఖాతాలో", "appu", "migata", "migatha", "taruvata", "tarvatha", "appuga", "khatalo",
        ),
        "upi": _p("యూపీఐ", "ఫోన్ పే", "ఫోన్పే", "గూగుల్ పే", "పేటీఎం", "జీపే", "ఆన్లైన్", "ఆన్ లైన్",
                  "upi ద్వారా", "యూపీఐ ద్వారా", "upi lo", "upi dwara"),
    },
    modes={
        "fully_paid": _p(
            "మొత్తం ఇచ్చాడు", "పూర్తిగా ఇచ్చాడు", "పూర్తి డబ్బులు ఇచ్చాడు", "పూర్తిగా కట్టాడు",
            "మొత్తం కట్టాడు", "full ga ichadu", "motham ichadu", "purtiga ichadu",
        ),
        "fully_cash": _p("మొత్తం నగదు", "అంతా నగదు", "పూర్తిగా నగదు", "నగదు అమ్మకం", "antha nagadu",
                         "motham nagadu"),
        "fully_upi": _p("మొత్తం upi", "అంతా upi", "పూర్తిగా upi", "మొత్తం యూపీఐ", "అంతా యూపీఐ",
                        "motham upi", "antha upi", "purtiga upi"),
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
    repayment_words=frozenset({"తీర్చాడు", "తీర్చింది", "తిరిగి", "జమ", "teerchadu", "tirigi",
                               # "the old baaki": paying off a debt, not buying (2U)
                               "పాత", "బాకీలో", "paata", "paatha"}),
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
    question_words=frozenset({"ఎంత", "ఎన్ని", "ఏమిటి", "చూపించు", "చూపించండి", "చెప్పు", "చెప్పండి",
                              "entha", "enta", "enni", "chupinchu", "chupinchandi", "cheppu",
                              "cheppandi", "ఏవి", "ఏది", "evi", "edi"}),
    first_person=frozenset({"నేను", "మేము", "మేం", "nenu", "memu"}),
    buy_verbs=frozenset({"కొన్నాను", "కొన్నాము", "కొన్నాం", "కొనుగోలు", "తెచ్చాను", "konnanu",
                         "konnamu", "techanu", "tecchanu"}),
    # Telugu verbs carry the person: "కొన్నాను" is "I bought" ("కొన్నాడు", he bought, is a sale).
    purchase_words=frozenset({"కొన్నాను", "కొన్నాము", "కొన్నాం", "తెప్పించాను", "konnanu", "konnamu",
                              "teppinchanu"}),
    supplier_words=frozenset({"సప్లయర్", "సప్లైయర్", "హోల్‌సేల్", "హోల్సేల్", "డీలర్", "మండీ",
                              "supplier", "wholesale", "dealer"}),
    supplier_before=frozenset({"నుండి", "నుంచి", "దగ్గర", "nundi", "nunchi", "daggara"}),
    expense_words=frozenset({"ఖర్చు", "ఖర్చులు", "అద్దె", "కరెంటు", "కరెంట్", "జీతం", "జీతాలు",
                             "kharchu", "adde", "jeetham", "jeetam",
                             # D-09: the English loanword, as Telugu speakers write it
                             "ఎలక్ట్రిసిటీ", "ఎలక్ట్రిసిటి", "ఎలెక్ట్రిసిటీ"}),
    shop_pay_words=frozenset({"ఇచ్చాను", "ఇచ్చాము", "ఇచ్చాం", "కట్టాను", "కట్టాము", "కట్టాం", "చెల్లించాను",
                              "ichanu", "icchanu", "kattanu", "chellinchanu"}),
    expense_answer_words=frozenset({"ఖర్చు", "ఖర్చే", "kharchu"}),
    customer_answer_words=frozenset({"కస్టమర్", "కస్టమరే", "customer"}),
    sale_answer_words=frozenset({"అమ్మకం", "అమ్మకమే", "ammakam"}),
    repayment_answer_words=frozenset({"బాకీ", "బాకీనే", "baaki", "చెల్లింపు", "chellimpu"}),
    strong_sale_words=frozenset({"అమ్మాను", "అమ్మకం", "అమ్మేశాను", "కస్టమర్", "ammanu", "ammakam"}),
    stock_words=frozenset({"స్టాక్", "మిగిలి", "మిగిలింది", "మిగిలాయి", "మిగిలున్నాయి", "stock",
                           "migili", "migilindi", "migilayi"}),
    low_words=frozenset({"తక్కువ", "తక్కువగా", "takkuvaga", "అయిపోతున్నాయి", "అయిపోయాయి", "అయిపోతుంది", "అయిపోయింది",
                         "takkuva", "aipotunnayi", "aipoyayi", "aipotundi", "aipoyindi"}),
    product_words=frozenset({"సరుకులు", "సరుకు", "వస్తువులు", "ప్రొడక్ట్స్", "sarukulu", "saruku",
                             "vastuvulu", "products", "items"}),
    stock_filler=frozenset({"ఇంకా", "ఉన్నాయి", "ఉంది", "inka", "unnayi", "undi", "ఎన్ని", "enni"}),
    balance_words=frozenset({"బాకీ", "బాకి", "అప్పు", "బ్యాలెన్స్", "బకాయి", "baaki", "baki", "appu",
                             "balance", "bakaayi"}),
    history_words=frozenset({"చరిత్ర", "లావాదేవీలు", "లెక్క", "లెక్కలు", "ఖాతా", "charitra",
                             "lavadevilu", "lekka", "lekkalu", "khata", "transactions", "history"}),
    summary_words=frozenset({"సారాంశం", "రిపోర్ట్", "saramsam", "report"}),
    today_words=frozenset({"ఈరోజు", "ఇవాళ", "ఇవ్వాళ", "ivala", "ivvala", "eeroju", "iroju", "roju",
                           "రోజు"}),
    sales_topic_words=frozenset({"అమ్మకాలు", "అమ్మకం", "అమ్మాను", "వసూలు", "కలెక్షన్", "ammakalu",
                                 "ammakam", "ammanu", "vasulu", "collection", "sales", "sale"}),
    took_words=frozenset({"తీసుకున్నాడు", "తీసుకుంది", "తీసుకున్నారు", "teesukunnadu", "tisukunnadu"}),
    register_words=frozenset({"చేర్చు", "చేర్చండి", "యాడ్", "నమోదు", "add", "cherchu", "namodu"}),
    new_words=frozenset({"కొత్త", "kotha", "kottha", "kotta"}),
    customer_words=frozenset({"కస్టమర్", "కస్టమరు", "customer"}),
    surname_words=frozenset({"ఇంటిపేరు", "ఇంటి", "intiperu", "inti", "surname"}),
    alias_after=_p("అని పిలుస్తాం", "అని పిలుస్తాము", "అని పిలుస్తారు", "అని అంటాం", "అని అంటాము",
                   "ani pilustam", "ani pilustaam", "ani pilustamu", "ani pilustaamu",
                   "ani pilustaru", "ani antam", "ani antamu"),
    strong_hints=frozenset({"entha", "enta", "undi", "chupinchu", "chupinchandi", "ivala", "ivvala", "ante", "marchipo",
                            "eeroju", "cheppu", "cheppandi", "pilustam", "pilustaamu", "gurtupettuko",
                            "kotha", "lavadevilu"}),
    remember_words=frozenset({"గుర్తుపెట్టుకో", "గుర్తుంచుకో", "గుర్తు", "gurtupettuko", "gurtunchuko",
                              "gurthu", "gurtu"}),
    spelling_words=frozenset({"పేరు", "స్పెల్లింగ్", "peru", "spelling"}),
    honorifics=frozenset({"అన్న", "అన్నా", "అక్క", "గారు", "బావ", "మామ", "anna", "akka", "garu",
                          "gaaru", "bava", "mama"}),
    query_filler=frozenset({"ఉంది", "ఉన్నాయి", "కి", "కు", "ది", "యొక్క", "మొత్తం", "నాకు", "ఇప్పటివరకు",
                            "undi", "unnayi", "ki", "ku", "di", "naaku", "naku", "motham", "lo",
                            "ni", "ఇతన్ని", "ఆమెని", "అతన్ని", "itanni", "atanni", "manam", "memu",
                            "మేము", "మనం", "నంబర్", "మొబైల్", "ga", "గా", "ఈ", "ee", "ఇది", "idi"}),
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


ROLE_CUES: dict[str, Phrases] = {
    k: _merge_phrases("roles", k) for k in ("total", "cash", "upi", "credit", "paid")
}
MODE_CUES: dict[str, Phrases] = {
    k: _merge_phrases("modes", k) for k in ("fully_paid", "fully_cash", "fully_upi", "all_credit")
}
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

# Milestone 2C
QUESTION_WORDS = _union("question_words")
BALANCE_WORDS = _union("balance_words")
HISTORY_WORDS = _union("history_words")
SUMMARY_WORDS = _union("summary_words")
TODAY_WORDS = _union("today_words")
SALES_TOPIC_WORDS = _union("sales_topic_words")
TOOK_WORDS = _union("took_words")
REGISTER_WORDS = _union("register_words")
NEW_WORDS = _union("new_words")
CUSTOMER_WORDS = _union("customer_words")
SURNAME_WORDS = _union("surname_words")
ALIAS_BEFORE: Phrases = [p for lex in LEXICONS.values() for p in lex.alias_before]
ALIAS_AFTER: Phrases = [p for lex in LEXICONS.values() for p in lex.alias_after]
REMEMBER_WORDS = _union("remember_words")
SPELLING_WORDS = _union("spelling_words")
HONORIFICS = _union("honorifics")
QUERY_FILLER = _union("query_filler")
STOCK_WORDS = _union("stock_words")
FIRST_PERSON = _union("first_person")
BUY_VERBS = _union("buy_verbs")
PURCHASE_WORDS = _union("purchase_words")
SUPPLIER_WORDS = _union("supplier_words")
SUPPLIER_BEFORE = _union("supplier_before")
SUPPLIER_AFTER = _union("supplier_after")
EXPENSE_WORDS = _union("expense_words")
STRONG_SALE_WORDS = _union("strong_sale_words")
SHOP_PAY_WORDS = _union("shop_pay_words")
SPEND_VERBS = _union("spend_verbs")
EXPENSE_ANSWER_WORDS = _union("expense_answer_words")
CUSTOMER_ANSWER_WORDS = _union("customer_answer_words")
SALE_ANSWER_WORDS = _union("sale_answer_words")
REPAYMENT_ANSWER_WORDS = _union("repayment_answer_words")
CLARIFY_ANSWER_WORDS = EXPENSE_ANSWER_WORDS | CUSTOMER_ANSWER_WORDS | SALE_ANSWER_WORDS | REPAYMENT_ANSWER_WORDS
LOW_WORDS = _union("low_words")
PRODUCT_WORDS = _union("product_words")
STOCK_FILLER = _union("stock_filler")
# Grocery words that the lists above treat as stop words (so they are never customer names).
# In a stock question they are the product: "How much rice is left?".
GROCERY_WORDS = frozenset({
    "rice", "sugar", "oil", "dal", "milk", "atta", "soap", "tea",
    "चावल", "चीनी", "तेल", "दाल", "दूध", "आटा", "chawal", "cheeni", "tel", "doodh", "aata",
    "బియ్యం", "చక్కెర", "నూనె", "పప్పు", "పాలు",
})  # fmt: skip

# Round 3 Module 2: words that make an amount a unit price ("15 each", "15 per packet",
# "15 रुपये प्रति पैकेट", "15 రూపాయల చొప్పున"). Such an amount is never taken as the sale total.
# Hindi and Telugu entries need a native speaker's review.
UNIT_PRICE_WORDS = frozenset({
    "each", "apiece", "per", "ea",
    "प्रति", "हरेक", "prati",
    "చొప్పున", "ఒక్కొక్కటి", "ఒక్కోటి", "choppuna", "okkokkati",
})  # fmt: skip


# --- Round 3 Module 3: expense categories ----------------------------------------------------
# Words that name an expense category, in every language (the scripts don't overlap). They only
# choose the category once a message is already an expense (EXPENSE_WORDS above starts it) or
# while the chat asks for the category; they never start an expense on their own, so the Round 2
# intent baseline is unchanged. Two categories in one message are asked about, never guessed.
# Day 2 (D-03, nlu/rules.py): with the shop paying or spending ("I spent 200 on transport",
# "ఆటో కి 200 ఇచ్చాను") a category word does start an expense; with an unspecified "paid / gave"
# the message is ambiguous and the chat asks. A name is set aside for a category only in an
# expense or in that ambiguous pattern; "Auto Ramesh 500" and "auto 200" keep the Round 2 name.
EXPENSE_CATEGORY_WORDS: dict[str, frozenset[str]] = {
    "rent": frozenset({"rent", "kiraya", "किराया", "adde", "అద్దె"}),
    "electricity": frozenset({"electricity", "current", "power", "bijli", "बिजली", "కరెంటు", "కరెంట్", "karentu",
                              "इलेक्ट्रिसिटी", "ఎలక్ట్రిసిటీ", "ఎలక్ట్రిసిటి", "ఎలెక్ట్రిసిటీ"}),  # D-09
    "salary": frozenset({"salary", "salaries", "wages", "wage", "tankhwah", "तनख्वाह", "तनख़्वाह", "वेतन", "vetan",
                         "jeetham", "jeetam", "జీతం", "జీతాలు"}),
    "transport": frozenset({"transport", "auto", "delivery", "petrol", "diesel", "freight", "ट्रांसपोर्ट", "भाड़ा",
                            "ఆటో", "రవాణా", "ట్రాన్స్‌పోర్ట్"}),
    "maintenance": frozenset({"repair", "repairs", "maintenance", "मरम्मत", "रिपेयर", "రిపేర్", "మరమ్మతు"}),
    "supplies": frozenset({"supplies", "packing", "bags", "stationery", "पैकिंग", "థైలీలు", "ప్యాకింగ్"}),
    "other": frozenset({"other", "others", "misc", "अन्य", "दूसरा", "ఇతర", "ఇతరాలు"}),
}  # fmt: skip
# Every category word, compared without zero-width (non-)joiners: the tokenizer splits a word at
# U+200C, so "ట్రాన్స్‌పోర్ట్" is matched in its joined form (nlu/rules.py `category_forms`).
CATEGORY_WORDS_JOINED: dict[str, frozenset[str]] = {
    c: frozenset(w.replace("\u200c", "").replace("\u200d", "") for w in said)
    for c, said in EXPENSE_CATEGORY_WORDS.items()
}
ALL_CATEGORY_WORDS = frozenset().union(*CATEGORY_WORDS_JOINED.values())


# --- Day 2, Phase 3: Business Brain questions (read-only) -------------------------------------
# Used only by nlu/brain.py, and only in messages without an amount. Hindi and Telugu entries
# need a native speaker's review.
WEEK_WORDS = frozenset({
    "week", "weekly", "week's",
    "हफ्ते", "हफ़्ते", "हफ्ता", "हफ़्ता", "सप्ताह", "hafte", "hafta", "saptah",
    "వారం", "వారంలో", "vaaram", "varam",
})  # fmt: skip
# Periods Business Brain does not answer for: the reply says "today or this week" instead.
OTHER_PERIOD_WORDS = frozenset({
    "month", "monthly", "year", "yearly", "tomorrow", "yesterday", "next", "last",
    "महीने", "महीना", "साल", "कल", "पिछले", "अगले", "mahine", "mahina", "saal", "kal", "pichhle", "agle",
    "నెల", "నెలలో", "సంవత్సరం", "రేపు", "నిన్న", "గత", "వచ్చే", "nela", "repu", "ninna",
})  # fmt: skip
PROFIT_WORDS = frozenset({
    "profit", "profits", "profitable", "loss", "margin",
    "मुनाफा", "मुनाफ़ा", "लाभ", "फायदा", "फ़ायदा", "नुकसान", "munafa", "labh", "fayda", "faayda", "nuksan",
    "లాభం", "లాభాలు", "నష్టం", "labham", "laabham", "nashtam",
})  # fmt: skip
MOST_WORDS = frozenset({
    "most", "best", "top", "highest",
    "सबसे", "sabse",
    "ఎక్కువగా", "ఎక్కువ", "ekkuvaga", "ekkuva",
})  # fmt: skip
SOLD_FORM_WORDS = frozenset({  # "sold" forms beyond sales_topic_words
    "seller", "sellers", "selling",
    "बिकी", "बिके", "बिक", "बिकता", "biki", "bike",
    "అమ్ముడైంది", "అమ్ముడైనది", "అమ్ముడైన", "అమ్ముడుపోయింది", "అమ్ముడయ్యింది", "ammudaindi",
})  # fmt: skip
# "How was business this week?", "How is my shop doing?": a how-word with a business word asks for
# the sales summary. Both are needed, so "my shop" alone never starts it.
BUSINESS_WORDS = frozenset({
    "business", "shop", "store", "dukaan", "dukan", "dhandha", "dhanda",
    "दुकान", "धंधा", "कारोबार", "बिज़नेस", "बिजनेस", "व्यापार",
    "వ్యాపారం", "దుకాణం", "బిజినెస్", "vyaparam", "dukanam",
})  # fmt: skip
HOW_WORDS = frozenset({
    "how", "how's", "hows",
    "कैसा", "कैसी", "कैसे", "kaisa", "kaisi", "kaise",
    "ఎలా", "ela",
})  # fmt: skip
# "Who owes me?", "Who owes me the most?": a question about every customer, not one named "Who".
WHO_WORDS = frozenset({
    "who", "whom", "who's",
    "कौन", "किसका", "किसकी", "किसने", "kaun", "kiska",
    "ఎవరు", "ఎవరి", "ఎవరికి", "evaru", "evari",
})  # fmt: skip
ALL_CUSTOMER_WORDS = frozenset({
    "customers", "everyone", "everybody", "all",
    "ग्राहकों", "कस्टमरों", "सब", "सभी", "सबका", "grahakon", "sab", "sabhi",
    "కస్టమర్లు", "కస్టమర్లందరూ", "అందరూ", "అందరి", "customerlu", "andaru",
})  # fmt: skip
BRAIN_EXPENSE_WORDS = frozenset({
    "expense", "expenses", "spending", "spend", "spent", "kharcha",
    "खर्च", "खर्चा", "खर्चे", "ख़र्च", "ख़र्चा", "ख़र्चे", "kharch", "kharche",
    "ఖర్చు", "ఖర్చులు", "kharchu", "kharchulu",
})  # fmt: skip
MONEY_FLOW_WORDS = frozenset({
    "income", "inflow", "outflow", "cashflow",
    "आमदनी", "आमदनी", "aamdani", "amdani",
    "ఆదాయం", "aadaayam", "adayam",
})  # fmt: skip
# "how many" words: a count of one product sold is not a shop-wide question (not answered here).
COUNT_WORDS = frozenset({"many", "कितने", "kitne", "ఎన్ని", "enni"})


# --- Day 2: Shop-specific Memory (nlu/requests.py `_memory_request`) ---------------------------
# Used only in messages without an amount. Hindi and Telugu entries need a native speaker's review.
# "<alias> means <product>": the word between the new name and the product it names.
MEANS_WORDS = frozenset({
    "means",
    "मतलब", "यानी", "यानि", "matlab", "matlb", "yaani", "yani",
    "అంటే", "ante", "antey",
})  # fmt: skip
# Words that ask what the shop has taught the assistant ("What do you remember?").
MEMORY_WORDS = frozenset({
    "remember", "remembered", "memory", "memories",
    "याद", "yaad",
    "గుర్తు", "గుర్తుంచుకున్న", "గుర్తుంచుకున్నవి", "గుర్తుపెట్టుకున్న", "గుర్తున్నవి", "gurtu", "gurthu",
})  # fmt: skip
MEMORY_SHOW_WORDS = frozenset({
    "what", "show", "list", "tell",
    "क्या", "दिखाओ", "दिखाइए", "दिखाएं", "बताओ", "बताइए", "kya", "dikhao", "batao",
    "ఏమి", "ఏం", "ఏమేమి", "చూపించు", "చూపించండి", "చూపు", "చెప్పు", "emi", "chupinchu", "cheppu",
})  # fmt: skip
# "forget <alias>" (English, the word first) and "<alias> भूल जाओ" / "<alias> మర్చిపో" (after).
FORGET_BEFORE = frozenset({"forget", "unlearn"})
FORGET_AFTER: Phrases = _p(
    "भूल जाओ", "भूल जाइए", "भूल जाएं", "भूलो", "bhool jao", "bhul jao", "bhool jaao", "bhul jaao", "bhoolo",
    "మర్చిపో", "మర్చిపోండి", "మర్చిపోవు", "marchipo", "marchipondi",
)
# Words around an alias or a product name that are never part of it.
MEMORY_FILLER = frozenset({
    "please", "pls", "the", "a", "an", "about", "word", "name", "alias", "now", "this", "that", "it",
    "का", "की", "के", "को", "नाम", "ka", "ki", "ke", "ko", "naam",
    "ని", "పేరు", "peru",
})  # fmt: skip
