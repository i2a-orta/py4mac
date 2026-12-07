# DBaaS Explorer

Inventaire des bases de données rangées dans HashiCorp Vault, connexion avec les comptes de Vault, explorateur d'objets et requêtes.

| Fichier | Rôle |
|---|---|
| `dbaas_explorer.py` | **L'outil à utiliser**, sans données de démonstration. Fabriqué automatiquement : ne pas le modifier à la main. |
| `dbaas_explorer_demo.py` | Le même outil **avec** un faux Vault et de fausses bases (`--demo` ou bouton « Ouvrir la démo »). C'est **le fichier qu'on modifie**. |
| `fabriquer_sans_demo.py` | Fabrique `dbaas_explorer.py` depuis `dbaas_explorer_demo.py` : retire les blocs `# >>> DEMO` … `# <<< DEMO`, vérifie qu'il ne reste rien de la démo, puis tamponne le résultat. |

```
~/mac/explorer/venv/bin/pip install "psycopg[binary]" pymongo oracledb pymssql   # pilotes, sans droits admin
~/mac/explorer/venv/bin/python ~/mac/explorer/dbaas_explorer.py                  # connexion (adresse + jeton)
~/mac/explorer/venv/bin/python ~/mac/explorer/dbaas_explorer_demo.py --demo      # données de test
python3 dbaas_explorer.py --version                                               # version + contrôle d'intégrité
```

Après une modification de `dbaas_explorer_demo.py` :

```
python3 dbaas_explorer_demo.py --tamponner    # empreinte de la version démo
python3 fabriquer_sans_demo.py                # régénère et tamponne dbaas_explorer.py
```

## Pilotes

| Moteur | Pilote | Remarque |
|---|---|---|
| PostgreSQL | `psycopg` 3 (ou `psycopg2`) | libpq en code C |
| MongoDB | `pymongo` | `mongodb+srv://` non pris en charge (résolution DNS bloquée par le verrou) |
| Oracle | `oracledb` (mode thin, sans client Oracle) | |
| SQL Server | `pymssql` | FreeTDS en code C ; pas d'interruption de requête |
| Elasticsearch / OpenSearch | aucun : `http.client` | certificat vérifié comme pour Vault |

Les pilotes sont importés **avant** la pose du verrou ; un pilote absent n'empêche que la connexion à son moteur (Paramètres › Pilotes donne la commande `pip`).

## Connexion à Vault

- Adresse + namespace de départ (facultatif, par exemple `admin` sur HCP Vault) + jeton.
- Les adresses qui ont **fonctionné au moins une fois** sont retenues (liste déroulante, la plus récente d'abord, avec leur namespace) ; « Oublier » retire une adresse.
- Le jeton n'est jamais enregistré.

## Analyse de Vault

- Namespaces : `sys/namespaces` récursif (Vault Enterprise). Si la liste est refusée, « Ajouter un namespace… » (retenu pour l'adresse).
- Moteurs `database` : configurations (`config/`), rôles dynamiques (`roles/`) et statiques (`static-roles/`), rattachés à leur base par `db_name`.
- Moteurs KV v1 et v2 : secrets lus pour y trouver une base (URL, JDBC, descripteur Oracle, chaîne ADO.NET, ou champs hôte/port/base) et ses comptes (`username`/`password`, `app_user`/`app_password`…). Au plus 300 secrets par namespace, filtre de chemin possible (Paramètres).
- Trois analyses de namespaces en parallèle ; F5 relance.
- **Autre Vault (1.2)** : « Ajouter un namespace… » accepte aussi l'adresse d'un autre Vault, avec son propre jeton (en mémoire seulement). Ses namespaces apparaissent sous un nœud « Vault <adresse> », ses comptes sont lus et révoqués dans ce Vault-là, et F5 le relit aussi. Option « Analyser aussi ses sous-namespaces ». Clic droit sur le nœud : « Retirer ce Vault de l'inventaire ». L'adresse est retenue après une connexion réussie, sans passer devant celle de la connexion principale.

## Fiche d'une base

Chemin Vault, hôtes, base ou service, options, chaîne de connexion (mot de passe masqué) et équivalent JDBC, comptes visibles :

| Compte | Mot de passe | Connexion |
|---|---|---|
| Rôle statique | lu dans `static-creds/` au moment voulu | oui |
| Rôle dynamique | Vault crée un compte temporaire (`creds/`) | oui, avec confirmation ; révoqué à la fermeture de l'onglet |
| Secret KV | dans le secret | oui |
| Compte racine de Vault | non lisible | non |

« Afficher le mot de passe » le montre 30 s ; « Copier le mot de passe » et « Copier la chaîne complète » l'effacent du presse-papiers au bout de 30 s.

## Onglet de connexion

- Explorateur d'objets : schémas, tables, vues, colonnes, autres bases du serveur (PostgreSQL, SQL Server) ; bases, collections et champs (MongoDB) ; index, alias et champs (Elasticsearch). Double-clic : premières lignes.
- Éditeur : Ctrl+Entrée exécute la sélection ou le bloc sous le curseur, Ctrl+Maj+Entrée tout l'éditeur. SQL ; commandes façon mongosh (`db.getCollection("x").find({…}).sort({…}).limit(n)`, `aggregate`, `countDocuments`, `distinct`, `show collections`, `use`) ; requêtes façon Kibana Dev Tools (`GET index/_search` + corps JSON).
- Résultats : grille triable (au plus 1000 lignes, réglable), onglet JSON (MongoDB, Elasticsearch), messages, copie, export CSV, historique.

### Lecture seule par défaut

| Moteur | Protection |
|---|---|
| PostgreSQL | session `read_only` + contrôle des requêtes + ROLLBACK après chaque requête |
| Oracle | `SET TRANSACTION READ ONLY` + contrôle + ROLLBACK |
| SQL Server | contrôle des requêtes + ROLLBACK |
| MongoDB | seules les méthodes de lecture passent ; `$out` et `$merge` refusés ; `runCommand` limité |
| Elasticsearch | GET, et POST vers `_search`, `_count`, `_msearch`, `_sql`, `_mget`… |

« Autoriser l'écriture » se coche **onglet par onglet**, avec confirmation. En SQL, la transaction est alors manuelle : rien n'est enregistré avant « Valider (COMMIT) » ; fermer l'onglet ou revenir en lecture seule demande de valider ou d'annuler.

## Sécurité

- Jeton et mots de passe en mémoire seulement ; le fichier `~/Library/Application Support/DBaaS Explorer/config.json` (droits 600, 10 copies de sécurité) ne contient que les adresses, namespaces et réglages.
- Certificats toujours vérifiés (trousseau du Mac + certificat d'entreprise facultatif) pour Vault et Elasticsearch ; PostgreSQL `require` devient `verify-full` (réglable) ; MongoDB TLS avec le même fichier d'autorités.
- Autorité propre à une base (1.1) : un certificat trouvé dans Vault, en PEM ou en base64 (`ca_certificate_base64` d'IBM Cloud Databases, `tls_ca` d'une configuration `database`), est utilisé tout seul pour cette base. Sinon, fiche › « Certificat de la base… » (PEM, DER ou base64) : seul le chemin du fichier est retenu, par `hôte:port` (`certificatsBases`). Les clés privées ne sont jamais lues. En cas de refus, le message explique la cause et les remèdes.
- **Certificat chez IBM Cloud (1.2)** : pour une base PostgreSQL, MongoDB ou Elasticsearch d'IBM Cloud Databases, « Récupérer chez IBM Cloud… » (dans le message d'erreur) ou « Depuis IBM Cloud… » (dans la fiche) ouvre une session avec un **code à usage unique** IBM (bouton « Obtenir un code… »), comme `ibmcloud login --sso`. L'outil choisit ensuite le compte, retrouve la base (par le guid du nom d'hôte, sinon par l'hôte, ou par le port quand Vault ne donne qu'une IP) et lit son certificat d'autorité. Le certificat est enregistré dans `certificats/` du dossier des réglages, puis la connexion est relancée.
  - Si Vault ne donne qu'une adresse IP, le vrai nom du serveur est retenu (`nomsTlsBases`) : PostgreSQL se connecte à l'IP (`hostaddr`) en vérifiant le certificat sur ce nom (`verify-full`).
  - Le code, les jetons IBM et la session restent en mémoire ; seuls des GET partent vers IBM (plus l'échange du code). Le compte choisi est retenu (`ibmCompte`).
  - **Proxy (1.3)** : si IBM Cloud est introuvable (Mac sans accès direct à Internet), la fenêtre affiche « Proxy vers IBM Cloud ». Elle propose les proxys cités dans le fichier de configuration automatique (PAC) du Mac, lu par `scutil --proxy` avant la pose du verrou (le JavaScript n'est pas exécuté : seules les lignes `PROXY hôte:port` sont reprises). Le code n'est pas effacé, puisqu'il n'a pas été envoyé. Le proxy qui a marché est retenu (`proxyIbm`) et ne sert qu'à IBM Cloud. Un proxy qui exige une authentification (407) n'est pas pris en charge.
  - **Réglages de PaaS Explorer** : s'il est installé sur le Mac, son `config.json` est lu (lecture seule, aucun secret dedans). L'outil reprend son proxy (proposé d'emblée), son adresse IAM (par exemple `private.iam.cloud.ibm.com`) et son certificat d'entreprise, pour joindre IBM Cloud de la même façon.
  - **Réseau privé IBM** : case « Réseau privé IBM Cloud » (`private.iam…`, `private.resource-controller…`, `api.<région>.private.databases…`). Sans proxy, si l'adresse publique d'IAM est introuvable mais que l'adresse privée répond vraiment (connexion TCP réussie), l'outil y passe tout seul. Le choix est retenu (`ibmPrive`).
  - Si la liste des comptes n'est pas joignable, l'outil prend le compte inscrit dans le jeton.
  - Il faut le droit de lire les informations de connexion de la base dans IBM Cloud ; sinon (403), le message renvoie vers l'équipe qui la gère.
  - Testé seulement contre un faux IBM Cloud : à valider sur le vrai.
- Verrou anti-exfiltration : aucun programme lancé ; réseau vers Vault, le proxy, et les hôtes de la base choisie seulement. Si un serveur annonce d'autres hôtes (réplicas MongoDB), l'outil demande avant de les autoriser. libpq et FreeTDS (code C) échappent au verrou mais ne reçoivent que l'hôte de l'inventaire.
- Seules écritures vers Vault : `creds/<rôle>` (création d'un compte temporaire, après confirmation) et `sys/leases/revoke` (sa révocation).

## À valider sur le vrai Vault et les vraies bases

Testé seulement contre la démo, un faux Vault HTTP et des ports fermés : rien n'a encore touché un vrai Vault ni une vraie base.
