import hashlib
import hmac
import json

import pytest

import app as web
import whatsapp
from medecin import prescriptions

PHONE_ID = "111"
CUSTOMER = "33600000001"


class Now:
    def submit(self, function, *args):
        function(*args)


@pytest.fixture
def sent(tmp_path, monkeypatch):
    for name, value in {
        "DATABASE": str(tmp_path / "test.db"),
        "META_APP_SECRET": "secret",
        "META_VERIFY_TOKEN": "verify",
        "PIOLET_PHONE_NUMBER_ID": PHONE_ID,
    }.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(prescriptions, "FOLDER", tmp_path)
    messages = []
    monkeypatch.setattr(web, "worker", Now())
    monkeypatch.setattr(whatsapp, "send_text", lambda *args: messages.append(args))
    monkeypatch.setattr(whatsapp, "download", lambda media_id: (b"ogg", "audio/ogg"))
    monkeypatch.setattr(web.assistant, "reply_to", lambda db, customer, text=None, audio=None: text or audio[1])
    return messages


def post(message, phone_id=PHONE_ID, secret=b"secret"):
    value = {"metadata": {"phone_number_id": phone_id, "display_phone_number": "15550000000"}, "messages": [{"from": CUSTOMER, **message}]}
    body = json.dumps({"entry": [{"changes": [{"value": value}]}]}).encode()
    signature = "sha256=" + hmac.new(secret, body, hashlib.sha256).hexdigest()
    return web.app.test_client().post(
        "/webhook", data=body, content_type="application/json", headers={"X-Hub-Signature-256": signature}
    ).status_code


def text(body, message_id="m1"):
    return {"id": message_id, "type": "text", "text": {"body": body}}


def test_text_is_answered_once_in_the_same_conversation(sent):
    assert post(text("bonjour")) == 200
    assert post(text("bonjour")) == 200
    assert sent == [(PHONE_ID, CUSTOMER, "bonjour")]


def test_voice_note_is_downloaded(sent):
    post({"id": "m1", "type": "audio", "audio": {"id": "media"}})
    assert sent == [(PHONE_ID, CUSTOMER, "audio/ogg")]


def test_other_types_get_an_explanation(sent):
    post({"id": "m1", "type": "image", "image": {"id": "media"}})
    assert "notes vocales" in sent[0][2]


def test_forged_request_is_refused(sent):
    assert post(text("bonjour"), secret=b"wrong") == 403
    assert web.app.test_client().post("/webhook", data=b"{}").status_code == 403
    assert sent == []


def test_message_for_another_number_is_ignored(sent):
    assert post(text("bonjour"), phone_id="999") == 200
    assert sent == []


@pytest.mark.parametrize("piolet_id, kind, service", [
    (PHONE_ID, "document", "doctor"),
    (PHONE_ID, "text", "piolet"),
    ("222", "text", "doctor"),
])
def test_doctor_number_can_be_shared_with_piolet(sent, tmp_path, monkeypatch, piolet_id, kind, service):
    (tmp_path / "config.ini").write_text("[medecin]\nnumero = +1 555 000 0000\n")
    monkeypatch.setenv("PIOLET_PHONE_NUMBER_ID", piolet_id)
    monkeypatch.setattr(web.prescriptions, "handle", lambda *args: "doctor")
    monkeypatch.setattr(web, "answer_order", lambda *args: "piolet")
    post({"id": "m1", "type": kind})
    assert sent == [(PHONE_ID, CUSTOMER, service)]


def test_status_updates_are_accepted(sent):
    body = json.dumps({"entry": [{"changes": [{"value": {"statuses": [{}]}}]}]}).encode()
    assert list(whatsapp.incoming_messages(json.loads(body))) == []


def test_webhook_verification(sent):
    client = web.app.test_client()
    query = {"hub.mode": "subscribe", "hub.challenge": "42", "hub.verify_token": "verify"}
    assert client.get("/webhook", query_string=query).data == b"42"
    assert client.get("/webhook", query_string={**query, "hub.verify_token": "no"}).status_code == 403


def test_privacy_page(sent):
    assert web.app.test_client().get("/confidentialite").status_code == 200
