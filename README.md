# Agent d’analyse SQL et de génération de rapports PDF

Pose une question sur les vidéos YouTube de `rag_ionis`. Le projet produit un PDF avec une
synthèse, des tableaux et, si la question s’y prête, des graphiques. Construct
choisit les requêtes et rédige le rapport avec GPT-6 Luna par défaut. PostgreSQL
calcule les chiffres, puis Python les insère dans le document.

## Le projet en trois étapes

| Étape | Entrée | Sortie |
| --- | --- | --- |
| **Connecter** | Le rôle analytique PostgreSQL et l’accès SSH à Contabo | Une connexion à `rag_ionis` en lecture seule |
| **Analyser** | Ta question et les tables accessibles | Des résultats SQL en mémoire et des aperçus transmis à Construct |
| **Produire** | Le brouillon proposé par Construct et les résultats SQL | Un rapport validé, un PDF et une trace locale |

Pour suivre un cas concret, lis [le parcours d’une question](#parcours-dune-question).
Pour retrouver les composants dans le dépôt, consulte
[le guide de lecture du code](#guide-de-lecture-du-code).

### Explorer le pipeline dans le navigateur

Ouvre [le studio local](studio/index.html) dans ton navigateur. Au démarrage,
le Studio affiche une exécution sur les vidéos les plus vues de l’IONIS-STM,
avec GPT-6 Luna dans Construct et GPT-6.1 Terra pour les deux relectures.
La trace montre les appels SQL, les compteurs de tokens et les coûts estimés.
Clique une étape du graphe pour lire son
rôle et ses données, ou utilise les contrôles sous « Carte du pipeline » pour
suivre les événements dans l’ordre. L’inspecteur affiche un aperçu et le JSON
de l’événement sélectionné. Sur le nœud **Demande**, l’onglet **Lancement**
permet de copier une commande PowerShell reconstituée à partir de la question
et des paramètres de la trace. `--max-steps` limite les appels au modèle. Chaque
appel peut demander plusieurs outils. Pour le modèle et le juge, **Prompt**
montre les instructions du tour et **À ce tour précis** affiche la requête
et la réponse enregistrées.
Chaque outil a son propre nœud. **Aperçu et gestion du contexte** présente un
exemple de sortie. **Schéma JSON** montre sa définition et **À ce tour précis**
affiche la demande et la réponse de l’appel sélectionné. Le résultat complet
de `run_sql` est conservé dans ResultStore pendant l’analyse.

Le menu liste les traces du dossier `runs/` et permet de revenir à la trace
par défaut. Le projet met à jour le catalogue après chaque exécution. Recharge
le Studio pour voir les nouveaux rapports. Le menu permet aussi d’importer
un fichier seul. Le Studio relit ces traces localement dans le navigateur.

### Demander un rapport dans le Studio

Sous Windows, double-clique sur [Lancer-Studio.bat](Lancer-Studio.bat) pour ouvrir
la page de demande. Garde la fenêtre du serveur ouverte pendant l’utilisation.

Depuis la racine du projet, avec la base et le fichier `.env` prêts, démarre le serveur local.

```powershell
uv run --locked --env-file .env python scripts/serve_studio.py
```

Ouvre [Demander un rapport](http://127.0.0.1:8765/studio/rapport.html), saisis ta question
et télécharge le PDF obtenu. Chaque envoi lance la commande `report` avec ses réglages
par défaut et utilise uniquement le texte de la demande en cours. Les traces restent
disponibles dans l’explorateur du Studio.

## Générer un rapport

Ouvre un terminal à la racine du projet, dans le dossier qui contient ce README.
Après avoir renseigné `.env`, lance directement cette commande.

```powershell
uv run --locked report "Quelles vidéos ont le plus de vues d’après leur dernier relevé ?" --out rapport.pdf
```

Le terminal affiche le chemin du PDF et l’identifiant de la trace. Le fichier
`rapport.pdf` apparaît dans le dossier courant. Pour l’ouvrir sous Windows,
utilise `Invoke-Item .\rapport.pdf`.

Ajoute `--review-data` pour vérifier la synthèse avant le rendu du PDF. Le juge
reçoit la demande et les requêtes d’origine. Il peut interroger PostgreSQL en lecture
seule et transmettre une preuve à Construct. L’agent tente une correction, puis
fait vérifier la nouvelle synthèse. La livraison exige un verdict positif quand
cette option est activée.

Ajoute `--review-pdf` pour demander une relecture visuelle après la création
du fichier. La commande envoie au juge la question et les images du PDF,
par lots de quatre pages au maximum.
Si le juge signale un défaut qui gêne la lecture, le modèle d’analyse reçoit
l’avis dans le même fil et peut rappeler `write_report` une fois. Le PDF révisé
remplace le PDF initial si le juge valide toutes ses pages.
Combine `--review-data --review-pdf` pour activer les deux passes. Les deux juges
utilisent GPT-6.1 Terra par défaut. `--review-model` permet de choisir un autre modèle.
`--model gpt-6.2-sol --review-model gpt-6.2-sol` utilise l’API OpenAI pour
Construct et les deux juges, avec `OPENAI_API_KEY` dans `.env`.

Dans le Studio, importe la trace de cette exécution et sélectionne **Juge
visuel** dans la chronologie. L’onglet **À ce tour précis** affiche le lot
examiné et l’avis du juge. Clique sur une vignette pour l’agrandir. Les images
sont conservées dans la trace. Si la relecture échoue, le PDF reste disponible
et l’erreur apparaît dans la trace.

Construct utilise `gpt-6-luna` par défaut avec `OPENAI_API_KEY` et dispose de
12 tours avant relecture. Construct et les juges utilisent l’effort de raisonnement
et les limites de tokens de leur fournisseur. La commande
`uv run --locked report --help` affiche les réglages possibles.

### Première installation sur Linux ou Windows

1. **Installe les dépendances.** Utilise Python 3.11 ou plus récent et `uv`.

   ```powershell
   uv sync --locked
   ```

2. **Renseigne la configuration locale.** Si `.env` n’existe pas encore, crée-le avec
   `cp .env.example .env` sous Linux ou `Copy-Item .env.example .env` sous
   PowerShell. Renseigne `OPENAI_API_KEY` pour Construct et les juges par défaut.
   Ajoute `MISTRAL_API_KEY` si tu choisis un modèle hébergé par Mistral.
   Renseigne `REPORT_DATABASE_URL` avec le rôle `rag_ionis_analytics`.
   Avec `REPORT_SSH_HOST=contabo`, le projet ouvre un tunnel par rapport
   vers le port PostgreSQL sur le VPS. L’alias SSH doit fonctionner avec une clé
   et une empreinte d’hôte déjà connue. Git ignore `.env`.

### Si une commande échoue

| Message ou symptôme | Étape à vérifier |
| --- | --- |
| PowerShell ne reconnaît pas `uv` | Si `uv` est installé comme module de Python 3.13, remplace `uv` par `py -3.13 -m uv` dans les commandes. |
| Connexion à PostgreSQL impossible | Vérifie l’accès avec `ssh contabo` et la configuration de `REPORT_DATABASE_URL` dans `.env`. |
| `OPENAI_API_KEY` est absente | Renseigne la clé dans `.env` et lance la commande avec `--env-file .env`. |
| `MISTRAL_API_KEY` est absente | Vérifie que la ligne dans `.env` contient une valeur et que la commande inclut `--env-file .env`. |

## Parcours d’une question

La démo classe les vidéos les plus vues de l’IONIS-STM selon le dernier relevé
disponible pour chacune. Construct inspecte le schéma, retient un relevé par
vidéo, puis transmet le résultat du classement au rapport.

| Appel dans la trace | Ce qui passe à l’étape suivante |
| --- | --- |
| `describe_table` | Les colonnes, leurs types et les clés. Le paramètre facultatif `sample_columns` ajoute jusqu’à trois lignes pour les colonnes demandées. |
| `run_sql` | Un identifiant de résultat et un aperçu du classement. Le résultat complet reste dans le `ResultStore`. |
| `create_chart` | L’identifiant du graphique produit à partir du résultat SQL. |
| `write_report` | Le brouillon avec les références aux valeurs SQL, au tableau et au graphique. |

### Comment une valeur arrive dans le PDF

Si le classement est enregistré dans `r3`, la référence `{{r3.Vues[0]}}`
désigne le nombre de vues de sa première ligne. Python insère la valeur issue
de PostgreSQL après validation. Les tableaux et graphiques utilisent le résultat
complet conservé en mémoire.

## Architecture

```mermaid
flowchart LR
    CLI["Demande en langage naturel"] --> Agent["Boucle Python"]
    Agent -->|"Messages et outils"| LLM["LLMClient"]
    LLM -->|"Appels de fonctions"| Agent
    Agent -->|"Outils de données"| SQL["Schéma et SQL"]
    SQL -->|"Lecture seule"| DB[("PostgreSQL rag_ionis")]
    SQL -->|"Résultat complet"| Store[("ResultStore en mémoire")]
    SQL -->|"Identifiant et aperçu"| Agent
    Agent -->|"create_chart"| Chart["Matplotlib"]
    Store --> Chart
    Agent -->|"write_report"| Report["Validation et résolution des valeurs"]
    Store --> Report
    Chart -->|"PNG"| Render["ReportLab"]
    Report --> Render
    Render --> PDF["Rapport PDF"]
    Agent --> Trace["Trace JSONL"]
```

À chaque tour, la boucle Python envoie les instructions, la question, les
descriptions des outils et l’intégralité des échanges précédents.
Construct peut demander un outil, par exemple `run_sql`. Python exécute l’outil et renvoie sa réponse avec l’identifiant de
l’appel. Construct reçoit cette réponse au tour suivant et décide de la suite.
Une colonne inconnue ou une référence invalide peut ainsi être corrigée.
La boucle s’arrête quand `write_report` est validé, quand le nombre maximal
d’appels est atteint ou en cas d’erreur du modèle. Le dernier appel est réservé à
`write_report`. Le prompt demande de finaliser avec les résultats déjà obtenus.
Si aucun rapport valide n’est remis, la CLI renvoie une erreur. La CLI
transmet un rapport validé au moteur PDF.

| Choix | Raison |
| --- | --- |
| `LLMClient` et boucle Python | Tester les appels successifs avec un client scripté et isoler l’adaptateur HTTP Mistral. |
| AST SQLGlot et transaction en lecture seule | Valider un unique `SELECT` ou `WITH … SELECT` et exécuter la requête avec les droits du rôle analytique et des limites de résultat. |
| `ResultStore` et aperçu borné | Garder localement les lignes complètes pour les tableaux et graphiques. Le modèle reçoit l’identifiant, les colonnes, les types, le nombre de lignes et jusqu’à cinq exemples. |
| Références numériques | Résoudre `{{r1.total[0]}}` depuis la première ligne de la colonne `total`. La validation refuse les nombres saisis directement dans le texte. |
| Matplotlib et ReportLab | Générer les graphiques PNG, mettre en page le rapport validé et écrire le PDF. |
| Traçage JSONL | Inspecter les messages, les appels d’outils, les latences et les compteurs de tokens. Une grille tarifaire connue fournit une estimation en USD. |

### Guide de lecture du code

| Si tu veux comprendre… | Commence ici |
| --- | --- |
| Comment le projet accède à rag_ionis | [Configuration et tunnel SSH](src/sql_report_agent/database.py), puis [outils PostgreSQL](src/sql_report_agent/tools/postgres.py). |
| Ce que lance la commande `report` | [CLI](src/sql_report_agent/cli.py), puis `AnalysisAgent.run_report()` dans [la boucle](src/sql_report_agent/agent/loop.py). |
| Comment Python et Mistral dialoguent | [Contrat LLMClient](src/sql_report_agent/llm/base.py) et [adaptateur HTTP Mistral](src/sql_report_agent/llm/mistral.py). |
| Comment un appel d’outil est exécuté | [Outils exposés](src/sql_report_agent/tools/registry.py), [validation SQL](src/sql_report_agent/tools/sql.py) et [stockage des résultats](src/sql_report_agent/store.py). |
| Comment se construit le PDF | [Graphiques](src/sql_report_agent/tools/charts.py), [validation du rapport](src/sql_report_agent/tools/report.py) et [rendu PDF](src/sql_report_agent/render/pdf.py). |
| Comment vérifier le résultat | [Trace et relecture](src/sql_report_agent/tracing.py), puis [le juge des données](src/sql_report_agent/agent/data_review.py). |

Le [test de la boucle](tests/test_agent.py) montre quels messages sont envoyés
au modèle et quelles lignes restent dans le `ResultStore`. Les
[tests du rapport](tests/test_report.py) montrent la résolution des références
et le refus des nombres saisis directement.

## Relire une exécution

Remplacer `RUN_ID` par l’identifiant affiché par la CLI. L’option `--verbose`
affiche les messages du modèle et les sorties d’outils enregistrées.

```sh
uv run --locked replay RUN_ID
uv run --locked replay RUN_ID --verbose
```

Une exécution ordinaire écrit dans `runs/RUN_ID/trace.jsonl`. Les graphiques
éventuels sont dans `runs/RUN_ID/charts/`. Dans la sortie de `replay`, cherche
`run_sql` pour voir les requêtes et leurs aperçus, puis `write_report` pour
retrouver le rapport proposé. `--runs-dir` permet à `replay`
de retrouver une trace enregistrée dans un dossier personnalisé.

## Limites connues

- La fenêtre de contexte du modèle s’applique à l’historique complet envoyé à
  chaque appel. Le client envoie une clé de cache stable par exécution, avec une
  clé distincte pour le juge visuel. Mistral fournit le nombre de tokens
  effectivement réutilisés après chaque appel.
- Les requêtes ont un délai par défaut de cinq secondes, une limite de
  10 000 lignes et un plafond de volume estimé. Les grandes extractions
  nécessitent une agrégation ou un filtre. Un tableau PDF affiche jusqu’à
  huit colonnes et les 50 premières lignes.
- La vérification numérique contrôle la présence des valeurs et la validité
  des références. L’interprétation, l’unité et la causalité restent à examiner
  dans le rapport. Le coût est estimé aux tarifs standard en tenant compte des
  tokens mis en cache lorsque leur tarif est connu.
## Déploiement sur Contabo

Chaque push sur `master` met à jour le Studio public et l’image Docker de
l’agent privé. Le lanceur sur le VPS se connecte à PostgreSQL via le réseau
Docker de `rag_ionis`, avec le rôle analytique. Le Studio public affiche la trace de
démonstration. La génération à la demande utilise le lanceur privé ou le Studio
local configuré avec `.env`.

## Vérifier le projet

```sh
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pytest
```

Les tests couvrent la validation et les bornes SQL, les appels aux modèles
et le rendu des graphiques et des rapports. Les tests PDF vérifient le texte, les graphiques, les tableaux
sur plusieurs pages et la numérotation.
