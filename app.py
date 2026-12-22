import hmac
import logging
import os
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

from flask import Flask, abort, render_template, request

import whatsapp
from piolet import assistant, orders

app = Flask(__name__)
# Meta wants a fast answer, so messages are handled after it. One worker keeps them in order.
# shortcut: messages still waiting are lost on a restart, use a real queue in production.
worker = ThreadPoolExecutor(max_workers=1)


def database():
    return closing(orders.connect(os.environ.get("DATABASE", "piolet.db")))


@app.get("/webhook")
def verify():
    token = request.args.get("hub.verify_token", "")
    if not hmac.compare_digest(token.encode(), os.environ["META_VERIFY_TOKEN"].encode()):
        abort(403)
    return request.args.get("hub.challenge", ""), {"Content-Type": "text/plain"}


@app.post("/webhook")
def receive():
    if not whatsapp.valid_signature(request.get_data(), request.headers.get("X-Hub-Signature-256", "")):
        abort(403)
    with database() as db:
        for number_id, message in whatsapp.incoming_messages(request.get_json()):
            if number_id == os.environ["PIOLET_PHONE_NUMBER_ID"] and is_new(db, message["id"]):
                worker.submit(handle, number_id, message)
    return "", 200


@app.get("/confidentialite")
def privacy():
    return render_template("confidentialite.html")


def is_new(db, message_id):
    """Meta may deliver the same message several times."""
    return db.execute("INSERT OR IGNORE INTO received VALUES (?)", (message_id,)).rowcount == 1


def handle(number_id, message):
    customer = message["from"]
    try:
        with database() as db:
            if message["type"] == "text":
                reply = assistant.reply_to(db, customer, text=message["text"]["body"])
            elif message["type"] == "audio":
                reply = assistant.reply_to(db, customer, audio=whatsapp.download(message["audio"]["id"]))
            elif message["type"] == "reaction":
                return
            else:
                reply = "Je lis seulement les messages écrits et les notes vocales."
        whatsapp.send_text(number_id, customer, reply)
    except Exception:
        logging.exception("Message %s failed", message["id"])
