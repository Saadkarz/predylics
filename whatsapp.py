import hashlib
import hmac
import os

import requests

API = "https://graph.facebook.com/v25.0"


def valid_signature(body, signature):
    expected = hmac.new(os.environ["META_APP_SECRET"].encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(f"sha256={expected}".encode(), signature.encode())


def incoming_messages(payload):
    """Yield (receiving phone number ID, message)."""
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            for message in value.get("messages", []):
                yield value["metadata"]["phone_number_id"], message


def send_text(phone_number_id, to, text):
    response = requests.post(
        f"{API}/{phone_number_id}/messages",
        headers=headers(),
        json={"messaging_product": "whatsapp", "to": to, "type": "text", "text": {"body": text}},
        timeout=15,
    )
    response.raise_for_status()


def download(media_id):
    """Return (content, MIME type)."""
    media = requests.get(f"{API}/{media_id}", headers=headers(), timeout=15)
    media.raise_for_status()
    content = requests.get(media.json()["url"], headers=headers(), timeout=30)
    content.raise_for_status()
    # Voice notes arrive as "audio/ogg; codecs=opus", Gemini wants the bare type.
    return content.content, media.json()["mime_type"].split(";")[0]


def headers():
    return {"Authorization": f"Bearer {os.environ['META_ACCESS_TOKEN']}"}
