"""English reply templates. Amounts are always formatted by the backend, never by an LLM."""

from collections.abc import Callable
from typing import Any

HELP = (
    'I can record sales for you. For example: "Ramesh bought goods for 500, paid 200 cash", '
    '"sale to Ramesh 500 fully paid", "Ramesh took goods worth 500 on credit" or "cash sale of 120".'
)
ONLY_ENGLISH = (
    "Sorry, right now I only understand English sales. Telugu and Hindi are coming next. "
    "You can still use the Sale and Payment screens in any language."
)
REPAYMENT_NOT_YET = (
    "Recording payments in the chat is coming soon. Please use the Payment screen for now."
)
QUERY_NOT_YET = (
    "Balances, history and summaries in the chat are coming soon. Please use the Customers, "
    "History or Home screens for now."
)
UPI_NOT_SUPPORTED = (
    "UPI payments are not supported yet, so I won't record any UPI amount. "
    "I'll only record cash and udhaar (credit)."
)
ASK_CUSTOMER = 'Who is the customer? Tell me their name, or say "walk-in" for a cash sale without a customer.'
ASK_TOTAL = "How much was the total sale?"
ASK_TOTAL_UNCLEAR = "I'm not sure which amount is which. How much was the total sale?"
ASK_CASH = "How much was paid now in cash? Say 0 if it is all on credit (udhaar)."
CONFIRM_REASK = 'Say "yes" to save this sale or "no" to cancel it. Nothing is saved until you confirm.'
CANCELLED = "Cancelled. Nothing was saved."
NOTHING_TO_CANCEL = "There is nothing to cancel."
EXPIRED = "That preview expired, so nothing was saved. Please tell me the sale again."
NOTHING_TO_CONFIRM = "There is nothing waiting for confirmation."
SUPERSEDED = "I replaced the previous preview with this new sale. Nothing was saved from it."
START_OVER = "Let's start over. Tell me the sale again, or use the Sale screen."
DIDNT_UNDERSTAND = "Sorry, I didn't understand that."
ALREADY_SAVED = "This sale was already saved."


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
        f'I couldn\'t find a customer named {first}. Check the spelling and tell me the name again, '
        f'say "walk-in", or register them on the Customers screen.'
    )


def verify_namesake(full: str, code: str, mobile: str | None) -> str:
    return (
        f"More than one customer is named {full}. Is this the right one: {full}, {code}, "
        f"mobile {mobile or 'not saved'}? Tap to confirm before I continue."
    )


def saved(rupees: Callable[[int], str], full: str | None, balance: int | None) -> str:
    if full is None:
        return "Saved the walk-in sale."
    return f"Saved. {full}'s balance is now {rupees(balance or 0)}."


ERRORS: dict[str, Callable[[Callable[[int], str], dict[str, Any]], str]] = {
    "CASH_EXCEEDS_TOTAL": lambda r, d: (
        f"Cash paid ({r(d.get('cash_paise', 0))}) can't be more than the total ({r(d.get('total_paise', 0))}). "
        "Please tell me the sale again."
    ),
    "CREDIT_EXCEEDS_TOTAL": lambda r, d: (
        f"Udhaar ({r(d.get('credit_paise', 0))}) can't be more than the total ({r(d.get('total_paise', 0))}). "
        "Please tell me the sale again."
    ),
    "AMOUNTS_DONT_ADD_UP": lambda r, d: (
        f"Cash {r(d.get('cash', 0))} plus udhaar {r(d.get('credit', 0))} doesn't equal the total "
        f"{r(d.get('total', 0))}. Please tell me the sale again."
    ),
    "UNEXPLAINED_AMOUNT": lambda r, d: (
        f"I'm not sure what {r(d.get('amount_paise', 0))} was for. "
        "Please tell me the sale again with the total and the cash paid."
    ),
    "CREDIT_REQUIRES_CUSTOMER": lambda r, d: (
        "A walk-in sale must be paid in full. For udhaar, tell me the customer's name."
    ),
    "SALE_TOTAL_NOT_POSITIVE": lambda r, d: "The sale total must be more than zero.",
    "CUSTOMER_INACTIVE": lambda r, d: "That customer is inactive, so I can't record a sale for them.",
    "CUSTOMER_NOT_FOUND": lambda r, d: "I couldn't find that customer.",
    "CUSTOMER_VERIFICATION_REQUIRED": lambda r, d: (
        "More than one customer has this name. Please verify the customer first."
    ),
    "CREDIT_MISMATCH": lambda r, d: "The udhaar must equal the total minus the cash paid.",
    "INVALID_MOBILE": lambda r, d: "That doesn't look like a 10-digit mobile number. Please say it again.",
}


def error(rupees: Callable[[int], str], code: str, details: dict[str, Any]) -> str:
    render = ERRORS.get(code)
    return render(rupees, details) if render else "Sorry, I couldn't do that. Please try again."
