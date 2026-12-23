import configparser
import hashlib
import io
import logging
import re
import sqlite3
from contextlib import closing
from pathlib import Path

import requests
from pypdf import PdfReader

import whatsapp

FOLDER = Path(__file__).parent
PATIENT_ID = re.compile(r"Identifiant patient fictif\s*/\s*(\w+)")

CONTACT = "Contactez le cabinet."


class Refused(Exception):
    """The message is in French because it is sent to the patient."""


def load_config():
    # Read for every message, so the doctor never has to restart anything.
    config = configparser.ConfigParser(interpolation=None)
    config.BOOLEAN_STATES = {"oui": True, "non": False}
    config.read(FOLDER / "config.ini", encoding="utf-8-sig")
    return config


def doctor_number(config):
    return digits(config.get("medecin", "numero", fallback=""))


def handle(number_id, message):
    """Answer a patient. Return the text to send, or None once the prescription is sent."""
    if message["type"] != "document":
        return "Envoyez ici votre résultat d'analyse en PDF pour recevoir votre ordonnance."
    try:
        config = load_config()
        patient = find_patient(config, message["from"])
        result = read_result(message["document"], patient)
        prescription = find_prescription(config[patient], patient)
        save_result(patient, result)
        send_once(number_id, message["from"], patient, prescription)
    except Refused as refusal:
        logging.warning("Result refused for %s: %s", message["id"], refusal)
        return str(refusal)


def find_patient(config, phone):
    patients = [
        name for name in config.sections()
        if name != "medecin" and digits(config[name].get("telephone", "")) == digits(phone)
    ]
    # A number shared by two patients does not say whose prescription to send.
    if len(patients) != 1:
        raise Refused(f"Je ne peux pas vous identifier avec ce numéro. {CONTACT}")
    return patients[0]


def read_result(document, patient):
    if document.get("mime_type") != "application/pdf":
        raise Refused("Envoyez votre résultat d'analyse au format PDF.")
    content, _ = whatsapp.download(document["id"])
    text = pdf_text(content)
    if "bilan" not in text.lower():
        raise Refused("Ce document ne ressemble pas à un résultat d'analyse.")
    if patient_ids(text) != {patient}:
        raise Refused(f"Ce résultat ne correspond pas à votre dossier. {CONTACT}")
    return content


def find_prescription(settings, patient):
    unavailable = Refused(f"Votre ordonnance n'est pas encore disponible. {CONTACT}")
    if not settings.getboolean("autorisee", fallback=False):
        raise unavailable
    # Only the file name counts, so the setting cannot point outside the folder.
    path = FOLDER / "ordonnances" / Path(settings.get("ordonnance", "")).name
    if not path.is_file():
        logging.error("Prescription missing for %s", patient)
        raise unavailable
    content = path.read_bytes()
    text = pdf_text(content)
    if "ordonnance" not in text.lower() or patient_ids(text) != {patient}:
        logging.error("%s is not a prescription for %s", path.name, patient)
        raise unavailable
    return content


def send_once(number_id, phone, patient, prescription):
    key = (patient, hashlib.sha256(prescription).hexdigest())
    with closing(sqlite3.connect(FOLDER / "medecin.db", isolation_level=None)) as db:
        db.execute("CREATE TABLE IF NOT EXISTS sent (patient TEXT, sha256 TEXT, PRIMARY KEY (patient, sha256))")
        if db.execute("SELECT 1 FROM sent WHERE patient = ? AND sha256 = ?", key).fetchone():
            raise Refused(f"Votre ordonnance vous a déjà été envoyée dans cette conversation. {CONTACT}")
        media_id = whatsapp.upload_pdf(number_id, prescription)
        db.execute("INSERT INTO sent VALUES (?, ?)", key)
        try:
            whatsapp.send_pdf(number_id, phone, media_id, f"ordonnance-{patient}.pdf", "Voici votre ordonnance.")
        except requests.HTTPError:
            # Meta refused it, so it can be tried again. After a timeout it may have been delivered.
            db.execute("DELETE FROM sent WHERE patient = ? AND sha256 = ?", key)
            raise


def save_result(patient, content):
    folder = FOLDER / "resultats"
    folder.mkdir(exist_ok=True)
    (folder / f"{patient}-{hashlib.sha256(content).hexdigest()[:12]}.pdf").write_bytes(content)


def pdf_text(content):
    try:
        return "\n".join(page.extract_text() for page in PdfReader(io.BytesIO(content)).pages)
    except Exception as error:  # pypdf raises many types on a damaged file
        raise Refused("Je n'arrive pas à lire ce PDF. Pouvez-vous le renvoyer ?") from error


def patient_ids(text):
    return set(PATIENT_ID.findall(text))


def digits(phone):
    return re.sub(r"\D", "", phone)
