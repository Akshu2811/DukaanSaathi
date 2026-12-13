"""Business Brain questions (Day 2, Phase 3). Pure: no database.

A small, explicit set of read-only questions about the whole shop, in English, Hindi and
Telugu. Each becomes `QueryRequest(kind="brain", topic=..., period=...)`; the dialogue answers
it from the existing reports (assistant/brain_answers.py) and never saves anything.

Topics and what starts them (the message must have NO money amount):
- "profit": a profit / loss word ("Did I make a profit this week?", "मुनाफा", "లాభం").
- "best_sellers": a "most / best / top" word with a sold or product word ("Which product sold the
  most?", "सबसे ज्यादा कौन सा सामान बिका?", "ఏ సరుకు ఎక్కువగా అమ్ముడైంది?").
- "outstanding": an owe / udhaar word with an all-customers word, and no customer name left
  ("How much do customers owe me?", "ग्राहकों का कुल कितना उधार है?"). "How much does Ravi owe
  me?" stays the Round 2 balance question.
- "expenses": an expense / spend word in a question ("What were my expenses this week?"). An
  expense entry ("rent expense 8000 cash", "I spent 200 on transport") has an amount and is
  never a question.
- "money": an income / money-in-out word in a question or with a period.
- "outstanding" also for "Who owes me?" / "Who owes me the most?" (a who / most word, no name).
- "sales" also for a how-word with a business word ("How was business this week?").
- "sales": a sales word with "this week" in a question or with a summary word. With "today"
  (or no period) the Round 2 daily summary answers instead (`kind="summary"`), so "How much
  did my shop sell today?" gets exactly the Round 2 reply.

Period: "today" words → "today"; week words → "week" (Monday to today); another period ("last
month", "tomorrow") → None, which the dialogue answers with "today or this week only". With no
period word: profit and best sellers default to the week, expenses and money to today;
outstanding has no period (balances right now).
"""

from dataclasses import dataclass
from typing import Literal

from app.modules.assistant.nlu import lexicon as lx
from app.modules.assistant.nlu.rules import Parsed

Topic = Literal["profit", "best_sellers", "outstanding", "expenses", "money", "sales"]
Period = Literal["today", "week"]
DEFAULT_PERIOD: dict[str, Period | None] = {
    "profit": "week", "best_sellers": "week", "expenses": "today", "money": "today", "sales": "today",
    "outstanding": None,
}

_NOT_A_NAME = (
    lx.ALL_CUSTOMER_WORDS | lx.BALANCE_WORDS | lx.QUESTION_WORDS | lx.QUERY_FILLER | lx.WEEK_WORDS
    | lx.TODAY_WORDS | lx.WHO_WORDS | lx.MOST_WORDS | {"the", "us"} | {"total", "कुल", "मొత్తం", "మొత్తం", "kul", "motham", "ఉన్నారు", "है", "hai", "me", "my"}
)  # fmt: skip


# UTC-02 (13 Dec 2026): "How much does Srinivas earn?" and "How much did Ramesh sell?" name a
# person, so the shop's sales never answer them (requests.py asks about the customer instead).
# "How much did we / my shop earn?" and "How much did I sell today?" name no one and stay the sales
# question. English words only; Hindi and Telugu questions are unchanged.
EARN_WORDS = frozenset({"earn", "earns", "earned", "earning", "earnings"})
SELL_VERBS = frozenset({"sell", "sells", "sold", "selling"})
_NOT_A_PERSON = (
    _NOT_A_NAME | lx.BUSINESS_WORDS | lx.OTHER_PERIOD_WORDS | EARN_WORDS | SELL_VERBS
    | {"what", "were", "was", "our", "i", "we", "you"}
)  # fmt: skip


def person_names(p: Parsed, start: int = 0) -> list[str]:
    """The name words of a person in the message (from token `start`), without shop, period or
    question words that `name_run` would otherwise take for a name ("my shop", "last month")."""
    from app.modules.assistant.nlu.requests import name_run  # requests imports this module

    return [n for n in name_run(p.raw, p.tokens, start) if n.lower() not in _NOT_A_PERSON]


_SELLING_WELL = frozenset({"well", "fast", "fastest", "popular", "best"})
_NOT_YET = frozenset({
    "not", "hasn't", "hasnt", "haven't", "havent", "didn't", "didnt", "yet", "still",
    "नहीं", "nahi", "nahin", "अभी", "లేదు", "ఇవ్వలేదు", "కట్టలేదు", "ledu", "ivvaledu", "kattaledu",
})  # fmt: skip


@dataclass(frozen=True)
class BrainQuestion:
    topic: Topic
    period: Period | None  # None: no period applies (outstanding) or the one asked is unsupported
    unsupported_period: bool = False


def _period(words: set[str], topic: Topic) -> tuple[Period | None, bool]:
    if topic == "outstanding":
        return None, False
    if words & lx.OTHER_PERIOD_WORDS:  # "last week", "next month", "yesterday": not answered here
        return None, True
    if words & lx.WEEK_WORDS:
        return "week", False
    if words & lx.TODAY_WORDS:
        return "today", False
    return DEFAULT_PERIOD[topic], False


def _topic(p: Parsed, words: set[str]) -> Topic | None:
    from app.modules.assistant.nlu.requests import name_run  # requests imports this module

    asked = bool(words & lx.QUESTION_WORDS) or p.raw.rstrip().endswith("?")
    if words & lx.PROFIT_WORDS:
        return "profit"
    selling = words & (lx.SALES_TOPIC_WORDS | lx.SOLD_FORM_WORDS | lx.PRODUCT_WORDS)
    if selling and (words & lx.MOST_WORDS or (asked and words & _SELLING_WELL)):
        return "best_sellers"  # "Which product sold the most?", "What is selling well?"
    if asked and words & lx.WHO_WORDS and words & (lx.PAY_WORDS | lx.REPAYMENT_WORDS) and words & _NOT_YET:
        names = [n for n in name_run(p.raw, p.tokens) if n.lower() not in _NOT_A_NAME]
        if not names:
            return "outstanding"  # "Who has not paid me yet?" is about every customer"
    if words & lx.BALANCE_WORDS and words & (lx.ALL_CUSTOMER_WORDS | lx.WHO_WORDS | lx.MOST_WORDS):
        names = [n for n in name_run(p.raw, p.tokens) if n.lower() not in _NOT_A_NAME]
        return "outstanding" if not names else None
    if words & (lx.HISTORY_WORDS | lx.BALANCE_WORDS | lx.CUSTOMER_WORDS | lx.REGISTER_WORDS | lx.STOCK_WORDS):
        return None  # about one customer, an entry to make or stock: not a shop-wide question
    if words & lx.BRAIN_EXPENSE_WORDS and asked:
        return "expenses"
    money_words = bool(words & lx.MONEY_FLOW_WORDS) or ("money" in words and bool(words & {"in", "out", "came", "went"}))
    if money_words and (asked or words & (lx.WEEK_WORDS | lx.TODAY_WORDS)):
        return "money"
    if words & lx.SALES_TOPIC_WORDS and not words & lx.COUNT_WORDS and (asked or words & lx.SUMMARY_WORDS):
        if words & (EARN_WORDS | SELL_VERBS) and person_names(p):
            return None  # "How much does Srinivas earn?", "How much did Ramesh sell?": about a person
        return "sales"
    if words & lx.SUMMARY_WORDS and words & lx.WEEK_WORDS:
        return "sales"
    if words & lx.BUSINESS_WORDS and words & lx.HOW_WORDS and not words & (lx.PRODUCT_WORDS | lx.COUNT_WORDS):
        return "sales"  # "How was business this week?", "आज धंधा कैसा रहा?", "ఈ వారం వ్యాపారం ఎలా ఉంది?"
    return None


def detect(p: Parsed) -> BrainQuestion | None:
    if p.money:
        return None  # an amount means an entry, never a question
    words = set(p.words)
    topic = _topic(p, words)
    if topic is None:
        return None
    period, unsupported = _period(words, topic)
    if topic == "sales" and unsupported:
        return None  # "How much did I sell yesterday?" keeps its Round 2 reading (known issue, not changed)
    return BrainQuestion(topic=topic, period=period, unsupported_period=unsupported)
