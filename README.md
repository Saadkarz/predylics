# Test technique Predylics

## Exercice 1 : commandes PIOLET

En cours. Il reste à connecter WhatsApp.

- `piolet/catalogue.csv` contient les produits, les prix en centimes et le stock de départ.
- `piolet/orders.py` contient les règles de commande.
- `piolet/understanding.py` envoie le message, écrit ou vocal, à Gemini et reçoit une demande structurée.
- `piolet/assistant.py` transforme cette demande en réponse pour le client.
- `tests/` reprend le parcours de l'énoncé et les cas limites.

Gemini décrit seulement ce que veut le client. Les prix, les quantités et le stock sont calculés par le code. Si un mot désigne plusieurs produits, comme « hydrofuge », l'assistant demande lequel.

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

Les tests simulent les réponses de Gemini et n'ont pas besoin de clé.

Pour discuter avec l'assistant dans le terminal, copiez `.env.example` vers `.env`, renseignez `GEMINI_API_KEY`, puis lancez :

```
.venv\Scripts\python -m piolet
```

`GEMINI_MODELS` liste les modèles à essayer dans l'ordre. Si le premier est saturé, le suivant répond.
