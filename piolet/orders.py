import csv
import math
import sqlite3
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path

CATALOGUE = Path(__file__).with_name("catalogue.csv")

SCHEMA = """
CREATE TABLE IF NOT EXISTS products (
    ref TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    surface_m2 TEXT NOT NULL,
    price_cents INTEGER NOT NULL,
    stock INTEGER NOT NULL CHECK (stock >= 0)
);
CREATE TABLE IF NOT EXISTS quotes (
    id INTEGER PRIMARY KEY,
    customer TEXT NOT NULL,
    number INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    UNIQUE (customer, number)
);
CREATE TABLE IF NOT EXISTS quote_lines (
    quote_id INTEGER NOT NULL REFERENCES quotes (id),
    ref TEXT NOT NULL REFERENCES products (ref),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    price_cents INTEGER NOT NULL,
    PRIMARY KEY (quote_id, ref)
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY,
    customer TEXT NOT NULL,
    author TEXT NOT NULL,
    text TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS received (message_id TEXT PRIMARY KEY);
"""


class OrderError(Exception):
    """The message is in French because it is sent to the customer."""


def connect(path):
    db = sqlite3.connect(path, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(SCHEMA)
    with CATALOGUE.open(encoding="utf-8", newline="") as f:
        # Existing products are kept: their stock already reflects past orders.
        db.executemany(
            "INSERT OR IGNORE INTO products VALUES (:ref, :name, :surface_m2, :price_cents, :stock)",
            csv.DictReader(f),
        )
    return db


@contextmanager
def transaction(db):
    # IMMEDIATE takes the write lock first, so two orders cannot read the same stock.
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        db.execute("ROLLBACK")
        raise
    db.execute("COMMIT")


def get_product(db, ref):
    product = db.execute("SELECT * FROM products WHERE ref = ?", (ref,)).fetchone()
    if product is None:
        raise OrderError(f"Je ne trouve pas la référence {ref} dans notre catalogue.")
    return product


def pieces_for_surface(db, ref, surface_m2):
    """Boards are sold whole, so the count is rounded up. Pass the surface as text or Decimal."""
    return math.ceil(Decimal(surface_m2) / Decimal(get_product(db, ref)["surface_m2"]))


def create_quote(db, customer, quantities):
    """Quote {ref: pieces} and return (number, replaced number or None)."""
    if not quantities or any(quantity < 1 for quantity in quantities.values()):
        raise OrderError("Indiquez une quantité d'au moins une plaque.")
    with transaction(db):
        products = {ref: get_product(db, ref) for ref in quantities}
        for ref, quantity in quantities.items():
            check_stock(products[ref], quantity)
        replaced = open_quote(db, customer)
        if replaced:
            set_status(db, replaced["id"], "replaced")
        number = db.execute(
            "SELECT COALESCE(MAX(number), 0) + 1 FROM quotes WHERE customer = ?", (customer,)
        ).fetchone()[0]
        quote_id = db.execute(
            "INSERT INTO quotes (customer, number) VALUES (?, ?)", (customer, number)
        ).lastrowid
        db.executemany(
            "INSERT INTO quote_lines VALUES (?, ?, ?, ?)",
            [(quote_id, ref, quantity, products[ref]["price_cents"]) for ref, quantity in quantities.items()],
        )
    return number, replaced["number"] if replaced else None


def confirm_quote(db, customer, number):
    """Reserve the stock. Confirming the same quote twice reserves it once."""
    with transaction(db):
        quote = db.execute(
            "SELECT * FROM quotes WHERE customer = ? AND number = ?", (customer, number)
        ).fetchone()
        if quote is None:
            raise OrderError(f"Je ne trouve pas de devis {number}.")
        if quote["status"] == "confirmed":
            return
        if quote["status"] != "open":
            current = open_quote(db, customer)
            hint = f" Votre devis en cours est le devis {current['number']}." if current else ""
            raise OrderError(f"Le devis {number} n'est plus valable.{hint}")
        for line in quote_lines(db, quote["id"]):
            check_stock(line, line["quantity"])
            db.execute(
                "UPDATE products SET stock = stock - ? WHERE ref = ?", (line["quantity"], line["ref"])
            )
        set_status(db, quote["id"], "confirmed")


def cancel_quote(db, customer):
    """Cancel the open quote and return its number."""
    with transaction(db):
        quote = open_quote(db, customer)
        if quote is None:
            raise OrderError("Vous n'avez pas de devis en cours.")
        set_status(db, quote["id"], "cancelled")
    return quote["number"]


def quote_text(db, customer, number, replaced=None):
    title = f"*Devis {number}*" + (f"\n_Remplace le devis {replaced}_" if replaced else "")
    return (
        f"{title}\n\n{order_summary(db, customer, number)}\n\n"
        f"Pour commander, écrivez ou dites « *Je valide le devis {number}* ».\n"
        "Vous pouvez aussi modifier la demande ou répondre « *Annuler* »."
    )


def order_summary(db, customer, number):
    quote = db.execute(
        "SELECT id FROM quotes WHERE customer = ? AND number = ?", (customer, number)
    ).fetchone()
    lines = quote_lines(db, quote["id"])
    details = [
        f"• *{line['name']}* ({line['ref']})\n"
        f"   {line['quantity']} pièce{'s' if line['quantity'] > 1 else ''}"
        f" à {euros(line['price_cents'])}{' chacune' if line['quantity'] > 1 else ''}"
        for line in lines
    ]
    total = sum(line["quantity"] * line["price_cents"] for line in lines)
    return "\n".join(details) + f"\n\n*Total à payer : {euros(total)}*"


def quote_lines(db, quote_id):
    return db.execute(
        "SELECT l.ref, l.quantity, l.price_cents, p.name, p.stock"
        " FROM quote_lines l JOIN products p USING (ref) WHERE l.quote_id = ? ORDER BY l.rowid",
        (quote_id,),
    ).fetchall()


def open_quote(db, customer):
    return db.execute(
        "SELECT * FROM quotes WHERE customer = ? AND status = 'open'", (customer,)
    ).fetchone()


def set_status(db, quote_id, status):
    db.execute("UPDATE quotes SET status = ? WHERE id = ?", (status, quote_id))


def check_stock(product, quantity):
    if quantity > product["stock"]:
        raise OrderError(f"Stock insuffisant pour {product['name']} : il en reste {product['stock']}.")


def euros(cents):
    return f"{cents // 100},{cents % 100:02d} €"
