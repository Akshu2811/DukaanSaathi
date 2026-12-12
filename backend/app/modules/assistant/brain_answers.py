"""Read-only Business Brain answers for the chat (Day 2, Phase 3).

"How much did I sell this week?", "What were my expenses this week?", "Which product sold the
most?", "How much do customers owe me?", "Did I make a profit this week?" (and the Hindi and
Telugu forms, nlu/brain.py). Every figure comes from business_brain.service, the same functions
as GET /api/business-brain/summary, so the chat and the API always agree. Nothing is written,
no provider is called, and profit is never guessed.
"""

from typing import TYPE_CHECKING, Any

from app.core.quantity import format_quantity
from app.modules.assistant import replies as r
from app.modules.assistant.nlu.requests import QueryRequest
from app.modules.business_brain import service
from app.modules.reports.service import business_date

if TYPE_CHECKING:
    from app.modules.assistant.dialogue import Turn


def _day(d: Any) -> str:
    return d.strftime("%d/%m/%Y")


def answer(turn: "Turn", request: QueryRequest) -> None:
    t, topic = turn.t, request.topic
    # No `turn.result`: the frozen frontend's AssistantResultCard draws a result type it does not
    # know as the daily-summary card and throws on it. The answer is the reply text; the figures are
    # in GET /api/business-brain/summary (the same service functions).
    if topic == "outstanding":
        data = service.outstanding_section(turn.db, turn.shop_id)
        if data["total_paise"] <= 0:
            turn.say(t.BRAIN_OUTSTANDING_NONE)
        else:
            top = [(c["customer"]["full_name"], c["balance_paise"]) for c in data["top"]]
            turn.say(t.brain_outstanding_reply(r.rupees, data["total_paise"], data["customers_with_outstanding"], top))
        return
    if request.period is None:  # "last month", "tomorrow": only today and this week are answered
        turn.say(t.BRAIN_PERIOD_UNSUPPORTED)
        return
    today = business_date(turn.now, turn.timezone)
    p = service.period_for("week" if request.period == "week" else "day", today, today, turn.timezone)
    label = t.brain_period(p.kind, _day(p.start), _day(p.end))
    if topic == "sales":
        data = service.sales_section(turn.db, turn.shop_id, p)
        turn.say(t.brain_sales_reply(r.rupees, label, data))
    elif topic in ("expenses", "money"):
        data = service.money_section(turn.db, turn.shop_id, p)
        if topic == "money":
            turn.say(t.brain_money_reply(r.rupees, label, data))
        else:
            cats = [(t.EXPENSE_CATEGORIES.get(c, c), v) for c, v in data["expenses_by_category"].items() if v]
            turn.say(t.brain_expenses_reply(r.rupees, label, data, cats))
    elif topic == "best_sellers":
        data = service.best_sellers(turn.db, turn.shop_id, p, service.SUMMARY_BEST_LIMIT)
        top = [(i["name"], i["sales_paise"], f"{format_quantity(i['quantity_milli'])} {i['unit']}")
               for i in data["items"] if i["rank"] == 1]
        if not top:
            turn.say(t.brain_best_none(label, data["sales_without_product_lines"]))
        else:
            turn.say(t.brain_best_reply(r.rupees, label, top, data["sales_without_product_lines"]))
    else:  # profit
        best = service.best_sellers(turn.db, turn.shop_id, p, service.SUMMARY_BEST_LIMIT)
        data = service.profit_section(turn.db, turn.shop_id, p, best)
        turn.say(t.brain_profit_reply(label, [(x["code"], x["count"]) for x in data["reasons"]]))
