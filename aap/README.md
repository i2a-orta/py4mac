# AAP Admin

Console d'administration d'Ansible Automation Platform (AWX / Tower).

| Fichier | Rôle |
|---|---|
| `aap_admin.py` | **L'outil à utiliser**, sans données de démonstration. Fabriqué automatiquement : ne pas le modifier à la main. |
| `aap_admin_demo.py` | Le même outil **avec** un faux AAP en mémoire (`--demo` ou bouton « Ouvrir la démo »). C'est **le fichier qu'on modifie**. |
| `fabriquer_sans_demo.py` | Fabrique `aap_admin.py` depuis `aap_admin_demo.py` : retire les blocs `# >>> DEMO` … `# <<< DEMO`, vérifie qu'il ne reste rien de la démo, puis tamponne le résultat. |

```
~/mac/explorer/venv/bin/python ~/mac/explorer/aap_admin.py               # connexion (adresse + jeton)
~/mac/explorer/venv/bin/python ~/mac/explorer/aap_admin_demo.py --demo   # données de test
python3 aap_admin.py --version       # version + contrôle d'intégrité
```

Après une modification de `aap_admin_demo.py` :

```
python3 aap_admin_demo.py --tamponner    # empreinte de la version démo
python3 fabriquer_sans_demo.py           # régénère et tamponne aap_admin.py
```

Tout code propre à la démo doit être placé entre deux lignes `# >>> DEMO` et `# <<< DEMO`.

## Vues

On passe d'une vue à l'autre par les trois boutons carrés en haut de la fenêtre, ou par Ctrl+1 / Ctrl+2 / Ctrl+3.

Les modèles, les utilisateurs et les projets sont **paginés par l'API** : seule la page affichée est demandée à AAP (10 à 200 lignes, réglable et mémorisé pour chaque liste), et la recherche est faite par AAP.

1. **Modèles et traitements** : modèles de job et workflows, puis leurs traitements.
   - La sortie s'affiche comme dans AAP : lignes colorées, PLAY et TASK repliables. Les lignes trop longues passent à la ligne (case « Retour à la ligne », cochée par défaut). Le séparateur entre l'en-tête du traitement et la sortie se règle à la souris.
   - Un clic sur une ligne ouvre le détail de l'événement : onglets Détails, JSON, sorties standard et d'erreur, événement complet.
   - **Recherche dans les extra vars** : avec la case « Extra vars » cochée, le filtre des modèles cherche aussi dans leurs extra vars (noms et valeurs, JSON ou YAML) et dans leurs questionnaires (variable, question, valeur par défaut, choix). La colonne « Trouvé dans les extra vars » montre ce qui correspond. Le filtre sur les extra vars est fait par AAP (`extra_vars__icontains`, au plus 200 résultats par type). Les questionnaires, que l'API ne sait pas filtrer, sont lus une fois par session et seulement pour les modèles qui en ont un (F5 pour relire).
   - **Paramètres de lancement** (au-dessus de la sortie, aussi pour un workflow) : un résumé (nombre de variables, limite, tags, mode check) et, en le dépliant, les extra vars et les options passées au lancement, en JSON. Les secrets restent masqués par AAP (`$encrypted$`).
   - **Erreurs seulement** (Ctrl+E) ne garde que les échecs, les hôtes injoignables et les `ERROR!`, avec leur tâche, leur play et le récapitulatif.
   - Pour un workflow : liste des nœuds, « Échecs seulement », « Sortie de l'échec ».
2. **Utilisateurs** : liste paginée et recherche.
   - **Voir comme cet utilisateur** : ce qu'il voit et peut lancer, avec l'origine de chaque droit (direct, équipe, organisation).
   - **Copier ses droits vers…** : copie les rôles directs et les appartenances aux équipes de A vers B. Les droits sont seulement ajoutés, avec une confirmation avant l'envoi.
3. **Projets** : dépôt GitLab, tag, branche ou commit sourcé, révision, dernières mises à jour (avec leur sortie) et modèles qui imposent leur propre référence.

## Sécurité

- Le jeton reste en mémoire ; seuls l'adresse, le certificat et le proxy sont enregistrés (`~/Library/Application Support/AAP Admin/config.json`, droits 600, 10 copies de sécurité).
- Le certificat du serveur est toujours vérifié : trousseau du Mac, plus un certificat d'entreprise facultatif.
- Le verrou anti-exfiltration est posé : le réseau ne va que vers l'adresse saisie (et le proxy), aucun programme n'est lancé.
- La seule écriture vers AAP est `POST users/<id>/roles/` (copie de droits). Rien n'est jamais retiré.
