import shutil
from pathlib import Path

import pytest
import requests

import whatsapp
from medecin import prescriptions

SOURCE = Path(prescriptions.__file__).parent
ALICE = "33600000001"
BOB = "33600000002"


@pytest.fixture
def clinic(tmp_path, monkeypatch):
    shutil.copytree(SOURCE / "ordonnances", tmp_path / "ordonnances")
    config = (SOURCE / "config.example.ini").read_text(encoding="utf-8").replace("= non", "= oui")
    (tmp_path / "config.ini").write_text(config, encoding="utf-8")
    monkeypatch.setattr(prescriptions, "FOLDER", tmp_path)
    monkeypatch.setattr(whatsapp, "download", lambda name: ((SOURCE / name).read_bytes(), "application/pdf"))
    monkeypatch.setattr(whatsapp, "upload_pdf", lambda number_id, content: content)
    return tmp_path


@pytest.fixture
def sent(clinic, monkeypatch):
    documents = []
    monkeypatch.setattr(whatsapp, "send_pdf", lambda number, to, content, *rest: documents.append((to, content)))
    return documents


def send(phone, file="exemples/bilan-P01.pdf", mime_type="application/pdf"):
    document = {"id": file, "mime_type": mime_type}
    return prescriptions.handle("111", {"id": "m1", "from": phone, "type": "document", "document": document})


def prescription(patient):
    return (SOURCE / "ordonnances" / f"ordonnance-{patient}.pdf").read_bytes()


def edit(clinic, old, new):
    path = clinic / "config.ini"
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")


def test_each_patient_gets_their_own_prescription(clinic, sent):
    assert send(ALICE) is None
    assert send(BOB, "exemples/bilan-P02.pdf") is None
    assert sent == [(ALICE, prescription("P01")), (BOB, prescription("P02"))]
    assert len(list((clinic / "resultats").iterdir())) == 2


def test_second_result_does_not_send_again(sent):
    send(ALICE)
    assert "déjà été envoyée" in send(ALICE)
    assert len(sent) == 1


@pytest.mark.parametrize("phone, file, mime_type, reply", [
    ("33600000009", "exemples/bilan-P01.pdf", "application/pdf", "vous identifier"),
    (ALICE, "exemples/bilan-P02.pdf", "application/pdf", "ne correspond pas"),
    (ALICE, "ordonnances/ordonnance-P01.pdf", "application/pdf", "ne ressemble pas"),
    (ALICE, "prescriptions.py", "application/pdf", "pas à lire"),
    (ALICE, "exemples/bilan-P01.pdf", "image/png", "au format PDF"),
])
def test_refused_documents(sent, phone, file, mime_type, reply):
    assert reply in send(phone, file, mime_type)
    assert sent == []


@pytest.mark.parametrize("old, new, reply", [
    ("autorisee = oui", "autorisee = non", "pas encore disponible"),
    ("ordonnance-P01.pdf", "ordonnance-P02.pdf", "pas encore disponible"),
    ("ordonnance-P01.pdf", "absente.pdf", "pas encore disponible"),
    ("ordonnance-P01.pdf", "../config.ini", "pas encore disponible"),
    ("00 02", "00 01", "vous identifier"),
])
def test_settings_mistakes_never_send_the_wrong_file(clinic, sent, old, new, reply):
    edit(clinic, old, new)
    assert reply in send(ALICE)
    assert sent == []


def test_settings_change_without_restart(clinic, sent):
    edit(clinic, "00 01", "00 07")
    assert send("33600000007") is None
    assert "vous identifier" in send(ALICE)


@pytest.mark.parametrize("error, attempts", [(requests.HTTPError, 2), (requests.Timeout, 1)])
def test_only_a_clear_refusal_can_be_retried(clinic, monkeypatch, error, attempts):
    calls = []

    def fail(*args):
        calls.append(args)
        raise error

    monkeypatch.setattr(whatsapp, "send_pdf", fail)
    for _ in range(2):
        try:
            send(ALICE)
        except error:
            pass
    assert len(calls) == attempts


def test_text_explains_what_to_send(clinic):
    assert "PDF" in prescriptions.handle("111", {"id": "m1", "from": ALICE, "type": "text"})
