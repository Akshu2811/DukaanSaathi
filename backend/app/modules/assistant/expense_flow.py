"""Round 3 Module 3: recording an expense in the chat.

An expense starts only from explicit expense language (nlu `expense` intent: "expense", "rent",
"kharcha", "किराया", "అద్దె", ...). The flow asks, one question at a time, for what is missing,
and never guesses:
1. the category: exactly one category word (lexicon.EXPENSE_CATEGORY_WORDS); none or two means ask;
2. the amount: taken from the message only when it has exactly one amount;
3. cash or UPI: an expense is money already paid, and the method is never assumed.
The preview is planned by expenses.plan_expense (the same checks as the Expenses screen) and held
in `pending_expenses`; nothing is saved until an explicit yes (typed or the button). Chat
expenses are dated today in the business timezone. The LLM is not used for expenses.
"""

from typing import TYPE_CHECKING, Any

from app.core.errors import ConflictError, DomainError
from app.modules.assistant import pending_expenses
from app.modules.assistant import replies as r
from app.modules.assistant.nlu import lexicon as lx
from app.modules.assistant.nlu.grounding import said_method
from app.modules.assistant.nlu.rules import Parsed, category_forms
from app.modules.expenses import service as expenses
from app.modules.reports.service import business_date

if TYPE_CHECKING:
    from app.modules.assistant.dialogue import Turn


def categories_said(parsed: Parsed) -> set[str]:
    # Day 2 (D-09): also across a zero-width non-joiner and without a Telugu case suffix.
    words = category_forms(parsed.raw, parsed.tokens)
    return {c for c, said in lx.CATEGORY_WORDS_JOINED.items() if words & said}


def is_complete_request(parsed: Parsed) -> bool:
    """A category and an amount: a new expense, not an answer to the current question."""
    return len(categories_said(parsed)) == 1 and len(parsed.money) >= 1


def start(turn: "Turn", parsed: Parsed) -> None:
    """A new expense. Any entry in progress and any open preview is replaced first."""
    found = categories_said(parsed)
    amount = parsed.money[0].paise if len(parsed.money) == 1 and parsed.money[0].paise > 0 else None
    start_with(
        turn,
        category=found.pop() if len(found) == 1 else None,
        amount_paise=amount,
        paid_method=said_method(parsed) if amount is not None else None,
    )


def start_with(turn: "Turn", *, category: str | None, amount_paise: int | None, paid_method: str | None) -> None:
    """A new expense from details already said: from a message, or (Day 2, D-03) carried over from
    "Paid 200 for transport" once the shopkeeper answers "expense". Only what is missing is asked,
    one question at a time; the method is never assumed."""
    if turn.has_preview:
        turn._supersede_pending()
    task: dict[str, Any] = {
        "kind": "expense",
        "category": category,
        "amount_paise": amount_paise,
        "paid_method": paid_method if amount_paise is not None else None,
        "awaiting": None,
        "retries": 0,
    }
    turn.state["task"] = task
    advance(turn)


def advance(turn: "Turn") -> None:
    task = turn.task
    assert task is not None
    t = turn.t
    if task["category"] is None:
        turn._ask("collecting", "expense_category", t.EXPENSE_ASK_CATEGORY)
    elif task["amount_paise"] is None:
        turn._ask("collecting", "expense_amount", t.EXPENSE_ASK_AMOUNT)
    elif task["paid_method"] is None:
        turn._ask("collecting", "expense_method", t.expense_ask_method(r.rupees, task["amount_paise"]))
    else:
        _hold(turn)


def answer(turn: "Turn", parsed: Parsed) -> None:
    """The shopkeeper's answer to the expense question being asked."""
    task = turn.task
    assert task is not None
    awaiting = task.get("awaiting")
    if awaiting == "expense_category":
        found = categories_said(parsed)
        if len(found) != 1:
            turn._retry()
            return
        task["category"] = found.pop()
        # "rent 8000 cash" answers the next questions too, but only with exactly one amount.
        if task["amount_paise"] is None and len(parsed.money) == 1 and parsed.money[0].paise > 0:
            task["amount_paise"] = parsed.money[0].paise
            task["paid_method"] = said_method(parsed)
    elif awaiting == "expense_amount":
        if len(parsed.money) != 1 or parsed.money[0].paise <= 0:
            turn._retry()
            return
        task["amount_paise"] = parsed.money[0].paise
        task["paid_method"] = said_method(parsed)
    elif awaiting == "expense_method":
        method = said_method(parsed)
        # As for Bug 13: an amount in the answer must be the amount asked about.
        if method is None or any(m.paise != task["amount_paise"] for m in parsed.money):
            turn._retry()
            return
        task["paid_method"] = method
    else:
        turn._retry()
        return
    task["awaiting"] = None
    advance(turn)


def correct(turn: "Turn", parsed: Parsed) -> bool:
    """Day 2: a correction to the expense waiting for confirmation: "300", "UPI", "it was
    transport", "UPI 300". The old preview is superseded (nothing is saved from it) and a new one is
    shown, which needs its own yes. Two amounts or two categories are not guessed: the hint is
    shown and the preview stays. False if the message changes nothing (the yes / no question is
    asked again)."""
    task = turn.task
    if task is None or parsed.request is not None or parsed.first_name is not None:
        return False
    found = categories_said(parsed)
    amounts = [m.paise for m in parsed.money if m.paise > 0]
    method = said_method(parsed)
    if not (found or amounts or method):
        return False
    if len(found) > 1 or len(set(amounts)) > 1:
        turn.say(turn.t.CORRECTION_HINT_EXPENSE)
        return True
    if found:
        task["category"] = found.pop()
    if amounts:
        task["amount_paise"] = amounts[0]
    if method:
        task["paid_method"] = method
    if pending_expenses.supersede_live(turn.db, conversation_id=turn.conversation_id, now=turn.now):
        turn.say(turn.t.CORRECTED)
    turn.state["pending_expense_id"] = None
    _hold(turn)
    return True


def _hold(turn: "Turn") -> None:
    task = turn.task
    assert task is not None
    today = business_date(turn.now, turn.timezone)
    try:
        plan = expenses.plan_expense(
            category=task["category"], amount_paise=task["amount_paise"], paid_method=task["paid_method"],
            spent_on=None, note=None, today=today,
        )  # fmt: skip
    except DomainError as exc:
        turn.say(r.error(turn.language, exc.code, exc.details))
        turn._reset()
        return
    payload = {
        "category": plan.category,
        "amount_paise": plan.amount_paise,
        "paid_method": plan.paid_method,
        "spent_on": plan.spent_on.isoformat(),  # the date shown is the date saved
        "note": None,
    }
    preview = dict(payload)
    action = pending_expenses.create(
        turn.db, shop_id=turn.shop_id, conversation_id=turn.conversation_id, payload=payload, preview=preview,
        now=turn.now, ttl_seconds=turn.ttl_seconds,
    )  # fmt: skip
    turn.state["pending_action_id"] = None
    turn.state["pending_purchase_id"] = None
    turn.state["pending_expense_id"] = action.id
    turn.state["step"] = "awaiting_confirmation"
    task["awaiting"] = None
    turn.say(preview_text(turn, preview))


def preview_text(turn: "Turn", preview: dict[str, Any]) -> str:
    t = turn.t
    method = t.LABEL["upi"] if preview["paid_method"] == "upi" else t.LABEL["cash"]
    out = [
        t.CHECK_EXPENSE,
        f"{t.CATEGORY}: {t.EXPENSE_CATEGORIES[preview['category']]}",
        f"{t.AMOUNT_PAID}: {r.rupees(preview['amount_paise'])} ({method})",
        f"{t.EXPENSE_DATE}: {preview['spent_on']}",
    ]
    if preview["paid_method"] == "upi":
        out.append(t.UPI_NOTE)  # declared by the shopkeeper, never verified
    out.append(t.CONFIRM_REASK_EXPENSE)
    return "\n".join(out)


# --- confirmation ------------------------------------------------------------------------------


def confirm(turn: "Turn", action_id: int | None, *, from_button: bool = False) -> None:
    if action_id is None:
        turn.say(turn.t.NOTHING_TO_CONFIRM)
        return
    current = turn.state.get("pending_expense_id") == action_id
    if action_id in turn.expense_failures:
        # Rejected in the previous attempt of this turn (rolled back); record the failure.
        error = turn.expense_failures[action_id]
        pending_expenses.mark_failed(turn.db, action_id, error.code, turn.now)
        if current:
            turn._reset()
        turn.say(r.error(turn.language, error.code, error.details))
        return
    outcome = pending_expenses.confirm(turn.db, turn.shop_id, action_id, turn.now, business_date(turn.now, turn.timezone))
    if outcome.status == "saved":
        turn._reset()
        turn.expense = outcome.expense
        assert outcome.expense is not None
        label = turn.t.EXPENSE_CATEGORIES[outcome.expense.category]
        turn.say(turn.t.expense_saved(r.rupees, outcome.expense.amount_paise, label))
    elif outcome.status == "replayed":
        turn.expense = outcome.expense
        turn.expense_replayed = True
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
            raise pending_expenses.not_pending_error(outcome.action)
        turn.say(turn.t.NOTHING_TO_CONFIRM)


def cancel_button(turn: "Turn", action_id: int) -> None:
    turn.state["offer"] = None
    action = pending_expenses.get_action(turn.db, turn.shop_id, action_id)
    if action.status == "confirmed":
        raise ConflictError(
            "ACTION_CONFIRMED", "This expense was already saved. Reverse it on the Expenses screen to correct it."
        )
    if not pending_expenses.cancel(turn.db, action_id, turn.now):
        raise pending_expenses.not_pending_error(action)
    if turn.state.get("pending_expense_id") == action_id:
        turn._reset()
    turn.say(turn.t.CANCELLED)
