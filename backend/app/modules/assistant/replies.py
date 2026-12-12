"""Reply rendering in English, Hindi or Telugu. All money text is built here from integer paise."""

from types import ModuleType
from typing import Any

from app.core.quantity import format_quantity
from app.modules.assistant.locales import en, hi, te

LOCALES: dict[str, ModuleType] = {"en": en, "hi": hi, "te": te}


def locale(language: str) -> ModuleType:
    return LOCALES.get(language, en)


def rupees(paise: int) -> str:
    """Indian digit grouping: 12505050 → ₹1,25,050.50."""
    negative = paise < 0
    paise = abs(paise)
    whole, fraction = divmod(paise, 100)
    digits = str(whole)
    if len(digits) > 3:
        head, tail = digits[:-3], digits[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        digits = ",".join(groups + [tail])
    text = f"₹{digits}" + (f".{fraction:02d}" if fraction else "")
    return f"−{text}" if negative else text


def evidence_line(t: ModuleType, field: str, ev: dict[str, Any]) -> str:
    amount = rupees(int(ev["paise"]))
    if ev["source"] == "derived":
        # Backend-generated formulas ("total − cash") are shown in the reply language.
        return f"{t.FIELD[field]} {amount} ({t.calculated(t.FORMULAS.get(ev['text'], ev['text']))})"
    if ev["source"] == "answer":
        return f"{t.FIELD[field]} {amount} ({t.your_answer(ev['text'])})"
    if ev["source"] == "model":
        # The amount is in the message; its role was understood by the LLM (2D).
        return f"{t.FIELD[field]} {amount} ({t.understood(ev['text'])})"
    return f"{t.FIELD[field]} {amount} ({t.from_words(ev['text'])})"


def preview(language: str, kind: str, preview: dict[str, Any], evidence: dict[str, Any]) -> str:
    t = locale(language)
    customer = preview.get("customer")
    lines = [t.CHECK_SALE if kind == "sale" else t.CHECK_PAYMENT]
    lines.append(f"{t.CUSTOMER}: {customer['full_name']} ({customer['code']})" if customer else f"{t.CUSTOMER}: {t.WALK_IN}")
    upi = False
    if kind == "sale":
        # Previews saved before 2U have no "upi" evidence; they were cash and credit only.
        for field in ("total", "cash", "upi", "credit"):
            if field in evidence:
                lines.append(evidence_line(t, field, evidence[field]))
        upi = int(preview.get("upi_paise") or 0) > 0
        for item in preview.get("lines") or []:  # Round 3 Module 2: product lines
            product = item["product"]
            text = f"{t.ITEM}: {product['name']} {format_quantity(item['quantity_milli'])} {product['unit']}"
            if item.get("stock_after_milli") is not None:
                text += f" ({t.STOCK_AFTER} {format_quantity(item['stock_after_milli'])} {product['unit']})"
            lines.append(text)
    else:
        method = preview.get("method") or "cash"
        label = "repayment_upi" if method == "upi" else "repayment"
        lines.append(evidence_line(t, label, evidence["repayment"]))
        upi = method == "upi"
    if preview.get("balance_before_paise") is not None:
        lines.append(
            f"{t.BALANCE}: {rupees(preview['balance_before_paise'])} → {rupees(preview['balance_after_paise'])}"
        )
    if upi:
        lines.append(t.UPI_NOTE)  # declared by the shopkeeper, never verified
    lines.append(t.CONFIRM_REASK if kind == "sale" else t.CONFIRM_REASK_PAYMENT)
    return "\n".join(lines)


def error(language: str, code: str, details: dict[str, Any]) -> str:
    return locale(language).error(rupees, code, details)


def history_line(language: str, item: dict[str, Any], day: str) -> str:
    """One ledger row of a history answer, built from the backend's integer amounts."""
    t = locale(language)
    kind = item["kind"]
    after = f"{t.LABEL['balance']} {rupees(item['balance_after_paise'])}"
    if kind == "sale":
        parts = [f"{t.LABEL['cash']} {rupees(item['cash_paise'])}"]
        if item.get("upi_paise"):
            parts.append(f"{t.LABEL['upi']} {rupees(item['upi_paise'])}")
        parts.append(f"{t.LABEL['credit']} {rupees(item['credit_paise'])}")
        detail = f"{t.KIND['sale']} {rupees(item['total_paise'])} ({', '.join(parts)})"
    elif kind == "repayment":
        method = t.LABEL["upi"] if item.get("repayment_method") == "upi" else t.LABEL["cash"]
        detail = f"{t.KIND['repayment']} {rupees(item['repayment_paise'])} ({method})"
    else:
        detail = f"{t.KIND['reversal']} #{item['reverses_id']} ({rupees(item['balance_delta_paise'])})"
    return f"{day}: {detail} → {after}"
