"""Add 60-90 days of demonstration history to one shop, even one that already has data.

    python scripts/seed_demo_history.py --shop-id 1 --profile busy --dry-run
    python scripts/seed_demo_history.py --shop-id 1 --profile busy
    python scripts/seed_demo_history.py --shop-id 2 --profile steady

Profiles: "busy" (90 days, weekend peaks, much udhaar, this week above last week) and "steady"
(60 days, mostly cash and UPI, weekday trade, this week below last week). The data is invented.

Every record goes through the app's services (customers, products, inventory, purchases, ledger,
expenses) with `now` set in the past, so every rule, stock check and audit event applies. Stock is
only ever opening stock, purchases, sales and (where needed) one stock-count adjustment; balances
come from the ledger; repayments never exceed what is owed; cash or UPI is always stated.

Existing data is never changed: a customer of the same name is reused (and only used after the
moment it was created), a product of the same name that the shop made itself is left alone.

Safe to re-run: the plan is fixed for the shop, profile and start date, and every write carries
its own idempotency key (`demo-history:<date>:...`), so a second run replays instead of adding.
The date is taken from the keys already saved, so a re-run on a later day plans the same rows.
`--dry-run` prints the plan and the resulting stock and balances and writes nothing.
Refuses to run when APP_ENV=production.
"""

import argparse
import random
import sys
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import func, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

import app.main  # noqa: E402,F401  (registers every table, as the app does)
from app.core.config import Settings, get_settings  # noqa: E402
from app.core.db import create_db_engine, create_session_factory  # noqa: E402
from app.modules.customers import service as customers  # noqa: E402
from app.modules.customers.models import Customer  # noqa: E402
from app.modules.customers.normalize import normalize_name_key  # noqa: E402
from app.modules.customers.schemas import CustomerCreate  # noqa: E402
from app.modules.expenses import service as expenses  # noqa: E402
from app.modules.expenses.models import Expense  # noqa: E402
from app.modules.inventory import service as inventory  # noqa: E402
from app.modules.inventory.lines import LineSpec  # noqa: E402
from app.modules.inventory.models import StockMovement  # noqa: E402
from app.modules.ledger import service as ledger  # noqa: E402
from app.modules.ledger.models import LedgerTransaction  # noqa: E402
from app.modules.products import service as products  # noqa: E402
from app.modules.products.models import WHOLE_UNITS, Product  # noqa: E402
from app.modules.products.normalize import product_key  # noqa: E402
from app.modules.products.schemas import ProductCreate  # noqa: E402
from app.modules.purchases import service as purchases  # noqa: E402
from app.modules.purchases.models import Purchase  # noqa: E402
from app.modules.shops.models import Shop  # noqa: E402

PREFIX = "demo-history"

# name, category, unit, price (₹), cost (₹), low-stock threshold (units), demand weight,
# quantities a customer buys (units), other names (aliases)
CATALOGUE = {
    "Sona Masoori Rice": ("Rice & Grains", "kg", 62, 54, 25, 9, (1, 2, 5, 5, 10), ["biyyam", "బియ్యం", "chawal", "चावल"]),
    "Basmati Rice": ("Rice & Grains", "kg", 110, 95, 8, 3, (1, 1, 2, 5), []),
    "Wheat Atta 5kg": ("Atta & Flour", "bag", 245, 215, 6, 5, (1, 1, 2), []),
    "Bombay Rava": ("Atta & Flour", "kg", 48, 40, 5, 3, (0.5, 1, 1, 2), []),
    "Toor Dal": ("Dal & Pulses", "kg", 145, 126, 8, 6, (0.5, 1, 1, 2), ["kandi pappu", "కంది పప్పు", "arhar dal"]),
    "Moong Dal": ("Dal & Pulses", "kg", 125, 108, 5, 3, (0.5, 1, 1), []),
    "Chana Dal": ("Dal & Pulses", "kg", 95, 82, 5, 3, (0.5, 1, 1, 2), []),
    "Sunflower Oil": ("Oil & Ghee", "litre", 155, 138, 10, 6, (1, 1, 2, 5), ["నూనె", "tel", "तेल"]),
    "Groundnut Oil": ("Oil & Ghee", "litre", 190, 170, 5, 3, (1, 1, 2), []),
    "Cow Ghee 500ml": ("Oil & Ghee", "bottle", 330, 295, 3, 2, (1,), []),
    "Sugar": ("Sugar & Salt", "kg", 46, 41, 15, 6, (1, 1, 2, 5), ["chakkera", "చక్కెర", "cheeni", "चीनी"]),
    "Iodised Salt 1kg": ("Sugar & Salt", "packet", 28, 22, 10, 4, (1, 1, 2), []),
    "Jaggery": ("Sugar & Salt", "kg", 70, 58, 4, 2, (0.5, 1, 1), []),
    "Glucose Biscuits": ("Biscuits", "packet", 10, 8, 30, 8, (2, 3, 4, 6), []),
    "Cream Biscuits": ("Biscuits", "packet", 30, 25, 15, 5, (1, 2, 3), []),
    "Potato Chips": ("Snacks", "packet", 20, 16, 20, 6, (1, 2, 3, 4), []),
    "Namkeen Mixture 200g": ("Snacks", "packet", 50, 41, 10, 4, (1, 1, 2), []),
    "Instant Noodles": ("Snacks", "packet", 14, 12, 30, 8, (2, 4, 4, 6), ["noodles", "నూడుల్స్"]),
    "Tea Powder 250g": ("Tea & Coffee", "packet", 140, 120, 8, 5, (1, 1, 2), []),
    "Instant Coffee 50g": ("Tea & Coffee", "packet", 160, 138, 5, 2, (1,), []),
    "Milk 500ml": ("Dairy", "packet", 30, 27, 20, 9, (1, 2, 2, 4), ["paalu", "పాలు", "doodh", "दूध"]),
    "Curd 500g": ("Dairy", "packet", 35, 30, 10, 5, (1, 1, 2), []),
    "Paneer 200g": ("Dairy", "packet", 90, 78, 4, 2, (1, 1, 2), []),
    "Eggs": ("Dairy", "dozen", 84, 72, 5, 4, (1, 1, 2), []),
    "Cola 750ml": ("Beverages", "bottle", 40, 33, 12, 4, (1, 1, 2), []),
    "Mango Drink 600ml": ("Beverages", "bottle", 35, 29, 10, 3, (1, 2), []),
    "Bath Soap": ("Personal Care", "piece", 38, 32, 15, 5, (1, 2, 3, 4), []),
    "Shampoo 180ml": ("Personal Care", "bottle", 140, 120, 5, 2, (1,), []),
    "Toothpaste 150g": ("Personal Care", "piece", 95, 82, 6, 3, (1, 1, 2), []),
    "Detergent Powder 1kg": ("Cleaning", "packet", 120, 104, 8, 4, (1, 1, 2), []),
    "Dishwash Bar": ("Cleaning", "piece", 25, 20, 12, 4, (1, 2, 3), []),
    "Floor Cleaner 1L": ("Cleaning", "bottle", 110, 95, 4, 2, (1,), []),
    "Turmeric Powder 100g": ("Masalas", "packet", 35, 28, 8, 3, (1, 1, 2), []),
    "Chilli Powder 100g": ("Masalas", "packet", 45, 37, 8, 3, (1, 1, 2), []),
    "Garam Masala 50g": ("Masalas", "packet", 40, 33, 6, 2, (1, 1), []),
}

# Customer kinds: cash (pays at once), credit (udhaar, repays part now and then), partial (pays part
# at the counter), settler (udhaar, then clears it in full later), owing (udhaar, has not paid back).
# first, last, kind, mobile?, other spellings of the first name (from seed_demo.py; need a native
# speaker's review)
BUSY_CUSTOMERS = [
    ("Ramesh", "Kumar", "partial", False, []),  # already in shop 1: reused, never duplicated
    ("Lakshmi", "Devi", "credit", True, ["లక్ష్మి", "लक्ष्मी"]),
    ("Suresh", "Reddy", "settler", True, ["సురేష్", "सुरेश"]),
    ("Anil", "Sharma", "cash", True, ["అనిల్", "अनिल"]),
    ("Priya", "Naidu", "partial", True, []), ("Venkatesh", "Rao", "credit", False, []),
    ("Sunitha", "Goud", "settler", True, []), ("Ravi", "Teja", "cash", False, []),
    ("Kavitha", "Rani", "owing", True, []), ("Srinivas", "Murthy", "partial", False, []),
    ("Padma", "Kumari", "settler", True, []), ("Mahesh", "Varma", "cash", True, []),
    ("Sravani", "Patel", "credit", False, []), ("Kiran", "Chowdary", "owing", True, []),
    ("Deepika", "Iyer", "cash", False, []), ("Rajesh", "Gupta", "partial", True, []),
    ("Swathi", "Reddy", "settler", False, []), ("Naresh", "Yadav", "credit", True, []),
    ("Anjali", "Verma", "cash", False, []), ("Prakash", "Joshi", "owing", False, []),
    ("Bhavani", "Prasad", "partial", True, []), ("Gopal", "Krishna", "cash", False, []),
    ("Meena", "Kumari", "settler", True, []), ("Arjun", "Rao", "credit", False, []),
    ("Saritha", "Devi", "cash", True, []), ("Harish", "Chandra", "partial", False, []),
    ("Usha", "Rani", "owing", True, []), ("Mohan", "Lal", "cash", False, []),
]
STEADY_CUSTOMERS = [
    ("Pavan", "Sharma", "cash", False, []),  # already in shop 2: reused, never duplicated
    ("Ritu", "Agarwal", "cash", True, []), ("Sanjay", "Mishra", "credit", True, []),
    ("Neha", "Singh", "cash", False, []), ("Vikram", "Malhotra", "settler", True, []),
    ("Pooja", "Saxena", "cash", True, []), ("Amit", "Tiwari", "partial", False, []),
    ("Shalini", "Kapoor", "cash", False, []), ("Rahul", "Mehta", "owing", True, []),
    ("Divya", "Nair", "cash", True, []), ("Manoj", "Pandey", "settler", False, []),
    ("Geeta", "Bhatt", "cash", False, []), ("Karthik", "Subramanian", "partial", True, []),
    ("Farhan", "Khan", "cash", True, []), ("Sneha", "Kulkarni", "credit", False, []),
    ("Imran", "Shaikh", "cash", False, []), ("Rekha", "Jain", "settler", True, []),
    ("Varun", "Bansal", "cash", False, []), ("Asha", "Pillai", "owing", False, []),
    ("Deepak", "Chauhan", "cash", True, []), ("Nisha", "Thakur", "partial", False, []),
    ("Rohit", "Dubey", "cash", True, []),
]

# Final stock: ("critical", units), ("low", units: below the threshold), "normal" or "high".
BUSY_PRODUCTS = {
    "Sona Masoori Rice": ("low", 24), "Basmati Rice": "normal", "Wheat Atta 5kg": "normal",
    "Bombay Rava": "high", "Toor Dal": ("critical", 0), "Moong Dal": "normal", "Chana Dal": "high",
    "Sunflower Oil": ("low", 8), "Groundnut Oil": "normal", "Cow Ghee 500ml": "normal", "Sugar": "high",
    "Iodised Salt 1kg": "high", "Glucose Biscuits": "normal", "Cream Biscuits": "normal",
    "Potato Chips": "high", "Namkeen Mixture 200g": "normal", "Instant Noodles": ("critical", 3),
    "Tea Powder 250g": ("low", 7), "Instant Coffee 50g": "normal", "Milk 500ml": ("critical", 2),
    "Curd 500g": "normal", "Eggs": "normal", "Cola 750ml": "high", "Bath Soap": ("low", 10),
    "Toothpaste 150g": "normal", "Detergent Powder 1kg": "normal", "Dishwash Bar": "high",
    "Turmeric Powder 100g": "normal",
}
STEADY_PRODUCTS = {
    "Sugar": "normal",  # already in shop 2 with its own stock: left alone
    "Sona Masoori Rice": "high", "Wheat Atta 5kg": ("critical", 1), "Bombay Rava": "normal",
    "Toor Dal": "normal", "Moong Dal": "high", "Sunflower Oil": "normal", "Groundnut Oil": "high",
    "Cow Ghee 500ml": "normal", "Iodised Salt 1kg": "normal", "Jaggery": "normal",
    "Glucose Biscuits": ("low", 28), "Cream Biscuits": "high", "Potato Chips": "normal",
    "Instant Noodles": "normal", "Tea Powder 250g": "normal", "Milk 500ml": ("critical", 2),
    "Curd 500g": "normal", "Paneer 200g": "normal", "Eggs": ("low", 4),
    "Mango Drink 600ml": "normal", "Shampoo 180ml": "normal", "Detergent Powder 1kg": ("low", 6),
    "Floor Cleaner 1L": "normal", "Chilli Powder 100g": ("low", 5), "Garam Masala 50g": "high",
    "Bath Soap": "normal",
}

# Expenses: (days before today, category, amount ₹, cash or UPI, note). Fixed categories:
# wages are "salary", packaging is "supplies", internet and miscellaneous are "other".
BUSY_EXPENSES = [
    (73, "rent", 12000, "upi", "Shop rent for October"), (42, "rent", 12000, "upi", "Shop rent for November"),
    (12, "rent", 12000, "upi", "Shop rent for December"), (66, "electricity", 2140, "upi", "Electricity bill"),
    (35, "electricity", 1890, "upi", "Electricity bill"), (5, "electricity", 2360, "upi", "Electricity bill"),
    (60, "other", 599, "upi", "Internet bill"), (29, "other", 599, "upi", "Internet bill"),
    (44, "salary", 6000, "cash", "Helper wages"), (13, "salary", 6000, "cash", "Helper wages"),
    (51, "maintenance", 1200, "cash", "Fridge repair"), (20, "transport", 450, "cash", "Auto fare to the market"),
    (0, "supplies", 380, "cash", "Carry bags and packing paper"),
]
STEADY_EXPENSES = [
    (42, "rent", 9500, "upi", "Shop rent for November"), (12, "rent", 9500, "upi", "Shop rent for December"),
    (38, "electricity", 1450, "upi", "Electricity bill"), (8, "electricity", 1620, "upi", "Electricity bill"),
    (31, "other", 499, "upi", "Internet bill"), (1, "other", 499, "upi", "Internet bill"),
    (16, "salary", 4000, "cash", "Helper wages"), (47, "transport", 300, "cash", "Tempo charge for stock"),
    (24, "supplies", 260, "cash", "Packaging covers"), (19, "maintenance", 850, "cash", "Shutter repair"),
    (0, "other", 150, "cash", "Pooja items for the shop"),
]


@dataclass(frozen=True)
class Profile:
    days: int  # history length, today included
    weekly_sales: list[int]  # sales per calendar week, oldest first (the last is this week)
    weekday_weight: tuple[int, ...]  # Monday..Sunday
    hours: tuple[int, int]
    walk_in_share: float
    cash_share: float  # of money paid at the counter, the share in cash (the rest UPI)
    line_weights: dict[int, int]  # number of lines -> weight
    repayments: int
    purchases: int
    suppliers: list[str]
    customers: list
    products: dict
    expenses: list
    price_bump: int  # rupees added to every selling price (the two shops differ)


PROFILES = {
    "busy": Profile(
        days=91, weekly_sales=[3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 5, 6], weekday_weight=(1, 1, 1, 1, 2, 3, 3),
        hours=(8, 21), walk_in_share=0.3, cash_share=0.65, line_weights={1: 12, 2: 18, 3: 25, 4: 20, 5: 14, 6: 11},
        repayments=9, purchases=18,
        suppliers=["Sri Balaji Traders", "Annapurna Distributors", "Ganesh Wholesale", "Fresh Dairy Agency"],
        customers=BUSY_CUSTOMERS, products=BUSY_PRODUCTS, expenses=BUSY_EXPENSES, price_bump=0,
    ),
    "steady": Profile(
        days=61, weekly_sales=[3, 4, 5, 5, 6, 5, 6, 7, 4], weekday_weight=(3, 3, 3, 3, 3, 2, 1),
        hours=(9, 20), walk_in_share=0.5, cash_share=0.4, line_weights={1: 25, 2: 28, 3: 22, 4: 13, 5: 7, 6: 5},
        repayments=6, purchases=13, suppliers=["Om Sai Wholesale", "Metro Kirana Supplies", "City Dairy Agency"],
        customers=STEADY_CUSTOMERS, products=STEADY_PRODUCTS, expenses=STEADY_EXPENSES, price_bump=2,
    ),
}


@dataclass
class Item:
    name: str
    category: str
    unit: str
    price: int  # paise
    cost: int
    threshold: int  # milli
    weight: int
    buys: tuple
    aliases: list[str]
    final: object
    step: int  # smallest quantity sold, milli
    product_id: int | None = None
    frozen: bool = False  # the shop's own product: never touched


@dataclass
class Person:
    first: str
    last: str
    kind: str
    mobile: str | None
    aliases: list[str]
    customer_id: int | None = None
    available: datetime | None = None  # never used before this moment
    balance: int = 0  # paise, simulated (the ledger checks it again)


@dataclass(order=True)
class Event:
    at: datetime
    order: int
    kind: str = field(compare=False)
    key: str = field(compare=False)
    data: dict = field(compare=False, default_factory=dict)


def _local(day: date, hour: int, minute: int, zone: ZoneInfo) -> datetime:
    return datetime.combine(day, time(hour, minute), zone)


def _anchor(db: Session, shop: int, today: date) -> date:
    """The start date of an earlier run (from its keys), else today."""
    keys = [
        db.scalar(select(func.min(m.idempotency_key)).where(m.shop_id == shop, m.idempotency_key.like(f"{PREFIX}:%")))
        for m in (StockMovement, LedgerTransaction, Purchase, Expense)
    ]
    found = sorted(k for k in keys if k)
    return date.fromisoformat(found[0].split(":")[1]) if found else today


def build_plan(db: Session, shop: int, profile: Profile, anchor: date, now: datetime, zone: ZoneInfo):
    rng = random.Random(f"{PREFIX}:{shop}:{anchor.isoformat()}:{profile.days}")
    first_day = anchor - timedelta(days=profile.days - 1)
    start = _local(first_day, 7, 0, zone)
    tag = f"{PREFIX}:{anchor.isoformat()}"
    seq = iter(range(1, 100_000))

    # --- products ---
    items: list[Item] = []
    for index, (name, final) in enumerate(profile.products.items()):
        cat, unit, price, cost, thr, weight, buys, aliases = CATALOGUE[name]
        step = 500 if unit in ("kg", "litre") and min(buys) < 1 else 1000
        item = Item(name, cat, unit, (price + profile.price_bump) * 100, cost * 100, thr * 1000, weight, buys,
                    aliases, final, step)
        existing = db.scalar(select(Product).where(Product.shop_id == shop, Product.name_key == product_key(name)))
        if existing is not None:
            item.product_id = existing.id
            opened = db.scalar(select(StockMovement.id).where(
                StockMovement.shop_id == shop, StockMovement.product_id == existing.id,
                StockMovement.idempotency_key == f"{tag}:open:{index:02d}"))
            item.frozen = opened is None  # made by the shop itself, not by this script
        items.append(item)
    live = [i for i in items if not i.frozen]

    # --- customers ---
    people: list[Person] = []
    for n, (first, last, kind, has_mobile, aliases) in enumerate(profile.customers, start=1):
        person = Person(first, last, kind, f"90000{shop % 10}{n:04d}" if has_mobile else None, aliases)
        found = db.scalar(select(Customer).where(
            Customer.shop_id == shop, Customer.first_name_key == normalize_name_key(first),
            Customer.last_name_key == normalize_name_key(last)))
        person.available = start + timedelta(minutes=30 + n)
        if found is not None:
            person.customer_id = found.id
            created = found.created_at.replace(tzinfo=UTC) if found.created_at.tzinfo is None else found.created_at
            if created > start + timedelta(hours=2):  # added later (by the shop): only used after that
                person.available = created + timedelta(minutes=5)
            person.balance = db.scalar(select(func.coalesce(func.sum(LedgerTransaction.balance_delta_paise), 0)).where(
                LedgerTransaction.shop_id == shop, LedgerTransaction.customer_id == found.id,
                LedgerTransaction.idempotency_key.not_like(f"{PREFIX}:%"))) or 0
        people.append(person)

    events: list[Event] = []
    for i, item in enumerate(items):
        if item.product_id is None:
            events.append(Event(start + timedelta(seconds=i), next(seq), "product", f"product:{i:02d}", {"item": item}))
    for n, person in enumerate(people):
        if person.customer_id is None:
            events.append(Event(person.available, next(seq), "customer", f"customer:{n:02d}", {"person": person}))

    # --- sales: weekly counts, weekday weights, never in the future ---
    days = [first_day + timedelta(days=d) for d in range(profile.days)]
    weeks: dict[date, list[date]] = {}
    for d in days:
        weeks.setdefault(d - timedelta(days=d.weekday()), []).append(d)
    week_starts = sorted(weeks)
    counts = profile.weekly_sales[-len(week_starts):]
    sale_times: list[datetime] = []
    for monday, count in zip(week_starts, counts, strict=True):
        pool = weeks[monday]
        for _ in range(count):
            day = rng.choices(pool, weights=[profile.weekday_weight[d.weekday()] for d in pool])[0]
            last_hour = profile.hours[1] if day < anchor else 11  # fixed, so a re-run plans the same rows
            sale_times.append(_local(day, rng.randint(profile.hours[0], last_hour), rng.randrange(0, 60, 5), zone))
    sale_times.sort()
    if all(t.date() != anchor for t in sale_times):  # the dashboard's "today" always has a sale
        sale_times[-1] = _local(anchor, 10, 20, zone)
        sale_times.sort()

    sizes = list(profile.line_weights)
    for n, at in enumerate(sale_times):
        lines_wanted = rng.choices(sizes, weights=[profile.line_weights[s] for s in sizes])[0]
        chosen: list[Item] = []
        while len(chosen) < min(lines_wanted, len(live)):
            pick = rng.choices(live, weights=[i.weight for i in live])[0]
            if pick not in chosen:
                chosen.append(pick)
        lines = []
        for item in chosen:
            qty = int(rng.choice(item.buys) * 1000)
            lines.append((item, qty, item.price * qty // 1000))
        candidates = [p for p in people if p.available < at.astimezone(UTC) - timedelta(minutes=1)]
        who = None if rng.random() < profile.walk_in_share or not candidates else rng.choice(candidates)
        events.append(Event(at, next(seq), "sale", f"sale:{n:03d}", {"lines": lines, "person": who}))

    # A customer who joined near the end (e.g. one the shop added itself) buys once the next day.
    for n, person in enumerate(people):
        local_day = person.available.astimezone(zone).date()
        if local_day > first_day + timedelta(days=30) and local_day < anchor:
            at = _local(local_day + timedelta(days=1), 18, 0, zone)
            item = max(live, key=lambda i: i.weight)
            qty = int(max(item.buys) * 1000)
            events.append(Event(at, next(seq), "sale", f"late-sale:{n:02d}",
                                {"lines": [(item, qty, item.price * qty // 1000)], "person": person, "force": "partial"}))

    # --- purchases: restocking runs; low-stock items are not bought in the last three weeks ---
    span = profile.days - 1
    for n in range(profile.purchases):
        day = first_day + timedelta(days=round(3 + n * (span - 5) / max(1, profile.purchases - 1)))
        day = min(day, anchor - timedelta(days=1))
        recent = (anchor - day).days < 21
        pool = [i for i in live if not (recent and isinstance(i.final, tuple))]
        supplier = profile.suppliers[n % len(profile.suppliers)]
        if "Dairy" in supplier:
            dairy = [i for i in pool if i.category == "Dairy"]
            pool = dairy or pool
        picked = rng.sample(pool, k=min(len(pool), rng.randint(2, 6)))
        lines = [(i, i.threshold * rng.choice((1, 1, 2, 3)), 0) for i in picked]
        lines = [(i, q, i.cost * q // 1000) for i, q, _ in lines]
        total = sum(t for _, _, t in lines)
        status = rng.choices(("paid", "partial", "unpaid"), weights=(6, 3, 1))[0]
        paid = total if status == "paid" else (total // 2 // 1000 * 1000 if status == "partial" else 0)
        method = None if paid == 0 else ("upi" if rng.random() < 0.6 else "cash")
        events.append(Event(_local(day, 7, 30, zone), next(seq), "purchase", f"purchase:{n:02d}",
                            {"lines": lines, "paid": paid, "method": method, "supplier": supplier, "day": day}))

    # --- expenses ---
    for n, (ago, category, amount, method, note) in enumerate(profile.expenses):
        day = anchor - timedelta(days=ago)
        at = _local(day, 19, 0, zone) if ago else _local(day, profile.hours[0], 10, zone)
        events.append(Event(at, next(seq), "expense", f"expense:{n:02d}",
                            {"category": category, "amount": amount * 100, "method": method, "note": note, "day": day}))

    # --- repayment slots ---
    for n in range(profile.repayments):
        day = first_day + timedelta(days=round(10 + n * (span - 10) / max(1, profile.repayments - 1)))
        hour = 18 if day < anchor else 11
        events.append(Event(_local(day, hour, 30, zone), next(seq), "repayment", f"repayment:{n:02d}", {}))

    # Keep everything in the past, in its order.
    events.sort()
    limit = now - timedelta(seconds=len(events) + 60)
    for offset, event in enumerate(events):
        if event.at.astimezone(UTC) > limit:
            event.at = limit + timedelta(seconds=offset)

    # --- simulate balances and payments in time order ---
    for event in events:
        if event.kind == "sale":
            total = sum(t for _, _, t in event.data["lines"])
            person: Person | None = event.data["person"]
            kind = event.data.get("force") or (person.kind if person else "cash")
            if kind == "cash" or person is None:
                paid = total
            elif kind == "partial":
                paid = total * rng.randint(30, 70) // 100 // 1000 * 1000
            elif kind in ("credit", "owing"):
                paid = 0 if rng.random() < 0.7 else total * rng.randint(20, 50) // 100 // 1000 * 1000
            else:  # settler
                paid = 0
            if paid == total or rng.random() < 0.85:
                cash = paid if rng.random() < profile.cash_share else 0
            else:
                cash = paid // 2 // 1000 * 1000  # split between cash and UPI
            event.data.update(cash=cash, upi=paid - cash, total=total)
            if person is not None:
                person.balance += total - paid
        elif event.kind == "repayment":
            ready = [p for p in people if p.balance >= 5_000 and p.kind != "owing"
                     and p.available < event.at.astimezone(UTC)]
            if not ready:
                event.kind = "skip"
                continue
            settlers = [p for p in ready if p.kind == "settler"]
            person = max(settlers or ready, key=lambda p: p.balance)
            amount = person.balance if person.kind == "settler" else max(5_000, person.balance // 2 // 5_000 * 5_000)
            person.balance -= amount
            event.data.update(person=person, amount=amount,
                              method="cash" if rng.random() < profile.cash_share else "upi")
    events = [e for e in events if e.kind != "skip"]

    # --- stock: opening = what keeps it at or above zero and ends at the planned level ---
    for item in live:
        moves: list[tuple[datetime, int]] = []
        for event in events:
            for line in event.data.get("lines", []) if event.kind in ("sale", "purchase") else []:
                if line[0] is item:
                    moves.append((event.at, line[1] if event.kind == "purchase" else -line[1]))
        running, lowest = 0, 0
        for _, delta in sorted(moves, key=lambda m: m[0]):
            running += delta
            lowest = min(lowest, running)
        if isinstance(item.final, tuple):
            target = item.final[1] * 1000
        else:
            factor = rng.choice((15, 20, 25, 30)) if item.final == "normal" else rng.choice((40, 50, 60))
            target = item.threshold * factor // 10 // 1000 * 1000
            target = max(target, item.threshold + 1000)
        opening = max(-lowest, target - running, item.step)
        opening = -(-opening // item.step) * item.step
        final = opening + running
        if not isinstance(item.final, tuple) and item.threshold < final <= item.threshold * 8:
            target = final  # a normal or high level reached by itself: no stock count needed
        index = items.index(item)
        events.append(Event(start + timedelta(seconds=10 + index), next(seq), "opening", f"open:{index:02d}",
                            {"item": item, "quantity": opening}))
        if final != target:
            events.append(Event(_local(anchor, 6, 30, zone) + timedelta(seconds=index), next(seq), "count",
                                f"count:{index:02d}", {"item": item, "delta": target - final}))
        item.final = (item.final, target)
    events.sort()
    return events, items, people, tag


def execute(db: Session, shop: int, events: list[Event], tag: str, today: date) -> dict[str, int]:
    done = {"new": 0, "replayed": 0}

    def note(result_replayed: bool) -> None:
        done["replayed" if result_replayed else "new"] += 1

    for event in events:
        key, at, data = f"{tag}:{event.key}", event.at.astimezone(UTC), event.data
        if event.kind == "product":
            item: Item = data["item"]
            product = products.create_product(db, shop, ProductCreate(
                name=item.name, sku=f"KS-{list(CATALOGUE).index(item.name) + 1:03d}",
                category=item.category, unit=item.unit, whole_units_only=item.unit in WHOLE_UNITS,
                selling_price_paise=item.price, cost_price_paise=item.cost, track_stock=True,
                low_stock_threshold_milli=item.threshold), at)
            item.product_id = product.id
            for alias in item.aliases:
                products.add_alias(db, shop, product.id, alias, at)
            note(False)
        elif event.kind == "customer":
            person: Person = data["person"]
            customer, _ = customers.register_customer(
                db, shop, CustomerCreate(first_name=person.first, last_name=person.last, mobile=person.mobile), at)
            person.customer_id = customer.id
            for alias in person.aliases:
                customers.add_alias(db, shop, customer.id, "first", alias, at)
            note(False)
        elif event.kind == "opening":
            note(inventory.record_adjustment(db, shop, product_id=data["item"].product_id, kind="opening",
                                             quantity_milli=data["quantity"], idempotency_key=key, now=at).replayed)
        elif event.kind == "count":
            note(inventory.record_adjustment(db, shop, product_id=data["item"].product_id, kind="adjustment",
                                             delta_milli=data["delta"], reason="Stock count: damaged or expired",
                                             idempotency_key=key, now=at).replayed)
        elif event.kind == "sale":
            person = data["person"]
            note(ledger.record_sale(
                db, shop, customer_id=person.customer_id if person else None, total_paise=data["total"],
                cash_paise=data["cash"], upi_paise=data["upi"], credit_paise=data["total"] - data["cash"] - data["upi"],
                note=None, idempotency_key=key, now=at, identity_confirmed=True,
                lines=[LineSpec(i.product_id, q, t) for i, q, t in data["lines"]]).replayed)
        elif event.kind == "repayment":
            note(ledger.record_repayment(db, shop, customer_id=data["person"].customer_id, amount_paise=data["amount"],
                                         note=None, idempotency_key=key, now=at, identity_confirmed=True,
                                         method=data["method"]).replayed)
        elif event.kind == "purchase":
            note(purchases.record_purchase(
                db, shop, lines=[LineSpec(i.product_id, q, t) for i, q, t in data["lines"]], total_paise=None,
                paid_paise=data["paid"], paid_method=data["method"], supplier_name=data["supplier"],
                purchased_on=data["day"], note=None, idempotency_key=key, now=at, today=today).replayed)
        elif event.kind == "expense":
            note(expenses.record_expense(db, shop, category=data["category"], amount_paise=data["amount"],
                                         paid_method=data["method"], spent_on=data["day"], note=data["note"],
                                         idempotency_key=key, now=at, today=today).replayed)
    return done


def _rupees(paise: int) -> str:
    return f"₹{paise / 100:,.2f}" if paise % 100 else f"₹{paise // 100:,}"


def report(events: list[Event], items: list[Item], people: list[Person], shop: int, profile_name: str) -> None:
    kinds = {k: sum(e.kind == k for e in events) for k in
             ("product", "customer", "opening", "sale", "repayment", "purchase", "expense", "count")}
    first = min(e.at for e in events if e.kind == "sale").date()
    print(f"Shop {shop} ({profile_name}): sales from {first}; new products {kinds['product']}, new customers "
          f"{kinds['customer']}, opening stock {kinds['opening']}, sales {kinds['sale']}, repayments "
          f"{kinds['repayment']}, purchases {kinds['purchase']}, expenses {kinds['expense']}, stock counts "
          f"{kinds['count']}.")
    print("  Final stock (planned):")
    for item in items:
        if item.frozen:
            print(f"    {item.name}: the shop's own product, left alone")
            continue
        state, target = item.final
        label = state[0] if isinstance(state, tuple) else state
        print(f"    {item.name}: {target / 1000:g} {item.unit} (threshold {item.threshold / 1000:g}) [{label}]")
    owing = sorted((p for p in people if p.balance), key=lambda p: -p.balance)
    print(f"  Balances (planned, incl. earlier rows): {len(owing)} customers owe "
          f"{_rupees(sum(p.balance for p in owing))}: "
          + ", ".join(f"{p.first} {p.last} {_rupees(p.balance)}" for p in owing))


def run(argv: list[str], settings: Settings | None = None, now: datetime | None = None) -> int:
    parser = argparse.ArgumentParser(description="Add demonstration history to one DukaanSaathi shop.")
    parser.add_argument("--shop-id", type=int, required=True)
    parser.add_argument("--profile", choices=sorted(PROFILES), required=True)
    parser.add_argument("--dry-run", action="store_true", help="Print the plan; write nothing.")
    args = parser.parse_args(argv)
    settings = settings or get_settings()
    if settings.is_production:
        print("Refused: APP_ENV is production. Demo data is for development databases only.", file=sys.stderr)
        return 2
    zone = ZoneInfo(settings.business_timezone)
    now = now or datetime.now(UTC)
    today = now.astimezone(zone).date()
    profile = PROFILES[args.profile]
    factory = create_session_factory(create_db_engine(settings.database_url))
    with factory() as db:
        if db.get(Shop, args.shop_id) is None:
            print(f"No shop with id {args.shop_id}.", file=sys.stderr)
            return 2
        anchor = _anchor(db, args.shop_id, today)
        events, items, people, tag = build_plan(db, args.shop_id, profile, anchor, now, zone)
        db.rollback()
        report(events, items, people, args.shop_id, args.profile)
        if args.dry_run:
            print("Dry run: nothing was written.")
            return 0
        done = execute(db, args.shop_id, events, tag, today)
        print(f"Written: {done['new']} new, {done['replayed']} already there (replayed).")
    return 0


if __name__ == "__main__":
    raise SystemExit(run(sys.argv[1:]))
