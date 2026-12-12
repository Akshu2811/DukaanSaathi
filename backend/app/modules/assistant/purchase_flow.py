"""Round 3 Module 2: recording a purchase in the chat.

A purchase starts only from explicit purchase language (nlu `purchase` intent, L2). The flow
asks, one question at a time, for what is missing, and never guesses:
1. the product: an exact match on a product name or confirmed alias (products.resolve);
2. the quantity;
3. the total: taken from the message only when it has exactly one amount and no unit price;
4. the amount paid to the supplier now (always asked; "0" / "nothing" means unpaid);
5. cash or UPI, when something was paid and the method was not said (never assumed).
The preview is planned by purchases.plan_purchase (the same checks as the Purchases screen) and
held in `pending_purchases`; nothing is saved until an explicit yes (typed or the button).
The LLM is not used for purchases.
"""

from typing import TYPE_CHECKING, Any

from app.core.errors import ConflictError, DomainError
from app.core.quantity import format_quantity
from app.modules.assistant import pending_purchases
from app.modules.assistant import replies as r
from app.modules.assistant.nlu import lexicon as lx
from app.modules.assistant.nlu.grounding import said_method
from app.modules.assistant.nlu.rules import Parsed
from app.modules.assistant.sale_lines import unit_price_said
from app.modules.inventory.lines import LineSpec
from app.modules.products import service as products
from app.modules.purchases import service as purchases
from app.modules.reports.service import business_date

if TYPE_CHECKING:
    from app.modules.assistant.dialogue import Turn


def _product_words(parsed: Parsed, supplier: str | None) -> list[str]:
    covered = {i for m in parsed.mentions for i in range(m.start, m.end)}
    skip = set((supplier or "").lower().split())
    return [
        t.text
        for i, t in enumerate(parsed.tokens)
        if i not in covered and not t.is_number and t.text not in skip and t.text not in lx.HONORIFICS
    ]


def _find_product(turn: "Turn", words: list[str]) -> Any | None:
    if not words:
        return None
    match = products.resolve(turn.db, turn.shop_id, words)
    if match.status != "found" or not match.products[0].is_active:
        return None
    return match.products[0]


def start(turn: "Turn", parsed: Parsed) -> None:
    """A new purchase. Any open preview (sale, repayment or purchase) is replaced first."""
    if turn.has_preview:
        turn._supersede_pending()
    task: dict[str, Any] = {
        "kind": "purchase",
        "supplier_name": parsed.supplier_name,
        "product_id": None,
        "product_name": None,
        "quantity_milli": None,
        "total_paise": None,
        "paid_paise": None,
        "paid_method": None,
        "awaiting": None,
        "retries": 0,
    }
    turn.state["task"] = task
    product = _find_product(turn, _product_words(parsed, parsed.supplier_name))
    if product is not None:
        task.update(product_id=product.id, product_name=product.name)
    quantities = [m for m in parsed.mentions if m.kind == "quantity"]
    if len(quantities) == 1:
        task["quantity_milli"] = quantities[0].paise * 10  # hundredths -> thousandths
    money = parsed.money
    if len(money) == 1 and not unit_price_said(parsed) and money[0].paise > 0:
        task["total_paise"] = money[0].paise
    advance(turn)


def advance(turn: "Turn") -> None:
    task = turn.task
    assert task is not None
    t = turn.t
    if task["product_id"] is None:
        turn._ask("collecting", "purchase_product", t.PURCHASE_ASK_PRODUCT)
    elif task["quantity_milli"] is None:
        turn._ask("collecting", "purchase_quantity", t.PURCHASE_ASK_QUANTITY)
    elif task["total_paise"] is None:
        turn._ask("collecting", "purchase_total", t.PURCHASE_ASK_TOTAL)
    elif task["paid_paise"] is None:
        turn._ask("collecting", "purchase_paid", t.PURCHASE_ASK_PAID)
    elif task["paid_paise"] > 0 and task["paid_method"] is None:
        turn._ask("collecting", "purchase_method", t.purchase_ask_method(r.rupees, task["paid_paise"]))
    else:
        _hold(turn)


def answer(turn: "Turn", parsed: Parsed) -> None:
    """The shopkeeper's answer to the purchase question being asked."""
    task = turn.task
    assert task is not None
    awaiting = task.get("awaiting")
    words = set(parsed.words)
    numbers = [m for m in parsed.mentions if m.kind in ("money", "quantity")]
    if awaiting == "purchase_product":
        product = _find_product(turn, _product_words(parsed, None))
        if product is None:
            _reask(turn, t_not_found(turn, parsed))
            return
        task.update(product_id=product.id, product_name=product.name)
    elif awaiting == "purchase_quantity":
        if len(numbers) != 1 or numbers[0].paise <= 0:
            turn._retry()
            return
        task["quantity_milli"] = numbers[0].paise * 10
    elif awaiting == "purchase_total":
        if len(parsed.money) != 1 or parsed.money[0].paise <= 0 or unit_price_said(parsed):
            turn._retry()
            return
        task["total_paise"] = parsed.money[0].paise
    elif awaiting == "purchase_paid":
        method = said_method(parsed)
        if words & lx.ZERO_WORDS and not parsed.money:
            paid = 0
        elif words & lx.ALL_WORDS and not parsed.money:
            paid = task["total_paise"]
        elif len(parsed.money) == 1:
            paid = parsed.money[0].paise
        else:
            turn._retry()
            return
        if paid > task["total_paise"]:
            details = {"total_paise": task["total_paise"], "paid_paise": paid}
            _reask(turn, r.error(turn.language, "PURCHASE_PAID_EXCEEDS_TOTAL", details))
            return
        task["paid_paise"] = paid
        if paid > 0 and method is not None:
            task["paid_method"] = method
    elif awaiting == "purchase_method":
        method = said_method(parsed)
        # As for Bug 13: an amount in the answer must be the amount asked about.
        if method is None or any(m.paise != task["paid_paise"] for m in parsed.money):
            turn._retry()
            return
        task["paid_method"] = method
    else:
        turn._retry()
        return
    task["awaiting"] = None
    advance(turn)


def _reask(turn: "Turn", message: str) -> None:
    """Say why the answer can't be used and ask the same question again (counts as a retry)."""
    from app.modules.assistant.dialogue import MAX_RETRIES  # imported here: dialogue imports this module

    task = turn.task
    assert task is not None
    task["retries"] = task.get("retries", 0) + 1
    if task["retries"] > MAX_RETRIES:
        turn._reset()
        turn.say(turn.t.START_OVER)
        return
    turn.say(message)
    advance(turn)


def t_not_found(turn: "Turn", parsed: Parsed) -> str:
    return turn.t.purchase_product_not_found(" ".join(_product_words(parsed, None)) or parsed.raw)


def _hold(turn: "Turn") -> None:
    task = turn.task
    assert task is not None
    today = business_date(turn.now, turn.timezone)
    lines = [{"product_id": task["product_id"], "quantity_milli": task["quantity_milli"], "line_total_paise": task["total_paise"]}]
    try:
        plan = purchases.plan_purchase(
            turn.db, turn.shop_id, lines=[LineSpec(**x) for x in lines], total_paise=task["total_paise"],
            paid_paise=task["paid_paise"], paid_method=task["paid_method"], supplier_name=task["supplier_name"],
            purchased_on=None, note=None, today=today,
        )  # fmt: skip
    except DomainError as exc:
        turn.say(r.error(turn.language, exc.code, exc.details))
        turn._reset()
        return
    payload = {
        "lines": lines,
        "total_paise": plan.total_paise,
        "paid_paise": plan.paid_paise,
        "paid_method": plan.paid_method,
        "supplier_name": plan.supplier_name,
        "purchased_on": plan.purchased_on.isoformat(),  # the date shown is the date saved
        "note": None,
    }
    preview = {
        "supplier_name": plan.supplier_name,
        "purchased_on": plan.purchased_on.isoformat(),
        "total_paise": plan.total_paise,
        "paid_paise": plan.paid_paise,
        "paid_method": plan.paid_method,
        "payment_status": plan.payment_status,
        "outstanding_paise": plan.outstanding_paise,
        "lines": [
            {"product": {"id": x.product.id, "code": x.product.code, "name": x.product.name, "unit": x.product.unit},
             "quantity_milli": x.quantity_milli, "line_total_paise": x.line_total_paise, "track_stock": x.tracked,
             "stock_before_milli": x.stock_before_milli, "stock_after_milli": x.stock_after_milli}
            for x in plan.lines
        ],
    }  # fmt: skip
    action = pending_purchases.create(
        turn.db, shop_id=turn.shop_id, conversation_id=turn.conversation_id, payload=payload, preview=preview,
        now=turn.now, ttl_seconds=turn.ttl_seconds,
    )
    turn.state["pending_action_id"] = None
    turn.state["pending_expense_id"] = None
    turn.state["pending_purchase_id"] = action.id
    turn.state["step"] = "awaiting_confirmation"
    task["awaiting"] = None
    turn.say(preview_text(turn, preview))


def preview_text(turn: "Turn", preview: dict[str, Any]) -> str:
    t = turn.t
    out = [t.CHECK_PURCHASE]
    if preview.get("supplier_name"):
        out.append(f"{t.SUPPLIER}: {preview['supplier_name']}")
    for item in preview["lines"]:
        p = item["product"]
        text = f"{t.ITEM}: {p['name']} {format_quantity(item['quantity_milli'])} {p['unit']}"
        if item.get("stock_after_milli") is not None:
            text += f" ({t.STOCK_AFTER} {format_quantity(item['stock_after_milli'])} {p['unit']})"
        out.append(text)
    out.append(f"{t.PURCHASE_TOTAL}: {r.rupees(preview['total_paise'])}")
    paid = r.rupees(preview["paid_paise"])
    if preview.get("paid_method"):
        paid += f" ({t.LABEL['upi'] if preview['paid_method'] == 'upi' else t.LABEL['cash']})"
    out.append(f"{t.PAID_NOW}: {paid}")
    out.append(f"{t.STILL_TO_PAY}: {r.rupees(preview['outstanding_paise'])}")
    if preview.get("paid_method") == "upi":
        out.append(t.UPI_NOTE)  # declared by the shopkeeper, never verified
    out.append(t.CONFIRM_REASK_PURCHASE)
    return "\n".join(out)


# --- confirmation ------------------------------------------------------------------------------


def confirm(turn: "Turn", action_id: int | None, *, from_button: bool = False) -> None:
    if action_id is None:
        turn.say(turn.t.NOTHING_TO_CONFIRM)
        return
    current = turn.state.get("pending_purchase_id") == action_id
    if action_id in turn.purchase_failures:
        # Rejected in the previous attempt of this turn (rolled back); record the failure.
        error = turn.purchase_failures[action_id]
        pending_purchases.mark_failed(turn.db, action_id, error.code, turn.now)
        if current:
            turn._reset()
        turn.say(r.error(turn.language, error.code, error.details))
        return
    outcome = pending_purchases.confirm(
        turn.db, turn.shop_id, action_id, turn.now, business_date(turn.now, turn.timezone)
    )
    if outcome.status == "saved":
        turn._reset()
        turn.purchase = outcome.purchase
        assert outcome.purchase is not None
        turn.say(turn.t.purchase_saved(r.rupees, outcome.purchase.total_paise, outcome.purchase.outstanding_paise))
    elif outcome.status == "replayed":
        turn.purchase = outcome.purchase
        turn.purchase_replayed = True
        if current:
            turn._reset()
        turn.say(turn.t.ALREADY_SAVED)
    elif outcome.status == "expired":
        if current:
            turn._reset()
        turn.say(turn.t.EXPIRED)
        if from_button:
            turn.after_commit_error = ConflictError("ACTION_EXPIRED", "This preview expired. Nothing was saved.")
    else:  # cancelled / superseded / failed
        if from_button:
            raise pending_purchases.not_pending_error(outcome.action)
        turn.say(turn.t.NOTHING_TO_CONFIRM)


def cancel_button(turn: "Turn", action_id: int) -> None:
    turn.state["offer"] = None
    action = pending_purchases.get_action(turn.db, turn.shop_id, action_id)
    if action.status == "confirmed":
        raise ConflictError(
            "ACTION_CONFIRMED", "This purchase was already saved. Reverse it on the Purchases screen to correct it."
        )
    if not pending_purchases.cancel(turn.db, action_id, turn.now):
        raise pending_purchases.not_pending_error(action)
    if turn.state.get("pending_purchase_id") == action_id:
        turn._reset()
    turn.say(turn.t.CANCELLED)
