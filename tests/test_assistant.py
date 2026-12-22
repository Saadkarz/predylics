import json
from decimal import Decimal

import pytest

from piolet import assistant, orders, understanding

ALICE = "33600000001"


@pytest.fixture
def db():
    connection = orders.connect(":memory:")
    yield connection
    connection.close()


@pytest.fixture
def say(db, monkeypatch):
    def send(intent, *items, number=None, text="message", audio=None):
        request = {
            "intent": intent,
            "quote_number": number,
            "items": [{"refs": refs, "quantity": quantity, "unit": unit} for refs, quantity, unit in items],
        }
        monkeypatch.setattr(assistant, "understand", lambda *args: request)
        monkeypatch.setattr(assistant, "transcribe", lambda *args: "note vocale")
        return assistant.reply_to(db, ALICE, None if audio else text, audio)

    return send


def test_order_changed_then_confirmed(db, say):
    assert "3 pièces à 9,20 €" in say("order", (["STD"], 7, "m2"))
    assert say("order", (["HYD"], 5, "piece")).startswith("*Devis 2*\n_Remplace le devis 1_")
    assert say("confirm", number=1) == "Le devis 1 n'est plus valable. Votre devis en cours est le devis 2."
    confirmation = say("confirm", number=2)
    assert "Votre commande est confirmée !" in confirmation
    assert "74,00 €" in confirmation
    assert orders.get_product(db, "HYD")["stock"] == 7


@pytest.mark.parametrize(
    "item, question",
    [
        ((["HYD", "MINI"], 5, "piece"), "Quelle plaque voulez-vous"),
        ((["STD"], None, "piece"), "Quelle quantité"),
        ((["STD"], Decimal("2.5"), "piece"), "se vendent entières"),
        ((["BOIS"], 5, "piece"), "Je ne trouve pas ce produit"),
        ((["STD"], -3, "m2"), "au moins une plaque"),
        ((["HYD"], 13, "piece"), "il en reste 12"),
    ],
)
def test_unclear_or_impossible_order_creates_no_quote(db, say, item, question):
    assert question in say("order", item)
    assert orders.open_quote(db, ALICE) is None


def test_same_product_twice_is_added_up(say):
    assert "4 pièces" in say("order", (["STD"], 1, "piece"), (["STD"], 7, "m2"))


def test_confirm_and_cancel_without_quote(say):
    assert "pas de devis en cours" in say("confirm")
    assert "pas de devis en cours" in say("cancel")


def test_voice_note_is_kept_as_text_in_the_history(db, say):
    say("catalogue", audio=(b"ogg", "audio/ogg"))
    assert [m["text"] for m in assistant.history(db, ALICE)][0] == "note vocale"


def test_confirming_without_a_number_asks_for_it(db, say):
    say("order", (["HYD"], 5, "piece"))
    assert "Je valide le devis 1" in say("confirm")
    assert orders.get_product(db, "HYD")["stock"] == 12


def test_voice_note_is_transcribed_without_the_conversation(monkeypatch):
    sent = []
    monkeypatch.setattr(understanding, "generate", lambda *args: sent.append(args) or {"transcript": "devis 2"})
    assert understanding.transcribe(b"ogg", "audio/ogg") == "devis 2"
    assert "Échanges" not in str(sent)


def test_failure_is_reported_and_leaves_the_quote_open(db, say, monkeypatch):
    say("order", (["STD"], 1, "piece"))

    def fail(*args):
        raise understanding.UnderstandingError("timeout")

    monkeypatch.setattr(assistant, "understand", fail)
    assert "renvoyer" in assistant.reply_to(db, ALICE, "Je valide")
    assert orders.open_quote(db, ALICE)["number"] == 1


class Response:
    def __init__(self, text):
        self.text = text

    def raise_for_status(self):
        pass

    def json(self):
        return {"candidates": [{"content": {"parts": [{"text": self.text}]}}]}


def test_next_model_takes_over_when_one_is_busy(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setenv("GEMINI_MODELS", "busy,ready")

    def post(url, **kwargs):
        if "busy" in url:
            raise understanding.requests.Timeout
        return Response(json.dumps({"quantity": 4.5}))

    monkeypatch.setattr(understanding.requests, "post", post)
    assert understanding.understand([], [], "bonjour")["quantity"] == Decimal("4.5")

    monkeypatch.setattr(understanding.requests, "post", lambda *a, **k: Response("not json"))
    with pytest.raises(understanding.UnderstandingError):
        understanding.understand([], [], "bonjour")
