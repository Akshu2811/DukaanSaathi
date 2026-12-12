"""Read-only stock answers for the chat (Round 3 Module 1).

"How many Maggi packets are left?", "Which products are running low?", "Show stock". The
product is found only by an exact match on its name or a confirmed alias (products.resolve);
several matches are all listed, and similar names are offered as suggestions, never chosen.
Nothing is written: every number comes from the stock movements (inventory.stock).
"""

from typing import TYPE_CHECKING, Any

from app.core.quantity import format_quantity
from app.modules.assistant.nlu.requests import QueryRequest
from app.modules.inventory.stock import stock_levels
from app.modules.products import service as products
from app.modules.products.models import Product

if TYPE_CHECKING:
    from app.modules.assistant.dialogue import Turn

LIST_LIMIT = 10


def _item(product: Product, stock: int) -> dict[str, Any]:
    status = products.stock_status(product, stock)
    return {
        "id": product.id,
        "code": product.code,
        "name": product.name,
        "unit": product.unit,
        "track_stock": product.track_stock,
        "stock_milli": stock if product.track_stock else None,
        "stock_status": status,
        "low_stock_threshold_milli": product.low_stock_threshold_milli,
    }


def _line(turn: "Turn", item: dict[str, Any]) -> str:
    qty = format_quantity(item["stock_milli"] or 0)
    return turn.t.stock_line(item["name"], qty, item["unit"], item["stock_status"])


def answer(turn: "Turn", request: QueryRequest) -> None:
    t = turn.t
    if request.kind == "low_stock":
        rows = products.low_stock(turn.db, turn.shop_id)
        items = [_item(p, s) for p, s in rows[:LIST_LIMIT]]
        turn.result = {"type": "low_stock", "total_count": len(rows), "products": items}
        if not rows:
            turn.say(t.LOW_STOCK_NONE)
            return
        turn.say("\n".join([t.low_stock_header(len(rows))] + [_line(turn, i) for i in items]))
        return

    if not request.product_words:  # "Show stock": every stock-tracked product
        rows = [(p, s) for p, s in products.list_products(turn.db, turn.shop_id) if p.track_stock]
        items = [_item(p, s) for p, s in rows[:LIST_LIMIT]]
        turn.result = {"type": "stock", "query": None, "total_count": len(rows), "products": items, "suggestions": []}
        if not rows:
            turn.say(t.STOCK_NONE_TRACKED)
            return
        turn.say("\n".join([t.stock_header(len(rows))] + [_line(turn, i) for i in items]))
        return

    match = products.resolve(turn.db, turn.shop_id, request.product_words)
    levels = stock_levels(turn.db, turn.shop_id, [p.id for p in match.products])
    items = [_item(p, levels.get(p.id, 0)) for p in match.products]
    suggestions = [{"id": p.id, "code": p.code, "name": p.name, "unit": p.unit} for p in match.suggestions]
    turn.result = {
        "type": "stock",
        "query": match.query,
        "total_count": len(items),
        "products": items,
        "suggestions": suggestions,
    }
    if match.status == "not_found":
        turn.say(t.stock_not_found(match.query, [s["name"] for s in suggestions]))
    elif match.status == "ambiguous":
        turn.say("\n".join([t.stock_ambiguous(match.query)] + [_line(turn, i) for i in items]))
    else:
        turn.say(_line(turn, items[0]))
