"""Shared synthetic universe for LSK Global Manufacturing & Distribution (mandate section 12).

Golden records keep the sample identifiers used by the legacy simulators and the AI integration
(ORD-10245, CUST-2005, INV-30045, ...). Generated records are deterministic for a given seed and
as-of date and occupy ID ranges that do not overlap the golden records, so each service can seed
its own slice from the same universe. All names and amounts are synthetic.
"""
import random
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal

AS_OF = date(2026, 12, 28)
SEED = 20261228
CENT = Decimal("0.01")
PRICE_PLACES = Decimal("0.0001")

GENERATED_ORDER_START = 10248
GENERATED_ORDER_COUNT = 57
GENERATED_INVOICE_START = 30047


@dataclass(frozen=True)
class CustomerRecord:
    id: str
    name: str
    segment: str
    tier: str
    region: str
    credit_limit: Decimal
    payment_terms_days: int


@dataclass(frozen=True)
class ProductRecord:
    sku: str
    description: str
    uom: str
    list_price: Decimal
    category: str


@dataclass(frozen=True)
class LineRecord:
    product_sku: str
    quantity: int
    unit_price: Decimal


@dataclass(frozen=True)
class OrderRecord:
    id: str
    customer_id: str
    status: str
    created_on: date
    requested_delivery: date | None
    customer_po_ref: str | None
    lines: tuple[LineRecord, ...]


@dataclass(frozen=True)
class InvoiceRecord:
    id: str
    order_id: str
    customer_id: str
    amount: Decimal
    paid_amount: Decimal
    status: str
    issued_on: date
    due_date: date


GOLDEN_CUSTOMERS = (
    CustomerRecord("CUST-2005", "Gulf Coast Foods (Fictional)", "priority", "priority", "Southeast", Decimal("250000.00"), 30),
    CustomerRecord("CUST-2006", "Example Market Group (Fictional)", "standard", "standard", "Northeast", Decimal("120000.00"), 45),
)

GOLDEN_PRODUCTS = (
    ProductRecord("SUGAR-IND-50", "Industrial sugar", "bags", Decimal("30.0000"), "sugar"),
    ProductRecord("SUGAR-REF-50", "Refined sugar", "bags", Decimal("26.5000"), "sugar"),
    ProductRecord("SUGAR-RAW-KG", "Raw sugar", "kg", Decimal("1.2000"), "sugar"),
)

GOLDEN_ORDERS = (
    OrderRecord("ORD-10245", "CUST-2005", "confirmed", date(2026, 11, 20), date(2026, 12, 27), "PO-55331",
                (LineRecord("SUGAR-IND-50", 500, Decimal("30.0000")),)),
    OrderRecord("ORD-10246", "CUST-2006", "confirmed", date(2026, 11, 25), date(2026, 12, 30), "PO-55332",
                (LineRecord("SUGAR-REF-50", 200, Decimal("26.5000")),)),
    OrderRecord("ORD-10247", "CUST-2005", "processing", date(2026, 12, 18), date(2027, 1, 2), "PO-55340",
                (LineRecord("SUGAR-RAW-KG", 1200, Decimal("1.2000")),)),
)

GOLDEN_INVOICES = (
    InvoiceRecord("INV-30045", "ORD-10245", "CUST-2005", Decimal("15000.00"), Decimal("0.00"), "open",
                  date(2026, 11, 21), date(2026, 12, 21)),
    InvoiceRecord("INV-30046", "ORD-10246", "CUST-2006", Decimal("5300.00"), Decimal("5300.00"), "paid",
                  date(2026, 11, 26), date(2027, 1, 9)),
)

_GENERATED_CUSTOMER_NAMES = (
    "Harbor Bakery Co", "Northgate Beverages", "Riverside Confectionery", "Summit Dairy Supply",
    "Cedar Ridge Snacks", "Bluewater Food Partners", "Lakeshore Packaging Users", "Prairie Ingredients LLC",
    "Ironbridge Candy", "Maple Street Grocers",
)
_REGIONS = ("Southeast", "Northeast", "Midwest", "Southwest", "West")
_GENERATED_PRODUCTS = (
    ProductRecord("PACK-BAG-PP50", "PP woven sack, 50 lb", "EA", Decimal("0.8500"), "packaging"),
    ProductRecord("PACK-LINER-LG", "Large food-grade bag liner", "EA", Decimal("0.3200"), "packaging"),
    ProductRecord("FG-DEXTROSE-25", "Food-grade dextrose, 25 kg", "kg", Decimal("2.1000"), "ingredient"),
    ProductRecord("FG-STARCH-20", "Food-grade corn starch, 20 kg", "kg", Decimal("1.7500"), "ingredient"),
    ProductRecord("FG-SALT-25", "Food-grade fine salt, 25 kg", "kg", Decimal("0.6500"), "ingredient"),
)


# Full profile sizes (mandate section 13). The light profile keeps the values above, so existing identifiers and
# records do not change. Full-profile extras use ranges that do not overlap the light records.
FULL_CUSTOMER_EXTRA = 248          # CUST-2007 .. CUST-2254, giving 250 customers with the golden two
FULL_PRODUCT_EXTRA = 150 - len(GOLDEN_PRODUCTS) - len(_GENERATED_PRODUCTS)   # 150 products in total
FULL_ORDER_COUNT = 5000 - len(GOLDEN_ORDERS)   # generated orders, so that all orders together total 5,000
FULL_SUPPLIER_COUNT = 50
FULL_PURCHASE_ORDER_COUNT = 1000
_NAME_PREFIXES = ("Harbor", "Northgate", "Riverside", "Summit", "Cedar", "Bluewater", "Lakeshore", "Prairie", "Ironbridge",
                  "Maple", "Eastfield", "Redwood")
_NAME_SUFFIXES = ("Bakery", "Beverages", "Confectionery", "Dairy", "Snacks", "Food Partners", "Packaging", "Ingredients",
                  "Candy", "Grocers", "Foods", "Brands", "Farms", "Kitchens", "Supply", "Mills", "Distributors",
                  "Provisions", "Pantry", "Cooperative", "Works")
_SUPPLIER_STEMS = ("Crown Sugar Refinery", "Meridian Starch", "Coastal Salt Works", "Granite Packaging", "Pinecrest Chemicals",
                   "Atlas Polymer", "Cascade Flour", "Lighthouse Ingredients", "Orchard Glucose", "Sterling Sacks")
_GRADES = ("Standard", "Premium", "Organic", "Kosher", "Low-sodium", "Export")
_PRODUCT_FAMILIES = (
    ("FG-GLUCOSE", "Food-grade glucose syrup, {size} kg", "kg", "ingredient", ("10", "25", "50")),
    ("FG-MALTO", "Food-grade maltodextrin, {size} kg", "kg", "ingredient", ("10", "20", "25")),
    ("FG-CITRIC", "Food-grade citric acid, {size} kg", "kg", "ingredient", ("5", "10", "25")),
    ("FG-LECITHIN", "Food-grade lecithin, {size} kg", "kg", "ingredient", ("5", "10")),
    ("PACK-SACK", "Printed sugar sack, {size} lb", "EA", "packaging", ("25", "50", "100")),
    ("PACK-CARTON", "Corrugated carton, size {size}", "EA", "packaging", ("A", "B", "C", "D", "E")),
    ("PACK-TAPE", "Packing tape roll, {size} m", "EA", "packaging", ("50", "100", "150")),
    ("SUG-IND", "Industrial sugar, {size} kg", "kg", "sugar", ("25", "50", "1000")),
    ("SUG-REF", "Refined sugar, {size} kg", "kg", "sugar", ("1", "2", "5", "50")),
    ("SUG-RAW", "Raw sugar, {size} kg", "kg", "sugar", ("25", "50")),
)


def _customer_name(index: int) -> str:
    if index < len(_GENERATED_CUSTOMER_NAMES):
        return _GENERATED_CUSTOMER_NAMES[index]
    return f"{_NAME_PREFIXES[index % len(_NAME_PREFIXES)]} {_NAME_SUFFIXES[(index // len(_NAME_PREFIXES)) % len(_NAME_SUFFIXES)]}"


def _full_products() -> tuple[ProductRecord, ...]:
    """Deterministic family-by-size catalogue. The first light SKUs are kept as they are."""
    rng = random.Random(SEED + 3)
    extra = []
    for family, pattern, uom, category, sizes in _PRODUCT_FAMILIES:
        for size in sizes:
            for grade in _GRADES:
                sku = f"{family}-{size}-{grade[:3].upper()}"
                base = Decimal(rng.randint(40, 2400)) / Decimal(100)
                extra.append(ProductRecord(sku, f"{grade} " + pattern.format(size=size).lower(), uom, base.quantize(PRICE_PLACES), category))
    return tuple(extra[:FULL_PRODUCT_EXTRA])


def all_products(full: bool = False) -> tuple[ProductRecord, ...]:
    if full:
        return GOLDEN_PRODUCTS + _GENERATED_PRODUCTS + _full_products()
    return GOLDEN_PRODUCTS + _GENERATED_PRODUCTS


def all_customers(extra: int = 10) -> tuple[CustomerRecord, ...]:
    rng = random.Random(SEED)
    generated = []
    for index in range(extra):
        name = _customer_name(index)
        segment = rng.choice(["standard", "standard", "priority"])
        generated.append(
            CustomerRecord(
                id=f"CUST-{2007 + index}",
                name=name,
                segment=segment,
                tier=segment,
                region=rng.choice(_REGIONS),
                credit_limit=Decimal(rng.choice([50000, 80000, 120000, 150000])).quantize(CENT),
                payment_terms_days=rng.choice([30, 45, 60]),
            )
        )
    return GOLDEN_CUSTOMERS + tuple(generated)


BILLABLE = ("confirmed", "processing", "fulfilled")


def generated_orders(customers: tuple[CustomerRecord, ...] = None, count: int = GENERATED_ORDER_COUNT,
                     products_list: tuple[ProductRecord, ...] = None, min_billable: int = 0) -> tuple[OrderRecord, ...]:
    """Deterministic order history over the 24 months before AS_OF. ``count`` sets how many are generated."""
    customers = customers or all_customers()
    products = {product.sku: product for product in (products_list or all_products())}
    rng = random.Random(SEED + 1)
    created_dates = sorted(AS_OF - timedelta(days=rng.randint(1, 730)) for _ in range(count))
    orders = []
    for index, created in enumerate(created_dates):
        customer = rng.choice(customers)
        recent = (AS_OF - created).days <= 30
        status = rng.choice(["draft", "confirmed", "processing"]) if recent else rng.choice(
            ["fulfilled", "fulfilled", "fulfilled", "confirmed", "cancelled"]
        )
        line_count = rng.randint(1, 3)
        skus = rng.sample(sorted(products), line_count)
        lines = []
        for sku in skus:
            product = products[sku]
            quantity = rng.randint(10, 400) if product.uom != "kg" else rng.randint(100, 2000)
            factor = Decimal(rng.randint(95, 105)) / Decimal(100)
            lines.append(LineRecord(sku, quantity, (product.list_price * factor).quantize(PRICE_PLACES)))
        orders.append(
            OrderRecord(
                id=f"ORD-{GENERATED_ORDER_START + index}",
                customer_id=customer.id,
                status=status,
                created_on=created,
                requested_delivery=created + timedelta(days=rng.randint(5, 30)),
                customer_po_ref=f"PO-{rng.randint(10000, 99999)}",
                lines=tuple(lines),
            )
        )
    # Full profile only: cancelled orders are re-opened as fulfilled, in order, until enough orders can be invoiced.
    billable = sum(1 for order in orders if order.status in BILLABLE)
    for index, order in enumerate(orders):
        if billable >= min_billable:
            break
        if order.status == "cancelled":
            orders[index] = replace(order, status="fulfilled")
            billable += 1
    return tuple(orders)


def generated_invoices(orders: tuple[OrderRecord, ...], customers: tuple[CustomerRecord, ...] = None) -> tuple[InvoiceRecord, ...]:
    """One invoice per billed generated order. Amounts are sums of Decimal line totals."""
    customers = {customer.id: customer for customer in (customers or all_customers())}
    rng = random.Random(SEED + 2)
    invoices = []
    number = GENERATED_INVOICE_START
    for order in orders:
        if order.status not in ("confirmed", "processing", "fulfilled"):
            continue
        amount = sum(
            (Decimal(line.quantity) * line.unit_price for line in order.lines), Decimal("0")
        ).quantize(CENT)
        customer = customers[order.customer_id]
        issued = order.created_on + timedelta(days=rng.randint(1, 3))
        due = issued + timedelta(days=customer.payment_terms_days)
        if due <= AS_OF and order.status == "fulfilled" and rng.random() < 0.8:
            status, paid = "paid", amount
        elif due <= AS_OF and rng.random() < 0.3:
            status, paid = "partially_paid", (amount / 2).quantize(CENT)
        else:
            status, paid = "open", Decimal("0.00")
        invoices.append(
            InvoiceRecord(f"INV-{number}", order.id, order.customer_id, amount, paid, status, issued, due)
        )
        number += 1
    return tuple(invoices)
