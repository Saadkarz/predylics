# Test technique Predylics

Deux assistants WhatsApp dans une même application Flask.

| Livrable | Où le trouver |
|---|---|
| Exercice 1, commandes PIOLET | `piolet/` |
| Exercice 2, ordonnances | `medecin/` |
| Échanges avec WhatsApp | `app.py` et `whatsapp.py` |
| Vidéos de démonstration | `docs/` |
| Tests | `tests/` |
| Ressources Google Cloud | `infra/main.tf` |
| Pipeline CI/CD | `.github/workflows/ci.yml` |

## Exercice 1 : commandes PIOLET

Le client écrit ou envoie une note vocale sur WhatsApp, reçoit un devis, le modifie ou le valide dans la même conversation.

[![Vidéo de l'exercice 1](docs/exercice1-piolet.jpg)](docs/exercice1-piolet.mp4)

[Voir la vidéo (2 min 18)](docs/exercice1-piolet.mp4) : commande par note vocale, changement d'avis, ancien devis refusé, validation et stock mis à jour.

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

Le patient envoie son résultat d'analyse en PDF au numéro du médecin et reçoit son ordonnance dans la même conversation.

[![Vidéo de l'exercice 2](docs/exercice2-medecin.jpg)](docs/exercice2-medecin.mp4)

[Voir la vidéo (1 min 17)](docs/exercice2-medecin.mp4) : résultat d'un autre patient refusé, ordonnance reçue, second envoi bloqué.

- `medecin/config.example.ini` montre les réglages du médecin : son numéro WhatsApp, puis le téléphone, l'ordonnance et l'autorisation de chaque patient.
- `medecin/ordonnances/` contient les ordonnances PDF. Pour en changer une, il suffit de remplacer le fichier.
- `medecin/prescriptions.py` contient les contrôles et l'envoi.
- `medecin/exemples/` contient les deux résultats fictifs fournis.
- `tests/test_prescriptions.py` couvre les erreurs de destinataire et les doublons.

Le médecin copie `config.example.ini` vers `config.ini` et le modifie avec un éditeur de texte. Le fichier est relu à chaque message, sans redémarrage.

L'ordonnance part seulement si toutes ces conditions sont réunies :

1. le numéro de l'expéditeur correspond à un seul patient ;
2. l'identifiant écrit dans le résultat est celui de ce patient ;
3. le médecin a mis `autorisee = oui` ;
4. l'identifiant écrit dans l'ordonnance est aussi celui de ce patient ;
5. cette ordonnance ne lui a pas déjà été envoyée.

Si le médecin remplace le PDF, la nouvelle version peut être envoyée. Si Meta ne répond pas à temps, l'envoi n'est pas retenté, car le patient a peut-être déjà reçu le document.

L'identifiant est lu dans le texte du PDF. Un résultat scanné, sans texte, est donc refusé.

Meta ne fournit qu'un numéro de test. S'il est utilisé pour les deux exercices, les documents vont au médecin et les autres messages à PIOLET.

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

## Pipeline CI/CD

GitHub Actions lance `.github/workflows/ci.yml` à chaque pull request et à chaque push sur `main`.

| Tâche | Rôle | Dépend de |
|---|---|---|
| `test` | installe les dépendances et lance `pytest` | |
| `terraform` | vérifie le format et la validité de `infra/main.tf` | |
| `image` | construit l'image Docker, la démarre et ouvre une page | `test` |
| `deploy` | publie l'image et met à jour Cloud Run | `image` et `terraform` |

Une tâche en échec bloque celles qui en dépendent. `deploy` ne tourne que sur `main`, et seulement si la variable `GCP_PROJECT` est définie dans le dépôt.

## Étapes proposées, non testées

L'infrastructure est une esquisse, comme demandé. Le pipeline vérifie sa validité, mais elle n'a pas été déployée. Pour le faire :

1. Créez les ressources décrites en commentaires à la fin de `infra/main.tf`, en particulier une base de données. Les fichiers SQLite seraient perdus à chaque redémarrage de Cloud Run.
2. Créez les secrets, puis ajoutez leurs valeurs dans Secret Manager :

   ```
   terraform -chdir=infra init
   terraform -chdir=infra apply -target=google_secret_manager_secret.app -var project=PROJET -var image=IMAGE -var piolet_phone_number_id=ID
   ```

3. Lancez le même `apply` sans `-target`.
4. Définissez dans GitHub les variables `GCP_PROJECT`, `GCP_REGION`, `GCP_IDENTITY_PROVIDER` et `GCP_DEPLOY_ACCOUNT` pour activer `deploy`.
