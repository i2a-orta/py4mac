#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Fabrique dbaas_explorer.py (sans données de démonstration) à partir de dbaas_explorer_demo.py.

    python3 fabriquer_sans_demo.py

- retire tout ce qui se trouve entre les lignes « # >>> DEMO » et « # <<< DEMO » (marqueurs compris) ;
- adapte l'en-tête (docstring) ;
- sauvegarde l'ancien dbaas_explorer.py en dbaas_explorer.py.precedent avant de l'écraser ;
- vérifie qu'il ne reste rien de la démo et que le fichier se compile ;
- lance « python3 dbaas_explorer.py --tamponner » pour mettre à jour EMPREINTE / REPERES.

On ne modifie donc que dbaas_explorer_demo.py, puis on relance ce script.
Python 3.9+, bibliothèque standard seulement.
"""
import os
import re
import shutil
import subprocess
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.path.join(ICI, "dbaas_explorer_demo.py")
CIBLE = os.path.join(ICI, "dbaas_explorer.py")

REMPLACEMENTS = [
    ("Version AVEC données de démonstration (dbaas_explorer_demo.py). dbaas_explorer.py est le même outil\n"
     "sans la démo : il se fabrique depuis ce fichier avec  python3 fabriquer_sans_demo.py\n"
     "(les parties propres à la démo sont entre les marqueurs « >>> DEMO » et « <<< DEMO »).\n",
     "Version SANS données de démonstration. Ne pas modifier ce fichier : il est fabriqué depuis\n"
     "dbaas_explorer_demo.py par  python3 fabriquer_sans_demo.py\n"),
    ("  ~/mac/explorer/venv/bin/python ~/mac/explorer/dbaas_explorer_demo.py           fenêtre de connexion\n"
     "  ~/mac/explorer/venv/bin/python ~/mac/explorer/dbaas_explorer_demo.py --demo    données de test\n"
     "  python dbaas_explorer_demo.py --version      version et contrôle d'intégrité\n"
     "  python dbaas_explorer_demo.py --tamponner    met à jour EMPREINTE / REPERES après une modification\n",
     "  ~/mac/explorer/venv/bin/python ~/mac/explorer/dbaas_explorer.py\n"
     "  python dbaas_explorer.py --version      version et contrôle d'intégrité\n"),
]

INTERDITS = ("DemoVault", "DemoSql", "DemoMongo", "DemoElastic", "connecteur_demo", "_donnees_vault_demo",
             "--demo", ">>> DEMO", "<<< DEMO", "btn_demo", "import sqlite3", "import random")


def retirer_blocs(texte):
    sortie, dans_bloc, ouverture = [], False, 0
    for no, ligne in enumerate(texte.split("\n"), 1):
        marque = ligne.strip()
        if marque == "# >>> DEMO":
            if dans_bloc:
                raise SystemExit("Marqueur « >>> DEMO » imbriqué ligne %d" % no)
            dans_bloc, ouverture = True, no
            continue
        if marque == "# <<< DEMO":
            if not dans_bloc:
                raise SystemExit("Marqueur « <<< DEMO » sans ouverture ligne %d" % no)
            dans_bloc = False
            continue
        if not dans_bloc:
            sortie.append(ligne)
    if dans_bloc:
        raise SystemExit("Bloc « >>> DEMO » ouvert ligne %d jamais fermé" % ouverture)
    return re.sub(r"\n{4,}", "\n\n\n", "\n".join(sortie))


def main():
    with open(SOURCE, "r", encoding="utf-8") as f:
        texte = f.read().replace("\r\n", "\n")
    texte = retirer_blocs(texte)
    for avant, apres in REMPLACEMENTS:
        if texte.count(avant) != 1:
            raise SystemExit("En-tête inattendu, à adapter dans REMPLACEMENTS :\n%s" % avant)
        texte = texte.replace(avant, apres)
    texte = re.sub(r'^EMPREINTE = "[^"\n]*"', 'EMPREINTE = ""', texte, count=1, flags=re.M)
    texte = re.sub(r'^REPERES = "[^"\n]*"', 'REPERES = ""', texte, count=1, flags=re.M)
    restes = [m for m in INTERDITS if m in texte]
    if restes:
        raise SystemExit("Il reste du code de démo : %s" % ", ".join(restes))
    compile(texte, CIBLE, "exec")
    if os.path.exists(CIBLE):
        shutil.copy2(CIBLE, CIBLE + ".precedent")
    with open(CIBLE, "w", encoding="utf-8", newline="\n") as f:
        f.write(texte)
    r = subprocess.run([sys.executable, CIBLE, "--tamponner"], capture_output=True, text=True)
    sys.stdout.write(r.stdout)
    sys.stderr.write(r.stderr)
    if r.returncode != 0:
        raise SystemExit("Tamponnage refusé : voir ci-dessus.")
    sauvegarde_tampon = CIBLE + ".avant-tampon"
    if os.path.exists(sauvegarde_tampon):
        os.remove(sauvegarde_tampon)
    with open(CIBLE, "r", encoding="utf-8") as f:
        lignes = f.read().split("\n")
    while lignes and lignes[-1] == "":
        lignes.pop()
    print("dbaas_explorer.py fabriqué : %d lignes, dernière ligne : %s" % (len(lignes), lignes[-1].strip()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
