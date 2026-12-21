"""Chat with the assistant in the terminal, without WhatsApp."""
from dotenv import load_dotenv

from piolet import assistant, orders

load_dotenv()
db = orders.connect("piolet.db")
while text := input("Vous : ").strip():
    print(assistant.reply_to(db, "console", text), "\n")
