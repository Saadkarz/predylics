import hmac
import logging
import os
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

from flask import Flask, abort, render_template, request

import whatsapp
from medecin import prescriptions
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
    doctor = prescriptions.doctor_number(prescriptions.load_config())
    with database() as db:
        for number, message in whatsapp.incoming_messages(request.get_json()):
            answer = choose_service(number, message, doctor)
            if answer and message["type"] != "reaction" and is_new(db, message["id"]):
                worker.submit(handle, answer, number["phone_number_id"], message)
    return "", 200


@app.get("/confidentialite")
def privacy():
    return render_template("confidentialite.html")


def is_new(db, message_id):
    """Meta may deliver the same message several times."""
    return db.execute("INSERT OR IGNORE INTO received VALUES (?)", (message_id,)).rowcount == 1


def choose_service(number, message, doctor):
    piolet = number["phone_number_id"] == os.environ["PIOLET_PHONE_NUMBER_ID"]
    if doctor and prescriptions.digits(number["display_phone_number"]) == doctor:
        # When both exercises share one test number, documents go to the doctor.
        if message["type"] == "document" or not piolet:
            return prescriptions.handle
    return answer_order if piolet else None


def answer_order(number_id, message):
    with database() as db:
        if message["type"] == "text":
            return assistant.reply_to(db, message["from"], text=message["text"]["body"])
        if message["type"] == "audio":
            return assistant.reply_to(db, message["from"], audio=whatsapp.download(message["audio"]["id"]))
    return "Je lis seulement les messages écrits et les notes vocales."


def handle(answer, number_id, message):
    try:
        reply = answer(number_id, message)
        if reply:
            whatsapp.send_text(number_id, message["from"], reply)
    except Exception:
        logging.exception("Message %s failed", message["id"])
