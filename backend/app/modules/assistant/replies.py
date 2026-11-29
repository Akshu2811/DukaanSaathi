"""Reply rendering in English, Hindi or Telugu. All money text is built here from integer paise."""

from types import ModuleType
from typing import Any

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
    return f"{t.FIELD[field]} {amount} ({t.from_words(ev['text'])})"


def preview(language: str, kind: str, preview: dict[str, Any], evidence: dict[str, Any]) -> str:
    t = locale(language)
    customer = preview.get("customer")
    fields = ("total", "cash", "credit") if kind == "sale" else ("repayment",)
    lines = [t.CHECK_SALE if kind == "sale" else t.CHECK_PAYMENT]
    lines.append(f"{t.CUSTOMER}: {customer['full_name']} ({customer['code']})" if customer else f"{t.CUSTOMER}: {t.WALK_IN}")
    for field in fields:
        lines.append(evidence_line(t, field, evidence[field]))
    if preview.get("balance_before_paise") is not None:
        lines.append(
            f"{t.BALANCE}: {rupees(preview['balance_before_paise'])} → {rupees(preview['balance_after_paise'])}"
        )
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
        detail = (
            f"{t.KIND['sale']} {rupees(item['total_paise'])} ({t.LABEL['cash']} {rupees(item['cash_paise'])}, "
            f"{t.LABEL['credit']} {rupees(item['credit_paise'])})"
        )
    elif kind == "repayment":
        detail = f"{t.KIND['repayment']} {rupees(item['repayment_paise'])}"
    else:
        detail = f"{t.KIND['reversal']} #{item['reverses_id']} ({rupees(item['balance_delta_paise'])})"
    return f"{day}: {detail} → {after}"
