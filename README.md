# Test technique Predylics

## Exercice 1 : commandes PIOLET

En cours. Le catalogue, le calcul des quantités, les devis et la réservation du stock fonctionnent. La connexion à WhatsApp et la compréhension des messages restent à faire.

- `piolet/catalogue.csv` contient les produits, les prix en centimes et le stock de départ.
- `piolet/orders.py` contient les règles de commande.
- `tests/test_orders.py` reprend le parcours de l'énoncé et les cas limites.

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
