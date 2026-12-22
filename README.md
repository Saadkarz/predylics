# Test technique Predylics

## Exercice 1 : commandes PIOLET

Le client écrit ou envoie une note vocale sur WhatsApp, reçoit un devis, le modifie ou le valide dans la même conversation.

- `piolet/catalogue.csv` contient les produits, les prix en centimes et le stock de départ.
- `piolet/orders.py` contient les règles de commande.
- `piolet/understanding.py` envoie le message, écrit ou vocal, à Gemini et reçoit une demande structurée.
- `piolet/assistant.py` transforme cette demande en réponse pour le client.
- `whatsapp.py` échange avec l'API WhatsApp de Meta.
- `app.py` reçoit les messages de Meta et envoie les réponses.
- `tests/` reprend le parcours de l'énoncé et les cas limites.

Gemini décrit seulement ce que veut le client. Les prix, les quantités et le stock sont calculés par le code. Si un mot désigne plusieurs produits, comme « hydrofuge », l'assistant demande lequel.

Une note vocale est d'abord transcrite seule. Quand Gemini voyait la conversation, il remplaçait parfois le numéro de devis entendu par celui du devis en cours. Sans numéro, l'assistant ne valide rien et redemande la phrase complète.

Chaque requête de Meta est vérifiée par sa signature. Un message livré deux fois ne reçoit qu'une réponse.

Les plaques se vendent entières : 7 m² de plaques standard donnent 3 pièces de 3 m². Le stock est vérifié au moment du devis, puis une seconde fois à la validation, car un autre client peut avoir commandé entre les deux. Il n'est réservé qu'à la validation.

Le fichier CSV sert à créer la base. Ensuite, le stock à jour est dans la base et relancer l'application ne le remet pas à zéro. Pour la même raison, modifier une ligne du CSV ne change pas un produit déjà enregistré.

## Exercice 2 : ordonnances

À faire.

## Commandes testées

Sous Windows, avec Python 3.12 :

```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest
```

Les tests simulent les réponses de Gemini et n'ont pas besoin de clé. Ceux de WhatsApp utilisent de faux messages Meta.

Pour discuter avec l'assistant dans le terminal, copiez `.env.example` vers `.env`, renseignez `GEMINI_API_KEY`, puis lancez :

```
.venv\Scripts\python -m piolet
```

`GEMINI_MODELS` liste les modèles à essayer dans l'ordre. Si le premier est saturé, le suivant répond.

Pour utiliser WhatsApp, renseignez aussi les variables `META_` et `PIOLET_PHONE_NUMBER_ID` dans `.env`. Pour changer de numéro, modifiez `PIOLET_PHONE_NUMBER_ID` et relancez l'application.

```
.venv\Scripts\python -m flask run --port 8000
ngrok http 8000
```

Dans l'application Meta :

1. Mettez l'adresse donnée par ngrok, suivie de `/webhook`, comme URL de rappel, et abonnez-vous au champ `messages`.
2. Mettez la même adresse, suivie de `/confidentialite`, comme politique de confidentialité, puis publiez l'application. Sans publication, Meta n'envoie pas les vrais messages.
3. Reliez le compte WhatsApp à l'application avec `POST /{WABA_ID}/subscribed_apps`. Le tableau de bord ne signale pas cet oubli.
