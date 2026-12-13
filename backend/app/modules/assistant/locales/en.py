"""English reply templates. Amounts are always formatted by the backend, never by an LLM.

hi.py and te.py define the same names. replies.py picks the module for the reply language.
"""

from collections.abc import Callable
from typing import Any

Rupees = Callable[[int], str]


def _who(d: dict, fallback: str) -> str:
    """The customer a refusal is about, by name and code, so the shopkeeper sees who was matched."""
    name, code = d.get("customer_name"), d.get("customer_code")
    if not name:
        return fallback
    return f"{name} ({code})" if code else str(name)


def _n(count: int, noun: str) -> str:
    """"1 sale", "2 sales"."""
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"

HELP = (
    'I can record sales and customer payments. For example: "Ramesh bought goods for 500, paid '
    '200 cash", "Ramesh took goods worth 500 on credit", "cash sale of 120" or "Ramesh paid 300". '
    'You can also ask "How much does Ramesh owe me?", "Show Ramesh\'s history", "How much did I sell '
    'today?", or say "Add a new customer named Suresh Reddy". UPI works too: "Ravi bought goods '
    'worth 1000, paid 400 by UPI and 300 cash".'
)
ASK_CUSTOMER = 'Who is the customer? Tell me their name, or say "walk-in" for a cash sale without a customer.'
ASK_PAYER = "Which customer paid? Tell me their name."
PAYMENT_NEEDS_CUSTOMER = "A payment needs a customer, so it can't be a walk-in. Which customer paid?"
ASK_TOTAL = "How much was the total sale?"
ASK_TOTAL_UNCLEAR = "I'm not sure which amount is which. How much was the total sale?"
ASK_PAID = "How much was paid now, and was it cash or UPI? Say 0 if it is all on credit (udhaar)."
ASK_REPAYMENT = "How much did the customer pay in cash?"
ASK_REPAYMENT_UNCLEAR = "I'm not sure which amount was paid. How much did the customer pay in cash?"
CONFIRM_REASK = 'Say "yes" to save this sale or "no" to cancel it. Nothing is saved until you confirm.'
CONFIRM_REASK_PAYMENT = 'Say "yes" to save this payment or "no" to cancel it. Nothing is saved until you confirm.'
CANCELLED = "Cancelled. Nothing was saved."
NOTHING_TO_CANCEL = "There is nothing to cancel."
EXPIRED = "That preview expired, so nothing was saved. Please tell me again."
NOTHING_TO_CONFIRM = "There is nothing waiting for confirmation."
SUPERSEDED = "I replaced the previous preview with this new one. Nothing was saved from it."
START_OVER = "Let's start over. Tell me again, or use the Sale and Payment screens."
DIDNT_UNDERSTAND = "Sorry, I didn't understand that."
ALREADY_SAVED = "This was already saved."

# Preview labels
CHECK_SALE = "Please check this sale:"
CHECK_PAYMENT = "Please check this payment:"
CUSTOMER = "Customer"
WALK_IN = "walk-in"
BALANCE = "Balance"
FIELD = {
    "total": "Total",
    "cash": "Cash paid",
    "upi": "UPI paid",
    "credit": "Udhaar (credit)",
    "repayment": "Received in cash",
    "repayment_upi": "Received by UPI",
}
FORMULAS: dict[str, str] = {}  # English formulas are shown as written


def from_words(text: str) -> str:
    return f'from "{text}"'


def understood(text: str) -> str:
    return f'understood from "{text}"'


def your_answer(text: str) -> str:
    return f'your answer: "{text}"'


def calculated(text: str) -> str:
    return f"calculated: {text}"


def ask_surname(first: str, count: int) -> str:
    return f"There are {count} customers named {first}. What is the surname? You can also tap one below."


def ask_mobile(full: str) -> str:
    return f"There is more than one {full}. What is their registered mobile number? You can also tap one below."


def pick_from_list(full: str) -> str:
    return f"These customers named {full} can't be told apart by mobile number. Please tap the right one."


def not_found(detail: str, first: str, last: str | None) -> str:
    if detail == "last_name":
        return f"I couldn't find {first} {last}. Check the surname and tell me again, or register them on the Customers screen."
    if detail == "mobile":
        return "No customer with that name has this mobile number. Please check the number."
    return (
        f"I couldn't find a customer named {first}. Check the spelling and tell me the name again, "
        f'say "walk-in", or register them on the Customers screen.'
    )


def suggestions(first: str) -> str:
    return (
        f"I couldn't find a customer named {first}. Is it one of these? Tap only if it is the same "
        "person, or tell me the name again."
    )


def verify_namesake(full: str, code: str, mobile: str | None) -> str:
    return (
        f"More than one customer is named {full}. Is this the right one: {full}, {code}, "
        f"mobile {mobile or 'not saved'}? Tap to confirm before I continue."
    )


def saved(rupees: Rupees, full: str | None, balance: int | None) -> str:
    if full is None:
        return "Saved the walk-in sale."
    return f"Saved. {full}'s balance is now {rupees(balance or 0)}."


def saved_payment(rupees: Rupees, full: str, balance: int | None, method: str | None = None) -> str:
    how = " by UPI" if method == "upi" else " in cash" if method == "cash" else ""
    return f"Saved the payment{how}. {full}'s balance is now {rupees(balance or 0)}."


ERRORS: dict[str, Callable[[Rupees, dict[str, Any]], str]] = {
    "STOCK_INSUFFICIENT": lambda r, d: f"Only {d.get('stock_text', '')} of {d.get('product_name', 'this product')} is in stock, so this sale was not saved. Check the quantity or update the stock first.",
    "QUANTITY_NOT_WHOLE": lambda r, d: "This product is counted in whole units only. Please say the quantity again. Nothing was saved.",
    "QUANTITY_TOO_LARGE": lambda r, d: "That quantity is too large. The most allowed, for one entry and for the stock, is 1,000,000 units. Nothing was saved.",
    "QUANTITY_NOT_POSITIVE": lambda r, d: "The quantity must be more than zero. Nothing was saved.",
    "CASH_EXCEEDS_TOTAL": lambda r, d: (
        f"Cash paid ({r(d.get('cash_paise', 0))}) can't be more than the total ({r(d.get('total_paise', 0))}). "
        "Please tell me the sale again."
    ),
    "CREDIT_EXCEEDS_TOTAL": lambda r, d: (
        f"Udhaar ({r(d.get('credit_paise', 0))}) can't be more than the total ({r(d.get('total_paise', 0))}). "
        "Please tell me the sale again."
    ),
    "AMOUNTS_DONT_ADD_UP": lambda r, d: (
        f"Cash {r(d.get('cash', 0))} plus UPI {r(d.get('upi', 0))} plus udhaar {r(d.get('credit', 0))} "
        f"doesn't equal the total {r(d.get('total', 0))}. Please tell me the sale again."
    ),
    "UNEXPLAINED_AMOUNT": lambda r, d: (
        f"I'm not sure what {r(d.get('amount_paise', 0))} was for. "
        "Please tell me again with each amount clearly."
    ),
    "CREDIT_REQUIRES_CUSTOMER": lambda r, d: "A walk-in sale must be paid in full. For udhaar, tell me the customer's name.",
    "SALE_TOTAL_NOT_POSITIVE": lambda r, d: "The sale total must be more than zero.",
    "REPAYMENT_NOT_POSITIVE": lambda r, d: "The payment must be more than zero.",
    "REPAYMENT_EXCEEDS_BALANCE": lambda r, d: (
        f"The customer owes only {r(d.get('balance_paise', 0))}, so I can't record "
        f"{r(d.get('amount_paise', 0))}. Tell me the correct amount, or say cancel."
    ),
    "NO_OUTSTANDING_BALANCE": lambda r, d: f"{_who(d, 'This customer')} doesn't owe anything, so there is no payment to record.",
    "CUSTOMER_INACTIVE": lambda r, d: "That customer is inactive, so I can't record anything for them.",
    "CUSTOMER_NOT_FOUND": lambda r, d: "I couldn't find that customer.",
    "CUSTOMER_VERIFICATION_REQUIRED": lambda r, d: "More than one customer has this name. Please verify the customer first.",
    "CREDIT_MISMATCH": lambda r, d: "The udhaar must equal the total minus the cash paid.",
    "UPI_EXCEEDS_TOTAL": lambda r, d: (
        f"UPI ({r(d.get('upi_paise', 0))}) can't be more than the total ({r(d.get('total_paise', 0))}). "
        "Please tell me the sale again."
    ),
    "PAID_EXCEEDS_TOTAL": lambda r, d: (
        f"The amount paid ({r(d.get('paid_paise', 0))}) can't be more than the total "
        f"({r(d.get('total_paise', 0))}). Please tell me the sale again."
    ),
    "INVALID_PAYMENT_METHOD": lambda r, d: "A payment is either cash or UPI.",
    "INVALID_MOBILE": lambda r, d: "That doesn't look like a 10-digit mobile number. Please say it again.",
    "MOBILE_ALREADY_REGISTERED": lambda r, d: "That mobile number is already registered to another customer.",
    "MOBILE_REQUIRED_FOR_DUPLICATE_NAME": lambda r, d: (
        "A customer with this name already exists, so a mobile number is needed to tell them apart."
    ),
    "NAME_REQUIRED": lambda r, d: "Please tell me the name.",
    "NAME_TOO_LONG": lambda r, d: "That name is too long. Please say a shorter name.",
    "NAME_INVALID_CHARACTERS": lambda r, d: "A name can only have letters. Please say it again.",
    "CANONICAL_NAME_NOT_LATIN": lambda r, d: "The saved name must be in English letters. Please say it again.",
    "ALIAS_ALREADY_EXISTS": lambda r, d: "This spelling is already saved.",
    "ALIAS_MATCHES_CANONICAL": lambda r, d: "This spelling is already the customer's saved name.",
}


def error(rupees: Rupees, code: str, details: dict[str, Any]) -> str:
    render = ERRORS.get(code)
    return render(rupees, details) if render else "Sorry, I couldn't do that. Please try again."


# --- Milestone 2C: read-only answers, aliases and registration ---------------------------

ASK_WHICH_CUSTOMER = "Which customer? Tell me their name or mobile number."
QUERY_BUSY = "I can answer that once this one is finished. Say cancel to stop it, or answer the question above."
STILL_WAITING = "The earlier entry is still waiting for you."
NO_HISTORY_SUFFIX = "No transactions yet."
KIND = {"sale": "Sale", "repayment": "Payment", "reversal": "Reversal"}
LABEL = {"cash": "cash", "upi": "UPI", "credit": "udhaar", "balance": "balance"}


def mobile_not_found(mobile: str) -> str:
    return f"No customer has the mobile number {mobile}. Please check the number or tell me the name."


def sold_by_reply(full: str, code: str, first: str) -> str:
    return (
        f"I keep only your shop's own sales, not what {full} ({code}) sells. I can tell you what {first} "
        f'bought from you or how much {first} owes: ask "Show {first}\'s history" or "How much does {first} owe me?".'
    )


def earnings_reply(full: str, code: str, first: str) -> str:
    return (
        f"I don't keep a record of what {full} ({code}) earns. I can tell you how much {first} owes "
        f'you or what {first} bought: ask "How much does {first} owe me?" or "Show {first}\'s history".'
    )


def balance_reply(rupees: Rupees, full: str, code: str, balance: int) -> str:
    if balance > 0:
        return f"{full} ({code}) owes you {rupees(balance)}."
    return f"{full} ({code}) has no outstanding balance ({rupees(0)})."


def history_header(rupees: Rupees, full: str, code: str, shown: int, total: int, balance: int) -> str:
    if total == 0:
        return f"{full} ({code}) has no transactions yet. Balance {rupees(balance)}."
    more = f" (latest {shown} of {total})" if total > shown else ""
    return f"Transactions for {full} ({code}){more}. Balance now {rupees(balance)}:"


def summary_reply(rupees: Rupees, day: str, s: dict) -> str:
    lines = [
        f"Today ({day}):",
        f"Sales {rupees(s['sales_paise'])} ({_n(s['sale_count'], 'sale')}): cash {rupees(s['cash_sales_paise'])}, "
        f"UPI {rupees(s['upi_sales_paise'])}, udhaar {rupees(s['credit_given_paise'])}",
        f"Payments received {rupees(s['repayments_paise'])} ({s['repayment_count']}): "
        f"cash {rupees(s['cash_repayments_paise'])}, UPI {rupees(s['upi_repayments_paise'])}",
        f"Cash collected {rupees(s['cash_collected_paise'])}, UPI collected {rupees(s['upi_collected_paise'])}, "
        f"total collected {rupees(s['total_collected_paise'])}",
        f"Total outstanding {rupees(s['current_outstanding_paise'])} ({_n(s['customers_with_outstanding'], 'customer')})",
    ]
    if s["reversal_count"]:
        lines.append(f"{s['reversal_count']} reversal(s) today are already subtracted.")
    return "\n".join(lines)


# Aliases
ALIAS_WHO = 'Which customer do you mean? Tell me the full name, for example "Ravi Teja is also called Ravi".'
NO_SPELLING_TO_REMEMBER = "There is no new spelling to remember right now."
ALIAS_NOT_SAVED = "OK, I won't remember that spelling. Nothing was saved."
ALIAS_REASK = 'Say "yes" to remember this spelling or "no" to skip it. Nothing is saved until you confirm.'
ALIAS_INVALID = "That spelling can't be saved as a name. Please say it again."


def ask_remember_alias(spellings: str, full: str, code: str) -> str:
    return f'Should I remember "{spellings}" as a name for {full} ({code})? Nothing is saved until you say yes.'


def alias_shared(spelling: str, others: str) -> str:
    return (
        f'Note: "{spelling}" is also a name of {others}, so when you say "{spelling}" I will still '
        "ask which customer you mean."
    )


def alias_exists(spelling: str, full: str) -> str:
    return f'"{spelling}" is already saved for {full}. Nothing to change.'


def alias_saved(spellings: str, full: str) -> str:
    return f'Saved. "{spellings}" now finds {full}.'


def remember_hint(spelling: str) -> str:
    return f'If "{spelling}" is how you say this customer\'s name, say "remember this spelling".'


# Registration
REG_ASK_NAME = "What is the new customer's full name (first name and surname)?"
REG_ASK_MOBILE = 'What is their mobile number? Say "cancel" to stop.'
REG_REASK = (
    'Say "yes" to register this customer or "no" to cancel. To correct it, tell me the mobile number, '
    '"surname Reddy", or the full name again.'
)
REG_CANCELLED = "Cancelled. No customer was registered."


def reg_ask_surname(first: str) -> str:
    return f"What is {first}'s surname?"


def reg_exists(full: str, existing: str) -> str:
    return (
        f"{full} is already registered: {existing}. If this is a different person, tell me their mobile "
        'number to tell them apart. Otherwise say "cancel".'
    )


def reg_mobile_taken(code: str, full: str) -> str:
    return f"That mobile number already belongs to {full} ({code}). Please tell me a different number."


def reg_confirm(first: str, last: str, mobile: str | None, native: str | None) -> str:
    lines = ["Please check the new customer:", f"Name: {first} {last}"]
    if native:
        lines.append(f'(English spelling of "{native}". The original is saved as another name.)')
    lines.append(f"Mobile: {mobile or 'not given'}")
    lines.append('Say "yes" to register or "no" to cancel. Nothing is saved until you confirm.')
    return "\n".join(lines)


def reg_saved(full: str, code: str) -> str:
    return f"Registered {full} as {code}."


def using_new_customer(full: str) -> str:
    return f"Continuing with {full}."


# --- Milestone 2U: UPI (declared by the shopkeeper, never verified) -----------------------

UPI_NOTE = "UPI is recorded as you told me. It is not checked with any bank or UPI app."
CORRECTED = "Updated. The earlier preview was not saved."
CORRECTION_HINT = (
    'Tell me the amount with the method, for example "UPI 400" or "cash 300", or say "no" to cancel.'
)


def ask_remainder(rupees: Rupees, amount: int) -> str:
    return f'{rupees(amount)} is not paid yet. Is it udhaar, or was it paid in cash or by UPI? Say "udhaar", "cash" or "UPI".'


def ask_method(rupees: Rupees, amount: int) -> str:
    return f'Was {rupees(amount)} paid in cash or by UPI? Say "cash" or "UPI".'


# --- Round 3 Module 1: stock questions (read-only) ---------------------------------------
# Quantities come from the backend as text ("4", "2.5"); units are labelled here.

UNIT = {
    "piece": ("piece", "pieces"), "packet": ("packet", "packets"), "kg": ("kg", "kg"),
    "g": ("g", "g"), "litre": ("litre", "litres"), "ml": ("ml", "ml"), "dozen": ("dozen", "dozen"),
    "bag": ("bag", "bags"), "bottle": ("bottle", "bottles"), "box": ("box", "boxes"),
}  # fmt: skip
STOCK_NONE_TRACKED = "No products have stock tracking yet. Add products and their opening stock first."
LOW_STOCK_NONE = "No products are running low."


def stock_line(name: str, qty: str, unit: str, status: str) -> str:
    if status == "untracked":
        return f"{name}: stock is not tracked."
    if status == "out":
        return f"{name}: out of stock."
    label = UNIT[unit][0] if qty == "1" else UNIT[unit][1]
    return f"{name}: {qty} {label} in stock" + (" (low)." if status == "low" else ".")


def stock_header(count: int) -> str:
    return f"Stock of {count} products:"


def low_stock_header(count: int) -> str:
    return f"{count} products are low or out of stock:" if count != 1 else "1 product is low or out of stock:"


def stock_ambiguous(text: str) -> str:
    return f'More than one product is called "{text}":'


def stock_not_found(text: str, suggestions: list[str]) -> str:
    line = f'I could not find a product called "{text}".'
    if suggestions:
        line += " Did you mean: " + ", ".join(suggestions) + "?"
    return line


# --- Round 3 Module 2: purchases, expenses and ambiguous entries (L2) -------------------

AMBIGUOUS_ENTRY = (
    "I could not tell whether this is a sale to a customer, stock you bought, or an expense, so "
    "nothing was saved. Please say it again, for example: \"Ramesh bought goods for 500\" (a sale) "
    "or \"I bought 24 Maggi packets for 300 from the supplier\" (a purchase)."
)


# --- Round 3 Module 2: purchases in the chat and product lines on sales ----------------------
ITEM = "Item"
STOCK_AFTER = "stock after"
CHECK_PURCHASE = "Please check this purchase:"
SUPPLIER = "Supplier"
PURCHASE_TOTAL = "Total"
PAID_NOW = "Paid now"
STILL_TO_PAY = "Still to pay"
PURCHASE_ASK_PRODUCT = "Which product did you buy? Say its name as it is in your product list."
PURCHASE_ASK_QUANTITY = "How much did you buy? Say the quantity, for example \"10 kg\" or \"24\"."
PURCHASE_ASK_TOTAL = "What was the total cost of this purchase?"
PURCHASE_ASK_PAID = "How much did you pay the supplier now? Say \"nothing\" if you haven't paid yet."
CONFIRM_REASK_PURCHASE = 'Say "yes" to save this purchase or "no" to cancel it. Nothing is saved until you confirm.'


def purchase_ask_method(rupees: Rupees, amount: int) -> str:
    return f'Was the {rupees(amount)} paid in cash or by UPI? Say "cash" or "UPI".'


def purchase_product_not_found(words: str) -> str:
    return f'I could not find "{words}" in your product list. Say the product name exactly, or add it on the Products screen first.'


def purchase_saved(rupees: Rupees, total: int, outstanding: int) -> str:
    text = f"Saved the purchase of {rupees(total)}. The stock has been added."
    return text + (f" Still to pay the supplier: {rupees(outstanding)}." if outstanding else "")


ERRORS["PURCHASE_PAID_EXCEEDS_TOTAL"] = lambda r, d: (
    f"The amount paid ({r(d.get('paid_paise', 0))}) can't be more than the purchase total "
    f"({r(d.get('total_paise', 0))}). Please say the amount paid again."
)
ERRORS["PRODUCT_INACTIVE"] = lambda r, d: "That product is no longer active, so nothing was saved."


# --- Round 3 Module 3: expenses in the chat ---------------------------------------------------
CHECK_EXPENSE = "Please check this expense:"
CATEGORY = "For"
AMOUNT_PAID = "Amount paid"
EXPENSE_DATE = "Date"
EXPENSE_CATEGORIES = {
    "rent": "Rent", "electricity": "Electricity", "salary": "Salary", "transport": "Transport",
    "maintenance": "Repairs", "supplies": "Shop supplies", "other": "Other",
}  # fmt: skip
EXPENSE_ASK_CATEGORY = (
    "What was this expense for? Say one of: rent, electricity, salary, transport, repairs, supplies or other."
)
EXPENSE_ASK_AMOUNT = "How much was paid for this expense?"
CONFIRM_REASK_EXPENSE = 'Say "yes" to save this expense or "no" to cancel it. Nothing is saved until you confirm.'


def expense_ask_method(rupees: Rupees, amount: int) -> str:
    return f'Was the {rupees(amount)} paid in cash or by UPI? Say "cash" or "UPI".'


def expense_saved(rupees: Rupees, amount: int, category: str) -> str:
    return f"Saved the expense: {category}, {rupees(amount)}."


# --- Day 2 (D-03): "Paid 200 for transport" -----------------------------------------------------


def expense_or_payment(rupees: Rupees, amount: int | None, category: str) -> str:
    """Asks which of three it was; never guesses (clarification wording correction)."""
    what = " ".join(x for x in (rupees(amount) if amount else "", f"for {category.lower()}" if category else "") if x)
    return (
        f"Was this {what + ' ' if what else ''}a sale (a customer bought from you), a repayment (a customer "
        "paid off udhaar), or an expense (you spent it for the shop)? "
        'Say "sale", "repayment" or "expense". Nothing has been saved.'
    )


CORRECTION_HINT_EXPENSE = 'Say one change at a time, for example "300", "UPI" or "transport", or say "no" to cancel.'


# --- Business Brain (Day 2, Phase 3): read-only whole-shop answers ------------------------------
BRAIN_PERIOD_UNSUPPORTED = "I can answer that for today or this week only. Nothing was saved."
BRAIN_OUTSTANDING_NONE = "No customer owes you anything right now."
BRAIN_PROFIT_REASONS = {
    "no_costing_method": "no method for the cost of goods sold has been set up",
    "no_sales": "there are no confirmed sales in this period",
    "sales_without_product_lines": "{count} sale(s) were recorded without products",
    "stock_without_recorded_cost": "{count} product(s) sold have stock without a recorded cost",
}


def brain_period(kind: str, start: str, end: str) -> str:
    return f"today ({end})" if kind == "day" else f"this week ({start} – {end})"


def brain_sales_reply(rupees: Rupees, label: str, d: dict) -> str:
    lines = [
        f"Sales {label}: {rupees(d['net_sales_paise'])} ({_n(d['sale_count'], 'sale')}): cash "
        f"{rupees(d['net_cash_sales_paise'])}, UPI {rupees(d['net_upi_sales_paise'])}, udhaar "
        f"{rupees(d['net_credit_given_paise'])}",
        f"Payments received {rupees(d['net_repayments_paise'])}.",
    ]
    if d["reversal_count"]:
        lines.append(f"{d['reversal_count']} reversal(s) are already subtracted.")
    return "\n".join(lines)


def brain_expenses_reply(rupees: Rupees, label: str, d: dict, categories: list[tuple[str, int]]) -> str:
    if not d["total_expenses_paise"] and not d["expense_count"]:
        lines = [f"No expenses recorded {label}."]
    else:
        lines = [f"Expenses {label}: {rupees(d['total_expenses_paise'])} ({d['expense_count']}): cash "
                 f"{rupees(d['cash_expenses_paise'])}, UPI {rupees(d['upi_expenses_paise'])}"]
        if categories:
            lines.append("By category: " + ", ".join(f"{name} {rupees(v)}" for name, v in categories))
    if d["total_paid_to_suppliers_paise"]:
        lines.append(f"Paid to suppliers at purchase time {rupees(d['total_paid_to_suppliers_paise'])}: "
                     "stock bought, not counted as an expense.")
    return "\n".join(lines)


def brain_money_reply(rupees: Rupees, label: str, d: dict) -> str:
    return "\n".join([
        f"Money {label}: collected cash {rupees(d['cash_collected_paise'])}, UPI {rupees(d['upi_collected_paise'])} "
        f"(total {rupees(d['total_collected_paise'])})",
        f"Expenses {rupees(d['total_expenses_paise'])}, paid to suppliers {rupees(d['total_paid_to_suppliers_paise'])}",
        f"Recorded net movement {rupees(d['net_total_movement_paise'])}. This is not cash in hand.",
    ])


def _without(n: int) -> str:
    return f"\n{n} sale(s) were recorded without products and are not included." if n else ""


def brain_best_reply(rupees: Rupees, label: str, top: list[tuple[str, int, str]], without: int) -> str:
    items = ", ".join(f"{name} {rupees(v)} ({qty})" for name, v, qty in top)
    head = f"Best sellers {label} (a tie, by sales value): " if len(top) > 1 else f"Best seller {label} (by sales value): "
    return head + items + _without(without)


def brain_best_none(label: str, without: int) -> str:
    return f"There are no confirmed sales with products {label}, so I can't say which product sold the most." + _without(without)


def brain_outstanding_reply(rupees: Rupees, total: int, count: int, top: list[tuple[str, int]]) -> str:
    owed = ", ".join(f"{name} {rupees(v)}" for name, v in top)
    return f"Customers owe you {rupees(total)} in total ({_n(count, 'customer')}). Highest: {owed}"


def brain_profit_reply(label: str, reasons: list[tuple[str, int | None]]) -> str:
    why = "; ".join(BRAIN_PROFIT_REASONS[code].format(count=n) for code, n in reasons)
    return (f"I can't calculate your profit {label}: the cost of the goods you sold isn't recorded reliably "
            f"({why}). Purchases are stock bought, not the cost of goods sold, so I don't use them as profit.")


# --- Day 2: Shop-specific Memory (product aliases, what I remember, forget) ---------------------
MEMORY_NOT_SAVED = "OK, I won't remember that. Nothing was saved."
MEMORY_REASK = 'Say "yes" to remember it or "no" to skip it. Nothing is saved until you confirm.'
MEMORY_ALIAS_INVALID = "That can't be saved as a product name. Please say it again."
MEMORY_PRODUCT_GONE = "That product is no longer active, so nothing was saved."
MEMORY_NONE = 'I don\'t remember any names yet. Teach me one, for example "noodles means Maggi".'
FORGET_KEPT = "OK, I will keep remembering it. Nothing was removed."
FORGET_REASK = 'Say "yes" to forget it or "no" to keep it. Nothing is removed until you confirm.'


def ask_memory_alias(alias: str, product: str, code: str) -> str:
    return (f'Should I remember "{alias}" as a name for {product} ({code})? '
            'Say "yes" to save it or "no" to skip. Nothing is saved until you say yes.')


def memory_alias_taken(alias: str, other: str) -> str:
    return (f'"{alias}" is already a name of another product ({other}), so I can\'t use it for this one: '
            "one name must find one product. Nothing was saved.")


def memory_alias_saved(alias: str, product: str) -> str:
    return f'Saved. I will remember that "{alias}" means {product}.'


def memory_alias_exists(alias: str, product: str) -> str:
    return f'I already remember "{alias}" as {product}. Nothing to change.'


def memory_alias_is_product(alias: str, product: str) -> str:
    return f'"{alias}" is the name of another product ({product}), so I can\'t use it for this one. Nothing was saved.'


def memory_alias_command(alias: str) -> str:
    return f'"{alias}" is a word I use for answers, payments or amounts, so it can\'t be a product name. Nothing was saved.'


def memory_product_not_found(text: str, suggestions: list[str]) -> str:
    line = f'I could not find a product called "{text}", so nothing was saved.'
    if suggestions:
        line += " Did you mean: " + ", ".join(suggestions) + "? Say it again with the exact name."
    return line


def memory_product_ambiguous(text: str, names: str) -> str:
    return f'More than one product is called "{text}": {names}. Say it again with the exact product name. Nothing was saved.'


def memory_header(products: int, customers: int) -> str:
    return f"I remember {products} product name(s) and {customers} customer spelling(s):"


def memory_product_line(alias: str, product: str, code: str) -> str:
    return f'"{alias}" → {product} ({code})'


def memory_customer_line(alias: str, full: str, code: str) -> str:
    return f'"{alias}" → {full} ({code}), customer'


def memory_more(count: int) -> str:
    return f"…and {count} more."


def ask_forget(alias: str, owners: str) -> str:
    return (f'Should I forget "{alias}" ({owners})? Say "yes" to forget it or "no" to keep it. '
            "Nothing is removed until you say yes.")


def forget_none(alias: str) -> str:
    return f'I don\'t remember "{alias}" as a name. Nothing to forget.'


def forgot(alias: str) -> str:
    return f'Done. I have forgotten "{alias}".'
