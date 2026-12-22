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

## Étapes proposées

Pour utiliser WhatsApp, renseignez aussi les variables `META_` et `PIOLET_PHONE_NUMBER_ID` dans `.env`. Pour changer de numéro, il suffit de modifier `PIOLET_PHONE_NUMBER_ID`.

```
.venv\Scripts\python -m flask run --port 8000
cloudflared tunnel --url http://localhost:8000
```

Dans Meta, l'URL de rappel est l'adresse donnée par `cloudflared`, suivie de `/webhook`. Il faut ensuite s'abonner au champ `messages`.
