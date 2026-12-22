import logging

from piolet import orders
from piolet.understanding import UnderstandingError, transcribe, understand

HISTORY_SIZE = 10


def reply_to(db, customer, text=None, audio=None):
    products = db.execute("SELECT * FROM products ORDER BY rowid").fetchall()
    try:
        if audio:
            text = transcribe(*audio)
        request = understand(products, history(db, customer), text)
    except UnderstandingError:
        logging.error("Message not understood")
        return "Je n'ai pas pu traiter votre message. Pouvez-vous le renvoyer dans un instant ?"
    try:
        reply = answer(db, customer, products, request)
    except orders.OrderError as error:
        reply = str(error)
    db.executemany(
        "INSERT INTO messages (customer, author, text) VALUES (?, ?, ?)",
        [(customer, "Client", text), (customer, "PIOLET", reply)],
    )
    return reply


def answer(db, customer, products, request):
    if request["intent"] == "confirm":
        return confirm(db, customer, request["quote_number"])
    if request["intent"] == "cancel":
        return f"Le devis {orders.cancel_quote(db, customer)} est annulé."
    if request["intent"] == "catalogue":
        return catalogue_text(products)
    if request["intent"] == "order" and request["items"]:
        return quote(db, customer, products, request["items"])
    return (
        "Dites-moi quel produit il vous faut et en quelle quantité, "
        "par exemple « 7 m² de plaques standard »."
    )


def confirm(db, customer, number):
    if number is None:
        # A number lost in a voice note must not confirm the wrong quote.
        current = orders.open_quote(db, customer)
        if current is None:
            raise orders.OrderError("Vous n'avez pas de devis en cours.")
        return f"Pour confirmer, écrivez ou dites « *Je valide le devis {current['number']}* »."
    orders.confirm_quote(db, customer, number)
    return f"✅ *Votre commande est confirmée !*\n\n{orders.order_summary(db, customer, number)}"


def quote(db, customer, products, items):
    names = {p["ref"]: p["name"] for p in products}
    quantities = {}
    for item in items:
        refs = [ref for ref in names if ref in item["refs"]]
        if not refs:
            return "Je ne trouve pas ce produit.\n\n" + catalogue_text(products)
        if len(refs) > 1:
            choices = "\n".join(f"• *{names[ref]}* ({ref})" for ref in refs)
            return f"Quelle plaque voulez-vous ?\n\n{choices}"
        ref, quantity = refs[0], item["quantity"]
        if quantity is None:
            return f"Quelle quantité voulez-vous pour {names[ref]} ? En pièces ou en m²."
        if item["unit"] == "m2":
            quantity = orders.pieces_for_surface(db, ref, quantity)
        elif quantity != int(quantity):
            return f"Les plaques se vendent entières. Combien de pièces voulez-vous pour {names[ref]} ?"
        quantities[ref] = quantities.get(ref, 0) + int(quantity)
    number, replaced = orders.create_quote(db, customer, quantities)
    return orders.quote_text(db, customer, number, replaced)


def catalogue_text(products):
    return "*Nos plaques*\n\n" + "\n\n".join(
        f"• *{p['name']}* ({p['ref']})\n"
        f"   {p['surface_m2'].replace('.', ',')} m² · {orders.euros(p['price_cents'])} · {p['stock']} en stock"
        for p in products
    )


def history(db, customer):
    rows = db.execute(
        "SELECT author, text FROM messages WHERE customer = ? ORDER BY id DESC LIMIT ?",
        (customer, HISTORY_SIZE),
    ).fetchall()
    return rows[::-1]
