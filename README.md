# Lab Inventory

Application web de gestion de l'inventaire d'un laboratoire, réalisée avec Flask et Azure SQL Database (mini-projet n° 5, module Cloud Computing).

Elle permet de consulter et de rechercher les équipements, d'en ajouter, de changer leur localisation ou leur état (Disponible, En prêt, En panne, En maintenance) et de les supprimer.

## Architecture

```text
Navigateur ──HTTP(S)──> Application Flask ──TDS chiffré, port 1433──> Azure SQL Database
                        (local, puis App Service)                     (InventaireLabo)
```

L'application ne stocke aucune donnée : l'inventaire se trouve uniquement dans Azure SQL. On peut donc redéployer ou remplacer l'application sans toucher aux données.

| Fichier | Rôle |
|---|---|
| `app.py` | Routes, validation et gestion des erreurs |
| `config.py` | Lecture des variables d'environnement |
| `database.py` | Connexion à Azure SQL |
| `models.py` | Modèle de la table `dbo.equipements` |
| `verifier_connexion.py` | Contrôle de la connexion et du schéma, en lecture seule |
| `templates/`, `static/` | Interface |
| `sql/` | Scripts à exécuter manuellement |
| `tests/` | Tests simulés et tests Azure |

### Routes

| Méthode | Adresse | Rôle |
|---|---|---|
| GET | `/` | Tableau de bord ; paramètres facultatifs `q` (recherche) et `etat` (filtre) |
| GET, POST | `/equipements/ajouter` | Ajouter un équipement |
| GET, POST | `/equipements/<id>/modifier` | Changer la localisation ou l'état |
| POST | `/equipements/<id>/supprimer` | Supprimer un équipement |

### Choix techniques

- **Recherche et filtres** : ils sont exécutés par Azure SQL (`LIKE` paramétré sur le nom, la catégorie et la localisation), sans tenir compte des accents ni des majuscules. Le JavaScript ne fait que rafraîchir les résultats pendant la saisie.
- **Statistiques** : une seule requête `GROUP BY etat` fournit les quatre indicateurs. « À surveiller » additionne En panne et En maintenance.
- **Schéma existant** : l'application n'appelle jamais `create_all()`. SQL Server génère `id` et `date_maj` à l'insertion.
- **Date en UTC** : chaque modification exécute aussi `date_maj = SYSUTCDATETIME()`.
- **Pas de connexion gardée ouverte** (`NullPool`) : une connexion inactive empêcherait la mise en pause de la base serverless et consommerait le quota gratuit.
- **Nouvelles tentatives** : la première connexion après une pause peut échouer (erreur 40613). L'application réessaie deux fois.
- **Sécurité** : connexion chiffrée avec vérification du certificat, requêtes paramétrées, jetons CSRF et utilisateur SQL à droits limités.

L'application n'a pas d'authentification : toute personne qui connaît son adresse peut modifier l'inventaire ou supprimer des équipements.

## Installation (Windows)

Prérequis :

- Python 3.12 ou plus récent (adapter `-3.13` ci-dessous à la version installée ; `py -0` les affiche)
- [Microsoft ODBC Driver 18 for SQL Server](https://learn.microsoft.com/sql/connect/odbc/download-odbc-driver-for-sql-server), ou `winget install Microsoft.msodbcsql.18` dans un terminal administrateur

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

## Configuration

### 1. Créer l'utilisateur SQL de l'application

L'application ne doit pas utiliser le compte administrateur du serveur. Connecté en administrateur à la base `InventaireLabo` :

1. Ouvrir `sql/create_app_user.sql` et le relire.
2. Remplacer `<MOT_DE_PASSE>` dans l'éditeur de requêtes, sans enregistrer le mot de passe dans le fichier.
3. Exécuter le script. Il crée `app_inventaire`, avec les droits `SELECT`, `INSERT`, `UPDATE` et `DELETE` sur `dbo.equipements`.

### 2. Autoriser son adresse IP

Dans le portail Azure : serveur SQL `inventairelabo` > Réseau > ajouter l'adresse IPv4 du client. L'option « Autoriser les services Azure » ne couvre pas un ordinateur personnel.

### 3. Remplir `.env`

| Variable | Description |
|---|---|
| `DB_SERVER` | Nom du serveur Azure SQL |
| `DB_NAME` | Nom de la base |
| `DB_USERNAME` | `app_inventaire` |
| `DB_PASSWORD` | Mot de passe choisi à l'étape 1, entre apostrophes |
| `DB_DRIVER` | Pilote ODBC installé (version 18 par défaut) |
| `APP_SECRET_KEY` | Clé qui signe les sessions et les jetons CSRF |
| `APP_VERSION` | Version affichée en pied de page |

Le fichier `.env` est exclu de Git et ne doit jamais être publié.

### 4. Tester la connexion

```powershell
.\.venv\Scripts\python verifier_connexion.py
```

| Erreur | Cause probable |
|---|---|
| `IM002` ou pilote non installé | Pilote ODBC absent ou `DB_DRIVER` incorrect |
| `40615` | Adresse IP non autorisée dans le pare-feu |
| `18456` | Nom d'utilisateur ou mot de passe incorrect |
| `40613` | Base en cours de réveil : réessayer après une minute |

## Lancement

```powershell
.\.venv\Scripts\python app.py
```

L'application est disponible sur <http://127.0.0.1:5000>. Le serveur se recharge quand le code change. Après une modification de `.env`, il faut l'arrêter (`Ctrl+C`) et le relancer.

## Tests

```powershell
# Tests simulés, sans réseau ni base de données
.\.venv\Scripts\python -m pytest

# Tests sur la vraie base Azure SQL (.env doit être configuré)
.\.venv\Scripts\python -m pytest -m azure
```

Les tests Azure annulent leurs écritures. Ils consomment toutefois un numéro d'`id` à chaque exécution, ce qui laisse un trou dans la numérotation.

## Démonstration

1. Afficher l'inventaire.
2. Ajouter « Carte ESP32 #07 », catégorie IoT, Salle B12, Disponible.
3. Passer son état à « En prêt ».
4. Vérifier dans Azure SQL : `SELECT * FROM dbo.equipements ORDER BY id;`
5. Après le déploiement, publier une version avec `APP_VERSION=v2` et vérifier que les données sont toujours présentes.

## Déploiement (étape suivante)

Cible prévue : Azure App Service Linux, Python 3.12, plan gratuit F1, avec GitHub Actions.

- Définir les variables du tableau ci-dessus dans les paramètres d'application d'App Service.
- Vérifier que `DB_DRIVER` correspond au pilote ODBC fourni par l'environnement App Service.
- Commande de démarrage : `gunicorn --bind=0.0.0.0 --timeout 120 app:app`. Le délai de 120 secondes laisse à la base le temps de sortir de pause.
