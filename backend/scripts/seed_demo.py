"""Fill one EMPTY shop with demonstration data (for a demo or a mentor's first visit).

    python scripts/seed_demo.py --username <owner of the shop>

Create the shop first (sign-up, or `scripts/manage_users.py create-shop`). The script refuses a
shop that already has a customer, a product or a ledger row, so it can never touch real data.

Everything goes through the same services as the app (customers, products, inventory, purchases,
ledger, expenses), with `now` set to the past nine days, so the rules, the audit log and the stock
checks all apply. Nothing is written with raw SQL. The data is invented: four customers with Telugu
and Hindi spellings, six products with other names, opening stock, one purchase, daily sales (some
on udhaar, some by UPI), two repayments and three expenses.
"""

import argparse
import sys
from datetime import datetime, time, timedelta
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

DAYS = 9

CUSTOMERS = [  # first, last, mobile, other spellings of the first name
    ("Ramesh", "Kumar", "9876500001", ["రమేష్", "रमेश"]),
    ("Lakshmi", "Devi", "9876500002", ["లక్ష్మి", "लक्ष्मी"]),
    ("Suresh", "Reddy", "9876500003", ["సురేష్", "सुरेश"]),
    ("Anil", "Sharma", "9876500004", ["అనిల్", "अनिल"]),
]

PRODUCTS = [  # name, unit, price (paise), low-stock level, opening stock, other names
    ("Rice", "kg", 5500, 20_000, 120_000, ["biyyam", "బియ్యం", "chawal", "चावल"]),
    ("Sugar", "kg", 4500, 10_000, 30_000, ["chakkera", "చక్కెర", "cheeni", "चीनी"]),
    ("Maggi", "packet", 1400, 20_000, 90_000, ["noodles", "నూడుల్స్"]),
    ("Toor Dal", "kg", 14_000, 5_000, 25_000, ["kandi pappu", "కంది పప్పు", "arhar dal"]),
    ("Sunflower Oil", "litre", 15_000, 5_000, 20_000, ["oil", "నూనె", "tel", "तेल"]),
    ("Milk", "packet", 3000, 10_000, 40_000, ["paalu", "పాలు", "doodh", "दूध"]),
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
        keys = iter(f"seed-demo-{n:05d}" for n in range(1, 10_000))

        def at(days_ago: int, hour: int, minute: int = 0) -> datetime:
            local = datetime.combine(today - timedelta(days=days_ago), time(hour, minute), zone)
            return min(local, datetime.now(zone)).astimezone(ZoneInfo("UTC"))

        start = at(DAYS, 8)
        people: dict[str, int] = {}
        for first, last, mobile, spellings in CUSTOMERS:
            customer, _ = customers.register_customer(
                db, shop, CustomerCreate(first_name=first, last_name=last, mobile=mobile), start
            )
            people[first] = customer.id
            for spelling in spellings:
                customers.add_alias(db, shop, customer.id, "first", spelling, start)

        goods: dict[str, tuple[int, int]] = {}  # name -> (id, price)
        for name, unit, price, low, opening, names in PRODUCTS:
            product = products.create_product(
                db, shop,
                ProductCreate(name=name, unit=unit, selling_price_paise=price, low_stock_threshold_milli=low),
                start,
            )
            db.commit()
            goods[name] = (product.id, price)
            for other in names:
                products.add_alias(db, shop, product.id, other, start)
            inventory.record_adjustment(
                db, shop, product_id=product.id, kind="opening", quantity_milli=opening,
                idempotency_key=next(keys), now=start,
            )

        sales = 0
        for days_ago in range(DAYS - 1, -1, -1):
            for index, (who, items, cash_share, upi_share) in enumerate(DAY_SALES):
                if (days_ago + index) % 3 == 0 and who is not None:
                    continue  # not every customer comes every day
                lines = [LineSpec(goods[n][0], q * 1000, goods[n][1] * q) for n, q in items]
                total = sum(line.line_total_paise for line in lines)
                cash = total * cash_share // 100 // 100 * 100
                upi = total * upi_share // 100 // 100 * 100
                ledger.record_sale(
                    db, shop, customer_id=people[who] if who else None, total_paise=total, cash_paise=cash,
                    upi_paise=upi, credit_paise=total - cash - upi, note=None, idempotency_key=next(keys),
                    now=at(days_ago, 9 + index, 10 * index), identity_confirmed=True, lines=lines,
                )
                sales += 1
            if days_ago == 4:
                purchases.record_purchase(
                    db, shop, lines=[LineSpec(goods["Rice"][0], 50_000, 225_000), LineSpec(goods["Milk"][0], 30_000, 75_000)],
                    total_paise=None, paid_paise=200_000, paid_method="upi", supplier_name="Sharma Traders",
                    purchased_on=today - timedelta(days=4), note=None, idempotency_key=next(keys), now=at(4, 7), today=today,
                )
            if days_ago in (6, 2):
                ledger.record_repayment(
                    db, shop, customer_id=people["Ramesh" if days_ago == 6 else "Lakshmi"], amount_paise=20_000,
                    note=None, idempotency_key=next(keys), now=at(days_ago, 18), identity_confirmed=True,
                    method="cash" if days_ago == 6 else "upi",
                )
        for days_ago, category, amount, method in ((7, "electricity", 120_000, "upi"), (3, "transport", 30_000, "cash"), (0, "supplies", 15_000, "cash")):
            expenses.record_expense(
                db, shop, category=category, amount_paise=amount, paid_method=method,
                spent_on=today - timedelta(days=days_ago), note=None, idempotency_key=next(keys),
                now=at(days_ago, 19), today=today,
            )
        print(f"Shop {shop}: {len(people)} customers, {len(goods)} products, {sales} sales over {DAYS} days, "
              "2 repayments, 1 purchase, 3 expenses.")
    return 0


if __name__ == "__main__":
    raise SystemExit(run(sys.argv[1:]))
