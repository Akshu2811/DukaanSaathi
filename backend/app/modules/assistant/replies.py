"""Reply rendering. All text that mentions money is built here from integer paise."""

from typing import Any

from app.modules.assistant.locales import en

_FIELD_LABEL = {"total": "Total", "cash": "Cash paid", "credit": "Udhaar (credit)"}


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


def evidence_line(field: str, ev: dict[str, Any]) -> str:
    amount = rupees(int(ev["paise"]))
    if ev["source"] == "derived":
        return f"{_FIELD_LABEL[field]} {amount} (calculated: {ev['text']})"
    if ev["source"] == "answer":
        return f'{_FIELD_LABEL[field]} {amount} (your answer: "{ev["text"]}")'
    return f'{_FIELD_LABEL[field]} {amount} (from "{ev["text"]}")'


def preview(preview: dict[str, Any], evidence: dict[str, Any]) -> str:
    customer = preview.get("customer")
    lines = ["Please check this sale:"]
    lines.append(
        f"Customer: {customer['full_name']} ({customer['code']})" if customer else "Customer: walk-in"
    )
    for field in ("total", "cash", "credit"):
        lines.append(evidence_line(field, evidence[field]))
    if preview.get("balance_before_paise") is not None:
        lines.append(
            f"Balance: {rupees(preview['balance_before_paise'])} → {rupees(preview['balance_after_paise'])}"
        )
    lines.append(en.CONFIRM_REASK)
    return "\n".join(lines)


def error(code: str, details: dict[str, Any]) -> str:
    return en.error(rupees, code, details)
