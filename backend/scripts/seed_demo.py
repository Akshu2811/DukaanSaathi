"""Fill one EMPTY shop with demonstration data (for a demo or a mentor's first visit).

    python scripts/seed_demo.py --username <owner of the shop>

Create the shop first (sign-up, or `scripts/manage_users.py create-shop`). The script refuses a
shop that already has a customer, a product or a ledger row, so it can never touch real data.

Everything goes through the same services as the app (customers, products, inventory, purchases,
ledger, expenses), with `now` set in the past, so the rules, the audit log and the stock checks all
apply. Nothing is written with raw SQL. The data is invented: four customers with Telugu and Hindi
spellings, six products with other names and cost prices, opening stock, then daily sales (some on
udhaar, some by UPI) from the first day of the month five months ago until today, weekly purchases
that top the stock up (at month-specific buying prices), repayments, monthly expenses and one
reversed sale. The months differ on purpose, so "My Business Performance" has something to explain:
a slow month with a repair bill (a loss), a month when oil cost more to buy, and a busy festival
month.
"""

import argparse
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import func, select  # noqa: E402

import app.main  # noqa: E402,F401  (registers every table, as the app does)
from app.core.config import Settings, get_settings  # noqa: E402
from app.core.db import create_db_engine, create_session_factory  # noqa: E402
from app.modules.auth.models import User  # noqa: E402
from app.modules.customers import service as customers  # noqa: E402
from app.modules.customers.models import Customer  # noqa: E402
from app.modules.customers.schemas import CustomerCreate  # noqa: E402
from app.modules.expenses import service as expenses  # noqa: E402
from app.modules.inventory import service as inventory  # noqa: E402
from app.modules.inventory.lines import LineSpec  # noqa: E402
from app.modules.ledger import service as ledger  # noqa: E402
from app.modules.ledger.models import LedgerTransaction  # noqa: E402
from app.modules.products import service as products  # noqa: E402
from app.modules.products.models import Product  # noqa: E402
from app.modules.products.schemas import ProductCreate  # noqa: E402
from app.modules.purchases import service as purchases  # noqa: E402

HISTORY_MONTHS = 5  # full months before the current one

CUSTOMERS = [  # first, last, mobile, other spellings of the first name
    ("Ramesh", "Kumar", "9876500001", ["రమేష్", "रमेश"]),
    ("Lakshmi", "Devi", "9876500002", ["లక్ష్మి", "लक्ष्मी"]),
    ("Suresh", "Reddy", "9876500003", ["సురేష్", "सुरेश"]),
    ("Anil", "Sharma", "9876500004", ["అనిల్", "अनिल"]),
]

PRODUCTS = [  # name, unit, price, cost price (paise), low-stock level, opening stock, other names
    ("Rice", "kg", 5500, 4700, 20_000, 120_000, ["biyyam", "బియ్యం", "chawal", "चावल"]),
    ("Sugar", "kg", 4500, 4000, 10_000, 30_000, ["chakkera", "చక్కెర", "cheeni", "चीनी"]),
    ("Maggi", "packet", 1400, 1150, 20_000, 90_000, ["noodles", "నూడుల్స్"]),
    ("Toor Dal", "kg", 14_000, 11_800, 5_000, 25_000, ["kandi pappu", "కంది పప్పు", "arhar dal"]),
    ("Sunflower Oil", "litre", 15_000, 13_200, 5_000, 20_000, ["oil", "నూనె", "tel", "तेल"]),
    ("Milk", "packet", 3000, 2650, 10_000, 40_000, ["paalu", "పాలు", "doodh", "दूध"]),
]

# One day's sales: (customer or None for walk-in, [(product, quantity)], cash share, UPI share).
# The shares are of the total, in percent; the rest is udhaar (only for a named customer).
DAY_SALES = [
    (None, [("Maggi", 6), ("Milk", 2)], 100, 0),
    ("Ramesh", [("Rice", 5), ("Toor Dal", 1)], 40, 0),
    (None, [("Sugar", 2), ("Sunflower Oil", 1)], 0, 100),
    ("Lakshmi", [("Rice", 3), ("Maggi", 4)], 0, 0),
    ("Suresh", [("Sunflower Oil", 1), ("Sugar", 1)], 100, 0),
    (None, [("Milk", 3)], 100, 0),
]

# How each month differs, by months before the current one (0 = this month).
# walk_in: quantity multiplier for walk-in sales (0 = only every other day); buy: buying price in
# percent of the cost price, per product (others 100); extra: one-off expenses that month.
MONTHS = {
    5: {"walk_in": 1, "buy": {}, "extra": []},
    4: {"walk_in": 1, "buy": {"Rice": 98}, "extra": [(14, "supplies", 40_000, "cash")]},
    3: {"walk_in": 0, "buy": {}, "extra": [(12, "maintenance", 350_000, "cash")]},  # slow month, fridge repair
    2: {"walk_in": 1, "buy": {"Sunflower Oil": 112, "Toor Dal": 106}, "extra": []},  # oil cost more to buy
    1: {"walk_in": 2, "buy": {"Sunflower Oil": 101}, "extra": [(20, "salary", 150_000, "upi")]},  # festival month
    0: {"walk_in": 1, "buy": {}, "extra": []},
}
# Every month: (day of month, category, amount, method).
MONTHLY_EXPENSES = [(1, "rent", 200_000, "cash"), (10, "electricity", 110_000, "upi"), (18, "transport", 30_000, "cash")]
STOCK_DAYS = 8  # a weekly purchase tops stock up to this many days of the busiest selling


def _first_of_month(day: date, back: int) -> date:
    index = day.year * 12 + day.month - 1 - back
    return date(index // 12, index % 12 + 1, 1)


def run(argv: list[str], settings: Settings | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fill one empty DukaanSaathi shop with demonstration data.")
    parser.add_argument("--username", required=True, help="An owner of the shop to fill.")
    args = parser.parse_args(argv)
    settings = settings or get_settings()
    zone = ZoneInfo(settings.business_timezone)
    factory = create_session_factory(create_db_engine(settings.database_url))
    with factory() as db:
        user = db.scalar(select(User).where(User.username == args.username))
        if user is None:
            print(f"No user named '{args.username}'.", file=sys.stderr)
            return 2
        shop = user.shop_id
        for model in (Customer, Product, LedgerTransaction):
            if db.scalar(select(func.count()).select_from(model).where(model.shop_id == shop)):
                print("This shop already has data. The demo data is only for an empty shop.", file=sys.stderr)
                return 2
        db.rollback()

        today = datetime.now(zone).date()
        first_day = _first_of_month(today, HISTORY_MONTHS)
        keys = iter(f"seed-demo-{n:05d}" for n in range(1, 100_000))

        def at(day: date, hour: int, minute: int = 0) -> datetime:
            local = datetime.combine(day, time(hour, minute), zone)
            return min(local, datetime.now(zone)).astimezone(ZoneInfo("UTC"))

        def months_back(day: date) -> int:
            return (today.year * 12 + today.month) - (day.year * 12 + day.month)

        start = at(first_day, 7)
        people: dict[str, int] = {}
        for first, last, mobile, spellings in CUSTOMERS:
            customer, _ = customers.register_customer(
                db, shop, CustomerCreate(first_name=first, last_name=last, mobile=mobile), start
            )
            people[first] = customer.id
            for spelling in spellings:
                customers.add_alias(db, shop, customer.id, "first", spelling, start)

        goods: dict[str, tuple[int, int, int]] = {}  # name -> (id, price, cost price)
        stock: dict[str, int] = {}  # what the script expects on the shelf, in thousandths
        for name, unit, price, cost, low, opening, names in PRODUCTS:
            product = products.create_product(
                db, shop,
                ProductCreate(name=name, unit=unit, selling_price_paise=price, cost_price_paise=cost,
                              low_stock_threshold_milli=low),
                start,
            )
            db.commit()
            goods[name] = (product.id, price, cost)
            stock[name] = opening
            for other in names:
                products.add_alias(db, shop, product.id, other, start)
            inventory.record_adjustment(
                db, shop, product_id=product.id, kind="opening", quantity_milli=opening,
                idempotency_key=next(keys), now=start,
            )

        # The most each product can sell in a day (busiest month), to size the weekly purchase.
        busiest = {name: 0 for name in goods}
        for who, items, _cash, _upi in DAY_SALES:
            for name, quantity in items:
                busiest[name] += quantity * 1000 * (2 if who is None else 1)

        owed = dict.fromkeys(people, 0)
        counts = {"sales": 0, "purchases": 0, "repayments": 0, "expenses": 0}
        reversed_one = False
        day = first_day
        number = 0
        while day <= today:
            month = MONTHS[months_back(day)]
            if number % 7 == 0:  # weekly purchase before the shop opens
                lines = []
                for name, (product_id, _price, cost) in goods.items():
                    need = STOCK_DAYS * busiest[name] - stock[name]
                    quantity = max(0, need // 1000) * 1000
                    if quantity:
                        unit_cost = cost * month["buy"].get(name, 100) // 100
                        lines.append(LineSpec(product_id, quantity, unit_cost * quantity // 1000))
                        stock[name] += quantity
                if lines:
                    total = sum(line.line_total_paise for line in lines)
                    paid = total if counts["purchases"] % 3 else total // 2 // 100 * 100
                    purchases.record_purchase(
                        db, shop, lines=lines, total_paise=None, paid_paise=paid,
                        paid_method="upi" if paid == total else "cash",
                        supplier_name="Sharma Traders" if counts["purchases"] % 2 else "Sri Lakshmi Agencies",
                        purchased_on=day, note=None, idempotency_key=next(keys), now=at(day, 7), today=today,
                    )
                    counts["purchases"] += 1
            for index, (who, items, cash_share, upi_share) in enumerate(DAY_SALES):
                if who is not None and (number + index) % 3 == 0:
                    continue  # not every customer comes every day
                factor = 1
                if who is None:
                    if month["walk_in"] == 0 and (number + index) % 2 == 0:
                        continue  # a slow month: fewer walk-in customers
                    factor = max(1, month["walk_in"])
                lines = [LineSpec(goods[n][0], q * factor * 1000, goods[n][1] * q * factor) for n, q in items]
                total = sum(line.line_total_paise for line in lines)
                cash = total * cash_share // 100 // 100 * 100
                upi = total * upi_share // 100 // 100 * 100
                result = ledger.record_sale(
                    db, shop, customer_id=people[who] if who else None, total_paise=total, cash_paise=cash,
                    upi_paise=upi, credit_paise=total - cash - upi, note=None, idempotency_key=next(keys),
                    now=at(day, 9 + index, 10 * index), identity_confirmed=True, lines=lines,
                )
                for n, q in items:
                    stock[n] -= q * factor * 1000
                if who is not None:
                    owed[who] += total - cash - upi
                counts["sales"] += 1
                if not reversed_one and months_back(day) == 2 and day.day >= 15 and who is None:
                    # Entered twice by mistake and undone the same evening: the stock comes back.
                    ledger.record_reversal(
                        db, shop, transaction_id=result.transaction.id, reason="Entered twice",
                        idempotency_key=next(keys), now=at(day, 20),
                    )
                    for n, q in items:
                        stock[n] += q * factor * 1000
                    reversed_one = True
            if day.day in (6, 20):
                for who, method in (("Ramesh", "cash"), ("Lakshmi", "upi")):
                    amount = owed[who] * 3 // 4 // 100 * 100
                    if amount > 0:
                        ledger.record_repayment(
                            db, shop, customer_id=people[who], amount_paise=amount, note=None,
                            idempotency_key=next(keys), now=at(day, 18), identity_confirmed=True, method=method,
                        )
                        owed[who] -= amount
                        counts["repayments"] += 1
            for when, category, amount, method in MONTHLY_EXPENSES + month["extra"]:
                if day.day == when:
                    expenses.record_expense(
                        db, shop, category=category, amount_paise=amount, paid_method=method, spent_on=day,
                        note=None, idempotency_key=next(keys), now=at(day, 19), today=today,
                    )
                    counts["expenses"] += 1
            day += timedelta(days=1)
            number += 1
        print(f"Shop {shop}: {len(people)} customers, {len(goods)} products, {counts['sales']} sales from "
              f"{first_day.isoformat()} to {today.isoformat()}, {counts['repayments']} repayments, "
              f"{counts['purchases']} purchases, {counts['expenses']} expenses, 1 reversed sale.")
    return 0


if __name__ == "__main__":
    raise SystemExit(run(sys.argv[1:]))
