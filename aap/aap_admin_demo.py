#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AAP Admin - console d'administration d'Ansible Automation Platform (AWX / Tower).

Version AVEC données de démonstration (aap_admin_demo.py). aap_admin.py est le même outil sans
la démo : il se fabrique depuis ce fichier avec  python3 fabriquer_sans_demo.py
(les parties propres à la démo sont entre les marqueurs « >>> DEMO » et « <<< DEMO »).

Vues (boutons carrés en haut de la fenêtre) :
  1. Modèles et traitements : modèles de job et workflows, leurs exécutions, la sortie
     des traitements comme dans AAP (lignes cliquables, détail JSON, filtre des erreurs,
     retour à la ligne), paramètres de lancement (extra vars, limite, tags, mode check) ;
     recherche des modèles aussi dans leurs extra vars et questionnaires (case « Extra vars »).
  2. Utilisateurs : recherche, vue simulée des droits d'un utilisateur,
     copie des droits d'un utilisateur A vers un utilisateur B (ajout seulement).
  3. Projets : dépôts GitLab, branche ou tag sourcé, révision, mises à jour.
Modèles, utilisateurs et projets sont paginés par l'API : seule la page affichée est chargée,
la recherche est faite par AAP.

Au démarrage : adresse d'AAP et jeton (gardé en mémoire uniquement), ou mode démo.

Lancement :
  ~/mac/explorer/venv/bin/python ~/mac/explorer/aap_admin_demo.py           fenêtre de connexion
  ~/mac/explorer/venv/bin/python ~/mac/explorer/aap_admin_demo.py --demo    données de test
  python aap_admin_demo.py --version      version et contrôle d'intégrité
  python aap_admin_demo.py --tamponner    met à jour EMPREINTE / REPERES après une modification

Raccourcis : Ctrl+1 / Ctrl+2 / Ctrl+3 changent de vue, F5 actualise, Ctrl+F cherche,
Ctrl+E bascule « Erreurs seulement » dans la sortie d'un traitement.

Python 3.9+, PySide6-Essentials (QtCore, QtGui, QtWidgets) et bibliothèque standard.
"""

EMPREINTE = "56e5ad57c18a67f1"
REPERES = "4972:8ce56d25,c67ebae3,413e2e39,130dfe75,206b811b,23bceea6,a5fd1c3c,90e39b9c,b0f54199,13ceba1f,4cd857fa,ebfc0be2,802f5ede,c14ca3cd,8431fada,8e894345,141c5425,7984f923,5f17d09e,9344ec65"

APP_NAME = "AAP Admin"
ORG_NAME = "explorateur-maison"
VERSION = "1.5"
VERSION_DATE = "01/12/2026"

import datetime
import hashlib
import html
import http.client
import json
import os
import re
import shutil
import socket
import ssl
import subprocess
import sys
import traceback
import unicodedata
import urllib.parse
# >>> DEMO
import random
import threading
import time
# <<< DEMO


# ======================================================================
# Version, PySide6, intégrité
# ======================================================================

def version_details():
    try:
        import PySide6
        pyside = PySide6.__version__
    except Exception:
        pyside = "absent"
    return "%s %s du %s\nPython %s\nPySide6 %s" % (
        APP_NAME, VERSION, VERSION_DATE, sys.version.split()[0], pyside)


def verifier_pyside():
    """Vérifie que PySide6 est présent et compatible avec ce Python."""
    try:
        import PySide6
    except ImportError:
        sys.stderr.write(
            "PySide6 est absent. Installez-le dans le venv :\n"
            "  ~/mac/explorer/venv/bin/pip install \"PySide6-Essentials<6.12\"\n")
        return False
    info = tuple(getattr(PySide6, "__version_info__", (0, 0))[:2])
    if sys.version_info < (3, 12) and info >= (6, 12):
        sys.stderr.write(
            "PySide6 %s plante avec Python %d.%d (« deallocating None »).\n"
            "Installez une version antérieure :\n"
            "  ~/mac/explorer/venv/bin/pip install \"PySide6-Essentials<6.12\"\n"
            % (PySide6.__version__, sys.version_info[0], sys.version_info[1]))
        return False
    return True


TRANCHE = 250


def _texte_compare(donnees):
    """Texte normalisé : ignore BOM, fins de ligne, espaces de fin, lignes vides de fin."""
    texte = donnees.decode("utf-8")
    if texte.startswith("\ufeff"):
        texte = texte[1:]
    texte = texte.replace("\r\n", "\n").replace("\r", "\n")
    texte = unicodedata.normalize("NFC", texte)
    lignes = [l.rstrip(" \t") for l in texte.split("\n")]
    while lignes and lignes[-1] == "":
        lignes.pop()
    for i, l in enumerate(lignes):
        if l.startswith("EMPREINTE = ") or l.startswith("REPERES = "):
            lignes[i] = ""
    return "\n".join(lignes) + "\n"


def _calculer_empreintes(donnees):
    texte = _texte_compare(donnees)
    emp = hashlib.sha256(texte.encode("utf-8")).hexdigest()[:16]
    lignes = texte.split("\n")[:-1]
    reps = []
    for i in range(0, len(lignes), TRANCHE):
        bloc = "\n".join(lignes[i:i + TRANCHE]) + "\n"
        reps.append(hashlib.sha256(bloc.encode("utf-8")).hexdigest()[:8])
    return emp, "%d:%s" % (len(lignes), ",".join(reps))


def verifier_integrite():
    """Renvoie (etat, message) ; etat vaut intact, modifie, inactif ou illisible."""
    if not EMPREINTE:
        return "inactif", "contrôle d'intégrité désactivé (EMPREINTE vide)"
    try:
        with open(os.path.abspath(__file__), "rb") as f:
            donnees = f.read()
        emp, rep = _calculer_empreintes(donnees)
    except Exception as e:
        return "illisible", "fichier illisible : %s" % e
    if emp == EMPREINTE:
        return "intact", "fichier intact"
    lieu = ""
    try:
        n_att, h_att = REPERES.split(":", 1)
        n_eff, h_eff = rep.split(":", 1)
        att, eff = h_att.split(","), h_eff.split(",")
        for k in range(max(len(att), len(eff))):
            a = att[k] if k < len(att) else ""
            b = eff[k] if k < len(eff) else ""
            if a != b:
                lieu = "premier écart entre les lignes %d et %d" % (k * TRANCHE + 1, (k + 1) * TRANCHE)
                break
        if n_att != n_eff:
            lieu += ("" if not lieu else " ; ") + "%s lignes au lieu de %s" % (n_eff, n_att)
    except Exception:
        lieu = "repères illisibles"
    return "modifie", "FICHIER MODIFIÉ OU ABÎMÉ depuis la livraison (%s)" % (lieu or "écart non localisé")


def _caracteres_invisibles(texte):
    trouves = []
    for no, ligne in enumerate(texte.split("\n"), 1):
        for col, ch in enumerate(ligne, 1):
            if ch in "\t\r":
                continue
            cat = unicodedata.category(ch)
            if cat in ("Zl", "Zp", "Cf", "Cc", "Co") or (cat == "Zs" and ch != " "):
                trouves.append((no, col, "U+%04X" % ord(ch)))
    return trouves


def tamponner_soi_meme():
    """Recalcule EMPREINTE et REPERES de ce fichier (sauvegarde .avant-tampon d'abord)."""
    chemin = os.path.abspath(__file__)
    with open(chemin, "rb") as f:
        donnees = f.read()
    texte = donnees.decode("utf-8")
    invisibles = _caracteres_invisibles(texte)
    if invisibles:
        print("Refusé : caractères invisibles écrits tels quels (à remplacer par \\u....) :")
        for no, col, code in invisibles[:20]:
            print("  ligne %d, colonne %d : %s" % (no, col, code))
        return 1
    emp, rep = _calculer_empreintes(donnees)
    shutil.copy2(chemin, chemin + ".avant-tampon")
    texte = re.sub(r'^EMPREINTE = "[^"\r\n]*"', 'EMPREINTE = "%s"' % emp, texte, count=1, flags=re.M)
    texte = re.sub(r'^REPERES = "[^"\r\n]*"', 'REPERES = "%s"' % rep, texte, count=1, flags=re.M)
    with open(chemin, "wb") as f:
        f.write(texte.encode("utf-8"))
    print("EMPREINTE = %s\nREPERES = %s" % (emp, rep))
    return 0


def ligne_de_commande_sans_qt():
    if "--version" in sys.argv[1:]:
        print(version_details())
        print(verifier_integrite()[1])
        return 0
    if "--tamponner" in sys.argv[1:]:
        return tamponner_soi_meme()
    return None


# ======================================================================
# Verrou anti-exfiltration (audit hook, impossible à retirer)
# ======================================================================

_RESEAU = {"hotes": set(), "ips": set()}
_VERROU = {"pose": False}

_MODULES_INTERDITS = (
    "urllib.request", "requests", "httpx", "urllib3", "ftplib", "smtplib", "poplib", "imaplib",
    "telnetlib", "nntplib", "asyncio", "webbrowser", "multiprocessing", "ctypes", "xmlrpc",
    "socketserver", "http.server", "http.cookiejar", "PySide6.QtNetwork", "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick", "PySide6.QtWebSockets",
    "PySide6.QtWebChannel", "PySide6.QtRemoteObjects", "PySide6.QtHttpServer",
)

_EVENEMENTS_INTERDITS = (
    "os.system", "os.exec", "os.posix_spawn", "os.spawn", "os.fork", "os.forkpty", "os.startfile",
    "pty.spawn", "subprocess.Popen", "socket.bind", "socket.sendto", "socket.gethostbyname",
    "socket.gethostbyaddr", "webbrowser.open", "ctypes.dlopen", "ctypes.dlsym",
)


def _cle_hote(hote):
    if isinstance(hote, bytes):
        hote = hote.decode("ascii", "replace")
    return str(hote or "").strip().lower().rstrip(".")


def _port(valeur):
    try:
        return int(valeur)
    except (TypeError, ValueError):
        return -1


def _audit(evenement, args):
    if evenement == "import":
        nom = args[0] or ""
        for m in _MODULES_INTERDITS:
            if nom == m or nom.startswith(m + "."):
                raise RuntimeError("Verrou : import de %s interdit" % nom)
    elif evenement in _EVENEMENTS_INTERDITS:
        raise RuntimeError("Verrou : %s interdit" % evenement)
    elif evenement == "socket.getaddrinfo":
        hote, port = _cle_hote(args[0]), _port(args[1])
        if (hote, port) in _RESEAU["hotes"] or (hote, port) in _RESEAU["ips"]:
            return
        raise RuntimeError("Verrou : résolution de %s:%s non autorisée" % (hote, port))
    elif evenement == "socket.connect":
        adresse = args[1]
        if isinstance(adresse, tuple) and len(adresse) >= 2:
            if (_cle_hote(adresse[0]), _port(adresse[1])) in _RESEAU["ips"]:
                return
        raise RuntimeError("Verrou : connexion vers %r non autorisée" % (adresse,))


def installer_verrou():
    if not _VERROU["pose"]:
        sys.addaudithook(_audit)
        _VERROU["pose"] = True


def resoudre_autorise(hote, port):
    """Autorise (hote, port) puis les IP qu'il désigne : seule porte d'entrée vers le réseau."""
    cle, port = _cle_hote(hote), int(port)
    _RESEAU["hotes"].add((cle, port))
    infos = socket.getaddrinfo(cle, port, 0, socket.SOCK_STREAM)
    for info in infos:
        _RESEAU["ips"].add((_cle_hote(info[4][0]), port))


# ======================================================================
# Avant le verrou : certificats du trousseau Mac, proxy du système
# ======================================================================

_CERTS = {"pem": []}
_PROXY_AUTO = {"url": "", "exclusions": []}


def exporter_certificats_mac():
    if sys.platform != "darwin":
        return
    trousseaux = ["/System/Library/Keychains/SystemRootCertificates.keychain",
                  "/Library/Keychains/System.keychain",
                  os.path.expanduser("~/Library/Keychains/login.keychain-db")]
    for kc in trousseaux:
        if not os.path.exists(kc):
            continue
        try:
            r = subprocess.run(["/usr/bin/security", "find-certificate", "-a", "-p", kc],
                               capture_output=True, timeout=30)
        except Exception:
            continue
        if r.returncode == 0:
            texte = r.stdout.decode("ascii", "replace")
            _CERTS["pem"].extend(re.findall(
                r"-----BEGIN CERTIFICATE-----.+?-----END CERTIFICATE-----", texte, re.S))


def detecter_proxy():
    url = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy") or ""
    excl = os.environ.get("NO_PROXY") or os.environ.get("no_proxy") or ""
    exclusions = [e.strip() for e in excl.split(",") if e.strip()]
    if sys.platform == "darwin":
        try:
            import _scproxy
            if not url:
                url = _scproxy._get_proxies().get("https", "")
            reglages = _scproxy._get_proxy_settings()
            exclusions += list(reglages.get("exceptions", []) or [])
        except Exception:
            pass
    _PROXY_AUTO["url"] = url
    _PROXY_AUTO["exclusions"] = exclusions


# ======================================================================
# Réglages (fichier JSON privé, copies de sécurité, écriture atomique)
# ======================================================================

def chemin_court(chemin):
    maison = os.path.expanduser("~")
    if chemin and chemin.startswith(maison):
        return "~" + chemin[len(maison):]
    return chemin


def dossier_config():
    if sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    elif sys.platform == "win32":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, APP_NAME)


class Config:
    """Réglages enregistrés. Jamais de jeton ici : il reste en mémoire."""
    DEFAUT = {"url": "", "caFile": "", "proxyMode": "auto", "proxy": "", "pageSize": 25,
              "pageSizeModeles": 50, "pageSizeProjets": 25,
              "geometrie": ""}

    def __init__(self):
        self.dossier = dossier_config()
        self.chemin = os.path.join(self.dossier, "config.json")
        self.data = dict(self.DEFAUT)
        self.charger()

    def charger(self):
        try:
            with open(self.chemin, "r", encoding="utf-8") as f:
                lu = json.load(f)
            for k in self.DEFAUT:
                if k in lu and isinstance(lu[k], type(self.DEFAUT[k])):
                    self.data[k] = lu[k]
        except Exception:
            pass

    def get(self, cle):
        return self.data.get(cle, self.DEFAUT.get(cle))

    def set(self, cle, valeur):
        if cle in self.DEFAUT:
            self.data[cle] = valeur

    def enregistrer(self):
        try:
            os.makedirs(self.dossier, mode=0o700, exist_ok=True)
            copies = os.path.join(self.dossier, "copies")
            if os.path.exists(self.chemin):
                os.makedirs(copies, mode=0o700, exist_ok=True)
                horo = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
                shutil.copy2(self.chemin, os.path.join(copies, "config-%s.json" % horo))
                anciennes = sorted(f for f in os.listdir(copies) if f.startswith("config-"))
                for f in anciennes[:-10]:
                    os.remove(os.path.join(copies, f))
            tmp = self.chemin + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({k: self.data[k] for k in self.DEFAUT}, f, indent=2, ensure_ascii=False)
            os.chmod(tmp, 0o600)
            os.replace(tmp, self.chemin)
        except Exception as e:
            sys.stderr.write("Réglages non enregistrés : %s\n" % e)


# ======================================================================
# Petits outils : dates, durées, états, couleurs ANSI
# ======================================================================

def parse_date(valeur):
    if not valeur:
        return None
    s = str(valeur).strip().replace("Z", "+00:00")
    m = re.match(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(\.\d+)?(.*)$", s)
    if m:
        frac = (m.group(2) or ".0")[1:7].ljust(6, "0")
        s = "%s.%s%s" % (m.group(1), frac, m.group(3) or "+00:00")
    try:
        d = datetime.datetime.fromisoformat(s)
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=datetime.timezone.utc)
    return d


def fmt_date(valeur, secondes=True):
    d = parse_date(valeur)
    if d is None:
        return ""
    return d.astimezone().strftime("%d/%m/%Y %H:%M:%S" if secondes else "%d/%m/%Y %H:%M")


def fmt_duree(sec):
    try:
        sec = float(sec)
    except (TypeError, ValueError):
        return ""
    if sec <= 0:
        return ""
    s = int(round(sec))
    if s < 60:
        return "%d s" % s
    if s < 3600:
        return "%d min %02d s" % (s // 60, s % 60)
    return "%d h %02d min" % (s // 3600, (s % 3600) // 60)


STATUTS = {
    "successful": ("Réussi", "ok"), "failed": ("Échec", "err"), "error": ("Erreur", "err"),
    "canceled": ("Annulé", "gris"), "running": ("En cours", "bleu"), "pending": ("En attente", "ambre"),
    "waiting": ("En attente", "ambre"), "new": ("Nouveau", "gris"), "never updated": ("Jamais lancé", "gris"),
    "missing": ("Manquant", "err"), "ok": ("OK", "ok"), "updating": ("Mise à jour", "bleu"),
}


def statut(valeur):
    """(libellé, clé de couleur) d'un état AAP."""
    v = (valeur or "").lower()
    if v in STATUTS:
        return STATUTS[v]
    return (valeur or "", "gris")


LANCEMENTS = {"manual": "Manuel", "relaunch": "Relance", "callback": "Rappel", "scheduled": "Planifié",
              "dependency": "Dépendance", "workflow": "Workflow", "webhook": "Webhook", "sync": "Synchro",
              "scm": "SCM"}

_ANSI = re.compile(r"\x1b\[([0-9;?]*)([A-Za-z])")
ANSI_COULEURS = {
    30: "#1b1b1b", 31: "#c42b1c", 32: "#107c10", 33: "#9d5d00", 34: "#0067c0", 35: "#8a2da5",
    36: "#00748a", 37: "#6e6e6e", 90: "#6e6e6e", 91: "#d13438", 92: "#107c10", 93: "#9d5d00",
    94: "#0067c0", 95: "#8a2da5", 96: "#00748a", 97: "#1b1b1b",
}


def ansi_segments(texte):
    """Découpe une ligne colorée ANSI en [(texte, couleur ou None, gras)]."""
    segments = []
    couleur, gras, pos = None, False, 0
    for m in _ANSI.finditer(texte):
        if m.start() > pos:
            segments.append((texte[pos:m.start()], couleur, gras))
        pos = m.end()
        if m.group(2) != "m":
            continue
        codes = [c for c in m.group(1).split(";") if c != ""] or ["0"]
        for c in codes:
            try:
                n = int(c)
            except ValueError:
                continue
            if n == 0:
                couleur, gras = None, False
            elif n == 1:
                gras = True
            elif n == 22:
                gras = False
            elif n == 39:
                couleur = None
            elif n in ANSI_COULEURS:
                couleur = ANSI_COULEURS[n]
    if pos < len(texte):
        segments.append((texte[pos:], couleur, gras))
    propres = []
    for t, c, g in segments:
        t = "".join(ch for ch in t.replace("\t", "    ") if ch >= " " or ch == "\t")
        if t:
            propres.append((t, c, g))
    return propres


def sans_ansi(texte):
    return "".join(s[0] for s in ansi_segments(texte))


# ======================================================================
# HTTP sans urllib.request : http.client sur un socket autorisé par le verrou
# ======================================================================

class HttpError(Exception):
    def __init__(self, status, message, detail=""):
        Exception.__init__(self, message)
        self.status = status
        self.message = message
        self.detail = detail

    def __str__(self):
        return self.message


def message_http(status, detail):
    textes = {
        400: "Requête refusée par AAP (400)",
        401: "Jeton refusé ou expiré (401). Créez un nouveau jeton dans AAP.",
        403: "Droits insuffisants pour cette opération (403).",
        404: "Adresse introuvable sur le serveur (404).",
        405: "Opération non permise (405).",
        429: "Trop de requêtes : AAP demande de patienter (429).",
    }
    msg = textes.get(status) or ("Erreur du serveur AAP (%d)" % status if status >= 500
                                  else "Réponse inattendue (%d)" % status)
    if detail:
        msg += "\n" + detail[:500]
    return msg


def message_erreur(err):
    if isinstance(err, HttpError):
        return err.message
    return "Erreur inattendue : %s : %s" % (type(err).__name__, err)


class Network:
    """Requêtes HTTPS : certificat toujours vérifié, proxy automatique, manuel ou aucun."""

    def __init__(self, config):
        self.config = config
        self._ctx = None
        self._ctx_cle = None

    def contexte(self):
        ca = self.config.get("caFile") or ""
        if self._ctx is not None and self._ctx_cle == ca:
            return self._ctx
        ctx = ssl.create_default_context()
        for pem in _CERTS["pem"]:
            try:
                ctx.load_verify_locations(cadata=pem)
            except Exception:
                pass
        if ca:
            try:
                ctx.load_verify_locations(cafile=os.path.expanduser(ca))
            except Exception as e:
                raise HttpError(0, "Certificat d'entreprise illisible (%s) : %s" % (chemin_court(ca), e))
        self._ctx, self._ctx_cle = ctx, ca
        return ctx

    def _proxy_pour(self, hote):
        mode = self.config.get("proxyMode")
        if mode == "aucun":
            return None
        if mode == "manuel":
            url = self.config.get("proxy") or ""
        else:
            url = _PROXY_AUTO["url"]
            h = hote.lower()
            for e in _PROXY_AUTO["exclusions"]:
                e = e.lower().strip()
                if e.startswith("*."):
                    e = e[1:]
                if e and (h == e.lstrip(".") or (e.startswith(".") and h.endswith(e))
                          or h.endswith("." + e)):
                    return None
            if h in ("localhost", "127.0.0.1", "::1"):
                return None
        if not url:
            return None
        if "://" not in url:
            url = "http://" + url
        u = urllib.parse.urlsplit(url)
        if not u.hostname:
            return None
        auth = None
        if u.username:
            brut = "%s:%s" % (urllib.parse.unquote(u.username), urllib.parse.unquote(u.password or ""))
            import base64
            auth = "Basic " + base64.b64encode(brut.encode("utf-8")).decode("ascii")
        return u.hostname, u.port or 8080, auth

    def requete(self, methode, url, entetes=None, corps=None, delai=30):
        u = urllib.parse.urlsplit(url)
        if u.scheme not in ("https", "http") or not u.hostname:
            raise HttpError(0, "Adresse invalide : %s" % url)
        hote = u.hostname
        port = u.port or (443 if u.scheme == "https" else 80)
        chemin = (u.path or "/") + ("?" + u.query if u.query else "")
        ctx = self.contexte() if u.scheme == "https" else None
        proxy = self._proxy_pour(hote)
        try:
            if proxy:
                resoudre_autorise(proxy[0], proxy[1])
                if ctx is not None:
                    conn = http.client.HTTPSConnection(proxy[0], proxy[1], timeout=delai, context=ctx)
                else:
                    conn = http.client.HTTPConnection(proxy[0], proxy[1], timeout=delai)
                conn.set_tunnel(hote, port, headers={"Proxy-Authorization": proxy[2]} if proxy[2] else None)
            else:
                resoudre_autorise(hote, port)
                if ctx is not None:
                    conn = http.client.HTTPSConnection(hote, port, timeout=delai, context=ctx)
                else:
                    conn = http.client.HTTPConnection(hote, port, timeout=delai)
        except socket.gaierror as e:
            raise HttpError(0, "Serveur introuvable : %s (%s)" % (proxy[0] if proxy else hote, e))
        try:
            conn.request(methode, chemin, body=corps, headers=entetes or {})
            rep = conn.getresponse()
            donnees = rep.read()
            return rep.status, {k.lower(): v for k, v in rep.getheaders()}, donnees
        except ssl.SSLCertVerificationError as e:
            raise HttpError(0, "Certificat du serveur refusé : %s\n"
                               "Indiquez le certificat de l'entreprise dans « Avancé »." % e.verify_message)
        except ssl.SSLError as e:
            raise HttpError(0, "Erreur TLS : %s" % e)
        except socket.timeout:
            raise HttpError(0, "Délai dépassé en attendant %s" % hote)
        except (OSError, http.client.HTTPException) as e:
            raise HttpError(0, "Connexion impossible à %s : %s" % (hote, e))
        finally:
            conn.close()


# ======================================================================
# API AAP (réelle et démo, même interface)
# ======================================================================

class ApiBase:
    demo = False
    hote = ""
    version = ""

    def get(self, chemin, params=None):
        raise NotImplementedError

    def post(self, chemin, corps):
        raise NotImplementedError

    def tout(self, chemin, params=None, maximum=5000):
        """Toutes les pages d'une liste (au plus `maximum` éléments)."""
        p = dict(params or {})
        p.setdefault("page_size", 200)
        res = self.get(chemin, p)
        elements = list(res.get("results", []))
        suivant = res.get("next")
        while suivant and len(elements) < maximum:
            res = self.get(suivant)
            elements.extend(res.get("results", []))
            suivant = res.get("next")
        return elements[:maximum]


def normaliser_url_aap(texte):
    """« aap.exemple.fr/#/jobs » ou « https://x/api/v2/ » -> https://x"""
    t = (texte or "").strip()
    if not t:
        return ""
    if "://" not in t:
        t = "https://" + t
    u = urllib.parse.urlsplit(t)
    chemin = u.path or ""
    for suffixe in ("/api/controller/v2", "/api/v2", "/api/controller", "/api"):
        i = chemin.find(suffixe)
        if i >= 0:
            chemin = chemin[:i]
            break
    return urllib.parse.urlunsplit((u.scheme.lower(), u.netloc, chemin.rstrip("/"), "", ""))


class AapApi(ApiBase):
    def __init__(self, url, jeton, net):
        self.base = normaliser_url_aap(url)
        u = urllib.parse.urlsplit(self.base)
        self.origine = "%s://%s" % (u.scheme, u.netloc)
        self.hote = u.netloc
        self.prefixe = "/api/v2/"
        self._jeton = jeton
        self.net = net

    def _url(self, chemin, params=None):
        if chemin.startswith("http://") or chemin.startswith("https://"):
            if urllib.parse.urlsplit(chemin).netloc != self.hote:
                raise HttpError(0, "Redirection vers un autre serveur refusée : %s" % chemin)
            url = chemin
        elif chemin.startswith("/"):
            url = self.origine + chemin
        else:
            url = self.base + self.prefixe + chemin
        if params:
            url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
        return url

    def _appel(self, methode, chemin, params=None, corps=None):
        url = self._url(chemin, params)
        entetes = {"Authorization": "Bearer " + self._jeton, "Accept": "application/json",
                   "User-Agent": "AAP-Admin/" + VERSION}
        donnees = None
        if corps is not None:
            donnees = json.dumps(corps).encode("utf-8")
            entetes["Content-Type"] = "application/json"
        for _ in range(4):
            status, hdr, brut = self.net.requete(methode, url, entetes, donnees)
            if status in (301, 302, 303, 307, 308) and methode == "GET" and hdr.get("location"):
                url = self._url(urllib.parse.urljoin(url, hdr["location"]))
                continue
            break
        if 200 <= status < 300:
            if not brut:
                return {}
            try:
                return json.loads(brut.decode("utf-8"))
            except ValueError:
                raise HttpError(status, "Réponse illisible (pas du JSON) : est-ce bien l'adresse d'AAP ?")
        detail = ""
        try:
            j = json.loads(brut.decode("utf-8"))
            if isinstance(j, dict):
                detail = str(j.get("detail") or j.get("msg") or j.get("error") or json.dumps(j)[:300])
            else:
                detail = json.dumps(j)[:300]
        except Exception:
            pass
        raise HttpError(status, message_http(status, detail), detail)

    def get(self, chemin, params=None):
        return self._appel("GET", chemin, params)

    def post(self, chemin, corps):
        return self._appel("POST", chemin, corps=corps)

    def detecter(self):
        """Vérifie le jeton ; essaie /api/v2/ puis /api/controller/v2/ (AAP 2.5)."""
        derniere = None
        for prefixe in ("/api/v2/", "/api/controller/v2/"):
            self.prefixe = prefixe
            try:
                moi = self.get("me/")
            except HttpError as e:
                if e.status == 404 and prefixe == "/api/v2/":
                    derniere = e
                    continue
                raise
            res = moi.get("results") or []
            if not res:
                raise HttpError(0, "Réponse inattendue de /me/")
            try:
                self.version = str(self.get("config/").get("version", ""))
            except HttpError:
                self.version = ""
            return res[0]
        raise derniere or HttpError(404, "API AAP introuvable")


# Rôles qui existent pour chaque type de ressource (sert au calcul des droits implicites).
_ROLES_PAR_TYPE = {
    "organization": ["Admin", "Execute", "Project Admin", "Inventory Admin", "Credential Admin",
                     "Workflow Admin", "Job Template Admin", "Auditor", "Member", "Read"],
    "team": ["Admin", "Member", "Read"],
    "job_template": ["Admin", "Execute", "Read"],
    "workflow_job_template": ["Admin", "Execute", "Approve", "Read"],
    "inventory": ["Admin", "Update", "Ad Hoc", "Use", "Read"],
    "project": ["Admin", "Use", "Update", "Read"],
    "credential": ["Admin", "Use", "Read"],
}


# >>> DEMO
# ----------------------------------------------------------------------
# Données de démonstration (absentes de aap_admin.py)
# ----------------------------------------------------------------------

def _iso(d):
    return d.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _sans_accent(t):
    return "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c))


_PRENOMS = ["Julie", "Marc", "Sophie", "Thomas", "Claire", "Nicolas", "Camille", "Hugo", "Laura",
            "Pierre", "Emma", "Lucas", "Chloé", "Antoine", "Léa", "Mathieu", "Sarah", "Julien",
            "Manon", "Romain", "Inès", "Benoît", "Élodie", "Yann"]
_NOMS = ["Martin", "Bernard", "Dubois", "Durand", "Lefebvre", "Moreau", "Laurent", "Simon", "Michel",
         "Garcia", "Roux", "Fournier", "Girard", "Bonnet", "Mercier", "Blanc", "Guérin", "Faure",
         "Rousseau", "Vincent", "Morel", "Lemoine", "Perrin", "Chevalier"]

_AFFICHAGE_TYPE = {"organization": "Organization", "team": "Team", "job_template": "Job Template",
                   "workflow_job_template": "Workflow Job Template", "inventory": "Inventory",
                   "project": "Project", "credential": "Credential"}

_HOTES_INV = {
    1: ["lxprd-web01", "lxprd-web02", "lxprd-web03", "lxprd-web04", "lxprd-db01", "lxprd-db02"],
    2: ["lxrec-web01", "lxrec-web02", "lxrec-db01"],
    3: ["mwprd-tc01", "mwprd-tc02", "mwprd-tc03"],
    4: ["localhost"],
}

_T_SOCLE = [("Gathering Facts", "setup"), ("Vérifier l'espace disque", "shell"),
            ("Installer les paquets du socle", "dnf"), ("Déployer /etc/chrony.conf", "template"),
            ("Redémarrer chronyd", "systemd"), ("Afficher la version du socle", "debug")]
_T_TOMCAT = [("Gathering Facts", "setup"), ("Arrêter tomcat", "systemd"), ("Installer tomcat", "dnf"),
             ("Déployer server.xml", "template"), ("Démarrer tomcat", "systemd"),
             ("Contrôler l'URL de santé", "uri"), ("Afficher la version déployée", "debug")]
_T_PATCH = [("Gathering Facts", "setup"), ("Vérifier l'espace disque", "shell"),
            ("Appliquer les correctifs", "dnf"), ("Redémarrer si nécessaire", "reboot"),
            ("Contrôler les services", "shell")]
_T_CERT = [("Gathering Facts", "setup"), ("Lire la date d'expiration", "shell"),
           ("Déposer le nouveau certificat", "copy"), ("Recharger nginx", "systemd")]
_T_SAUVE = [("Gathering Facts", "setup"), ("Lancer la sauvegarde", "shell"),
            ("Contrôler le journal de sauvegarde", "shell")]
_T_HARD = [("Gathering Facts", "setup"), ("Appliquer les règles CIS", "template"),
           ("Désactiver les services inutiles", "systemd"), ("Contrôler sshd_config", "shell")]
_T_F5 = [("Lire la configuration du pool", "uri"), ("Changer l'état du membre", "uri"),
         ("Contrôler l'état du pool", "uri")]

_ECHECS = {
    "shell": "non-zero return code",
    "dnf": "Failed to download packages: Curl error (28): Timeout was reached",
    "template": "Destination directory /etc/app does not exist",
    "systemd": "Unable to start service tomcat: Job for tomcat.service failed because the control "
               "process exited with error code.",
    "uri": "Status code was 503 and not [200]: HTTP Error 503: Service Unavailable",
    "copy": "Source cert/nouveau.pem not found",
    "reboot": "Timed out waiting for last boot time check (timeout=600)",
    "setup": "Failed to connect to the host via ssh",
    "debug": "The task includes an option with an undefined variable",
}


class _DonneesDemo:
    """Un faux AAP cohérent : organisations, équipes, utilisateurs, rôles, projets, jobs."""

    def __init__(self):
        rng = random.Random(20261201)
        self.rng = rng
        self.maintenant = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
        self.roles = {}
        self.roles_de = {}
        self.user_roles = {}
        self.team_roles = {}
        self._role_id = 1
        self.organisations = {
            1: {"id": 1, "type": "organization", "name": "Default"},
            2: {"id": 2, "type": "organization", "name": "Infra Linux"},
            3: {"id": 3, "type": "organization", "name": "Middleware"},
        }
        for o in self.organisations.values():
            self._creer_roles("organization", o["id"], o["name"])
        self.equipes = {}
        for tid, nom, org in [(1, "Exploitation", 2), (2, "Middleware N2", 3), (3, "Sécurité", 1),
                              (4, "Développeurs", 3), (5, "Astreinte", 2)]:
            self.equipes[tid] = {"id": tid, "type": "team", "name": nom, "organization": org,
                                 "summary_fields": {"organization": self._ref_org(org)}}
            self._creer_roles("team", tid, nom)
            self.team_roles[tid] = set()
        self.inventaires = {}
        for iid, nom, org in [(1, "Linux Production", 2), (2, "Linux Recette", 2),
                              (3, "Middleware Prod", 3), (4, "F5", 1)]:
            self.inventaires[iid] = {"id": iid, "type": "inventory", "name": nom, "organization": org,
                                     "total_hosts": len(_HOTES_INV[iid]),
                                     "summary_fields": {"organization": self._ref_org(org)}}
            self._creer_roles("inventory", iid, nom)
        self.identifiants = {}
        for cid, nom, org, genre in [(1, "Machine - compte de service ansible", 2, "Machine"),
                                     (2, "GitLab - deploy token", 1, "Source Control"),
                                     (3, "Vault - socle", 2, "Vault"),
                                     (4, "F5 - compte API", 1, "Network")]:
            self.identifiants[cid] = {"id": cid, "type": "credential", "name": nom, "organization": org,
                                      "credential_type_name": genre,
                                      "summary_fields": {"organization": self._ref_org(org)}}
            self._creer_roles("credential", cid, nom)
        self._creer_projets()
        self._creer_modeles()
        self._creer_utilisateurs()
        self._creer_executions()
        self._evenements = {}

    # -- briques ---------------------------------------------------------
    def _ref_org(self, oid):
        return {"id": oid, "name": self.organisations[oid]["name"]}

    def _creer_roles(self, rtype, rid, nom):
        self.roles_de[(rtype, rid)] = {}
        for nom_role in _ROLES_PAR_TYPE[rtype]:
            r = {"id": self._role_id, "type": "role", "url": "/api/v2/roles/%d/" % self._role_id,
                 "name": nom_role, "description": "",
                 "summary_fields": {"resource_name": nom, "resource_type": rtype,
                                    "resource_type_display_name": _AFFICHAGE_TYPE[rtype],
                                    "resource_id": rid}}
            self.roles[self._role_id] = r
            self.roles_de[(rtype, rid)][nom_role] = self._role_id
            self._role_id += 1

    def role(self, rtype, rid, nom):
        return self.roles_de[(rtype, rid)][nom]

    def _sha(self):
        return "%040x" % self.rng.getrandbits(160)

    def _uuid(self, rng):
        return "%08x-%04x-4%03x-%04x-%012x" % (rng.getrandbits(32), rng.getrandbits(16),
                                                rng.getrandbits(12), rng.getrandbits(16),
                                                rng.getrandbits(48))

    def _creer_projets(self):
        self.projets = {}
        donnees = [
            (6, "ansible-linux-socle", 2, "infra/ansible-linux-socle", "v3.4.2", ""),
            (7, "ansible-middleware-tomcat", 3, "middleware/ansible-tomcat", "v1.12.0", ""),
            (8, "ansible-middleware-websphere", 3, "middleware/ansible-websphere", "refs/tags/2.0.1",
             "refs/tags/*:refs/remotes/origin/tags/*"),
            (9, "ansible-securite-hardening", 1, "securite/ansible-hardening", "main", ""),
            (10, "ansible-sauvegarde", 2, "infra/ansible-sauvegarde", "release/2026.11", ""),
            (11, "ansible-reseau-f5", 1, "reseau/ansible-f5", "", ""),
            (12, "ansible-supervision", 2, "infra/ansible-supervision", "v0.9.7-rc1", ""),
            (13, "ansible-oracle", 3, "dba/ansible-oracle", "3f9c2e1a7b44d0c9e8f1a2b3c4d5e6f708192a3b", ""),
            (14, "playbooks-poc", 1, "", "", ""),
        ]
        applis = ["facturation", "paie", "crm", "portail-client", "referentiel", "ged", "messagerie",
                  "annuaire", "decisionnel", "achats", "stocks", "planning", "intranet", "extranet",
                  "api-partenaires", "batch-nuit", "monetique", "sinistres", "contrats", "relances"]
        for k, appli in enumerate(applis):
            ref = ["v%d.%d.%d" % (1 + k % 4, k % 7, k * 3 % 10), "main", "release/2026.%02d" % (1 + k % 12),
                   "", "refs/tags/%d.%d" % (2 + k % 3, k)][k % 5]
            donnees.append((300 + k, "app-%s" % appli, 3 if k % 2 else 2, "applis/%s" % appli, ref, ""))
        for pid, nom, org, depot, ref, refspec in donnees:
            manuel = not depot
            maj = self.maintenant - datetime.timedelta(hours=self.rng.randint(2, 400))
            etat = "failed" if pid == 10 else ("successful" if not manuel else "ok")
            p = {
                "id": pid, "type": "project", "name": nom, "description": "",
                "organization": org, "scm_type": "" if manuel else "git",
                "scm_url": "" if manuel else "https://gitlab.example.com/%s.git" % depot,
                "scm_branch": ref, "scm_refspec": refspec,
                "scm_revision": "" if manuel else (ref if len(ref) == 40 else self._sha()),
                "scm_clean": True, "scm_delete_on_update": False, "scm_update_on_launch": pid in (6, 7),
                "allow_override": pid in (6, 9, 10), "scm_update_cache_timeout": 0,
                "local_path": "_%d__%s" % (pid, nom.replace("-", "_")),
                "status": etat, "last_updated": _iso(maj), "last_job_run": _iso(maj),
                "credential": None if manuel else 2,
                "summary_fields": {"organization": self._ref_org(org),
                                   "credential": None if manuel else {"id": 2, "name": self.identifiants[2]["name"]},
                                   "last_job": {"id": 0, "status": etat, "finished": _iso(maj)}},
            }
            self.projets[pid] = p
            self._creer_roles("project", pid, nom)

    def _creer_modeles(self):
        self.modeles = {}
        donnees = [
            (20, "Socle Linux - Prod", 6, 1, "socle.yml", _T_SOCLE),
            (21, "Socle Linux - Recette", 6, 2, "socle.yml", _T_SOCLE),
            (22, "Déployer Tomcat - Prod", 7, 3, "deploy_tomcat.yml", _T_TOMCAT),
            (23, "Arrêter Tomcat", 7, 3, "stop_tomcat.yml", _T_TOMCAT[:2]),
            (24, "Patch Linux - Prod", 6, 1, "patch.yml", _T_PATCH),
            (25, "Patch Linux - Recette", 6, 2, "patch.yml", _T_PATCH),
            (26, "Renouveler les certificats", 9, 1, "certificats.yml", _T_CERT),
            (27, "Durcissement CIS", 9, 2, "cis.yml", _T_HARD),
            (28, "Sauvegarde applicative", 10, 1, "sauvegarde.yml", _T_SAUVE),
            (29, "F5 - Sortir un membre du pool", 11, 4, "f5_pool.yml", _T_F5),
            (30, "F5 - Remettre un membre dans le pool", 11, 4, "f5_pool.yml", _T_F5),
            (31, "Déployer WebSphere", 8, 3, "deploy_was.yml", _T_TOMCAT),
            (32, "Installer l'agent de supervision", 12, 1, "agent.yml", _T_SOCLE[:3]),
            (33, "Oracle - Contrôle des tablespaces", 13, 1, "tablespaces.yml", _T_SAUVE),
        ]
        def q(variable, question, genre="text", defaut="", choix=None):
            e = {"variable": variable, "question_name": question, "type": genre, "required": True,
                 "default": "$encrypted$" if genre == "password" else defaut}
            if choix:
                e["choices"] = choix
            return e
        variables = {
            20: {"ntp_serveurs": ["ntp1.example.com", "ntp2.example.com"], "paquets_socle": ["chrony", "vim", "tmux"]},
            22: {"tomcat_port": 8443, "tomcat_utilisateur": "tomcat", "url_sante": "/manager/health"},
            23: {"tomcat_service": "tomcat"},
            24: {"depot_satellite": "rhel8-prod", "exclure_paquets": ["kernel*", "java-*"]},
            26: {"keystore": "/opt/app/conf/keystore.p12"},
            27: "---\ncis_niveau: 1\nexceptions:\n  - \"5.2.4\"\n  - \"6.1.10\"\n",
            28: {"retention_jours": 30, "destination": "nfs-sauvegarde:/export/app"},
            29: {"f5_partition": "Common", "pool": "pool_tomcat_8443"},
            31: {"was_profil": "AppSrv01", "cellule": "mwprdCell01"},
            32: {"agent_version": "7.4.2", "serveur_supervision": "supervision.example.com"},
            33: {"seuil_alerte_pct": 85, "base": "ORAPRD1"},
        }
        variables[21] = variables[20]
        variables[25] = dict(variables[24], depot_satellite="rhel8-recette")
        variables[30] = variables[29]
        enquetes = {
            22: [q("version_cible", "Version de tomcat à déployer", defaut="9.0.87"),
                 q("redemarrer", "Redémarrer après déploiement ?", "multiplechoice", "oui", ["oui", "non"]),
                 q("mot_de_passe_manager", "Mot de passe du manager", "password")],
            24: [q("reboot_autorise", "Redémarrage autorisé ?", "multiplechoice", "non", ["oui", "non"]),
                 q("lot", "Lot de serveurs", "multiplechoice", "A", "A\nB\nC")],
            26: [q("domaines", "Domaines du certificat (un par ligne)", "textarea", "app.example.com"),
                 q("mot_de_passe_keystore", "Mot de passe du keystore", "password")],
            29: [q("membre", "Membre du pool (hôte:port)", defaut="mwprd-tc01:8443")],
            30: [q("membre", "Membre du pool (hôte:port)", defaut="mwprd-tc01:8443")],
        }
        for jid, nom, proj, inv, playbook, taches in donnees:
            org = self.projets[proj]["organization"]
            ev = variables.get(jid, {})
            self.modeles[jid] = {
                "id": jid, "type": "job_template", "name": nom, "description": "",
                "project": proj, "inventory": inv, "playbook": playbook, "organization": org,
                "scm_branch": "v3.5.0-rc2" if jid == 21 else "", "ask_scm_branch_on_launch": jid == 21,
                "extra_vars": ev if isinstance(ev, str) else (json.dumps(ev, ensure_ascii=False) if ev else ""),
                "survey_enabled": jid in enquetes, "_enquete": enquetes.get(jid, []),
                "_taches": taches,
                "summary_fields": {"organization": self._ref_org(org),
                                   "project": {"id": proj, "name": self.projets[proj]["name"]},
                                   "inventory": {"id": inv, "name": self.inventaires[inv]["name"]}},
            }
            self._creer_roles("job_template", jid, nom)
        # modèles supplémentaires (pour voir la pagination)
        applis = ["facturation", "paie", "crm", "portail-client", "referentiel", "ged", "messagerie",
                  "annuaire", "decisionnel", "achats", "stocks", "planning", "intranet", "extranet",
                  "api-partenaires", "batch-nuit", "monetique", "sinistres", "contrats", "relances"]
        actions = [("Déployer", _T_TOMCAT, "deploy.yml"), ("Redémarrer", _T_TOMCAT[:2] + _T_TOMCAT[4:5], "restart.yml"),
                   ("Contrôler", _T_SAUVE, "check.yml")]
        jid = 200
        for k, appli in enumerate(applis):
            for verbe, taches, playbook in actions[:2 if k % 3 else 3]:
                pid = 300 + k
                nom = "%s %s" % (verbe, appli)
                org = 3 if k % 2 else 2
                self.modeles[jid] = {
                    "id": jid, "type": "job_template", "name": nom, "description": "", "project": pid,
                    "inventory": 3 if org == 3 else 1, "playbook": playbook, "organization": org,
                    "scm_branch": "", "ask_scm_branch_on_launch": False,
                    "extra_vars": json.dumps({"appli": appli, "port_http": 8080 + k}),
                    "survey_enabled": False, "_enquete": [], "_taches": taches,
                    "summary_fields": {"organization": self._ref_org(org),
                                       "project": {"id": pid, "name": self.projets[pid]["name"]},
                                       "inventory": {"id": 3 if org == 3 else 1,
                                                     "name": self.inventaires[3 if org == 3 else 1]["name"]}},
                }
                self._creer_roles("job_template", jid, nom)
                jid += 1
        self.workflows = {}
        vars_wf = {40: {"pool": "pool_tomcat_8443"}, 41: {"lot": "A", "fenetre": {"debut": "22:00", "fin": "23:30"}}}
        enquetes_wf = {40: [q("version_cible", "Version de tomcat à déployer", defaut="9.0.87"),
                            q("ticket_changement", "Numéro de changement", defaut="CHG")]}
        for wid, nom, org, noeuds in [(40, "Déploiement Tomcat complet", 3, [29, 23, 22, 30]),
                                      (41, "Patch mensuel Linux", 2, [28, 24, 32]),
                                      (42, "Rotation des certificats", 1, [26, 22])]:
            self.workflows[wid] = {"id": wid, "type": "workflow_job_template", "name": nom,
                                   "extra_vars": json.dumps(vars_wf[wid]) if wid in vars_wf else "",
                                   "survey_enabled": wid in enquetes_wf, "_enquete": enquetes_wf.get(wid, []),
                                   "description": "", "organization": org, "_noeuds": noeuds,
                                   "summary_fields": {"organization": self._ref_org(org)}}
            self._creer_roles("workflow_job_template", wid, nom)

    def _creer_utilisateurs(self):
        rng = self.rng
        self.utilisateurs = {}
        debut = self.maintenant - datetime.timedelta(days=900)

        def ajouter(uid, login, prenom, nom, su=False, aud=False, ldap=True):
            cree = debut + datetime.timedelta(days=rng.randint(0, 800))
            dern = self.maintenant - datetime.timedelta(minutes=rng.randint(5, 60 * 24 * 40))
            self.utilisateurs[uid] = {
                "id": uid, "type": "user", "username": login, "first_name": prenom, "last_name": nom,
                "email": ("%s@example.com" % login) if prenom else "", "is_superuser": su,
                "is_system_auditor": aud, "created": _iso(cree),
                "last_login": _iso(dern) if rng.random() > 0.1 else None,
                "ldap_dn": ("uid=%s,ou=people,dc=example,dc=com" % login) if ldap else "",
                "external_account": None,
            }
            self.user_roles[uid] = set()

        ajouter(1, "admin", "", "", su=True, ldap=False)
        ajouter(2, "auditeur", "Compte", "Audit", aud=True, ldap=False)
        ajouter(3, "svc-ansible-api", "", "", ldap=False)
        vus = set()
        uid = 4
        while uid < 61:
            p, n = rng.choice(_PRENOMS), rng.choice(_NOMS)
            login = _sans_accent((p[0] + n).lower()).replace(" ", "")
            if login in vus:
                continue
            vus.add(login)
            ajouter(uid, login, p, n)
            uid += 1
        r = self.role
        # équipes : appartenance par le rôle Member de l'équipe
        membres = {1: list(range(4, 20)), 2: list(range(18, 30)), 3: list(range(30, 36)),
                   4: list(range(36, 50)), 5: [4, 5, 6, 18, 19]}
        for tid, uids in membres.items():
            for u in uids:
                self.user_roles[u].add(r("team", tid, "Member"))
        self.user_roles[4].add(r("team", 1, "Admin"))
        # droits des équipes
        tr = self.team_roles
        tr[1] |= {r("organization", 2, "Execute"), r("inventory", 1, "Use"), r("inventory", 2, "Use"),
                  r("organization", 2, "Read"), r("credential", 1, "Use")}
        tr[2] |= {r("job_template", 22, "Execute"), r("job_template", 23, "Execute"),
                  r("job_template", 31, "Execute"), r("workflow_job_template", 40, "Execute"),
                  r("inventory", 3, "Read"), r("project", 7, "Read"), r("project", 8, "Read")}
        tr[3] |= {r("organization", 1, "Admin"), r("job_template", 27, "Admin")}
        tr[4] |= {r("job_template", 22, "Read"), r("project", 7, "Use"), r("project", 8, "Use")}
        tr[5] |= {r("workflow_job_template", 41, "Execute"), r("job_template", 28, "Execute"),
                  r("job_template", 29, "Execute"), r("job_template", 30, "Execute")}
        # droits directs, pour que la copie A -> B ait de la matière
        self.user_roles[4] |= {r("job_template", 26, "Execute"), r("project", 6, "Update"),
                               r("organization", 3, "Job Template Admin"), r("credential", 3, "Use")}
        self.user_roles[5] |= {r("job_template", 20, "Execute"), r("job_template", 24, "Execute"),
                               r("inventory", 1, "Ad Hoc")}
        self.user_roles[18] |= {r("job_template", 31, "Admin"), r("workflow_job_template", 42, "Approve")}
        for u in range(50, 61):
            jt = rng.choice(list(self.modeles))
            self.user_roles[u].add(r("job_template", jt, rng.choice(["Execute", "Read"])))
        self.user_roles[3] |= {r("organization", 2, "Admin"), r("organization", 3, "Admin")}

    def _creer_executions(self):
        rng = self.rng
        lancements = []
        for jid in self.modeles:
            for _ in range(rng.randint(4, 13)):
                quand = self.maintenant - datetime.timedelta(minutes=rng.randint(30, 60 * 24 * 30))
                lancements.append((quand, "job", jid))
        for wid in self.workflows:
            for _ in range(rng.randint(3, 6)):
                quand = self.maintenant - datetime.timedelta(minutes=rng.randint(60, 60 * 24 * 30))
                lancements.append((quand, "wf", wid))
        lancements.sort()
        self.jobs, self.jobs_par_modele = {}, {}
        self.wjobs, self.wjobs_par_wf, self.noeuds = {}, {}, {}
        prochain = [1200]

        def nouvel_id():
            prochain[0] += 1
            return prochain[0]

        lanceurs = [u for u in self.utilisateurs.values() if u["first_name"]]
        for quand, genre, mid in lancements:
            auteur = rng.choice(lanceurs[:30])
            if genre == "job":
                etat = rng.choices(["successful", "failed", "canceled", "error"], [74, 18, 4, 4])[0]
                self._ajouter_job(nouvel_id(), mid, quand, etat, auteur,
                                  "scheduled" if rng.random() < 0.3 else "manual")
            else:
                wf = self.workflows[mid]
                wjid = nouvel_id()
                debut = quand
                noeuds, echec = [], False
                vars_wf = {"ticket_changement": "CHG%07d" % rng.randint(10000, 999999),
                           "demandeur": auteur["username"], "environnement": "prod",
                           "fenetre": {"debut": "22:00", "fin": "23:30"}}
                if "Tomcat" in wf["name"]:
                    vars_wf["version_cible"] = "9.0.%d" % rng.randint(80, 98)
                for k, jt in enumerate(wf["_noeuds"]):
                    noeud = {"id": wjid * 10 + k, "type": "workflow_job_node", "identifier": "noeud-%d" % (k + 1),
                             "do_not_run": echec, "job": None,
                             "summary_fields": {"unified_job_template": {"id": jt, "name": self.modeles[jt]["name"],
                                                                         "unified_job_type": "job"}}}
                    if not echec:
                        etat = rng.choices(["successful", "failed"], [85, 15])[0]
                        job = self._ajouter_job(nouvel_id(), jt, debut, etat, auteur, "workflow", vars_wf)
                        debut = parse_date(job["finished"]) + datetime.timedelta(seconds=2)
                        noeud["job"] = job["id"]
                        noeud["summary_fields"]["job"] = {"id": job["id"], "name": job["name"], "type": "job",
                                                          "status": etat, "failed": job["failed"],
                                                          "elapsed": job["elapsed"]}
                        echec = etat != "successful"
                    noeuds.append(noeud)
                fin = debut
                self.wjobs[wjid] = {
                    "id": wjid, "type": "workflow_job", "name": wf["name"],
                    "status": "failed" if echec else "successful", "failed": echec,
                    "started": _iso(quand), "finished": _iso(fin), "elapsed": (fin - quand).total_seconds(),
                    "launch_type": "manual", "workflow_job_template": mid, "unified_job_template": mid,
                    "job_explanation": "", "limit": "", "extra_vars": json.dumps(vars_wf),
                    "launched_by": {"id": auteur["id"], "name": auteur["username"], "type": "user"},
                    "summary_fields": {"workflow_job_template": {"id": mid, "name": wf["name"]},
                                       "unified_job_template": {"id": mid, "name": wf["name"],
                                                                "unified_job_type": "workflow_job"},
                                       "created_by": {"id": auteur["id"], "username": auteur["username"]}},
                }
                self.wjobs_par_wf.setdefault(mid, []).append(wjid)
                self.noeuds[wjid] = noeuds
        # le dernier job d'un modèle est en cours
        dernier = self.jobs_par_modele[22][-1]
        self.jobs[dernier].update({"status": "running", "failed": False, "finished": None,
                                   "elapsed": (self.maintenant - parse_date(self.jobs[dernier]["started"])).total_seconds(),
                                   "job_explanation": ""})
        # mises à jour des projets
        self.majs, self.majs_par_projet = {}, {}
        for pid, p in self.projets.items():
            if not p["scm_type"]:
                continue
            for k in reversed(range(rng.randint(3, 6))):
                quand = parse_date(p["last_updated"]) - datetime.timedelta(days=k * rng.randint(1, 6))
                mid = nouvel_id()
                etat = p["status"] if k == 0 else rng.choices(["successful", "failed"], [90, 10])[0]
                duree = rng.uniform(4, 25)
                self.majs[mid] = {
                    "id": mid, "type": "project_update", "name": p["name"], "status": etat,
                    "failed": etat == "failed", "started": _iso(quand),
                    "finished": _iso(quand + datetime.timedelta(seconds=duree)), "elapsed": round(duree, 3),
                    "launch_type": "manual" if k else "sync", "scm_branch": p["scm_branch"],
                    "scm_revision": p["scm_revision"] if k == 0 else self._sha(), "project": pid,
                    "job_explanation": "", "unified_job_template": pid,
                    "summary_fields": {"project": {"id": pid, "name": p["name"]},
                                       "unified_job_template": {"id": pid, "name": p["name"],
                                                                "unified_job_type": "project_update"}},
                }
                self.majs_par_projet.setdefault(pid, []).append(mid)
            self.projets[pid]["summary_fields"]["last_job"]["id"] = self.majs_par_projet[pid][-1]

    def _variables_demo(self, m, rng, vars_wf):
        nom = m["name"]
        v = {"environnement": "prod" if "Prod" in nom else "recette"}
        if "Tomcat" in nom or "WebSphere" in nom:
            v.update({"version_cible": "9.0.%d" % rng.randint(80, 98), "redemarrer": rng.random() < 0.8,
                      "url_sante": "/manager/health", "jvm": {"xms": "1g", "xmx": rng.choice(["2g", "4g"])}})
        elif "Patch" in nom:
            v.update({"reboot_autorise": rng.random() < 0.7, "exclure_paquets": ["kernel*", "java-*"],
                      "lot": rng.choice(["A", "B", "C"])})
        elif "certificats" in nom:
            v.update({"domaines": ["app.example.com", "api.example.com"], "duree_jours": 397,
                      "mot_de_passe_keystore": "$encrypted$"})
        elif "F5" in nom:
            v.update({"pool": "pool_tomcat_8443", "membre": "mwprd-tc0%d:8443" % rng.randint(1, 3),
                      "etat_membre": "disabled" if "Sortir" in nom else "enabled"})
        elif "Sauvegarde" in nom or "Oracle" in nom:
            v.update({"retention_jours": rng.choice([7, 30, 90]), "compression": True})
        if rng.random() < 0.5:
            v["ticket_changement"] = "CHG%07d" % rng.randint(10000, 999999)
        if vars_wf:
            v.update(vars_wf)
        return v

    def _ajouter_job(self, jid, mid, quand, etat, auteur, lancement, vars_wf=None):
        rng = self.rng
        m = self.modeles[mid]
        variables = self._variables_demo(m, rng, vars_wf)
        tags = rng.choice(["", "", "", "deploy", "config,restart"])
        sauter = rng.choice(["", "", "", "", "reboot"])
        duree = rng.uniform(20, 900)
        fin = quand + datetime.timedelta(seconds=duree)
        hotes = _HOTES_INV[m["inventory"]]
        limite = rng.choice(hotes) if (len(hotes) > 2 and rng.random() < 0.25) else ""
        explication, trace = "", ""
        if etat == "canceled":
            explication = "Job annulé à la demande de l'utilisateur."
        elif etat == "error":
            explication = "Job terminated due to error"
            trace = ("Traceback (most recent call last):\n"
                     "  File \"/var/lib/awx/venv/awx/lib/python3.11/site-packages/awx/main/tasks/jobs.py\", "
                     "line 604, in run\n    res = ansible_runner.interface.run(**params)\n"
                     "awx.main.exceptions.PostRunError: le conteneur d'exécution s'est arrêté (code 137 : "
                     "mémoire insuffisante)")
        job = {
            "id": jid, "type": "job", "name": m["name"], "status": etat,
            "failed": etat in ("failed", "error"), "started": _iso(quand), "finished": _iso(fin),
            "elapsed": round(duree, 3), "launch_type": lancement, "limit": limite,
            "playbook": m["playbook"], "job_template": mid, "unified_job_template": mid,
            "scm_branch": m["scm_branch"] or self.projets[m["project"]]["scm_branch"],
            "scm_revision": self.projets[m["project"]]["scm_revision"] or "",
            "job_explanation": explication, "result_traceback": trace, "forks": 5,
            "verbosity": rng.choice([0, 0, 0, 1, 2]), "job_type": "check" if rng.random() < 0.08 else "run",
            "job_tags": tags, "skip_tags": sauter, "diff_mode": rng.random() < 0.2, "timeout": 0,
            "extra_vars": json.dumps(variables, ensure_ascii=False),
            "launched_by": {"id": auteur["id"], "name": auteur["username"], "type": "user"},
            "summary_fields": {
                "job_template": {"id": mid, "name": m["name"]},
                "unified_job_template": {"id": mid, "name": m["name"], "unified_job_type": "job"},
                "inventory": {"id": m["inventory"], "name": self.inventaires[m["inventory"]]["name"]},
                "project": {"id": m["project"], "name": self.projets[m["project"]]["name"]},
                "created_by": {"id": auteur["id"], "username": auteur["username"]},
                "execution_environment": {"id": 1, "name": "Default execution environment"},
            },
        }
        self.jobs[jid] = job
        self.jobs_par_modele.setdefault(mid, []).append(jid)
        return job

    # -- événements (sortie des traitements), générés à la demande ----------
    def evenements_job(self, jid):
        if ("job", jid) in self._evenements:
            return self._evenements[("job", jid)]
        job = self.jobs[jid]
        m = self.modeles[job["job_template"]]
        hotes = _HOTES_INV[m["inventory"]]
        if job["limit"]:
            hotes = [job["limit"]]
        plays = [(m["name"], m["_taches"])]
        evs = self._simuler(job, hotes, plays, m["playbook"], random.Random(jid * 7919))
        self._evenements[("job", jid)] = evs
        return evs

    def evenements_maj(self, mid):
        if ("pu", mid) in self._evenements:
            return self._evenements[("pu", mid)]
        maj = self.majs[mid]
        taches = [("update project using git", "ansible.builtin.git"), ("Repository Version", "debug"),
                  ("Fetch galaxy roles from roles/requirements.(yml/yaml)", "command")]
        evs = self._simuler(maj, ["localhost"], [("Update source code", taches)], "project_update.yml",
                            random.Random(mid * 104729), est_maj=True)
        self._evenements[("pu", mid)] = evs
        return evs

    def _resultat(self, module, hote, change, rng, est_maj=False, job=None):
        if module == "setup":
            return {"ansible_facts": {"ansible_distribution": "RedHat", "ansible_distribution_version": "8.10",
                                      "ansible_hostname": hote, "ansible_memtotal_mb": rng.choice([7682, 15884, 31872]),
                                      "ansible_processor_vcpus": rng.choice([2, 4, 8])},
                    "changed": False, "_ansible_no_log": False}
        if module in ("shell", "command"):
            sortie = "Filesystem      Size  Used Avail Use%% Mounted on\n/dev/mapper/vg-var  20G  %dG  %dG  %d%% /var" % (
                rng.randint(4, 15), rng.randint(4, 15), rng.randint(20, 85))
            return {"changed": change, "cmd": "df -h /var", "rc": 0, "stdout": sortie, "stderr": "",
                    "stdout_lines": sortie.split("\n"), "stderr_lines": [], "delta": "0:00:00.0%02d" % rng.randint(10, 99)}
        if module == "dnf":
            return {"changed": change, "msg": "", "rc": 0,
                    "results": ["Installed: chrony-4.5-1.el8.x86_64"] if change else ["Nothing to do"]}
        if module in ("template", "copy"):
            return {"changed": change, "dest": "/etc/app/app.conf", "mode": "0644", "owner": "root",
                    "group": "root", "size": rng.randint(400, 9000), "state": "file",
                    "checksum": "%040x" % rng.getrandbits(160)}
        if module == "systemd":
            return {"changed": change, "name": "tomcat", "state": "started",
                    "status": {"ActiveState": "active", "SubState": "running"}}
        if module == "uri":
            return {"changed": False, "status": 200, "url": "https://%s:8443/health" % hote,
                    "msg": "OK (unknown bytes)", "elapsed": rng.randint(0, 2), "json": {"status": "UP"}}
        if module == "reboot":
            return {"changed": change, "elapsed": rng.randint(40, 120), "rebooted": change}
        if module == "ansible.builtin.git":
            return {"changed": change, "after": job.get("scm_revision", ""), "before": "%040x" % rng.getrandbits(160),
                    "remote_url_changed": False}
        if module == "debug":
            if est_maj:
                return {"msg": "Repository Version %s" % job.get("scm_revision", ""), "changed": False}
            return {"msg": "Version déployée : %d.%d.%d" % (rng.randint(1, 9), rng.randint(0, 20), rng.randint(0, 99)),
                    "changed": False}
        return {"changed": change}

    def _simuler(self, job, hotes, plays, playbook, rng, est_maj=False):
        evs = []
        etat = job["status"]
        debut = parse_date(job["started"])
        compteur = [0]
        ligne = [0]
        stats = {k: {} for k in ("ok", "changed", "failures", "dark", "skipped", "ignored", "rescued", "processed")}
        uuid_playbook = self._uuid(rng)

        def ajouter(evenement, stdout, parent="", **extra):
            compteur[0] += 1
            n = stdout.count("\r\n") + (1 if stdout else 0)
            quand = debut + datetime.timedelta(seconds=compteur[0] * 1.7)
            ev = {"id": job["id"] * 1000 + compteur[0], "type": "job_event" if not est_maj else "project_update_event",
                  "counter": compteur[0], "event": evenement, "event_display": evenement,
                  "failed": False, "changed": False, "uuid": self._uuid(rng), "parent_uuid": parent,
                  "host": None, "host_name": "", "playbook": playbook, "play": "", "task": "", "role": "",
                  "stdout": stdout, "start_line": ligne[0], "end_line": ligne[0] + n, "verbosity": 0,
                  "created": _iso(quand), "event_data": {"playbook": playbook, "playbook_uuid": uuid_playbook}}
            ev.update(extra)
            ligne[0] += n
            evs.append(ev)
            return ev

        if not est_maj:
            ajouter("verbose", "Identity added: /runner/artifacts/%d/ssh_key_data (cle-ansible)" % job["id"])
        ajouter("playbook_on_start", "")
        if etat == "error":
            ajouter("verbose", "\x1b[0;31mERROR! couldn't resolve module/action 'community.general.app_status'. "
                               "This often indicates a misspelling, missing collection, or incorrect module path."
                               "\x1b[0m\r\n\r\nThe error appears to be in '/runner/project/roles/app/tasks/main.yml': "
                               "line 14, column 3, but may\r\nbe elsewhere in the file depending on the exact syntax problem.")
            return evs
        actifs = list(hotes)
        arret_tache = None
        if etat in ("canceled", "running"):
            arret_tache = rng.randint(1, max(1, len(plays[0][1]) - 1))
        tache_echec = hote_echec = None
        if etat == "failed":
            tache_echec = rng.randint(0, len(plays[0][1]) - 1)
            hote_echec = rng.choice(hotes)
        ignore_tache = None
        if etat == "successful" and rng.random() < 0.35 and len(plays[0][1]) > 1:
            ignore_tache = 1
        for nom_play, taches in plays:
            play = ajouter("playbook_on_play_start", "\r\nPLAY [%s] %s" % (nom_play, "*" * max(3, 70 - len(nom_play))),
                           play=nom_play, parent=uuid_playbook)
            play["event_data"].update({"play": nom_play, "play_pattern": "all", "name": nom_play})
            for k, (nom_tache, module) in enumerate(taches):
                if arret_tache is not None and k >= arret_tache:
                    break
                tache = ajouter("playbook_on_task_start", "\r\nTASK [%s] %s" % (nom_tache, "*" * max(3, 70 - len(nom_tache))),
                                play=nom_play, task=nom_tache, parent=play["uuid"])
                tache["event_data"].update({"play": nom_play, "task": nom_tache, "task_action": module,
                                            "name": nom_tache, "is_conditional": False,
                                            "task_path": "/runner/project/%s:%d" % (playbook, 10 + k * 7)})
                for hote in list(actifs):
                    t0 = parse_date(tache["created"])
                    duree = round(rng.uniform(0.3, 6.0), 3)
                    data = {"play": nom_play, "play_pattern": "all", "task": nom_tache, "task_action": module,
                            "resolved_action": module if "." in module else "ansible.builtin." + module,
                            "task_path": tache["event_data"]["task_path"], "host": hote, "remote_addr": hote,
                            "start": _iso(t0), "end": _iso(t0 + datetime.timedelta(seconds=duree)),
                            "duration": duree, "event_loop": None, "role": "", "playbook": playbook}
                    commun = dict(play=nom_play, task=nom_tache, host_name=hote, host=sum(ord(c) for c in hote),
                                  parent=tache["uuid"])
                    stats["processed"][hote] = 1
                    if tache_echec == k and hote == hote_echec:
                        if module == "setup":
                            msg = "Failed to connect to the host via ssh: ssh: connect to host %s port 22: Connection timed out" % hote
                            res = {"changed": False, "msg": msg, "unreachable": True}
                            data["res"] = res
                            ajouter("runner_on_unreachable", "\x1b[1;31mfatal: [%s]: UNREACHABLE! => %s\x1b[0m"
                                    % (hote, json.dumps(res, ensure_ascii=False)), failed=True, event_data=data, **commun)
                            stats["dark"][hote] = 1
                        else:
                            res = {"changed": False, "msg": _ECHECS.get(module, "MODULE FAILURE"), "rc": 1,
                                   "stderr": _ECHECS.get(module, ""), "stdout": "", "_ansible_no_log": False}
                            if module in ("shell", "command"):
                                res.update({"cmd": "/opt/app/bin/controle.sh", "stderr": "controle.sh: le service app ne répond pas",
                                            "stderr_lines": ["controle.sh: le service app ne répond pas"]})
                            data["res"] = res
                            ajouter("runner_on_failed", "\x1b[0;31mfatal: [%s]: FAILED! => %s\x1b[0m"
                                    % (hote, json.dumps(res, ensure_ascii=False)), failed=True, event_data=data, **commun)
                            stats["failures"][hote] = 1
                        actifs.remove(hote)
                        continue
                    if ignore_tache == k and hote == hotes[-1]:
                        res = {"changed": False, "rc": 1, "cmd": "df -h /var", "msg": "non-zero return code",
                               "stderr": "df: /var: No such file or directory", "stdout": ""}
                        data["res"] = res
                        data["ignore_errors"] = True
                        ajouter("runner_on_failed", "\x1b[0;31mfatal: [%s]: FAILED! => %s\x1b[0m\r\n\x1b[0;36m...ignoring\x1b[0m"
                                % (hote, json.dumps(res, ensure_ascii=False)), failed=True, event_data=data, **commun)
                        stats["ignored"][hote] = stats["ignored"].get(hote, 0) + 1
                        stats["ok"][hote] = stats["ok"].get(hote, 0) + 1
                        continue
                    if module == "reboot" and rng.random() < 0.4:
                        data["res"] = {"changed": False, "skip_reason": "Conditional result was False", "skipped": True}
                        ajouter("runner_on_skipped", "\x1b[0;36mskipping: [%s]\x1b[0m" % hote, event_data=data, **commun)
                        stats["skipped"][hote] = stats["skipped"].get(hote, 0) + 1
                        continue
                    change = module in ("template", "copy", "systemd", "dnf", "reboot", "ansible.builtin.git") and rng.random() < 0.6
                    res = self._resultat(module, hote, change, rng, est_maj, job)
                    data["res"] = res
                    if module == "debug":
                        sortie = "\x1b[0;32mok: [%s] => {\x1b[0m\r\n\x1b[0;32m    \"msg\": \"%s\"\x1b[0m\r\n\x1b[0;32m}\x1b[0m" % (hote, res["msg"])
                    elif change:
                        sortie = "\x1b[0;33mchanged: [%s]\x1b[0m" % hote
                    else:
                        sortie = "\x1b[0;32mok: [%s]\x1b[0m" % hote
                    ajouter("runner_on_ok", sortie, changed=change, event_data=data, **commun)
                    stats["ok"][hote] = stats["ok"].get(hote, 0) + 1
                    if change:
                        stats["changed"][hote] = stats["changed"].get(hote, 0) + 1
                if tache_echec == k and not actifs:
                    break
            if tache_echec is not None and len(hotes) > 1 and actifs:
                pass
        if etat in ("canceled", "running"):
            return evs
        lignes = ["", "PLAY RECAP %s" % ("*" * 61)]
        for hote in hotes:
            ok = stats["ok"].get(hote, 0)
            ch = stats["changed"].get(hote, 0)
            ko = stats["failures"].get(hote, 0)
            dk = stats["dark"].get(hote, 0)
            sk = stats["skipped"].get(hote, 0)
            ig = stats["ignored"].get(hote, 0)
            coul = "0;31" if (ko or dk) else ("0;33" if ch else "0;32")
            lignes.append("\x1b[%sm%-26s\x1b[0m : \x1b[0;32mok=%-4d\x1b[0m \x1b[0;33mchanged=%-4d\x1b[0m "
                          "%sunreachable=%-4d\x1b[0m %sfailed=%-4d\x1b[0m skipped=%-4d rescued=0    ignored=%-4d"
                          % (coul, hote, ok, ch, "\x1b[1;31m" if dk else "\x1b[0m", dk,
                             "\x1b[0;31m" if ko else "\x1b[0m", ko, sk, ig))
        data = {k: v for k, v in stats.items()}
        data["playbook"] = playbook
        ajouter("playbook_on_stats", "\r\n".join(lignes), failed=etat == "failed", event_data=data, parent=uuid_playbook)
        return evs


class DemoApi(ApiBase):
    """Faux AAP en mémoire : mêmes chemins et mêmes réponses (paginées) que l'API v2."""
    demo = True
    hote = "aap-demo.example.com"
    version = "24.6.1 (démo)"

    def __init__(self):
        self.d = _DonneesDemo()
        self._verrou = threading.Lock()

    def _normaliser(self, chemin, params):
        p = {}
        if "?" in chemin:
            chemin, q = chemin.split("?", 1)
            p.update(dict(urllib.parse.parse_qsl(q)))
        for k, v in (params or {}).items():
            p[k] = str(v)
        if chemin.startswith("/api/v2/"):
            chemin = chemin[len("/api/v2/"):]
        return chemin.lstrip("/"), p

    def get(self, chemin, params=None):
        time.sleep(0.06)
        chemin, p = self._normaliser(chemin, params)
        with self._verrou:
            return json.loads(json.dumps(self._router(chemin, p)))

    def post(self, chemin, corps):
        time.sleep(0.05)
        chemin, _ = self._normaliser(chemin, None)
        m = re.fullmatch(r"users/(\d+)/roles/", chemin)
        with self._verrou:
            if not m:
                raise HttpError(405, message_http(405, "démo : seule l'attribution de rôles est simulée"))
            uid = int(m.group(1))
            if uid not in self.d.utilisateurs:
                raise HttpError(404, message_http(404, ""))
            rid = int((corps or {}).get("id", 0))
            if rid not in self.d.roles:
                raise HttpError(400, message_http(400, "rôle %d inconnu" % rid))
            if (corps or {}).get("disassociate"):
                raise HttpError(405, message_http(405, "retrait de droits non proposé"))
            self.d.user_roles[uid].add(rid)
            return {}

    # -- routage -----------------------------------------------------------
    def _page(self, elements, chemin, p, defaut=25):
        try:
            page = max(1, int(p.get("page", 1)))
            taille = min(200, max(1, int(p.get("page_size", defaut))))
        except ValueError:
            raise HttpError(400, message_http(400, "page invalide"))
        debut = (page - 1) * taille
        if elements and debut >= len(elements):
            raise HttpError(404, message_http(404, "Page invalide."))
        res = {"count": len(elements), "next": None, "previous": None,
               "results": elements[debut:debut + taille]}
        if debut + taille < len(elements):
            q = dict(p)
            q["page"] = str(page + 1)
            res["next"] = "/api/v2/%s?%s" % (chemin, urllib.parse.urlencode(q))
        if page > 1:
            q = dict(p)
            q["page"] = str(page - 1)
            res["previous"] = "/api/v2/%s?%s" % (chemin, urllib.parse.urlencode(q))
        return res

    @staticmethod
    def _trier(elements, ordre, defaut="id"):
        ordre = ordre or defaut
        inverse = ordre.startswith("-")
        cle = ordre.lstrip("-")
        return sorted(elements, key=lambda e: (e.get(cle) is None, str(e.get(cle) or "").lower()
                                               if not isinstance(e.get(cle), (int, float)) else e.get(cle)),
                      reverse=inverse)

    @staticmethod
    def _cherche(elements, texte, champs):
        if not texte:
            return elements
        t = texte.lower()
        return [e for e in elements if any(t in str(e.get(c) or "").lower() for c in champs)]

    @staticmethod
    def _filtres_api(elements, p):
        """Filtres de l'API v2 : champ__icontains=x et or__champ__icontains=x (OU entre eux)."""
        ou = [(k[4:-len("__icontains")], v.lower()) for k, v in p.items()
              if k.startswith("or__") and k.endswith("__icontains")]
        if ou:
            elements = [e for e in elements if any(v in str(e.get(c) or "").lower() for c, v in ou)]
        for k, v in p.items():
            if k.endswith("__icontains") and not k.startswith("or__"):
                champ = k[:-len("__icontains")]
                elements = [e for e in elements if v.lower() in str(e.get(champ) or "").lower()]
        return elements

    @staticmethod
    def _filtre(elements, p, champs):
        for c in champs:
            if c in p:
                v = p[c]
                elements = [e for e in elements if str(e.get(c)).lower() == v.lower()
                            or (v.lower() == "true" and e.get(c) is True)
                            or (v.lower() == "false" and e.get(c) is False)]
        return elements

    def _modele_public(self, m):
        e = {k: v for k, v in m.items() if not k.startswith("_")}
        if m["type"] == "job_template":
            ids = self.d.jobs_par_modele.get(m["id"], [])
            derniers = [self.d.jobs[i] for i in ids]
        else:
            ids = self.d.wjobs_par_wf.get(m["id"], [])
            derniers = [self.d.wjobs[i] for i in ids]
        if derniers:
            j = derniers[-1]
            e["status"] = j["status"]
            e["last_job_run"] = j["finished"] or j["started"]
            e["summary_fields"] = dict(e["summary_fields"])
            e["summary_fields"]["last_job"] = {"id": j["id"], "status": j["status"], "finished": j["finished"]}
        else:
            e["status"] = "never updated"
            e["last_job_run"] = None
        return e

    def _router(self, chemin, p):
        d = self.d
        m = re.fullmatch(r"([a-z_]+)/(?:(\d+)/(?:([a-z_]+)/)?)?", chemin)
        if not m:
            raise HttpError(404, message_http(404, chemin))
        coll, ident, sous = m.group(1), m.group(2), m.group(3)
        ident = int(ident) if ident else None
        if coll == "me":
            return self._page([d.utilisateurs[1]], chemin, p)
        if coll in ("config", "ping"):
            return {"version": self.version, "ha": False, "active_node": "aap-demo-1"}
        if coll == "unified_job_templates" and ident is None:
            types = (p.get("type") or "job_template,workflow_job_template").split(",")
            elems = []
            if "job_template" in types:
                elems += [self._modele_public(x) for x in d.modeles.values()]
            if "workflow_job_template" in types:
                elems += [self._modele_public(x) for x in d.workflows.values()]
            elems = self._cherche(elems, p.get("search"), ["name", "description"])
            return self._page(self._trier(elems, p.get("order_by"), "name"), chemin, p)
        if coll == "job_templates":
            if ident is None:
                elems = [self._modele_public(x) for x in d.modeles.values()]
                elems = self._filtres_api(self._filtre(elems, p, ["project", "organization", "inventory", "survey_enabled"]), p)
                return self._page(self._trier(elems, p.get("order_by"), "name"), chemin, p)
            if ident not in d.modeles:
                raise HttpError(404, message_http(404, ""))
            if sous == "jobs":
                elems = [d.jobs[i] for i in d.jobs_par_modele.get(ident, [])]
                elems = self._filtre(elems, p, ["failed", "status"])
                return self._page(self._trier(elems, p.get("order_by"), "-id"), chemin, p)
            if sous is None:
                return self._modele_public(d.modeles[ident])
            if sous == "survey_spec":
                spec = d.modeles[ident]["_enquete"]
                return {"name": "", "description": "", "spec": spec} if spec else {}
        if coll == "workflow_job_templates":
            if ident is None:
                elems = [self._modele_public(x) for x in d.workflows.values()]
                elems = self._filtres_api(self._filtre(elems, p, ["organization", "survey_enabled"]), p)
                return self._page(self._trier(elems, p.get("order_by"), "name"), chemin, p)
            if ident not in d.workflows:
                raise HttpError(404, message_http(404, ""))
            if sous == "workflow_jobs":
                elems = [d.wjobs[i] for i in d.wjobs_par_wf.get(ident, [])]
                elems = self._filtre(elems, p, ["failed", "status"])
                return self._page(self._trier(elems, p.get("order_by"), "-id"), chemin, p)
            if sous is None:
                return self._modele_public(d.workflows[ident])
            if sous == "survey_spec":
                spec = d.workflows[ident]["_enquete"]
                return {"name": "", "description": "", "spec": spec} if spec else {}
        if coll == "jobs" and ident is not None:
            if ident not in d.jobs:
                raise HttpError(404, message_http(404, ""))
            if sous is None:
                return d.jobs[ident]
            if sous == "job_events":
                return self._page(d.evenements_job(ident), chemin, p)
        if coll == "project_updates" and ident is not None:
            if ident not in d.majs:
                raise HttpError(404, message_http(404, ""))
            if sous is None:
                return d.majs[ident]
            if sous == "events":
                return self._page(d.evenements_maj(ident), chemin, p)
        if coll == "workflow_jobs" and ident is not None:
            if ident not in d.wjobs:
                raise HttpError(404, message_http(404, ""))
            if sous is None:
                return d.wjobs[ident]
            if sous == "workflow_nodes":
                return self._page(d.noeuds[ident], chemin, p)
        if coll == "users":
            if ident is None:
                elems = self._cherche(list(d.utilisateurs.values()), p.get("search"),
                                      ["username", "first_name", "last_name", "email"])
                return self._page(self._trier(elems, p.get("order_by"), "username"), chemin, p)
            if ident not in d.utilisateurs:
                raise HttpError(404, message_http(404, ""))
            if sous is None:
                return d.utilisateurs[ident]
            if sous == "roles":
                elems = [d.roles[r] for r in sorted(d.user_roles[ident])]
                return self._page(elems, chemin, p)
            if sous == "teams":
                tids = [d.roles[r]["summary_fields"]["resource_id"] for r in d.user_roles[ident]
                        if d.roles[r]["summary_fields"]["resource_type"] == "team"]
                elems = [d.equipes[t] for t in sorted(set(tids))]
                return self._page(elems, chemin, p)
            if sous == "organizations":
                return self._page([], chemin, p)
        if coll == "teams" and ident is not None:
            if ident not in d.equipes:
                raise HttpError(404, message_http(404, ""))
            if sous is None:
                return d.equipes[ident]
            if sous == "roles":
                elems = [d.roles[r] for r in sorted(d.team_roles[ident])]
                return self._page(elems, chemin, p)
        if coll == "projects":
            if ident is None:
                elems = self._filtres_api(self._filtre(list(d.projets.values()), p, ["organization"]), p)
                elems = self._cherche(elems, p.get("search"), ["name", "scm_url", "scm_branch"])
                return self._page(self._trier(elems, p.get("order_by"), "name"), chemin, p)
            if ident not in d.projets:
                raise HttpError(404, message_http(404, ""))
            if sous is None:
                return d.projets[ident]
            if sous == "project_updates":
                elems = [d.majs[i] for i in d.majs_par_projet.get(ident, [])]
                return self._page(self._trier(elems, p.get("order_by"), "-id"), chemin, p)
        if coll == "inventories" and ident is None:
            elems = self._filtre(list(d.inventaires.values()), p, ["organization"])
            return self._page(self._trier(elems, p.get("order_by"), "name"), chemin, p)
        if coll == "credentials" and ident is None:
            elems = self._filtre(list(d.identifiants.values()), p, ["organization"])
            return self._page(self._trier(elems, p.get("order_by"), "name"), chemin, p)
        if coll == "organizations" and ident is None:
            return self._page(list(d.organisations.values()), chemin, p)
        raise HttpError(404, message_http(404, "démo : %s non simulé" % chemin))

# <<< DEMO


# ======================================================================
# Logique métier : droits d'un utilisateur, références Git, événements
# ======================================================================

TYPES_RESSOURCE = {
    "job_template": "Modèle de job", "workflow_job_template": "Workflow", "inventory": "Inventaire",
    "project": "Projet", "credential": "Identifiant", "organization": "Organisation", "team": "Équipe",
    "instance_group": "Groupe d'instances", "execution_environment": "Environnement d'exécution",
    "notification_template": "Modèle de notification", "credential_type": "Type d'identifiant",
    "workflow_approval": "Approbation", "system": "Système",
}

DROITS_FR = {
    "Admin": "Admin", "Execute": "Exécution", "Read": "Lecture", "Use": "Utilisation",
    "Update": "Mise à jour", "Ad Hoc": "Ad hoc", "Member": "Membre", "Auditor": "Auditeur",
    "Approve": "Approbation", "Project Admin": "Admin des projets", "Inventory Admin": "Admin des inventaires",
    "Credential Admin": "Admin des identifiants", "Workflow Admin": "Admin des workflows",
    "Job Template Admin": "Admin des modèles", "Notification Admin": "Admin des notifications",
    "Execution Environment Admin": "Admin des environnements", "System Administrator": "Administrateur système",
    "System Auditor": "Auditeur système",
}

_IMPLIQUE = {
    "Admin": {"Admin", "Execute", "Read", "Use", "Update", "Ad Hoc", "Approve", "Member"},
    "Execute": {"Execute", "Read"}, "Use": {"Use", "Read"}, "Update": {"Update", "Read"},
    "Ad Hoc": {"Ad Hoc", "Use", "Read"}, "Member": {"Member", "Read"}, "Approve": {"Approve", "Read"},
    "Read": {"Read"},
}

_TOUS_TYPES = ("job_template", "workflow_job_template", "inventory", "project", "credential")
_ORG_IMPLIQUE = {
    "Admin": {t: "Admin" for t in _TOUS_TYPES},
    "Execute": {"job_template": "Execute", "workflow_job_template": "Execute"},
    "Read": {t: "Read" for t in _TOUS_TYPES},
    "Auditor": {t: "Read" for t in _TOUS_TYPES},
    "Job Template Admin": {"job_template": "Admin"},
    "Workflow Admin": {"workflow_job_template": "Admin"},
    "Project Admin": {"project": "Admin"},
    "Inventory Admin": {"inventory": "Admin"},
    "Credential Admin": {"credential": "Admin"},
}
_COLLECTION = {"job_template": "job_templates/", "workflow_job_template": "workflow_job_templates/",
               "inventory": "inventories/", "project": "projects/", "credential": "credentials/"}


def droit_fr(nom):
    return DROITS_FR.get(nom, nom)


def type_fr(rtype):
    return TYPES_RESSOURCE.get(rtype or "", rtype or "")


def infos_role(role):
    sf = role.get("summary_fields") or {}
    return sf.get("resource_type") or "", sf.get("resource_id"), sf.get("resource_name") or ""


def droits_utilisateur(api, utilisateur):
    """Simule ce qu'un utilisateur voit et peut lancer, à partir de ses rôles (directs, équipes, organisations)."""
    uid = utilisateur["id"]
    directs = api.tout("users/%d/roles/" % uid)
    equipes = api.tout("users/%d/teams/" % uid)
    sources = [(r, "Direct") for r in directs]
    for eq in equipes:
        for r in api.tout("teams/%d/roles/" % eq["id"]):
            sources.append((r, "Équipe « %s »" % eq.get("name", eq["id"])))
    entrees = {}

    def ajouter(rtype, rid, nom, droit, via):
        if rid is None:
            return
        e = entrees.setdefault((rtype, rid), {"type": rtype, "id": rid, "nom": nom, "droits": set(),
                                              "via": [], "direct": False})
        impliques = set(_IMPLIQUE.get(droit, {droit}))
        valides = _ROLES_PAR_TYPE.get(rtype)
        if valides:
            impliques = (impliques & set(valides)) | {droit}
        e["droits"] |= impliques
        libelle = "%s (%s)" % (via, droit_fr(droit))
        if libelle not in e["via"]:
            e["via"].append(libelle)
        if via == "Direct":
            e["direct"] = True

    cache_org = {}
    for role, via in sources:
        rtype, rid, nom = infos_role(role)
        if not rtype:
            continue
        ajouter(rtype, rid, nom, role.get("name", ""), via)
        if rtype == "organization" and role.get("name") in _ORG_IMPLIQUE:
            for ctype, droit in _ORG_IMPLIQUE[role["name"]].items():
                cle = (ctype, rid)
                if cle not in cache_org:
                    try:
                        cache_org[cle] = api.tout(_COLLECTION[ctype], {"organization": rid}, maximum=2000)
                    except HttpError:
                        cache_org[cle] = []
                for obj in cache_org[cle]:
                    ajouter(ctype, obj["id"], obj.get("name", ""), droit,
                            "%s → organisation « %s » %s" % (via, nom, droit_fr(role["name"])))
    liste = []
    for e in entrees.values():
        e["executable"] = e["type"] in ("job_template", "workflow_job_template") and "Execute" in e["droits"]
        liste.append(e)
    liste.sort(key=lambda e: (e["type"], e["nom"].lower()))
    return {"utilisateur": utilisateur, "entrees": liste, "equipes": equipes, "directs": directs,
            "superuser": bool(utilisateur.get("is_superuser")),
            "auditeur": bool(utilisateur.get("is_system_auditor"))}


def type_reference(ref, scm_type):
    """(clé, libellé) du type de référence Git d'un projet : tag, branche, commit, défaut."""
    if scm_type != "git":
        return "aucun", ("Manuel" if not scm_type else scm_type.upper())
    r = (ref or "").strip()
    if not r:
        return "defaut", "Branche par défaut"
    if r.startswith("refs/tags/"):
        return "tag", "Tag"
    if r.startswith("refs/heads/"):
        return "branche", "Branche"
    if r.startswith("refs/"):
        return "autre", "Référence"
    if re.fullmatch(r"[0-9a-f]{7,40}", r):
        return "commit", "Commit"
    if re.fullmatch(r"v?\d+(\.\d+)+([-+._][0-9A-Za-z.\-]+)?", r):
        return "tag", "Tag"
    return "branche", "Branche"


def nom_reference(ref):
    r = (ref or "").strip()
    for pre in ("refs/tags/", "refs/heads/"):
        if r.startswith(pre):
            return r[len(pre):]
    return r


def depot_court(url):
    if not url:
        return ""
    u = re.sub(r"^[a-z+]+://", "", url)
    u = re.sub(r"^[^@/]+@", "", u)
    return re.sub(r"\.git$", "", u)


EVT_ERREUR = {"runner_on_failed", "runner_on_unreachable", "runner_item_on_failed", "runner_on_async_failed",
              "runner_on_error"}
_TEXTE_ERREUR = re.compile(r"(?<![A-Za-z])ERROR!|(?<![A-Za-z])fatal:|FAILED!|Traceback \(most recent call last\)")
CHEMINS_EVENEMENTS = {
    "job": ("jobs", "job_events"),
    "project_update": ("project_updates", "events"),
    "inventory_update": ("inventory_updates", "events"),
    "ad_hoc_command": ("ad_hoc_commands", "events"),
    "system_job": ("system_jobs", "events"),
}
MAX_EVENEMENTS = 20000


def est_erreur(ev):
    if ev.get("event") in EVT_ERREUR:
        return True
    if ev.get("event") in ("verbose", "error", "debug"):
        return bool(_TEXTE_ERREUR.search(sans_ansi(ev.get("stdout") or "")))
    return False


def est_ignoree(ev):
    data = ev.get("event_data") or {}
    return bool(data.get("ignore_errors")) or "...ignoring" in (ev.get("stdout") or "")


# ======================================================================
# Qt (après la vérification de PySide6)
# ======================================================================

if __name__ == "__main__":
    _code_cli = ligne_de_commande_sans_qt()
    if _code_cli is not None:
        sys.exit(_code_cli)
    if not verifier_pyside():
        sys.exit(1)

from PySide6.QtCore import (QAbstractListModel, QModelIndex, QObject, QPointF, QRectF, QRunnable, QSize, Qt,
                            QThreadPool, QTimer, Signal, Slot)
from PySide6.QtGui import (QAction, QBrush, QColor, QFont, QFontDatabase, QFontMetrics, QIcon, QKeySequence,
                           QPainter, QPainterPath, QPalette, QPen, QPixmap, QPolygonF, QSyntaxHighlighter,
                           QTextCharFormat)
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog,
                               QFileDialog, QFormLayout, QFrame, QHBoxLayout, QLabel,
                               QLineEdit, QListView, QListWidget, QListWidgetItem, QMainWindow, QMenu, QMessageBox,
                               QPlainTextEdit, QPushButton, QSplitter, QStackedWidget, QStyle,
                               QStyledItemDelegate, QTabWidget, QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)


# ----------------------------------------------------------------------
# Thème clair Windows 11
# ----------------------------------------------------------------------

C = {
    "fond": "#f3f3f3", "surface": "#ffffff", "surface2": "#f9f9f9", "bord": "#e5e5e5", "bordfort": "#d1d1d1",
    "texte": "#1b1b1b", "texte2": "#5d5d5d", "texte3": "#8a8a8a", "accent": "#0067c0", "accentsurvol": "#1975c5",
    "accentpresse": "#3183ca", "accentclair": "#e8f1fb", "selection": "#dbe9f7", "survol": "#ececec",
    "ok": "#0f7b0f", "err": "#c42b1c", "ambre": "#9d5d00", "bleu": "#0067c0", "gris": "#6e6e6e",
    "nav": "#eeeeee", "code": "#ffffff", "gouttiere": "#f5f5f5", "errfond": "#fdf0ef", "errbord": "#f1bbb5",
    "violet": "#8a2da5", "violetfond": "#f4ecf8", "jaunefond": "#fff8e6",
}

STYLESHEET = """
QMainWindow, QDialog { background: @fond; }
QWidget { color: @texte; font-size: 13px; }
QLabel#titre { font-size: 20px; font-weight: 600; }
QLabel#sousTitre { color: @texte2; }
QLabel#section { font-size: 14px; font-weight: 600; }
QLabel#discret { color: @texte3; font-size: 12px; }
QLabel#badgeDemo { background: @ambre; color: white; border-radius: 4px; padding: 2px 8px; font-weight: 600; }
QLabel#erreur { color: @err; }
QLabel#boiteErreur { background: @errfond; border: 1px solid @errbord; border-radius: 6px; padding: 8px;
                     color: @err; }
QLabel#bandeau { background: @jaunefond; border: 1px solid #f0d8a0; border-radius: 6px; padding: 8px; }
QFrame#carte { background: @surface; border: 1px solid @bord; border-radius: 8px; }
QFrame#entete { background: @surface; border-bottom: 1px solid @bord; }
QToolButton#ongletVue { background: transparent; border: 1px solid transparent; border-radius: 6px;
              padding: 4px 2px; color: @texte2; font-size: 12px; }
QToolButton#ongletVue:hover { background: @survol; }
QToolButton#ongletVue:checked { background: @accentclair; border: 1px solid #b9d4f1; color: @accent;
              font-weight: 600; }
QPushButton { background: @surface; border: 1px solid @bordfort; border-bottom-color: #c4c4c4;
              border-radius: 4px; padding: 5px 12px; min-height: 18px; }
QPushButton:hover { background: @surface2; }
QPushButton:pressed { background: @survol; color: @texte2; }
QPushButton:disabled { color: @texte3; background: @surface2; border-color: @bord; }
QPushButton:checked { background: @errfond; border-color: @err; color: @err; font-weight: 600; }
QPushButton[accent="true"] { background: @accent; color: white; border: 1px solid #005ba1; }
QPushButton[accent="true"]:hover { background: @accentsurvol; }
QPushButton[accent="true"]:pressed { background: @accentpresse; }
QPushButton[accent="true"]:disabled { background: #a9c6e3; border-color: #a9c6e3; color: white; }
QPushButton[plat="true"] { background: transparent; border: none; color: @accent; padding: 4px 6px; }
QPushButton[plat="true"]:hover { background: @survol; }
QLineEdit, QComboBox, QPlainTextEdit { background: @surface; border: 1px solid @bordfort;
              border-bottom: 1px solid #8a8a8a; border-radius: 4px; padding: 4px 6px;
              selection-background-color: @accent; }
QLineEdit:focus, QComboBox:focus { border-bottom: 2px solid @accent; }
QTreeWidget, QListWidget, QListView { background: @surface; border: 1px solid @bord; border-radius: 6px;
              alternate-background-color: #fafafa; outline: none; }
QTreeWidget::item { padding: 3px 2px; }
QTreeWidget::item:hover, QListWidget::item:hover { background: @survol; }
QTreeWidget::item:selected, QListWidget::item:selected { background: @selection; color: @texte; }
QHeaderView::section { background: @surface; border: none; border-bottom: 1px solid @bord;
              border-right: 1px solid @bord; padding: 5px 6px; font-weight: 600; color: @texte2; }
QTabWidget::pane { border: 1px solid @bord; border-radius: 6px; background: @surface; top: -1px; }
QTabBar::tab { background: transparent; padding: 6px 14px; border: none; color: @texte2; }
QTabBar::tab:selected { color: @texte; border-bottom: 2px solid @accent; font-weight: 600; }
QTabBar::tab:hover { color: @texte; }
QStatusBar { background: @fond; color: @texte2; border-top: 1px solid @bord; }
QMenuBar { background: @fond; }
QMenu { background: @surface; border: 1px solid @bord; padding: 4px; }
QMenu::item { padding: 5px 24px 5px 12px; border-radius: 4px; }
QMenu::item:selected { background: @survol; color: @texte; }
QSplitter::handle { background: @fond; }
QToolTip { background: @surface; color: @texte; border: 1px solid @bord; padding: 4px; }
"""


def _feuille_de_style():
    return re.sub(r"@([a-z0-9]+)", lambda m: C.get(m.group(1), m.group(0)), STYLESHEET)


def apply_theme(app):
    app.setStyle("Fusion")
    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, QColor(C["fond"]))
    pal.setColor(QPalette.ColorRole.WindowText, QColor(C["texte"]))
    pal.setColor(QPalette.ColorRole.Base, QColor(C["surface"]))
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor("#fafafa"))
    pal.setColor(QPalette.ColorRole.Text, QColor(C["texte"]))
    pal.setColor(QPalette.ColorRole.Button, QColor(C["surface"]))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor(C["texte"]))
    pal.setColor(QPalette.ColorRole.Highlight, QColor(C["accent"]))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    pal.setColor(QPalette.ColorRole.ToolTipBase, QColor(C["surface"]))
    pal.setColor(QPalette.ColorRole.ToolTipText, QColor(C["texte"]))
    pal.setColor(QPalette.ColorRole.PlaceholderText, QColor(C["texte3"]))
    pal.setColor(QPalette.ColorRole.Link, QColor(C["accent"]))
    app.setPalette(pal)
    police = app.font()
    if sys.platform == "darwin":
        police.setPointSize(13)
    app.setFont(police)
    app.setStyleSheet(_feuille_de_style())


def police_mono(taille=None):
    f = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
    f.setPointSize(taille or (12 if sys.platform == "darwin" else 10))
    return f


def couleur_statut(cle):
    return QColor(C.get(cle, C["gris"]))


def item_statut(item, colonne, valeur):
    libelle, cle = statut(valeur)
    item.setText(colonne, "● " + libelle if libelle else "")
    item.setForeground(colonne, QBrush(couleur_statut(cle)))


def bouton(texte, accent=False, plat=False, infobulle="", checkable=False):
    b = QPushButton(texte)
    if accent:
        b.setProperty("accent", True)
    if plat:
        b.setProperty("plat", True)
    if infobulle:
        b.setToolTip(infobulle)
    b.setCheckable(checkable)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    return b


def etiquette(texte="", nom="", selectionnable=False, html_ok=False):
    l = QLabel(texte)
    if nom:
        l.setObjectName(nom)
    l.setTextFormat(Qt.TextFormat.RichText if html_ok else Qt.TextFormat.PlainText)
    if selectionnable:
        l.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return l


def arbre(colonnes, largeurs=None):
    t = QTreeWidget()
    t.setColumnCount(len(colonnes))
    t.setHeaderLabels(colonnes)
    t.setRootIsDecorated(False)
    t.setAlternatingRowColors(True)
    t.setUniformRowHeights(True)
    t.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    t.setSortingEnabled(True)
    t.sortByColumn(0, Qt.SortOrder.AscendingOrder)
    t.header().setStretchLastSection(True)
    t.header().setSectionsMovable(False)
    for i, w in enumerate(largeurs or []):
        if w:
            t.setColumnWidth(i, w)
    return t


class ItemTri(QTreeWidgetItem):
    """Élément d'arbre trié par une clé numérique ou textuelle (Qt.UserRole + 1)."""

    def __lt__(self, autre):
        col = self.treeWidget().sortColumn() if self.treeWidget() else 0
        a = self.data(col, Qt.ItemDataRole.UserRole + 1)
        b = autre.data(col, Qt.ItemDataRole.UserRole + 1)
        if a is not None and b is not None:
            try:
                return a < b
            except TypeError:
                pass
        return self.text(col).lower() < autre.text(col).lower()


def nouvel_item(valeurs, cles=None):
    it = ItemTri([str(v) if v is not None else "" for v in valeurs])
    for i, c in enumerate(cles or []):
        if c is not None:
            it.setData(i, Qt.ItemDataRole.UserRole + 1, c)
    return it


# ----------------------------------------------------------------------
# Icônes dessinées en QPainter (aucune image)
# ----------------------------------------------------------------------

def icone(nom, couleur=None, taille=20):
    ratio = 2
    pm = QPixmap(taille * ratio, taille * ratio)
    pm.setDevicePixelRatio(ratio)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    col = QColor(couleur or C["texte2"])
    s = float(taille)
    stylo = QPen(col, 1.6)
    stylo.setCapStyle(Qt.PenCapStyle.RoundCap)
    stylo.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(stylo)
    if nom == "app":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(C["accent"]))
        p.drawRoundedRect(QRectF(1, 1, s - 2, s - 2), s * 0.22, s * 0.22)
        p.setBrush(QColor("white"))
        tri = QPolygonF([QPointF(s * 0.5, s * 0.2), QPointF(s * 0.8, s * 0.8), QPointF(s * 0.2, s * 0.8)])
        p.drawPolygon(tri)
        p.setBrush(QColor(C["accent"]))
        p.drawEllipse(QPointF(s * 0.5, s * 0.6), s * 0.1, s * 0.1)
    elif nom == "modeles":
        for k in range(3):
            y = s * (0.25 + k * 0.25)
            p.drawLine(QPointF(s * 0.38, y), QPointF(s * 0.85, y))
        p.setBrush(col)
        tri = QPolygonF([QPointF(s * 0.12, s * 0.15), QPointF(s * 0.27, s * 0.25), QPointF(s * 0.12, s * 0.35)])
        p.drawPolygon(tri)
        p.drawEllipse(QPointF(s * 0.19, s * 0.5), s * 0.05, s * 0.05)
        p.drawEllipse(QPointF(s * 0.19, s * 0.75), s * 0.05, s * 0.05)
    elif nom == "utilisateurs":
        p.drawEllipse(QPointF(s * 0.38, s * 0.33), s * 0.14, s * 0.14)
        chemin = QPainterPath()
        chemin.moveTo(s * 0.12, s * 0.85)
        chemin.cubicTo(s * 0.14, s * 0.55, s * 0.62, s * 0.55, s * 0.64, s * 0.85)
        p.drawPath(chemin)
        p.drawEllipse(QPointF(s * 0.7, s * 0.36), s * 0.11, s * 0.11)
        chemin2 = QPainterPath()
        chemin2.moveTo(s * 0.72, s * 0.58)
        chemin2.cubicTo(s * 0.84, s * 0.6, s * 0.9, s * 0.7, s * 0.9, s * 0.82)
        p.drawPath(chemin2)
    elif nom == "projets":
        p.drawEllipse(QPointF(s * 0.3, s * 0.2), s * 0.09, s * 0.09)
        p.drawEllipse(QPointF(s * 0.3, s * 0.8), s * 0.09, s * 0.09)
        p.drawEllipse(QPointF(s * 0.72, s * 0.35), s * 0.09, s * 0.09)
        p.drawLine(QPointF(s * 0.3, s * 0.29), QPointF(s * 0.3, s * 0.71))
        chemin = QPainterPath()
        chemin.moveTo(s * 0.72, s * 0.44)
        chemin.cubicTo(s * 0.72, s * 0.62, s * 0.3, s * 0.55, s * 0.3, s * 0.7)
        p.drawPath(chemin)
    elif nom == "actualiser":
        r = QRectF(s * 0.2, s * 0.2, s * 0.6, s * 0.6)
        p.drawArc(r, 40 * 16, 290 * 16)
        p.setBrush(col)
        tri = QPolygonF([QPointF(s * 0.83, s * 0.12), QPointF(s * 0.85, s * 0.42), QPointF(s * 0.57, s * 0.33)])
        p.drawPolygon(tri)
    elif nom == "oeil":
        chemin = QPainterPath()
        chemin.moveTo(s * 0.08, s * 0.5)
        chemin.quadTo(s * 0.5, s * 0.05, s * 0.92, s * 0.5)
        chemin.quadTo(s * 0.5, s * 0.95, s * 0.08, s * 0.5)
        p.drawPath(chemin)
        p.setBrush(col)
        p.drawEllipse(QPointF(s * 0.5, s * 0.5), s * 0.11, s * 0.11)
    elif nom == "copier":
        p.drawRoundedRect(QRectF(s * 0.32, s * 0.12, s * 0.5, s * 0.56), 2, 2)
        p.drawRoundedRect(QRectF(s * 0.16, s * 0.32, s * 0.5, s * 0.56), 2, 2)
    elif nom == "erreur":
        tri = QPolygonF([QPointF(s * 0.5, s * 0.1), QPointF(s * 0.92, s * 0.86), QPointF(s * 0.08, s * 0.86)])
        p.drawPolygon(tri)
        p.drawLine(QPointF(s * 0.5, s * 0.38), QPointF(s * 0.5, s * 0.6))
        p.setBrush(col)
        p.drawEllipse(QPointF(s * 0.5, s * 0.73), s * 0.035, s * 0.035)
    elif nom == "retour":
        p.drawLine(QPointF(s * 0.2, s * 0.5), QPointF(s * 0.82, s * 0.5))
        p.drawLine(QPointF(s * 0.2, s * 0.5), QPointF(s * 0.45, s * 0.25))
        p.drawLine(QPointF(s * 0.2, s * 0.5), QPointF(s * 0.45, s * 0.75))
    elif nom == "deconnexion":
        p.drawLine(QPointF(s * 0.5, s * 0.12), QPointF(s * 0.5, s * 0.48))
        p.drawArc(QRectF(s * 0.18, s * 0.2, s * 0.64, s * 0.64), 120 * 16, 300 * 16)
    elif nom == "workflow":
        for (x, y) in ((0.2, 0.25), (0.2, 0.75), (0.8, 0.5)):
            p.drawRoundedRect(QRectF(s * (x - 0.13), s * (y - 0.1), s * 0.26, s * 0.2), 2, 2)
        p.drawLine(QPointF(s * 0.33, s * 0.25), QPointF(s * 0.67, s * 0.5))
        p.drawLine(QPointF(s * 0.33, s * 0.75), QPointF(s * 0.67, s * 0.5))
    elif nom == "job":
        p.drawRoundedRect(QRectF(s * 0.14, s * 0.18, s * 0.72, s * 0.64), 3, 3)
        p.setBrush(col)
        tri = QPolygonF([QPointF(s * 0.42, s * 0.36), QPointF(s * 0.64, s * 0.5), QPointF(s * 0.42, s * 0.64)])
        p.drawPolygon(tri)
    p.end()
    return QIcon(pm)


# ----------------------------------------------------------------------
# Tâches de fond (le réseau ne bloque jamais l'interface)
# ----------------------------------------------------------------------

class _Relais(QObject):
    fini = Signal(object, object)

    def __init__(self, ok, erreur):
        QObject.__init__(self)
        self._ok = ok
        self._erreur = erreur
        self.fini.connect(self._terminer)

    @Slot(object, object)
    def _terminer(self, resultat, err):
        _RELAIS_ACTIFS.discard(self)
        try:
            if err is None:
                self._ok(resultat)
            elif self._erreur is not None:
                self._erreur(err)
        except RuntimeError as e:
            if "deleted" not in str(e):
                raise
        self.deleteLater()


class _Tache(QRunnable):
    def __init__(self, fonction, relais):
        QRunnable.__init__(self)
        self.fonction = fonction
        self.relais = relais
        self.setAutoDelete(True)

    def run(self):
        try:
            res, err = self.fonction(), None
        except Exception as e:
            if not isinstance(e, HttpError):
                traceback.print_exc()
            res, err = None, e
        self.relais.fini.emit(res, err)


_RELAIS_ACTIFS = set()


def lancer(fonction, ok, erreur=None):
    """Exécute fonction() dans un fil de fond ; ok(résultat) ou erreur(exception) dans le fil principal."""
    relais = _Relais(ok, erreur)
    _RELAIS_ACTIFS.add(relais)
    QThreadPool.globalInstance().start(_Tache(fonction, relais))


class Session(QObject):
    """Connexion courante, partagée par les vues. Le jeton ne quitte jamais la mémoire."""
    jetonRefuse = Signal(str)

    def __init__(self, api, moi, config):
        QObject.__init__(self)
        self.api = api
        self.moi = moi
        self.config = config

    def erreur(self, err, parent=None, cible=None):
        msg = message_erreur(err)
        if isinstance(err, HttpError) and err.status == 401 and not self.api.demo:
            self.jetonRefuse.emit(msg)
            if cible is not None:
                cible.setText(msg)
            return
        if cible is not None:
            cible.setText(msg)
        else:
            QMessageBox.warning(parent, APP_NAME, msg)


# ----------------------------------------------------------------------
# Coloration du JSON
# ----------------------------------------------------------------------

class SurligneurJson(QSyntaxHighlighter):
    def __init__(self, document):
        QSyntaxHighlighter.__init__(self, document)

        def fmt(couleur, gras=False):
            f = QTextCharFormat()
            f.setForeground(QColor(couleur))
            if gras:
                f.setFontWeight(QFont.Weight.DemiBold)
            return f
        self.regles = [
            (re.compile(r"-?\b\d+(\.\d+)?([eE][+-]?\d+)?\b"), fmt("#9d5d00")),
            (re.compile(r"\b(true|false|null)\b"), fmt("#8a2da5")),
            (re.compile(r'"(?:[^"\\]|\\.)*"'), fmt("#107c10")),
            (re.compile(r'"(?:[^"\\]|\\.)*"(?=\s*:)'), fmt("#0050a0", True)),
        ]

    def highlightBlock(self, texte):
        for regex, f in self.regles:
            for m in regex.finditer(texte):
                self.setFormat(m.start(), m.end() - m.start(), f)


def json_joli(valeur):
    return json.dumps(valeur, indent=2, ensure_ascii=False, sort_keys=False)


def zone_json(texte, json_ok=True, retour=False):
    z = QPlainTextEdit()
    z.setReadOnly(True)
    z.setFont(police_mono())
    z.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth if retour else QPlainTextEdit.LineWrapMode.NoWrap)
    z.setPlainText(texte)
    if json_ok:
        z._surligneur = SurligneurJson(z.document())
    return z


# ----------------------------------------------------------------------
# Paramètres de lancement (extra vars, limite, tags…) d'un traitement
# ----------------------------------------------------------------------

_OPTIONS_LANCEMENT = ("limit", "job_type", "job_tags", "skip_tags", "verbosity", "diff_mode", "forks",
                      "scm_branch", "timeout")


def lire_extra_vars(valeur):
    """(objet ou None, texte) des extra_vars d'AAP, qui peuvent être du JSON, du YAML ou déjà un dict."""
    if isinstance(valeur, dict):
        return valeur, json_joli(valeur)
    texte = (valeur or "").strip()
    if not texte or texte in ("{}", "---", "--- {}"):
        return {}, ""
    try:
        objet = json.loads(texte)
        return objet, json_joli(objet)
    except ValueError:
        return None, texte


def _compter_masques(valeur):
    if isinstance(valeur, dict):
        return sum(_compter_masques(v) for v in valeur.values())
    if isinstance(valeur, list):
        return sum(_compter_masques(v) for v in valeur)
    return 1 if valeur == "$encrypted$" else 0


def parametres_lancement(job):
    """(extra_vars objet, extra_vars texte, options non vides) d'un job ou d'un workflow."""
    objet, texte = lire_extra_vars(job.get("extra_vars"))
    options = {}
    for cle in _OPTIONS_LANCEMENT:
        v = job.get(cle)
        if v in (None, "") or (cle != "forks" and v in (0, False)):
            continue
        if (cle == "job_type" and v == "run") or (cle == "forks" and v in (0, 5)):
            continue
        options[cle] = v
    return objet, texte, options


def _aplatir(valeur, chemin=""):
    """[(chemin, texte)] des feuilles d'un objet JSON : {"a": {"b": 1}} -> [("a.b", "1")]."""
    if isinstance(valeur, dict):
        res = []
        for k, v in valeur.items():
            res += _aplatir(v, "%s.%s" % (chemin, k) if chemin else str(k))
        return res or [(chemin, "{}")]
    if isinstance(valeur, list):
        res = []
        for i, v in enumerate(valeur):
            res += _aplatir(v, "%s[%d]" % (chemin, i))
        return res or [(chemin, "[]")]
    return [(chemin, valeur if isinstance(valeur, str) else json.dumps(valeur, ensure_ascii=False))]


def correspondances_variables(extra_vars, filtre, enquete=None):
    """Lignes « variable: valeur » des extra vars et du questionnaire qui contiennent `filtre` (en minuscules)."""
    trouves = []
    if not filtre:
        return trouves
    objet, texte = lire_extra_vars(extra_vars)
    if objet is None:
        trouves += [l.strip() for l in texte.splitlines() if filtre in l.lower() and l.strip() != "---"]
    elif objet:
        for chemin, val in _aplatir(objet):
            if filtre in chemin.lower() or filtre in val.lower():
                trouves.append("%s: %s" % (chemin, val))
    for question in enquete or []:
        secret = question.get("type") == "password"
        choix = question.get("choices") or ""
        if isinstance(choix, list):
            choix = " ".join(str(c) for c in choix)
        defaut = "" if secret else str(question.get("default") or "")
        texte_q = " ".join([str(question.get("variable") or ""), str(question.get("question_name") or ""),
                            defaut, str(choix)]).lower()
        if filtre in texte_q:
            trouves.append("questionnaire › %s = %s" % (question.get("variable", ""),
                                                         "(secret)" if secret else (defaut or "(vide)")))
    return trouves


_COLLECTIONS_MODELES = (("job_template", "job_templates/"), ("workflow_job_template", "workflow_job_templates/"))
MAX_RESULTATS_VARS = 200


def questionnaires_des_modeles(api):
    """{(type, id): (modèle, questions)} des seuls modèles qui ont un questionnaire actif."""
    res = {}
    for genre, coll in _COLLECTIONS_MODELES:
        for m in api.tout(coll, {"survey_enabled": "true", "order_by": "name"}, maximum=2000):
            try:
                spec = (api.get("%s%d/survey_spec/" % (coll, m["id"])) or {}).get("spec") or []
            except HttpError as e:
                if e.status == 401:
                    raise
                spec = []
            if spec:
                res[(genre, m["id"])] = (m, spec)
    return res


def chercher_dans_variables(api, texte, genre, cache):
    """Modèles dont le nom, les extra vars ou le questionnaire contiennent `texte`.

    Le filtre sur les extra vars est fait par AAP (extra_vars__icontains) : seuls les modèles
    trouvés sont transférés. Les questionnaires (non filtrables par l'API) ne sont lus que pour
    les modèles qui en ont un, une fois par session (cache, vidé par F5).
    Renvoie (liste de (modèle, correspondances), tronqué, remarque).
    """
    filtre = texte.lower()
    trouves = {}
    tronque = False
    remarque = ""
    collections = [(g, c) for g, c in _COLLECTIONS_MODELES if not genre or g == genre]
    # 1. par le nom (recherche d'AAP)
    p = {"search": texte, "order_by": "name", "page_size": MAX_RESULTATS_VARS,
         "type": genre or "job_template,workflow_job_template"}
    res = api.get("unified_job_templates/", p)
    tronque |= int(res.get("count") or 0) > MAX_RESULTATS_VARS
    for m in res.get("results", []):
        trouves[(m.get("type"), m["id"])] = (m, [])
    # 2. dans les extra vars, filtré par le serveur
    for g, coll in collections:
        try:
            res = api.get(coll, {"extra_vars__icontains": texte, "order_by": "name",
                                 "page_size": MAX_RESULTATS_VARS})
            elements = res.get("results", [])
            tronque |= int(res.get("count") or 0) > MAX_RESULTATS_VARS
        except HttpError as e:
            if e.status != 400:
                raise
            # Filtre refusé par ce serveur : lecture complète de cette collection, filtrée ici.
            remarque = "filtre extra_vars refusé par AAP : modèles lus en entier"
            elements = [m for m in api.tout(coll, {"order_by": "name"}, maximum=5000)
                        if filtre in str(m.get("extra_vars") or "").lower()]
        for m in elements:
            lignes = correspondances_variables(m.get("extra_vars"), filtre) or ["(dans les extra vars)"]
            cle = (g, m["id"])
            trouves[cle] = (trouves[cle][0] if cle in trouves else m, lignes)
    # 3. dans les questionnaires
    if cache.get("questionnaires") is None:
        cache["questionnaires"] = questionnaires_des_modeles(api)
    for (g, ident), (m, spec) in cache["questionnaires"].items():
        if genre and g != genre:
            continue
        lignes = correspondances_variables("", filtre, spec)
        if lignes:
            ancien = trouves.get((g, ident))
            trouves[(g, ident)] = (ancien[0] if ancien else m, (ancien[1] if ancien else []) + lignes)
    liste = sorted(trouves.values(), key=lambda t: (t[0].get("name") or "").lower())
    return liste, tronque, remarque


class BarrePagination(QWidget):
    """« ‹ Précédent  Page 2 / 7 · 160 modèles  Suivant › »  +  taille de page (enregistrée)."""
    pageDemandee = Signal(int)

    def __init__(self, config, cle_taille, singulier, pluriel, parent=None):
        QWidget.__init__(self, parent)
        self.config = config
        self.cle_taille = cle_taille
        self.singulier, self.pluriel = singulier, pluriel
        self.page = 1
        self.total = 0
        self.taille = int(config.get(cle_taille) or 25)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.btn_premier = bouton("«", infobulle="Première page")
        self.btn_prec = bouton("‹ Précédent")
        self.lbl = etiquette("", "sousTitre")
        self.btn_suiv = bouton("Suivant ›")
        self.btn_dernier = bouton("»", infobulle="Dernière page")
        self.btn_premier.clicked.connect(lambda: self.pageDemandee.emit(1))
        self.btn_prec.clicked.connect(lambda: self.pageDemandee.emit(self.page - 1))
        self.btn_suiv.clicked.connect(lambda: self.pageDemandee.emit(self.page + 1))
        self.btn_dernier.clicked.connect(lambda: self.pageDemandee.emit(self.nb_pages()))
        for w in (self.btn_premier, self.btn_prec, self.lbl, self.btn_suiv, self.btn_dernier):
            lay.addWidget(w)
        lay.addStretch(1)
        lay.addWidget(etiquette("Par page :", "sousTitre"))
        self.combo = QComboBox()
        for n in (10, 25, 50, 100, 200):
            self.combo.addItem(str(n), n)
        i = self.combo.findData(self.taille)
        self.combo.setCurrentIndex(i if i >= 0 else 1)
        self.taille = int(self.combo.currentData())
        self.combo.currentIndexChanged.connect(self._taille_changee)
        lay.addWidget(self.combo)
        self.maj(1, 0)

    def nb_pages(self):
        return max(1, (self.total + self.taille - 1) // self.taille)

    def _taille_changee(self, _i):
        self.taille = int(self.combo.currentData())
        self.config.set(self.cle_taille, self.taille)
        self.config.enregistrer()
        self.pageDemandee.emit(1)

    def maj(self, page, total):
        self.page, self.total = page, total
        n = self.nb_pages()
        self.lbl.setText("  Page %d / %d  ·  %d %s  " % (page, n, total, self.pluriel if total > 1 else self.singulier))
        self.btn_premier.setEnabled(page > 1)
        self.btn_prec.setEnabled(page > 1)
        self.btn_suiv.setEnabled(page < n)
        self.btn_dernier.setEnabled(page < n)

    def masquer_navigation(self, texte):
        """Mode « résultats de recherche » non paginés."""
        self.lbl.setText("  %s  " % texte)
        for b in (self.btn_premier, self.btn_prec, self.btn_suiv, self.btn_dernier):
            b.setEnabled(False)


class PanneauParametres(QWidget):
    """Bandeau repliable : ce qui a été passé au lancement (extra vars et options)."""

    def __init__(self, parent=None):
        QWidget.__init__(self, parent)
        self._ouvert = False
        self._texte = ""
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 0)
        lay.setSpacing(4)
        ligne = QHBoxLayout()
        self.btn = bouton("Paramètres de lancement ▸", plat=True,
                          infobulle="Extra vars et options passées au lancement (limite, tags, mode check…)")
        self.btn.clicked.connect(self.basculer)
        ligne.addWidget(self.btn)
        self.resume = etiquette("", "discret")
        ligne.addWidget(self.resume, 1)
        self.copier = bouton("Copier", plat=True, infobulle="Copier les paramètres")
        self.copier.clicked.connect(lambda: QApplication.clipboard().setText(self._texte))
        ligne.addWidget(self.copier)
        lay.addLayout(ligne)
        self.zone = zone_json("")
        self.zone.hide()
        lay.addWidget(self.zone)
        self.vider()

    def vider(self):
        self._texte = ""
        self.btn.setEnabled(False)
        self.btn.setText("Paramètres de lancement")
        self.resume.setText("")
        self.copier.hide()
        self.zone.hide()

    def afficher(self, job):
        objet, texte_vars, options = parametres_lancement(job)
        if not texte_vars and not options:
            self.vider()
            self.btn.setText("Aucun paramètre de lancement")
            return
        if objet is None:
            self._texte = "# extra_vars (YAML)\n%s" % texte_vars
            if options:
                self._texte += "\n\n# options\n%s" % json_joli(options)
        else:
            doc = {}
            if objet:
                doc["extra_vars"] = objet
            doc.update(options)
            self._texte = json_joli(doc)
        morceaux = []
        if isinstance(objet, dict) and objet:
            morceaux.append("%d variable%s" % (len(objet), "s" if len(objet) > 1 else ""))
        elif objet is None:
            morceaux.append("variables en YAML")
        if options.get("job_type") == "check":
            morceaux.append("mode check (simulation)")
        if options.get("limit"):
            morceaux.append("limite : %s" % options["limit"])
        if options.get("job_tags"):
            morceaux.append("tags : %s" % options["job_tags"])
        if options.get("skip_tags"):
            morceaux.append("tags ignorés : %s" % options["skip_tags"])
        masques = _compter_masques(objet) if objet else texte_vars.count("$encrypted$")
        if masques:
            morceaux.append("%d valeur%s masquée%s par AAP ($encrypted$)" % (masques, "s" if masques > 1 else "",
                                                                               "s" if masques > 1 else ""))
        self.resume.setText(" · ".join(morceaux))
        self.zone.setPlainText(self._texte)
        n = min(self._texte.count("\n") + 1, 8)
        self.zone.setFixedHeight(QFontMetrics(self.zone.font()).lineSpacing() * n + 14)
        self.btn.setEnabled(True)
        self.copier.show()
        self._appliquer()

    def basculer(self):
        self._ouvert = not self._ouvert
        self._appliquer()

    def _appliquer(self):
        visible = self._ouvert and bool(self._texte)
        self.zone.setVisible(visible)
        if self._texte:
            self.btn.setText("Paramètres de lancement %s" % ("▾" if visible else "▸"))


# ----------------------------------------------------------------------
# Détail d'un événement (comme la fenêtre « Détails de l'hôte » d'AAP)
# ----------------------------------------------------------------------

class DialogueEvenement(QDialog):
    def __init__(self, ev, parent=None):
        QDialog.__init__(self, parent)
        self.ev = ev
        data = ev.get("event_data") or {}
        res = data.get("res")
        hote = ev.get("host_name") or data.get("host") or ""
        self.setWindowTitle("Détails de l'événement" + (" - " + hote if hote else ""))
        self.resize(860, 640)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 12)
        libelle, cle = self._etat()
        haut = QHBoxLayout()
        titre = etiquette(hote or ev.get("event_display") or ev.get("event", ""), "titre")
        haut.addWidget(titre)
        pastille = etiquette(libelle)
        pastille.setStyleSheet("background:%s;color:white;border-radius:4px;padding:2px 10px;font-weight:600;"
                               % couleur_statut(cle).name())
        haut.addWidget(pastille)
        haut.addStretch(1)
        lay.addLayout(haut)
        onglets = QTabWidget()
        lay.addWidget(onglets, 1)

        details = QWidget()
        form = QFormLayout(details)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        form.setContentsMargins(16, 16, 16, 16)
        form.setVerticalSpacing(8)
        lignes = [
            ("Hôte", hote), ("Play", ev.get("play") or data.get("play", "")),
            ("Tâche", ev.get("task") or data.get("task", "")),
            ("Module", data.get("resolved_action") or data.get("task_action", "")),
            ("Fichier de la tâche", data.get("task_path", "")),
            ("Type d'événement", ev.get("event", "")), ("Début", fmt_date(data.get("start"))),
            ("Fin", fmt_date(data.get("end"))),
            ("Durée", "%.2f s" % data["duration"] if isinstance(data.get("duration"), (int, float)) else ""),
            ("Ligne", "%s à %s" % (ev.get("start_line", ""), ev.get("end_line", ""))),
            ("Créé", fmt_date(ev.get("created"))), ("Compteur", str(ev.get("counter", ""))),
        ]
        if isinstance(res, dict) and res.get("msg"):
            lignes.insert(4, ("Message", str(res.get("msg"))))
        if est_ignoree(ev) and ev.get("event") in EVT_ERREUR:
            lignes.insert(0, ("Remarque", "échec ignoré (ignore_errors)"))
        for k, v in lignes:
            if v:
                val = etiquette(str(v), selectionnable=True)
                val.setWordWrap(True)
                form.addRow(etiquette(k, "sousTitre"), val)
        onglets.addTab(details, "Détails")

        corps_json = res if res is not None else data
        onglets.addTab(zone_json(json_joli(corps_json)), "JSON")
        sortie = erreur = ""
        if isinstance(res, dict):
            sortie = res.get("stdout") or ("\n".join(res.get("stdout_lines") or []))
            erreur = res.get("stderr") or ("\n".join(res.get("stderr_lines") or []))
            if not erreur and ev.get("event") in EVT_ERREUR:
                erreur = str(res.get("msg") or "")
        if sortie:
            onglets.addTab(zone_json(sortie, False, True), "Sortie standard")
        if erreur:
            onglets.addTab(zone_json(erreur, False, True), "Erreur standard")
        if ev.get("stdout"):
            onglets.addTab(zone_json(sans_ansi(ev["stdout"].replace("\r\n", "\n")), False, True), "Ligne de sortie")
        onglets.addTab(zone_json(json_joli(ev)), "Événement complet")
        if erreur and ev.get("event") in EVT_ERREUR:
            onglets.setCurrentIndex(1)

        bas = QHBoxLayout()
        copier = bouton("Copier le JSON")
        copier.clicked.connect(lambda: QApplication.clipboard().setText(json_joli(corps_json)))
        bas.addWidget(copier)
        bas.addStretch(1)
        fermer = bouton("Fermer", accent=True)
        fermer.clicked.connect(self.accept)
        bas.addWidget(fermer)
        lay.addLayout(bas)

    def _etat(self):
        ev = self.ev
        e = ev.get("event", "")
        if e in EVT_ERREUR:
            if est_ignoree(ev):
                return "Échec ignoré", "ambre"
            return ("Injoignable", "err") if e == "runner_on_unreachable" else ("Échec", "err")
        if e == "runner_on_skipped":
            return "Ignoré", "gris"
        if ev.get("changed"):
            return "Modifié", "ambre"
        if e == "runner_on_ok":
            return "OK", "ok"
        if est_erreur(ev):
            return "Erreur", "err"
        return ev.get("event_display") or e or "Événement", "bleu"


# ----------------------------------------------------------------------
# Sortie d'un traitement (lignes colorées, repliables, cliquables)
# ----------------------------------------------------------------------

ROLE_LIGNE = Qt.ItemDataRole.UserRole + 10


class LigneSortie:
    __slots__ = ("segs", "texte", "bas", "ev", "genre", "play", "tache", "no", "coupe_l", "coupes")

    def __init__(self, segs, ev, genre, play, tache, no):
        self.coupe_l = -1
        self.coupes = None
        self.segs = segs
        self.texte = "".join(s[0] for s in segs)
        self.bas = self.texte.lower()
        self.ev = ev
        self.genre = genre
        self.play = play
        self.tache = tache
        self.no = no


def construire_lignes(evenements):
    lignes = []
    play = tache = -1
    for ie, ev in enumerate(evenements):
        sortie = ev.get("stdout") or ""
        if not sortie:
            continue
        typ = ev.get("event", "")
        morceaux = sortie.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        for morceau in morceaux:
            segs = ansi_segments(morceau)
            texte = "".join(s[0] for s in segs).strip()
            idx = len(lignes)
            genre = "ligne"
            if texte and typ == "playbook_on_play_start":
                genre, play, tache = "play", idx, -1
            elif texte and typ in ("playbook_on_task_start", "playbook_on_handler_task_start"):
                genre, tache = "tache", idx
            elif typ == "playbook_on_stats":
                genre, play, tache = "recap", -1, -1
            lignes.append(LigneSortie(segs, ie, genre, play, tache, idx + 1))
    return lignes


class ModeleSortie(QAbstractListModel):
    def __init__(self, vue):
        QAbstractListModel.__init__(self)
        self.vue = vue

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.vue.visibles)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or index.row() >= len(self.vue.visibles):
            return None
        i = self.vue.visibles[index.row()]
        if role == ROLE_LIGNE:
            return i
        if role == Qt.ItemDataRole.DisplayRole:
            return self.vue.lignes[i].texte
        return None

    def rafraichir(self):
        self.beginResetModel()
        self.endResetModel()


class DelegueSortie(QStyledItemDelegate):
    def __init__(self, vue):
        QStyledItemDelegate.__init__(self)
        self.vue = vue
        self.police = police_mono()
        self.gras = QFont(self.police)
        self.gras.setBold(True)
        self.fm = QFontMetrics(self.police)
        self.hauteur = self.fm.height() + 4
        self.gouttiere = self.fm.horizontalAdvance("000000") + 26
        self.largeur = 600
        self.car = max(1, self.fm.horizontalAdvance("M"))

    def largeur_texte(self):
        return max(self.car * 20, self.vue.liste.viewport().width() - self.gouttiere - 20)

    def _coupes(self, L):
        """Positions (en caractères) où la ligne passe à la rangée suivante, mesurées en pixels."""
        largeur = self.largeur_texte()
        if L.coupe_l == largeur and L.coupes is not None:
            return L.coupes
        coupes = []
        texte = L.texte
        fm = QFontMetrics(self.gras) if L.genre in ("play", "tache") else self.fm
        debut = 0
        while debut < len(texte) and fm.horizontalAdvance(texte[debut:]) > largeur:
            n = max(1, min(len(texte) - debut, largeur // self.car))
            while n > 1 and fm.horizontalAdvance(texte[debut:debut + n]) > largeur:
                n -= max(1, n // 20)
            while debut + n < len(texte) and fm.horizontalAdvance(texte[debut:debut + n + 1]) <= largeur:
                n += 1
            espace = texte.rfind(" ", debut + max(1, n - 25), debut + n)
            if espace > debut:
                n = espace + 1 - debut
            debut += n
            coupes.append(debut)
        L.coupe_l, L.coupes = largeur, coupes
        return coupes

    def rangees(self, L):
        """Découpe la ligne en rangées de segments (texte, couleur, gras)."""
        if not self.vue.retour:
            return [L.segs]
        coupes = self._coupes(L)
        if not coupes:
            return [L.segs]
        res = [[]]
        pos = 0
        k = 0
        for texte, couleur, gras in L.segs:
            while texte:
                limite = coupes[k] if k < len(coupes) else 10 ** 9
                morceau = texte[:limite - pos]
                if morceau:
                    res[-1].append((morceau, couleur, gras))
                    texte = texte[len(morceau):]
                    pos += len(morceau)
                if pos >= limite:
                    res.append([])
                    k += 1
        return [r for r in res if r] or [[]]

    def sizeHint(self, option, index):
        if not self.vue.retour:
            return QSize(self.largeur, self.hauteur)
        i = index.data(ROLE_LIGNE)
        n = 1
        if i is not None:
            n = len(self._coupes(self.vue.lignes[i])) + 1
        return QSize(self.vue.liste.viewport().width(), n * self.hauteur)

    def paint(self, p, option, index):
        i = index.data(ROLE_LIGNE)
        if i is None:
            return
        L = self.vue.lignes[i]
        r = option.rect
        p.save()
        selection = bool(option.state & QStyle.StateFlag.State_Selected)
        survol = bool(option.state & QStyle.StateFlag.State_MouseOver)
        if selection:
            p.fillRect(r, QColor(C["selection"]))
        elif self.vue.erreurs_ev[L.ev] and L.genre == "ligne":
            p.fillRect(r, QColor("#fff4e5" if self.vue.ignorees_ev[L.ev] else C["errfond"]))
        elif survol:
            p.fillRect(r, QColor("#f2f6fb"))
        gout = r.adjusted(0, 0, 0, 0)
        gout.setWidth(self.gouttiere)
        p.fillRect(gout, QColor(C["gouttiere"]))
        p.setPen(QColor(C["bord"]))
        p.drawLine(r.left() + self.gouttiere, r.top(), r.left() + self.gouttiere, r.bottom())
        if L.genre in ("play", "tache"):
            replie = i in self.vue.replies
            cx, cy = r.left() + 10, r.top() + self.hauteur / 2.0 + 0.5
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(C["texte2"]))
            if replie:
                tri = QPolygonF([QPointF(cx - 2, cy - 4), QPointF(cx + 3, cy), QPointF(cx - 2, cy + 4)])
            else:
                tri = QPolygonF([QPointF(cx - 4, cy - 2), QPointF(cx + 4, cy - 2), QPointF(cx, cy + 3)])
            p.drawPolygon(tri)
        p.setFont(self.police)
        p.setPen(QColor(C["texte3"]))
        zone_no = r.adjusted(16, 0, 0, 0)
        zone_no.setWidth(self.gouttiere - 22)
        zone_no.setHeight(self.hauteur)
        p.drawText(zone_no, int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter), str(L.no))
        entete = L.genre in ("play", "tache")
        for k, rangee in enumerate(self.rangees(L)):
            x = r.left() + self.gouttiere + 8
            base = r.top() + k * self.hauteur + (self.hauteur - self.fm.height()) // 2 + self.fm.ascent()
            if base - self.fm.ascent() > r.bottom():
                break
            for texte, couleur, gras in rangee:
                p.setFont(self.gras if gras or entete else self.police)
                p.setPen(QColor(couleur) if couleur else QColor(C["texte"]))
                p.drawText(x, base, texte)
                x += QFontMetrics(p.font()).horizontalAdvance(texte)
                if x > r.right():
                    break
        p.restore()


class VueSortie(QWidget):
    """Sortie d'un job : en-tête, lignes cliquables, filtre « Erreurs seulement », recherche."""
    retourDemande = Signal()

    def __init__(self, session, parent=None):
        QWidget.__init__(self, parent)
        self.session = session
        self._gen = 0
        self.type_job = None
        self.id_job = None
        self.job = {}
        self.evenements = []
        self.lignes = []
        self.visibles = []
        self.replies = set()
        self.erreurs_ev = []
        self.ignorees_ev = []
        self.recherche = ""
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        self.carte = QFrame()
        self.carte.setObjectName("carte")
        cl = QVBoxLayout(self.carte)
        cl.setContentsMargins(14, 10, 14, 10)
        cl.setSpacing(6)
        haut = QHBoxLayout()
        self.btn_retour = bouton("Retour au workflow", plat=True)
        self.btn_retour.setIcon(icone("retour", C["accent"], 16))
        self.btn_retour.clicked.connect(self.retourDemande.emit)
        self.btn_retour.hide()
        haut.addWidget(self.btn_retour)
        self.titre = etiquette("", "section")
        haut.addWidget(self.titre)
        self.pastille = etiquette("")
        haut.addWidget(self.pastille)
        haut.addStretch(1)
        self.resume = etiquette("", "sousTitre")
        haut.addWidget(self.resume)
        cl.addLayout(haut)
        self.infos = etiquette("", html_ok=True)
        self.infos.setWordWrap(True)
        self.infos.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        cl.addWidget(self.infos)
        self.parametres = PanneauParametres()
        cl.addWidget(self.parametres)
        self.boite_erreur = etiquette("", "boiteErreur", selectionnable=True)
        self.boite_erreur.setWordWrap(True)
        self.boite_erreur.hide()
        cl.addWidget(self.boite_erreur)
        self.separateur = QSplitter(Qt.Orientation.Vertical)
        self.separateur.setChildrenCollapsible(False)
        self.separateur.addWidget(self.carte)
        bas = QWidget()
        lay_bas = QVBoxLayout(bas)
        lay_bas.setContentsMargins(0, 6, 0, 0)
        lay_bas.setSpacing(6)
        self.separateur.addWidget(bas)
        self.separateur.setStretchFactor(0, 0)
        self.separateur.setStretchFactor(1, 1)
        lay.addWidget(self.separateur, 1)
        lay = lay_bas

        barre = QHBoxLayout()
        self.btn_erreurs = bouton("Erreurs seulement", checkable=True,
                                  infobulle="N'afficher que les tâches en échec, les hôtes injoignables "
                                            "et les erreurs (Ctrl+E)")
        self.btn_erreurs.setIcon(icone("erreur", C["err"], 16))
        self.btn_erreurs.toggled.connect(self._filtrer)
        barre.addWidget(self.btn_erreurs)
        self.champ = QLineEdit()
        self.champ.setPlaceholderText("Rechercher dans la sortie…")
        self.champ.setClearButtonEnabled(True)
        self.champ.textChanged.connect(self._recherche_changee)
        barre.addWidget(self.champ, 1)
        self.compte = etiquette("", "discret")
        barre.addWidget(self.compte)
        for texte, fn in (("Tout replier", self._replier), ("Tout déplier", self._deplier),
                          ("Copier", self._copier)):
            b = bouton(texte)
            b.clicked.connect(fn)
            barre.addWidget(b)
        self.retour = True
        self.chk_retour = QCheckBox("Retour à la ligne")
        self.chk_retour.setChecked(True)
        self.chk_retour.setToolTip("Couper les lignes trop longues au lieu de faire défiler horizontalement")
        self.chk_retour.toggled.connect(self._retour_change)
        barre.addWidget(self.chk_retour)
        self.btn_actualiser = bouton("")
        self.btn_actualiser.setIcon(icone("actualiser", C["texte2"], 16))
        self.btn_actualiser.setToolTip("Recharger la sortie")
        self.btn_actualiser.clicked.connect(self.recharger)
        barre.addWidget(self.btn_actualiser)
        lay.addLayout(barre)

        self.modele = ModeleSortie(self)
        self.delegue = DelegueSortie(self)
        self.liste = QListView()
        self.liste.setModel(self.modele)
        self.liste.setItemDelegate(self.delegue)
        self.liste.setMouseTracking(True)
        self.liste.setResizeMode(QListView.ResizeMode.Adjust)
        self.liste.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.liste.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.liste.verticalScrollBar().setSingleStep(self.delegue.hauteur * 3)
        self.liste.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.liste.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.liste.customContextMenuRequested.connect(self._menu)
        self.liste.clicked.connect(self._clic)
        self.liste.setStyleSheet("QListView { background: %s; }" % C["code"])
        lay.addWidget(self.liste, 1)
        self.etat = etiquette("", "discret")
        lay.addWidget(self.etat)
        self._appliquer_retour()

    def _appliquer_retour(self):
        self.liste.setUniformItemSizes(not self.retour)
        self.liste.setWordWrap(self.retour)
        self.liste.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff if self.retour
                                                else Qt.ScrollBarPolicy.ScrollBarAsNeeded)

    def _retour_change(self, actif):
        self.retour = actif
        self._appliquer_retour()
        self.modele.rafraichir()

    # -- chargement --------------------------------------------------------
    def charger(self, type_job, id_job, erreurs=False):
        self.type_job, self.id_job = type_job, id_job
        self._gen += 1
        gen = self._gen
        self.titre.setText("Traitement #%d" % id_job)
        self.pastille.setText("")
        self.pastille.setStyleSheet("")
        self.infos.setText("")
        self.resume.setText("")
        self.boite_erreur.hide()
        self.parametres.vider()
        self.evenements, self.lignes, self.visibles = [], [], []
        self.modele.rafraichir()
        self.etat.setText("Chargement de la sortie…")
        self._erreurs_voulues = erreurs
        coll, sous = CHEMINS_EVENEMENTS.get(type_job, ("jobs", "job_events"))
        api = self.session.api

        def travail():
            job = api.get("%s/%d/" % (coll, id_job))
            evs = api.tout("%s/%d/%s/" % (coll, id_job, sous), {"order_by": "counter"}, maximum=MAX_EVENEMENTS)
            return job, evs

        lancer(travail, lambda r: self._recu(gen, r), lambda e: self._echec(gen, e))

    def recharger(self):
        if self.id_job is not None:
            self.charger(self.type_job, self.id_job, self.btn_erreurs.isChecked())

    def _echec(self, gen, err):
        if gen != self._gen:
            return
        self.etat.setText("")
        self.session.erreur(err, self, self.etat)

    def _recu(self, gen, resultat):
        if gen != self._gen:
            return
        job, evs = resultat
        self.job = job
        self.evenements = evs
        self.erreurs_ev = [est_erreur(e) for e in evs]
        self.ignorees_ev = [est_ignoree(e) for e in evs]
        self.lignes = construire_lignes(evs)
        self.replies = set()
        longueur = max([len(L.texte) for L in self.lignes] or [40])
        self.delegue.largeur = self.delegue.gouttiere + 24 + self.delegue.fm.horizontalAdvance("M") * min(longueur, 2000)
        self._entete(job, evs)
        n_err = sum(1 for k, e in enumerate(self.erreurs_ev) if e and not self.ignorees_ev[k])
        n_ign = sum(1 for k, e in enumerate(self.erreurs_ev) if e and self.ignorees_ev[k])
        texte = "Erreurs seulement (%d)" % n_err
        if n_ign:
            texte += " + %d ignorée%s" % (n_ign, "s" if n_ign > 1 else "")
        self.btn_erreurs.setText(texte)
        self.btn_erreurs.setMinimumWidth(self.btn_erreurs.sizeHint().width() + 16)
        self.btn_erreurs.blockSignals(True)
        self.btn_erreurs.setChecked(bool(self._erreurs_voulues))
        self.btn_erreurs.blockSignals(False)
        trop = len(evs) >= MAX_EVENEMENTS
        self.etat.setText("%d événements, %d lignes%s" % (
            len(evs), len(self.lignes),
            " - sortie tronquée à %d événements" % MAX_EVENEMENTS if trop else ""))
        self._filtrer()
        if job.get("status") in ("running", "pending", "waiting"):
            self.etat.setText(self.etat.text() + " - traitement en cours : actualisez pour la suite")

    def _entete(self, job, evs):
        sf = job.get("summary_fields") or {}
        nom = ((sf.get("job_template") or sf.get("unified_job_template") or sf.get("project") or {}).get("name")
               or job.get("name", ""))
        self.titre.setText("%s  #%d" % (nom, job.get("id", 0)))
        libelle, cle = statut(job.get("status"))
        self.pastille.setText(libelle)
        self.pastille.setStyleSheet("background:%s;color:white;border-radius:4px;padding:1px 8px;font-weight:600;"
                                    % couleur_statut(cle).name())
        lanceur = (job.get("launched_by") or {}).get("name") or (sf.get("created_by") or {}).get("username", "")
        paires = [
            ("Lancé par", lanceur), ("Lancement", LANCEMENTS.get(job.get("launch_type"), job.get("launch_type", ""))),
            ("Début", fmt_date(job.get("started"))), ("Fin", fmt_date(job.get("finished"))),
            ("Durée", fmt_duree(job.get("elapsed"))), ("Inventaire", (sf.get("inventory") or {}).get("name", "")),
            ("Limite", job.get("limit", "")), ("Playbook", job.get("playbook", "")),
            ("Projet", (sf.get("project") or {}).get("name", "")),
            ("Branche / tag", job.get("scm_branch", "")), ("Révision", (job.get("scm_revision") or "")[:12]),
            ("Environnement", (sf.get("execution_environment") or {}).get("name", "")),
        ]
        morceaux = ["<span style='color:%s'>%s</span>&nbsp;%s" % (C["texte3"], html.escape(k), html.escape(str(v)))
                    for k, v in paires if v]
        self.infos.setText("&nbsp;&nbsp;·&nbsp;&nbsp;".join(morceaux))
        stats = None
        for e in reversed(evs):
            if e.get("event") == "playbook_on_stats":
                stats = e.get("event_data") or {}
                break
        if stats:
            def n(cle):
                return len([h for h, v in (stats.get(cle) or {}).items() if v])
            tous = set()
            for cle in ("ok", "changed", "failures", "dark", "skipped", "processed"):
                tous |= set((stats.get(cle) or {}).keys())
            self.resume.setText("Hôtes %d · OK %d · Modifiés %d · Échecs %d · Injoignables %d · Ignorés %d"
                                % (len(tous), n("ok"), n("changed"), n("failures"), n("dark"), n("skipped")))
        self.parametres.afficher(job)
        textes = []
        if job.get("job_explanation"):
            textes.append(job["job_explanation"])
        if job.get("result_traceback"):
            textes.append(job["result_traceback"])
        if textes:
            self.boite_erreur.setText("\n\n".join(textes))
            self.boite_erreur.show()
        else:
            self.boite_erreur.hide()

    # -- filtres -------------------------------------------------------------
    def _recherche_changee(self, texte):
        self.recherche = texte.strip().lower()
        self._filtrer()

    def basculer_erreurs(self):
        self.btn_erreurs.toggle()

    def _filtrer(self, *_):
        erreurs = self.btn_erreurs.isChecked()
        if erreurs or self.recherche:
            garder = set()
            for i, L in enumerate(self.lignes):
                if not L.texte.strip():
                    continue
                if erreurs and not (self.erreurs_ev[L.ev] or L.genre == "recap"):
                    continue
                if self.recherche and self.recherche not in L.bas:
                    continue
                garder.add(i)
                if L.play >= 0:
                    garder.add(L.play)
                if L.tache >= 0:
                    garder.add(L.tache)
            self.visibles = sorted(garder)
        else:
            vis = []
            for i, L in enumerate(self.lignes):
                if L.play >= 0 and L.play != i and L.play in self.replies:
                    continue
                if L.tache >= 0 and L.tache != i and L.tache in self.replies:
                    continue
                vis.append(i)
            self.visibles = vis
        self.modele.rafraichir()
        if erreurs and not any(self.erreurs_ev):
            self.compte.setText("aucune erreur")
        elif erreurs or self.recherche:
            self.compte.setText("%d ligne%s" % (len(self.visibles), "s" if len(self.visibles) > 1 else ""))
        else:
            self.compte.setText("")

    def _replier(self):
        self.replies = {i for i, L in enumerate(self.lignes) if L.genre == "tache"}
        self._filtrer()

    def _deplier(self):
        self.replies = set()
        self._filtrer()

    def _copier(self):
        QApplication.clipboard().setText("\n".join(self.lignes[i].texte for i in self.visibles))
        self.etat.setText("Sortie visible copiée (%d lignes)." % len(self.visibles))

    def _clic(self, index):
        i = index.data(ROLE_LIGNE)
        if i is None:
            return
        L = self.lignes[i]
        if L.genre in ("play", "tache") and not (self.btn_erreurs.isChecked() or self.recherche):
            if i in self.replies:
                self.replies.discard(i)
            else:
                self.replies.add(i)
            self._filtrer()
            for r, v in enumerate(self.visibles):
                if v == i:
                    self.liste.setCurrentIndex(self.modele.index(r))
                    break
            return
        self.ouvrir_evenement(L.ev)

    def ouvrir_evenement(self, ie):
        DialogueEvenement(self.evenements[ie], self).exec()

    def _menu(self, pos):
        index = self.liste.indexAt(pos)
        i = index.data(ROLE_LIGNE) if index.isValid() else None
        if i is None:
            return
        L = self.lignes[i]
        menu = QMenu(self)
        a1 = menu.addAction("Voir l'événement (JSON)…")
        a2 = menu.addAction("Copier la ligne")
        a3 = menu.addAction("Copier le JSON de l'événement")
        choix = menu.exec(self.liste.viewport().mapToGlobal(pos))
        if choix is a1:
            self.ouvrir_evenement(L.ev)
        elif choix is a2:
            QApplication.clipboard().setText(L.texte)
        elif choix is a3:
            QApplication.clipboard().setText(json_joli(self.evenements[L.ev]))


class DialogueSortie(QDialog):
    def __init__(self, session, type_job, id_job, parent=None, erreurs=False):
        QDialog.__init__(self, parent)
        self.setWindowTitle("Sortie du traitement #%d" % id_job)
        self.resize(1100, 760)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 12)
        self.vue = VueSortie(session, self)
        lay.addWidget(self.vue)
        self.vue.charger(type_job, id_job, erreurs)


# ======================================================================
# Vue 1 : modèles de job / workflows et leurs traitements
# ======================================================================

class VueWorkflow(QWidget):
    """Nœuds d'un traitement de workflow ; double-clic = sortie du job du nœud."""
    ouvrirJob = Signal(str, int, bool)

    def __init__(self, session, parent=None):
        QWidget.__init__(self, parent)
        self.session = session
        self._gen = 0
        self.id_wj = None
        self.noeuds = []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        carte = QFrame()
        carte.setObjectName("carte")
        cv = QVBoxLayout(carte)
        cv.setContentsMargins(14, 10, 14, 10)
        cv.setSpacing(4)
        cl = QHBoxLayout()
        self.titre = etiquette("", "section")
        cl.addWidget(self.titre)
        self.pastille = etiquette("")
        cl.addWidget(self.pastille)
        cl.addStretch(1)
        self.infos = etiquette("", "sousTitre")
        cl.addWidget(self.infos)
        cv.addLayout(cl)
        self.parametres = PanneauParametres()
        cv.addWidget(self.parametres)
        lay.addWidget(carte)
        barre = QHBoxLayout()
        self.btn_echecs = bouton("Échecs seulement", checkable=True)
        self.btn_echecs.setIcon(icone("erreur", C["err"], 16))
        self.btn_echecs.toggled.connect(self._remplir)
        barre.addWidget(self.btn_echecs)
        self.btn_sortie_echec = bouton("Sortie de l'échec", infobulle="Ouvre la sortie du premier nœud en échec, "
                                                                     "filtrée sur les erreurs")
        self.btn_sortie_echec.clicked.connect(self._ouvrir_echec)
        barre.addWidget(self.btn_sortie_echec)
        barre.addStretch(1)
        barre.addWidget(etiquette("Double-cliquez sur un nœud pour lire sa sortie.", "discret"))
        lay.addLayout(barre)
        self.arbre = arbre(["Nœud", "Modèle", "Traitement", "État", "Durée"], [90, 300, 100, 130, 90])
        self.arbre.setSortingEnabled(False)
        self.arbre.itemDoubleClicked.connect(self._double_clic)
        lay.addWidget(self.arbre, 1)
        self.etat = etiquette("", "discret")
        lay.addWidget(self.etat)

    def charger(self, id_wj):
        self.id_wj = id_wj
        self._gen += 1
        gen = self._gen
        self.arbre.clear()
        self.parametres.vider()
        self.etat.setText("Chargement du workflow…")
        api = self.session.api

        def travail():
            return api.get("workflow_jobs/%d/" % id_wj), api.tout("workflow_jobs/%d/workflow_nodes/" % id_wj)

        def ok(r):
            if gen != self._gen:
                return
            wj, self.noeuds = r
            self.noeuds.sort(key=lambda n: ((n.get("summary_fields") or {}).get("job") or {}).get("id") or 10 ** 12)
            self.titre.setText("%s  #%d" % (wj.get("name", ""), id_wj))
            self.parametres.afficher(wj)
            libelle, cle = statut(wj.get("status"))
            self.pastille.setText(libelle)
            self.pastille.setStyleSheet("background:%s;color:white;border-radius:4px;padding:1px 8px;"
                                        "font-weight:600;" % couleur_statut(cle).name())
            lanceur = (wj.get("launched_by") or {}).get("name", "")
            self.infos.setText("Lancé par %s · %s · %s" % (lanceur or "?", fmt_date(wj.get("started")),
                                                             fmt_duree(wj.get("elapsed")) or "en cours"))
            self.etat.setText("%d nœuds" % len(self.noeuds))
            self._remplir()

        def ko(e):
            if gen == self._gen:
                self.etat.setText("")
                self.session.erreur(e, self, self.etat)
        lancer(travail, ok, ko)

    @staticmethod
    def _en_echec(n):
        job = (n.get("summary_fields") or {}).get("job") or {}
        return job.get("status") in ("failed", "error") or bool(job.get("failed"))

    def _remplir(self, *_):
        self.arbre.clear()
        seulement = self.btn_echecs.isChecked()
        echecs = 0
        for n in self.noeuds:
            sf = n.get("summary_fields") or {}
            job = sf.get("job") or {}
            ujt = sf.get("unified_job_template") or {}
            if self._en_echec(n):
                echecs += 1
            elif seulement:
                continue
            it = nouvel_item([n.get("identifier") or n.get("id"), ujt.get("name", job.get("name", "")),
                              ("#%d" % job["id"]) if job.get("id") else "", "", fmt_duree(job.get("elapsed"))])
            if job.get("id"):
                item_statut(it, 3, job.get("status"))
                it.setIcon(1, icone("workflow" if job.get("type") == "workflow_job" else "job", C["texte2"], 16))
            else:
                it.setText(3, "Non exécuté" if n.get("do_not_run") else "En attente")
                it.setForeground(3, QBrush(QColor(C["texte3"])))
            it.setData(0, Qt.ItemDataRole.UserRole, n)
            self.arbre.addTopLevelItem(it)
        self.btn_echecs.setText("Échecs seulement (%d)" % echecs)
        self.btn_sortie_echec.setEnabled(echecs > 0)

    def _ouvrir_noeud(self, n, erreurs):
        job = (n.get("summary_fields") or {}).get("job") or {}
        if not job.get("id"):
            return
        genre = job.get("type") or "job"
        if genre == "workflow_job":
            self.charger(job["id"])
        elif genre == "workflow_approval":
            QMessageBox.information(self, APP_NAME, "Nœud d'approbation : pas de sortie.")
        else:
            self.ouvrirJob.emit(genre, job["id"], erreurs)

    def _double_clic(self, item, _col):
        self._ouvrir_noeud(item.data(0, Qt.ItemDataRole.UserRole), False)

    def _ouvrir_echec(self):
        for n in self.noeuds:
            if self._en_echec(n):
                self._ouvrir_noeud(n, True)
                return


class VueModeles(QWidget):
    titre_vue = "Modèles et traitements"
    titre_court = "Modèles"

    def __init__(self, session, parent=None):
        QWidget.__init__(self, parent)
        self.session = session
        self.modeles = []
        self._gen_modeles = 0
        self._gen_jobs = 0
        self.modele = None
        self.suivant = None
        self.wj_courant = None
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        lay.addWidget(split)

        gauche = QWidget()
        gl = QVBoxLayout(gauche)
        gl.setContentsMargins(0, 0, 6, 0)
        gl.addWidget(etiquette("Modèles", "section"))
        filtres = QHBoxLayout()
        self.recherche = QLineEdit()
        self.recherche.setPlaceholderText("Rechercher un modèle…")
        self.recherche.setClearButtonEnabled(True)
        self.minuterie = QTimer(self)
        self.minuterie.setSingleShot(True)
        self.minuterie.setInterval(400)
        self.minuterie.timeout.connect(lambda: self.aller(1))
        self.recherche.textChanged.connect(lambda _t: self.minuterie.start())
        self.recherche.returnPressed.connect(lambda: self.aller(1))
        filtres.addWidget(self.recherche, 1)
        self.type_modele = QComboBox()
        self.type_modele.addItems(["Tous", "Modèles de job", "Workflows"])
        self.type_modele.currentIndexChanged.connect(lambda _i: self.aller(1))
        filtres.addWidget(self.type_modele)
        self.chk_vars = QCheckBox("Extra vars")
        self.chk_vars.setToolTip("Chercher aussi dans les extra vars des modèles et dans leurs questionnaires "
                                 "(nom de variable, valeur par défaut, choix)")
        self.chk_vars.toggled.connect(self._mode_vars)
        filtres.addWidget(self.chk_vars)
        gl.addLayout(filtres)
        self.cache_vars = {}
        self.page = 1
        self.arbre_modeles = arbre(["Nom", "Type", "Dernier état", "Dernière exécution", "Organisation",
                                    "Trouvé dans les extra vars"], [250, 80, 110, 140, 110])
        self.arbre_modeles.setColumnHidden(5, True)
        self.arbre_modeles.currentItemChanged.connect(self._modele_choisi)
        gl.addWidget(self.arbre_modeles, 1)
        self.pagination = BarrePagination(session.config, "pageSizeModeles", "modèle", "modèles")
        self.pagination.pageDemandee.connect(self.aller)
        self.pagination.btn_prec.setText("‹")
        self.pagination.btn_suiv.setText("›")
        gl.addWidget(self.pagination)
        self.etat_modeles = etiquette("", "discret")
        gl.addWidget(self.etat_modeles)
        split.addWidget(gauche)

        droite = QSplitter(Qt.Orientation.Vertical)
        droite.setChildrenCollapsible(False)
        haut = QWidget()
        hl = QVBoxLayout(haut)
        hl.setContentsMargins(6, 0, 0, 6)
        ligne = QHBoxLayout()
        self.titre_jobs = etiquette("Sélectionnez un modèle", "section")
        ligne.addWidget(self.titre_jobs)
        ligne.addStretch(1)
        self.echecs_jobs = QCheckBox("Échecs seulement")
        self.echecs_jobs.toggled.connect(self._recharger_jobs)
        ligne.addWidget(self.echecs_jobs)
        self.btn_plus = bouton("Charger plus")
        self.btn_plus.clicked.connect(self._charger_plus)
        self.btn_plus.setEnabled(False)
        ligne.addWidget(self.btn_plus)
        hl.addLayout(ligne)
        self.arbre_jobs = arbre(["ID", "État", "Lancé par", "Lancement", "Début", "Durée", "Limite"],
                                [70, 110, 120, 90, 140, 80])
        self.arbre_jobs.currentItemChanged.connect(self._job_choisi)
        hl.addWidget(self.arbre_jobs, 1)
        self.etat_jobs = etiquette("", "discret")
        hl.addWidget(self.etat_jobs)
        droite.addWidget(haut)

        bas = QWidget()
        bl = QVBoxLayout(bas)
        bl.setContentsMargins(6, 6, 0, 0)
        self.pile = QStackedWidget()
        aide = etiquette("Choisissez un modèle puis un traitement pour lire sa sortie.\n\n"
                         "Cliquez sur une ligne d'hôte pour voir le détail JSON ; cliquez sur un en-tête "
                         "TASK ou PLAY pour le replier.\n« Erreurs seulement » (Ctrl+E) ne garde que les échecs.",
                         "sousTitre")
        aide.setAlignment(Qt.AlignmentFlag.AlignCenter)
        aide.setWordWrap(True)
        self.pile.addWidget(aide)
        self.sortie = VueSortie(session)
        self.sortie.retourDemande.connect(self._retour_workflow)
        self.pile.addWidget(self.sortie)
        self.workflow = VueWorkflow(session)
        self.workflow.ouvrirJob.connect(self._ouvrir_job_noeud)
        self.pile.addWidget(self.workflow)
        bl.addWidget(self.pile)
        droite.addWidget(bas)
        droite.setStretchFactor(0, 1)
        droite.setStretchFactor(1, 3)
        droite.setSizes([220, 520])
        split.addWidget(droite)
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        split.setSizes([520, 900])

    def focus_recherche(self):
        self.recherche.setFocus()
        self.recherche.selectAll()

    def _mode_vars(self, actif):
        self.arbre_modeles.setColumnHidden(5, not actif)
        self.recherche.setPlaceholderText("Rechercher par nom, variable ou valeur…" if actif
                                          else "Rechercher un modèle…")
        if self.recherche.text().strip():
            self.aller(1)

    def _genre(self):
        return {1: "job_template", 2: "workflow_job_template"}.get(self.type_modele.currentIndex())

    def actualiser(self):
        self.cache_vars = {}
        self.aller(self.page)
        if self.modele is not None:
            self._recharger_jobs()

    def aller(self, page):
        page = max(1, page)
        self._gen_modeles += 1
        gen = self._gen_modeles
        api = self.session.api
        texte = self.recherche.text().strip()
        genre = self._genre()
        cache = self.cache_vars

        def ko(e):
            if gen != self._gen_modeles:
                return
            if isinstance(e, HttpError) and e.status == 404 and page > 1:
                self.aller(1)
                return
            self.etat_modeles.setText("")
            self.session.erreur(e, self, self.etat_modeles)

        if texte and self.chk_vars.isChecked():
            self.etat_modeles.setText("Recherche dans les noms, extra vars et questionnaires…")

            def ok_vars(res):
                if gen != self._gen_modeles:
                    return
                liste, tronque, remarque = res
                self.page = 1
                self.modeles = liste
                n_vars = sum(1 for _m, t in liste if t)
                self.pagination.masquer_navigation("%d résultat%s%s" % (
                    len(liste), "s" if len(liste) > 1 else "", " (limité à %d par source)" % MAX_RESULTATS_VARS
                    if tronque else ""))
                self._remplir_modeles()
                texte_etat = "%d trouvé%s dans les extra vars ou questionnaires" % (n_vars, "s" if n_vars > 1 else "")
                if remarque:
                    texte_etat += " - " + remarque
                self.etat_modeles.setText(texte_etat)
            lancer(lambda: chercher_dans_variables(api, texte, genre, cache), ok_vars, ko)
            return

        params = {"page": page, "page_size": self.pagination.taille, "order_by": "name",
                  "type": genre or "job_template,workflow_job_template"}
        if texte:
            params["search"] = texte
        self.etat_modeles.setText("Chargement des modèles…")

        def ok(res):
            if gen != self._gen_modeles:
                return
            self.page = page
            self.modeles = [(m, []) for m in res.get("results", [])]
            self.pagination.maj(page, int(res.get("count") or 0))
            self._remplir_modeles()
            self.etat_modeles.setText("")
        lancer(lambda: api.get("unified_job_templates/", params), ok, ko)

    def _remplir_modeles(self, *_):
        courant = self.modele["id"] if self.modele else None
        self.arbre_modeles.blockSignals(True)
        self.arbre_modeles.clear()
        a_choisir = None
        for m, trouves in self.modeles:
            sf = m.get("summary_fields") or {}
            dernier = m.get("last_job_run") or (sf.get("last_job") or {}).get("finished")
            est_wf = m.get("type") == "workflow_job_template"
            resume = " ; ".join(trouves[:3]) + (" ; … (+%d)" % (len(trouves) - 3) if len(trouves) > 3 else "")
            it = nouvel_item([m.get("name", ""), "Workflow" if est_wf else "Job", "", fmt_date(dernier, False),
                              (sf.get("organization") or {}).get("name", ""), resume],
                             [None, None, None, dernier or "", None, None])
            if trouves:
                it.setToolTip(5, "\n".join(trouves[:40]))
                it.setForeground(5, QBrush(QColor(C["violet"])))
            it.setIcon(0, icone("workflow" if est_wf else "job", C["accent"] if est_wf else C["texte2"], 16))
            item_statut(it, 2, m.get("status"))
            it.setData(0, Qt.ItemDataRole.UserRole, m)
            if m.get("description"):
                it.setToolTip(0, m["description"])
            self.arbre_modeles.addTopLevelItem(it)
            if m.get("id") == courant:
                a_choisir = it
        if a_choisir is not None:
            self.arbre_modeles.setCurrentItem(a_choisir)
        self.arbre_modeles.blockSignals(False)

    def _modele_choisi(self, item, _avant=None):
        if item is None:
            return
        self.modele = item.data(0, Qt.ItemDataRole.UserRole)
        self._recharger_jobs()

    def _chemin_jobs(self):
        if self.modele.get("type") == "workflow_job_template":
            return "workflow_job_templates/%d/workflow_jobs/" % self.modele["id"]
        return "job_templates/%d/jobs/" % self.modele["id"]

    def _recharger_jobs(self, *_):
        if not self.modele:
            return
        est_wf = self.modele.get("type") == "workflow_job_template"
        self.titre_jobs.setText("%s : %s" % ("Workflow" if est_wf else "Traitements", self.modele.get("name", "")))
        self.arbre_jobs.clear()
        self.suivant = None
        self.btn_plus.setEnabled(False)
        params = {"order_by": "-id", "page_size": 25}
        if self.echecs_jobs.isChecked():
            params["failed"] = "true"
        self._charger_jobs(self._chemin_jobs(), params)

    def _charger_plus(self):
        if self.suivant:
            self._charger_jobs(self.suivant, None)

    def _charger_jobs(self, chemin, params):
        self._gen_jobs += 1
        gen = self._gen_jobs
        self.etat_jobs.setText("Chargement des traitements…")
        api = self.session.api

        def ok(res):
            if gen != self._gen_jobs:
                return
            self.suivant = res.get("next")
            self.btn_plus.setEnabled(bool(self.suivant))
            self.arbre_jobs.setSortingEnabled(False)
            for j in res.get("results", []):
                sf = j.get("summary_fields") or {}
                lanceur = (j.get("launched_by") or {}).get("name") or (sf.get("created_by") or {}).get("username", "")
                it = nouvel_item([j.get("id"), "", lanceur, LANCEMENTS.get(j.get("launch_type"), j.get("launch_type", "")),
                                  fmt_date(j.get("started")), fmt_duree(j.get("elapsed")), j.get("limit", "")],
                                 [j.get("id"), None, None, None, j.get("started") or "", float(j.get("elapsed") or 0), None])
                item_statut(it, 1, j.get("status"))
                it.setData(0, Qt.ItemDataRole.UserRole, j)
                if j.get("job_explanation"):
                    it.setToolTip(1, j["job_explanation"])
                self.arbre_jobs.addTopLevelItem(it)
            self.arbre_jobs.setSortingEnabled(True)
            self.arbre_jobs.sortItems(0, Qt.SortOrder.DescendingOrder)
            n = self.arbre_jobs.topLevelItemCount()
            self.etat_jobs.setText("%d traitement%s affiché%s sur %s" % (n, "s" if n > 1 else "", "s" if n > 1 else "",
                                                                         res.get("count", "?")))

        def ko(e):
            if gen == self._gen_jobs:
                self.etat_jobs.setText("")
                self.session.erreur(e, self, self.etat_jobs)
        lancer(lambda: api.get(chemin, params), ok, ko)

    def _job_choisi(self, item, _avant=None):
        if item is None:
            return
        j = item.data(0, Qt.ItemDataRole.UserRole)
        if j.get("type") == "workflow_job":
            self.wj_courant = j["id"]
            self.workflow.btn_echecs.setChecked(False)
            self.workflow.charger(j["id"])
            self.pile.setCurrentWidget(self.workflow)
        else:
            self.wj_courant = None
            self.sortie.btn_retour.hide()
            self.sortie.charger(j.get("type") or "job", j["id"])
            self.pile.setCurrentWidget(self.sortie)

    def _ouvrir_job_noeud(self, genre, ident, erreurs):
        self.sortie.btn_retour.setText("Retour au workflow #%d" % (self.workflow.id_wj or 0))
        self.sortie.btn_retour.show()
        self.sortie.charger(genre, ident, erreurs)
        self.pile.setCurrentWidget(self.sortie)

    def _retour_workflow(self):
        self.sortie.btn_retour.hide()
        self.pile.setCurrentWidget(self.workflow)

    def basculer_erreurs(self):
        if self.pile.currentWidget() is self.sortie:
            self.sortie.basculer_erreurs()
        elif self.pile.currentWidget() is self.workflow:
            self.workflow.btn_echecs.toggle()


# ======================================================================
# Vue 2 : utilisateurs
# ======================================================================

def nom_complet(u):
    nom = ("%s %s" % (u.get("first_name") or "", u.get("last_name") or "")).strip()
    return "%s (%s)" % (u.get("username", ""), nom) if nom else u.get("username", "")


def type_utilisateur(u):
    if u.get("is_superuser"):
        return "Administrateur système"
    if u.get("is_system_auditor"):
        return "Auditeur système"
    return "Normal"


def source_utilisateur(u):
    if u.get("ldap_dn"):
        return "LDAP"
    if u.get("external_account"):
        return "SSO"
    return "Local"


class DialogueVueUtilisateur(QDialog):
    """Ce que l'utilisateur voit et peut lancer, calculé depuis ses rôles."""

    ONGLETS = [("Modèles et workflows", ("job_template", "workflow_job_template")),
               ("Inventaires", ("inventory",)), ("Projets", ("project",)), ("Identifiants", ("credential",)),
               ("Organisations et équipes", ("organization", "team"))]

    def __init__(self, session, utilisateur, parent=None):
        QDialog.__init__(self, parent)
        self.session = session
        self.u = utilisateur
        self.donnees = None
        self.setWindowTitle("Vue de l'utilisateur %s" % utilisateur.get("username", ""))
        self.resize(1000, 680)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 12)
        haut = QHBoxLayout()
        ic = QLabel()
        ic.setPixmap(icone("oeil", C["accent"], 28).pixmap(28, 28))
        haut.addWidget(ic)
        haut.addWidget(etiquette("Ce que voit %s" % nom_complet(utilisateur), "titre"))
        haut.addStretch(1)
        lay.addLayout(haut)
        self.bandeau = etiquette("", "bandeau")
        self.bandeau.setWordWrap(True)
        self.bandeau.hide()
        lay.addWidget(self.bandeau)
        self.resume = etiquette("Calcul des droits…", "sousTitre")
        lay.addWidget(self.resume)
        filtres = QHBoxLayout()
        self.recherche = QLineEdit()
        self.recherche.setPlaceholderText("Filtrer…")
        self.recherche.setClearButtonEnabled(True)
        self.recherche.textChanged.connect(self._remplir)
        filtres.addWidget(self.recherche, 1)
        self.executables = QCheckBox("Seulement ce qu'il peut lancer")
        self.executables.toggled.connect(self._remplir)
        filtres.addWidget(self.executables)
        lay.addLayout(filtres)
        self.onglets = QTabWidget()
        self.arbres = []
        for titre, _types in self.ONGLETS:
            a = arbre(["Nom", "Type", "Droits", "Peut lancer", "Obtenu via"], [280, 120, 200, 90])
            self.arbres.append(a)
            self.onglets.addTab(a, titre)
        lay.addWidget(self.onglets, 1)
        note = etiquette("Calculé à partir des rôles de l'utilisateur, de ses équipes et des rôles d'organisation "
                         "(aucune connexion n'est faite en son nom). Les droits hérités d'un groupe LDAP/SSO "
                         "apparaissent via les équipes correspondantes.", "discret")
        note.setWordWrap(True)
        lay.addWidget(note)
        bas = QHBoxLayout()
        bas.addStretch(1)
        fermer = bouton("Fermer", accent=True)
        fermer.clicked.connect(self.accept)
        bas.addWidget(fermer)
        lay.addLayout(bas)
        api = session.api
        lancer(lambda: droits_utilisateur(api, utilisateur), self._recu,
               lambda e: session.erreur(e, self, self.resume))

    def _recu(self, donnees):
        self.donnees = donnees
        notes = []
        if donnees["superuser"]:
            notes.append("Administrateur système : il voit et peut lancer TOUT ce qui existe dans AAP, "
                         "quels que soient les rôles listés ci-dessous.")
        if donnees["auditeur"]:
            notes.append("Auditeur système : il voit tout en lecture seule.")
        if notes:
            self.bandeau.setText("\n".join(notes))
            self.bandeau.show()
        entrees = donnees["entrees"]
        n_exec = sum(1 for e in entrees if e["executable"])
        n_vus = sum(1 for e in entrees if e["type"] in ("job_template", "workflow_job_template"))
        par_type = {}
        for e in entrees:
            par_type[e["type"]] = par_type.get(e["type"], 0) + 1
        eq = ", ".join(t.get("name", "") for t in donnees["equipes"]) or "aucune"
        self.resume.setText("Peut lancer %d modèle%s sur %d visible%s · %d inventaire%s · %d projet%s · "
                            "%d identifiant%s · Équipes : %s" % (
                                n_exec, "s" if n_exec > 1 else "", n_vus, "s" if n_vus > 1 else "",
                                par_type.get("inventory", 0), "s" if par_type.get("inventory", 0) > 1 else "",
                                par_type.get("project", 0), "s" if par_type.get("project", 0) > 1 else "",
                                par_type.get("credential", 0), "s" if par_type.get("credential", 0) > 1 else "", eq))
        self._remplir()

    def _remplir(self, *_):
        if not self.donnees:
            return
        filtre = self.recherche.text().strip().lower()
        seul_exec = self.executables.isChecked()
        for k, (titre, types) in enumerate(self.ONGLETS):
            a = self.arbres[k]
            a.setSortingEnabled(False)
            a.clear()
            for e in self.donnees["entrees"]:
                if e["type"] not in types:
                    continue
                if seul_exec and not e["executable"]:
                    continue
                if filtre and filtre not in (e["nom"] + " " + " ".join(e["via"])).lower():
                    continue
                ordre = ["Admin", "Execute", "Use", "Update", "Ad Hoc", "Approve", "Member", "Read"]
                droits = ", ".join(droit_fr(d) for d in ordre if d in e["droits"])
                it = nouvel_item([e["nom"], type_fr(e["type"]), droits, "Oui" if e["executable"] else "",
                                  " ; ".join(e["via"])])
                if e["executable"]:
                    it.setForeground(3, QBrush(QColor(C["ok"])))
                it.setToolTip(4, "\n".join(e["via"]))
                a.addTopLevelItem(it)
            a.setSortingEnabled(True)
            a.sortItems(0, Qt.SortOrder.AscendingOrder)
            self.onglets.setTabText(k, "%s (%d)" % (titre, a.topLevelItemCount()))


class DialogueCopieDroits(QDialog):
    """Copie les rôles directs (et appartenances aux équipes) de A vers B. Ajout seulement."""

    def __init__(self, session, source, parent=None):
        QDialog.__init__(self, parent)
        self.session = session
        self.source = source
        self.cible = None
        self.roles_source = []
        self.roles_cible = set()
        self._gen = 0
        self._gen_comp = 0
        self.modifie = False
        self.setWindowTitle("Copier les droits de %s" % source.get("username", ""))
        self.resize(940, 700)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 12)
        lay.setSpacing(8)
        lay.addWidget(etiquette("Copier les droits", "titre"))
        lay.addWidget(etiquette("De : %s" % nom_complet(source), "section"))
        ligne = QHBoxLayout()
        ligne.addWidget(etiquette("Vers :", "section"))
        self.recherche = QLineEdit()
        self.recherche.setPlaceholderText("Chercher l'utilisateur qui recevra les droits (nom, prénom, e-mail)…")
        self.recherche.setClearButtonEnabled(True)
        self.minuterie = QTimer(self)
        self.minuterie.setSingleShot(True)
        self.minuterie.setInterval(350)
        self.minuterie.timeout.connect(self._chercher)
        self.recherche.textChanged.connect(lambda _t: self.minuterie.start())
        self.recherche.returnPressed.connect(self._chercher)
        ligne.addWidget(self.recherche, 1)
        lay.addLayout(ligne)
        self.resultats = QListWidget()
        self.resultats.setMaximumHeight(130)
        self.resultats.currentItemChanged.connect(self._cible_choisie)
        lay.addWidget(self.resultats)
        self.lbl_cible = etiquette("Aucun utilisateur cible choisi.", "sousTitre")
        lay.addWidget(self.lbl_cible)
        self.arbre = arbre(["Ressource", "Type", "Droit", "Chez la cible"], [330, 150, 170])
        self.arbre.itemChanged.connect(lambda *_: self._maj_bouton())
        lay.addWidget(self.arbre, 1)
        opts = QHBoxLayout()
        self.tout = QCheckBox("Tout cocher")
        self.tout.setChecked(True)
        self.tout.toggled.connect(self._tout_cocher)
        opts.addWidget(self.tout)
        self.avec_equipes = QCheckBox("Inclure les appartenances aux équipes")
        self.avec_equipes.setChecked(True)
        self.avec_equipes.toggled.connect(self._remplir)
        opts.addWidget(self.avec_equipes)
        opts.addStretch(1)
        lay.addLayout(opts)
        note = etiquette("Les droits sont seulement AJOUTÉS : rien n'est retiré à l'utilisateur cible. "
                         "Seuls les rôles attribués directement à la source sont copiés (pas ceux hérités de ses "
                         "équipes, qu'on copie en copiant l'appartenance à l'équipe). Les statuts administrateur "
                         "et auditeur système ne sont pas copiés.", "discret")
        note.setWordWrap(True)
        lay.addWidget(note)
        self.etat = etiquette("", "sousTitre")
        self.etat.setWordWrap(True)
        lay.addWidget(self.etat)
        bas = QHBoxLayout()
        bas.addStretch(1)
        fermer = bouton("Fermer")
        fermer.clicked.connect(self.accept)
        bas.addWidget(fermer)
        self.appliquer = bouton("Appliquer", accent=True)
        self.appliquer.setEnabled(False)
        self.appliquer.clicked.connect(self._appliquer)
        bas.addWidget(self.appliquer)
        lay.addLayout(bas)
        api = session.api
        self.etat.setText("Lecture des droits de %s…" % source.get("username", ""))
        lancer(lambda: api.tout("users/%d/roles/" % source["id"]), self._roles_source_recus,
               lambda e: session.erreur(e, self, self.etat))
        self.recherche.setFocus()

    def _roles_source_recus(self, roles):
        self.roles_source = [r for r in roles if infos_role(r)[0] and infos_role(r)[1] is not None]
        self.etat.setText("%d droit%s direct%s chez la source." % (
            len(self.roles_source), "s" if len(self.roles_source) > 1 else "", "s" if len(self.roles_source) > 1 else ""))
        self._remplir()

    def _chercher(self):
        texte = self.recherche.text().strip()
        self._gen += 1
        gen = self._gen
        if not texte:
            self.resultats.clear()
            return
        api = self.session.api

        def ok(res):
            if gen != self._gen:
                return
            self.resultats.blockSignals(True)
            self.resultats.clear()
            for u in res.get("results", []):
                if u["id"] == self.source["id"]:
                    continue
                it = QListWidgetItem("%s   ·   %s" % (nom_complet(u), u.get("email") or ""))
                it.setData(Qt.ItemDataRole.UserRole, u)
                self.resultats.addItem(it)
            self.resultats.blockSignals(False)
            if res.get("count", 0) > 20:
                self.etat.setText("%d utilisateurs trouvés : précisez la recherche." % res["count"])
        lancer(lambda: api.get("users/", {"search": texte, "page_size": 20, "order_by": "username"}), ok,
               lambda e: self.session.erreur(e, self, self.etat))

    def _cible_choisie(self, item, _avant=None):
        if item is None:
            return
        self.cible = item.data(Qt.ItemDataRole.UserRole)
        self.lbl_cible.setText("Cible : %s" % nom_complet(self.cible))
        self._comparer()

    def _comparer(self):
        if not self.cible:
            return
        self._gen_comp += 1
        gen = self._gen_comp
        api = self.session.api
        uid = self.cible["id"]
        self.etat.setText("Lecture des droits de %s…" % self.cible.get("username", ""))

        def ok(roles):
            if gen != self._gen_comp:
                return
            self.roles_cible = {r["id"] for r in roles}
            self.etat.setText("")
            self._remplir()
        lancer(lambda: api.tout("users/%d/roles/" % uid), ok, lambda e: self.session.erreur(e, self, self.etat))

    def _remplir(self, *_):
        self.arbre.blockSignals(True)
        self.arbre.setSortingEnabled(False)
        self.arbre.clear()
        for r in self.roles_source:
            rtype, rid, nom = infos_role(r)
            if rtype == "team" and r.get("name") == "Member" and not self.avec_equipes.isChecked():
                continue
            deja = r["id"] in self.roles_cible
            it = nouvel_item([nom, type_fr(rtype), droit_fr(r.get("name", "")),
                              "déjà présent" if deja else ("à ajouter" if self.cible else "")])
            it.setData(0, Qt.ItemDataRole.UserRole, r)
            if deja:
                it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsUserCheckable & ~Qt.ItemFlag.ItemIsEnabled)
                it.setForeground(3, QBrush(QColor(C["texte3"])))
            else:
                it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                it.setCheckState(0, Qt.CheckState.Checked if self.tout.isChecked() else Qt.CheckState.Unchecked)
                if self.cible:
                    it.setForeground(3, QBrush(QColor(C["ok"])))
            self.arbre.addTopLevelItem(it)
        self.arbre.setSortingEnabled(True)
        self.arbre.sortItems(1, Qt.SortOrder.AscendingOrder)
        self.arbre.blockSignals(False)
        self._maj_bouton()

    def _a_ajouter(self):
        roles = []
        for k in range(self.arbre.topLevelItemCount()):
            it = self.arbre.topLevelItem(k)
            r = it.data(0, Qt.ItemDataRole.UserRole)
            if ((it.flags() & Qt.ItemFlag.ItemIsEnabled) and it.checkState(0) == Qt.CheckState.Checked
                    and r["id"] not in self.roles_cible):
                roles.append(r)
        return roles

    def _tout_cocher(self, oui):
        self.arbre.blockSignals(True)
        for k in range(self.arbre.topLevelItemCount()):
            it = self.arbre.topLevelItem(k)
            if it.flags() & Qt.ItemFlag.ItemIsEnabled:
                it.setCheckState(0, Qt.CheckState.Checked if oui else Qt.CheckState.Unchecked)
        self.arbre.blockSignals(False)
        self._maj_bouton()

    def _maj_bouton(self):
        n = len(self._a_ajouter()) if self.cible else 0
        self.appliquer.setEnabled(n > 0)
        self.appliquer.setText("Ajouter %d droit%s" % (n, "s" if n > 1 else "") if n else "Appliquer")

    def _appliquer(self):
        roles = self._a_ajouter()
        if not roles or not self.cible:
            return
        liste = "\n".join("  • %s - %s : %s" % (type_fr(infos_role(r)[0]), infos_role(r)[2], droit_fr(r.get("name", "")))
                          for r in roles[:25])
        if len(roles) > 25:
            liste += "\n  … et %d autres" % (len(roles) - 25)
        rep = QMessageBox.question(
            self, APP_NAME, "Ajouter %d droit%s à %s ?\n\n%s%s" % (
                len(roles), "s" if len(roles) > 1 else "", nom_complet(self.cible), liste,
                "\n\n(Mode démo : seules les données de test changent.)" if self.session.api.demo else ""),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
        if rep != QMessageBox.StandardButton.Yes:
            return
        api = self.session.api
        uid = self.cible["id"]
        self.appliquer.setEnabled(False)
        self.etat.setText("Attribution en cours…")

        def travail():
            reussis, echecs = [], []
            for r in roles:
                try:
                    api.post("users/%d/roles/" % uid, {"id": r["id"]})
                    reussis.append(r)
                except HttpError as e:
                    if e.status == 401:
                        raise
                    echecs.append((r, e.message))
            return reussis, echecs

        def ok(res):
            reussis, echecs = res
            self.modifie = True
            texte = "%d droit%s ajouté%s à %s." % (len(reussis), "s" if len(reussis) > 1 else "",
                                                  "s" if len(reussis) > 1 else "", self.cible.get("username", ""))
            if echecs:
                texte += "\n\n%d refusé%s :\n" % (len(echecs), "s" if len(echecs) > 1 else "")
                texte += "\n".join("  • %s : %s - %s" % (infos_role(r)[2], droit_fr(r.get("name", "")),
                                                         m.split("\n")[0]) for r, m in echecs[:15])
                QMessageBox.warning(self, APP_NAME, texte)
            else:
                QMessageBox.information(self, APP_NAME, texte)
            self.etat.setText(texte.split("\n")[0])
            self._comparer()

        lancer(travail, ok, lambda e: (self.session.erreur(e, self, self.etat), self._maj_bouton()))


class VueUtilisateurs(QWidget):
    titre_vue = "Utilisateurs"
    titre_court = "Utilisateurs"

    def __init__(self, session, parent=None):
        QWidget.__init__(self, parent)
        self.session = session
        self.page = 1
        self.total = 0
        self._gen = 0
        self._gen_det = 0
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        barre = QHBoxLayout()
        self.recherche = QLineEdit()
        self.recherche.setPlaceholderText("Rechercher un utilisateur (identifiant, prénom, nom, e-mail)…")
        self.recherche.setClearButtonEnabled(True)
        self.minuterie = QTimer(self)
        self.minuterie.setSingleShot(True)
        self.minuterie.setInterval(400)
        self.minuterie.timeout.connect(lambda: self.aller(1))
        self.recherche.textChanged.connect(lambda _t: self.minuterie.start())
        self.recherche.returnPressed.connect(lambda: self.aller(1))
        barre.addWidget(self.recherche, 1)
        self.btn_vue = bouton("Voir comme cet utilisateur…",
                              infobulle="Ce que l'utilisateur sélectionné voit et peut lancer")
        self.btn_vue.setIcon(icone("oeil", C["texte2"], 16))
        self.btn_vue.clicked.connect(self._vue_utilisateur)
        barre.addWidget(self.btn_vue)
        self.btn_copie = bouton("Copier ses droits vers…",
                                infobulle="Ajoute les droits de l'utilisateur sélectionné à un autre utilisateur")
        self.btn_copie.setIcon(icone("copier", C["texte2"], 16))
        self.btn_copie.clicked.connect(self._copier_droits)
        barre.addWidget(self.btn_copie)
        lay.addLayout(barre)

        split = QSplitter(Qt.Orientation.Vertical)
        split.setChildrenCollapsible(False)
        haut = QWidget()
        hl = QVBoxLayout(haut)
        hl.setContentsMargins(0, 6, 0, 6)
        self.arbre = arbre(["Identifiant", "Prénom", "Nom", "E-mail", "Type", "Source", "Dernière connexion"],
                           [170, 110, 120, 230, 160, 70])
        self.arbre.setSortingEnabled(False)
        self.arbre.currentItemChanged.connect(self._choisi)
        self.arbre.itemDoubleClicked.connect(lambda *_: self._vue_utilisateur())
        hl.addWidget(self.arbre, 1)
        self.pagination = BarrePagination(session.config, "pageSize", "utilisateur", "utilisateurs")
        self.pagination.pageDemandee.connect(self.aller)
        hl.addWidget(self.pagination)
        split.addWidget(haut)

        bas = QWidget()
        bl = QVBoxLayout(bas)
        bl.setContentsMargins(0, 6, 0, 0)
        self.titre_det = etiquette("Droits directs", "section")
        bl.addWidget(self.titre_det)
        self.equipes = etiquette("", "sousTitre", selectionnable=True)
        self.equipes.setWordWrap(True)
        bl.addWidget(self.equipes)
        self.arbre_roles = arbre(["Ressource", "Type", "Droit"], [380, 180])
        bl.addWidget(self.arbre_roles, 1)
        split.addWidget(bas)
        split.setSizes([480, 260])
        lay.addWidget(split, 1)
        self.etat = etiquette("", "discret")
        lay.addWidget(self.etat)
        self._maj_boutons()

    def focus_recherche(self):
        self.recherche.setFocus()
        self.recherche.selectAll()

    def actualiser(self):
        self.aller(self.page)

    def aller(self, page):
        page = max(1, page)
        self._gen += 1
        gen = self._gen
        params = {"page": page, "page_size": self.pagination.taille, "order_by": "username"}
        texte = self.recherche.text().strip()
        if texte:
            params["search"] = texte
        self.etat.setText("Chargement…")
        api = self.session.api

        def ok(res):
            if gen != self._gen:
                return
            self.page = page
            self.total = int(res.get("count") or 0)
            self._remplir(res.get("results", []))

        def ko(e):
            if gen != self._gen:
                return
            if isinstance(e, HttpError) and e.status == 404 and page > 1:
                self.aller(1)
                return
            self.etat.setText("")
            self.session.erreur(e, self, self.etat)
        lancer(lambda: api.get("users/", params), ok, ko)

    def _remplir(self, utilisateurs):
        self.arbre.clear()
        for u in utilisateurs:
            it = nouvel_item([u.get("username", ""), u.get("first_name", ""), u.get("last_name", ""),
                              u.get("email", ""), type_utilisateur(u), source_utilisateur(u),
                              fmt_date(u.get("last_login"), False) or "jamais"])
            if u.get("is_superuser"):
                it.setForeground(4, QBrush(QColor(C["err"])))
            elif u.get("is_system_auditor"):
                it.setForeground(4, QBrush(QColor(C["ambre"])))
            it.setData(0, Qt.ItemDataRole.UserRole, u)
            self.arbre.addTopLevelItem(it)
        self.pagination.maj(self.page, self.total)
        self.etat.setText("")
        if self.arbre.topLevelItemCount():
            self.arbre.setCurrentItem(self.arbre.topLevelItem(0))
        else:
            self.arbre_roles.clear()
            self.equipes.setText("")
            self.titre_det.setText("Aucun utilisateur trouvé")
        self._maj_boutons()

    def _courant(self):
        it = self.arbre.currentItem()
        return it.data(0, Qt.ItemDataRole.UserRole) if it else None

    def _maj_boutons(self):
        ok = self._courant() is not None
        self.btn_vue.setEnabled(ok)
        self.btn_copie.setEnabled(ok)

    def _choisi(self, item, _avant=None):
        self._maj_boutons()
        u = self._courant()
        if not u:
            return
        self._gen_det += 1
        gen = self._gen_det
        self.titre_det.setText("Droits directs de %s" % nom_complet(u))
        self.arbre_roles.clear()
        self.equipes.setText("Chargement…")
        api = self.session.api

        def travail():
            return api.tout("users/%d/roles/" % u["id"]), api.tout("users/%d/teams/" % u["id"])

        def ok(res):
            if gen != self._gen_det:
                return
            roles, equipes = res
            self.equipes.setText("Équipes : %s" % (", ".join(e.get("name", "") for e in equipes) or "aucune"))
            self.arbre_roles.setSortingEnabled(False)
            for r in roles:
                rtype, _rid, nom = infos_role(r)
                self.arbre_roles.addTopLevelItem(nouvel_item([nom or r.get("name", ""), type_fr(rtype) or "Système",
                                                              droit_fr(r.get("name", ""))]))
            self.arbre_roles.setSortingEnabled(True)
            self.arbre_roles.sortItems(1, Qt.SortOrder.AscendingOrder)
            if not roles:
                self.arbre_roles.addTopLevelItem(nouvel_item(["(aucun rôle direct)", "", ""]))

        def ko(e):
            if gen == self._gen_det:
                self.equipes.setText("")
                self.session.erreur(e, self, self.equipes)
        lancer(travail, ok, ko)

    def _vue_utilisateur(self):
        u = self._courant()
        if u:
            DialogueVueUtilisateur(self.session, u, self).exec()

    def _copier_droits(self):
        u = self._courant()
        if not u:
            return
        d = DialogueCopieDroits(self.session, u, self)
        d.exec()
        if d.modifie:
            self._choisi(self.arbre.currentItem())


# ======================================================================
# Vue 3 : projets et références GitLab
# ======================================================================

class VueProjets(QWidget):
    titre_vue = "Projets"
    titre_court = "Projets"
    FILTRES = [("Toutes les références", None), ("Sur un tag", "tag"), ("Sur une branche", "branche"),
               ("Branche par défaut", "defaut"), ("Sur un commit", "commit"), ("Manuels", "aucun")]

    def __init__(self, session, parent=None):
        QWidget.__init__(self, parent)
        self.session = session
        self.projets = []
        self.page = 1
        self._gen = 0
        self._gen_det = 0
        self._recherche_ou = True
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        barre = QHBoxLayout()
        self.recherche = QLineEdit()
        self.recherche.setPlaceholderText("Rechercher par projet, dépôt, tag ou branche…")
        self.recherche.setClearButtonEnabled(True)
        self.minuterie = QTimer(self)
        self.minuterie.setSingleShot(True)
        self.minuterie.setInterval(400)
        self.minuterie.timeout.connect(lambda: self.aller(1))
        self.recherche.textChanged.connect(lambda _t: self.minuterie.start())
        self.recherche.returnPressed.connect(lambda: self.aller(1))
        barre.addWidget(self.recherche, 1)
        self.filtre = QComboBox()
        for texte, _cle in self.FILTRES:
            self.filtre.addItem(texte)
        self.filtre.setToolTip("Le type de référence est calculé par l'outil : ce filtre s'applique à la page affichée")
        self.filtre.currentIndexChanged.connect(self._remplir)
        barre.addWidget(self.filtre)
        lay.addLayout(barre)
        split = QSplitter(Qt.Orientation.Vertical)
        split.setChildrenCollapsible(False)
        haut = QWidget()
        hl = QVBoxLayout(haut)
        hl.setContentsMargins(0, 6, 0, 0)
        self.arbre = arbre(["Projet", "Organisation", "Dépôt GitLab", "Référence sourcée", "Type",
                            "Révision", "Dernière mise à jour", "État"], [230, 110, 300, 170, 80, 90, 140])
        self.arbre.currentItemChanged.connect(self._choisi)
        hl.addWidget(self.arbre, 1)
        self.pagination = BarrePagination(session.config, "pageSizeProjets", "projet", "projets")
        self.pagination.pageDemandee.connect(self.aller)
        hl.addWidget(self.pagination)
        split.addWidget(haut)

        bas = QWidget()
        bl = QHBoxLayout(bas)
        bl.setContentsMargins(0, 6, 0, 0)
        gauche = QVBoxLayout()
        self.titre_det = etiquette("Sélectionnez un projet", "section")
        gauche.addWidget(self.titre_det)
        self.details = etiquette("", html_ok=True)
        self.details.setWordWrap(True)
        self.details.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.details.setAlignment(Qt.AlignmentFlag.AlignTop)
        gauche.addWidget(self.details, 1)
        bl.addLayout(gauche, 2)
        milieu = QVBoxLayout()
        milieu.addWidget(etiquette("Dernières mises à jour depuis GitLab", "section"))
        self.arbre_majs = arbre(["ID", "État", "Début", "Durée", "Référence", "Révision"], [70, 100, 130, 70, 110])
        self.arbre_majs.itemDoubleClicked.connect(self._ouvrir_maj)
        self.arbre_majs.setToolTip("Double-cliquez pour lire la sortie de la mise à jour")
        milieu.addWidget(self.arbre_majs, 1)
        bl.addLayout(milieu, 3)
        droite = QVBoxLayout()
        droite.addWidget(etiquette("Modèles qui utilisent ce projet", "section"))
        self.arbre_modeles = arbre(["Modèle", "Référence forcée"], [240])
        droite.addWidget(self.arbre_modeles, 1)
        bl.addLayout(droite, 2)
        split.addWidget(bas)
        split.setSizes([420, 300])
        lay.addWidget(split, 1)
        self.etat = etiquette("", "discret")
        lay.addWidget(self.etat)

    def focus_recherche(self):
        self.recherche.setFocus()
        self.recherche.selectAll()

    def actualiser(self):
        self.aller(self.page)

    def aller(self, page):
        page = max(1, page)
        self._gen += 1
        gen = self._gen
        self.etat.setText("Chargement des projets…")
        api = self.session.api
        params = {"page": page, "page_size": self.pagination.taille, "order_by": "name"}
        texte = self.recherche.text().strip()
        if texte:
            if self._recherche_ou:
                for champ in ("name", "scm_url", "scm_branch", "description"):
                    params["or__%s__icontains" % champ] = texte
            else:
                params["search"] = texte

        def travail():
            try:
                return api.get("projects/", params)
            except HttpError as e:
                if e.status != 400 or "search" in params or not texte:
                    raise
                # Filtre « or__ » refusé par ce serveur : recherche simple d'AAP (nom, description).
                self._recherche_ou = False
                p = {k: v for k, v in params.items() if not k.startswith("or__")}
                p["search"] = texte
                return api.get("projects/", p)

        def ok(res):
            if gen != self._gen:
                return
            self.page = page
            self.projets = res.get("results", [])
            self.pagination.maj(page, int(res.get("count") or 0))
            self._remplir()

        def ko(e):
            if gen != self._gen:
                return
            if isinstance(e, HttpError) and e.status == 404 and page > 1:
                self.aller(1)
                return
            self.etat.setText("")
            self.session.erreur(e, self, self.etat)
        lancer(travail, ok, ko)

    def _remplir(self, *_):
        filtre = ""
        genre = self.FILTRES[self.filtre.currentIndex()][1]
        courant = self.arbre.currentItem().data(0, Qt.ItemDataRole.UserRole)["id"] if self.arbre.currentItem() else None
        self.arbre.blockSignals(True)
        self.arbre.setSortingEnabled(False)
        self.arbre.clear()
        compte = {"tag": 0, "branche": 0, "defaut": 0, "commit": 0}
        a_choisir = None
        for p in self.projets:
            cle, libelle = type_reference(p.get("scm_branch"), p.get("scm_type"))
            if cle in compte:
                compte[cle] += 1
            if genre and cle != genre:
                continue
            texte = " ".join(str(p.get(k) or "") for k in ("name", "scm_url", "scm_branch", "scm_revision")).lower()
            if filtre and filtre not in texte:
                continue
            sf = p.get("summary_fields") or {}
            ref = nom_reference(p.get("scm_branch")) or ("(défaut du dépôt)" if cle == "defaut" else "")
            it = nouvel_item([p.get("name", ""), (sf.get("organization") or {}).get("name", ""),
                              depot_court(p.get("scm_url")), ref, libelle, (p.get("scm_revision") or "")[:10],
                              fmt_date(p.get("last_updated"), False), ""],
                             [None, None, None, None, None, None, p.get("last_updated") or "", None])
            it.setIcon(0, icone("projets", C["texte2"], 16))
            if cle == "tag":
                it.setForeground(3, QBrush(QColor(C["violet"])))
                it.setForeground(4, QBrush(QColor(C["violet"])))
                f = it.font(3)
                f.setBold(True)
                it.setFont(3, f)
            elif cle == "commit":
                it.setForeground(4, QBrush(QColor(C["ambre"])))
            item_statut(it, 7, p.get("status"))
            it.setToolTip(2, p.get("scm_url") or "")
            it.setData(0, Qt.ItemDataRole.UserRole, p)
            self.arbre.addTopLevelItem(it)
            if p.get("id") == courant:
                a_choisir = it
        self.arbre.setSortingEnabled(True)
        if a_choisir is not None:
            self.arbre.setCurrentItem(a_choisir)
        self.arbre.blockSignals(False)
        self.etat.setText("Sur cette page : %d projets affichés sur %d · %d sur un tag · %d sur une branche · %d sur "
                          "la branche par défaut · %d sur un commit" % (
                              self.arbre.topLevelItemCount(), len(self.projets), compte["tag"], compte["branche"],
                              compte["defaut"], compte["commit"]))

    def _choisi(self, item, _avant=None):
        if item is None:
            return
        p = item.data(0, Qt.ItemDataRole.UserRole)
        sf = p.get("summary_fields") or {}
        cle, libelle = type_reference(p.get("scm_branch"), p.get("scm_type"))
        self.titre_det.setText(p.get("name", ""))
        paires = [
            ("Dépôt", p.get("scm_url") or "(projet manuel)"),
            ("Référence sourcée", "%s : %s" % (libelle, nom_reference(p.get("scm_branch")) or "branche par défaut du dépôt")),
            ("Refspec", p.get("scm_refspec")), ("Révision", p.get("scm_revision")),
            ("Identifiant SCM", (sf.get("credential") or {}).get("name")),
            ("Mise à jour au lancement", "oui" if p.get("scm_update_on_launch") else "non"),
            ("Référence modifiable par les modèles", "oui" if p.get("allow_override") else "non"),
            ("Dernière mise à jour", fmt_date(p.get("last_updated"))),
            ("Dossier local", p.get("local_path")),
        ]
        if cle == "tag" and not (p.get("scm_branch") or "").startswith("refs/tags/"):
            paires.append(("Remarque", "tag déduit du nom de la référence (format de version)"))
        lignes = ["<tr><td style='color:%s;padding-right:10px'>%s</td><td>%s</td></tr>" % (
            C["texte3"], html.escape(k), html.escape(str(v))) for k, v in paires if v]
        self.details.setText("<table>%s</table>" % "".join(lignes))
        self.arbre_majs.clear()
        self.arbre_modeles.clear()
        self._gen_det += 1
        gen = self._gen_det
        api = self.session.api
        pid = p["id"]

        def travail():
            majs = api.get("projects/%d/project_updates/" % pid, {"order_by": "-id", "page_size": 10})
            try:
                modeles = api.tout("job_templates/", {"project": pid, "order_by": "name"}, maximum=500)
            except HttpError:
                modeles = []
            return majs.get("results", []), modeles

        def ok(res):
            if gen != self._gen_det:
                return
            majs, modeles = res
            self.arbre_majs.setSortingEnabled(False)
            for m in majs:
                it = nouvel_item([m.get("id"), "", fmt_date(m.get("started"), False), fmt_duree(m.get("elapsed")),
                                  nom_reference(m.get("scm_branch")) or "défaut", (m.get("scm_revision") or "")[:10]],
                                 [m.get("id"), None, m.get("started") or "", float(m.get("elapsed") or 0), None, None])
                item_statut(it, 1, m.get("status"))
                it.setData(0, Qt.ItemDataRole.UserRole, m)
                self.arbre_majs.addTopLevelItem(it)
            self.arbre_majs.setSortingEnabled(True)
            self.arbre_majs.sortItems(0, Qt.SortOrder.DescendingOrder)
            if not majs:
                vide = nouvel_item(["", "", "(aucune mise à jour%s)" % (" : projet manuel" if not p.get("scm_type") else ""),
                                    "", "", ""])
                vide.setFlags(Qt.ItemFlag.NoItemFlags)
                self.arbre_majs.addTopLevelItem(vide)
            for m in modeles:
                force = m.get("scm_branch") or ""
                it = nouvel_item([m.get("name", ""), nom_reference(force) if force else "(celle du projet)"])
                if force:
                    it.setForeground(1, QBrush(QColor(C["ambre"])))
                self.arbre_modeles.addTopLevelItem(it)
            if not modeles:
                self.arbre_modeles.addTopLevelItem(nouvel_item(["(aucun modèle)", ""]))

        def ko(e):
            if gen == self._gen_det:
                self.session.erreur(e, self, self.etat)
        lancer(travail, ok, ko)

    def _ouvrir_maj(self, item, _col):
        m = item.data(0, Qt.ItemDataRole.UserRole) if item else None
        if m:
            DialogueSortie(self.session, "project_update", m["id"], self).exec()


# ======================================================================
# Connexion et fenêtre principale
# ======================================================================

class DialogueConnexion(QDialog):
    """Adresse d'AAP + jeton. Le jeton n'est jamais enregistré."""

    def __init__(self, config, net, parent=None, reconnexion_msg=""):
        QDialog.__init__(self, parent)
        self.config = config
        self.net = net
        self.api = None
        self.moi = None
        self._occupe = False
        self.setWindowTitle("%s - connexion" % APP_NAME)
        self.setWindowIcon(icone("app"))
        self.setMinimumWidth(560)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 18)
        lay.setSpacing(10)
        haut = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(icone("app", taille=40).pixmap(40, 40))
        haut.addWidget(logo)
        textes = QVBoxLayout()
        textes.addWidget(etiquette(APP_NAME, "titre"))
        textes.addWidget(etiquette("Ansible Automation Platform (AWX / Tower) - version %s" % VERSION, "sousTitre"))
        haut.addLayout(textes, 1)
        lay.addLayout(haut)
        if reconnexion_msg:
            b = etiquette(reconnexion_msg, "bandeau")
            b.setWordWrap(True)
            lay.addWidget(b)
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        form.setVerticalSpacing(10)
        self.url = QLineEdit(config.get("url") or "")
        self.url.setPlaceholderText("https://aap.exemple.fr")
        form.addRow("Adresse d'AAP", self.url)
        ligne_jeton = QHBoxLayout()
        self.jeton = QLineEdit()
        self.jeton.setEchoMode(QLineEdit.EchoMode.Password)
        self.jeton.setPlaceholderText("Jeton d'accès personnel (OAuth2)")
        ligne_jeton.addWidget(self.jeton, 1)
        self.voir = bouton("Afficher", checkable=False)
        self.voir.clicked.connect(self._basculer_jeton)
        ligne_jeton.addWidget(self.voir)
        form.addRow("Jeton", ligne_jeton)
        lay.addLayout(form)
        aide = etiquette("Le jeton se crée dans AAP : Utilisateur › Jetons › Ajouter (portée « Écriture » pour "
                         "pouvoir copier des droits, « Lecture » suffit sinon). Il reste en mémoire et n'est "
                         "jamais enregistré sur le disque ; l'adresse, elle, est retenue pour la prochaine fois.",
                         "discret")
        aide.setWordWrap(True)
        lay.addWidget(aide)

        self.btn_avance = bouton("Avancé ▸", plat=True)
        self.btn_avance.clicked.connect(self._basculer_avance)
        lay.addWidget(self.btn_avance, 0, Qt.AlignmentFlag.AlignLeft)
        self.avance = QFrame()
        self.avance.setObjectName("carte")
        fa = QFormLayout(self.avance)
        fa.setContentsMargins(12, 10, 12, 10)
        ligne_ca = QHBoxLayout()
        self.ca = QLineEdit(chemin_court(config.get("caFile") or ""))
        self.ca.setPlaceholderText("facultatif : certificat de l'autorité d'entreprise (.pem)")
        ligne_ca.addWidget(self.ca, 1)
        parcourir = bouton("Parcourir…")
        parcourir.clicked.connect(self._choisir_ca)
        ligne_ca.addWidget(parcourir)
        fa.addRow("Certificat", ligne_ca)
        self.proxy_mode = QComboBox()
        self.proxy_mode.addItem("Automatique (réglages du système)", "auto")
        self.proxy_mode.addItem("Aucun", "aucun")
        self.proxy_mode.addItem("Adresse ci-dessous", "manuel")
        i = self.proxy_mode.findData(config.get("proxyMode"))
        self.proxy_mode.setCurrentIndex(max(0, i))
        fa.addRow("Proxy", self.proxy_mode)
        self.proxy = QLineEdit(config.get("proxy") or "")
        self.proxy.setPlaceholderText("http://proxy.exemple.fr:8080")
        fa.addRow("Adresse du proxy", self.proxy)
        auto = _PROXY_AUTO["url"]
        fa.addRow("", etiquette("Proxy détecté : %s" % (re.sub(r"//[^@/]*@", "//", auto) if auto else "aucun"),
                                "discret"))
        self.avance.hide()
        lay.addWidget(self.avance)

        self.erreur = etiquette("", "erreur")
        self.erreur.setWordWrap(True)
        lay.addWidget(self.erreur)
        bas = QHBoxLayout()
        # >>> DEMO
        self.btn_demo = bouton("Ouvrir la démo", infobulle="Données de test, aucune connexion réseau")
        self.btn_demo.clicked.connect(self._demo)
        bas.addWidget(self.btn_demo)
        # <<< DEMO
        bas.addStretch(1)
        annuler = bouton("Quitter")
        annuler.clicked.connect(self.reject)
        bas.addWidget(annuler)
        self.btn_ok = bouton("Se connecter", accent=True)
        self.btn_ok.setDefault(True)
        self.btn_ok.clicked.connect(self._connecter)
        bas.addWidget(self.btn_ok)
        lay.addLayout(bas)
        (self.jeton if self.url.text() else self.url).setFocus()

    def _basculer_jeton(self):
        cache = self.jeton.echoMode() == QLineEdit.EchoMode.Password
        self.jeton.setEchoMode(QLineEdit.EchoMode.Normal if cache else QLineEdit.EchoMode.Password)
        self.voir.setText("Masquer" if cache else "Afficher")

    def _basculer_avance(self):
        visible = not self.avance.isVisible()
        self.avance.setVisible(visible)
        self.btn_avance.setText("Avancé ▾" if visible else "Avancé ▸")
        self.adjustSize()

    def _choisir_ca(self):
        chemin, _f = QFileDialog.getOpenFileName(self, "Certificat d'entreprise", os.path.expanduser("~"),
                                                 "Certificats (*.pem *.crt *.cer);;Tous les fichiers (*)")
        if chemin:
            self.ca.setText(chemin_court(chemin))

    # >>> DEMO
    def _demo(self):
        self.api = DemoApi()
        self.moi = self.api.get("me/")["results"][0]
        self.accept()
    # <<< DEMO

    def _connecter(self):
        if self._occupe:
            return
        url = normaliser_url_aap(self.url.text())
        jeton = self.jeton.text().strip()
        if not url:
            self.erreur.setText("Indiquez l'adresse d'AAP.")
            return
        if not jeton:
            self.erreur.setText("Indiquez un jeton.")
            return
        if url.startswith("http://"):
            rep = QMessageBox.question(self, APP_NAME, "L'adresse est en http : le jeton circulera en clair sur le "
                                                       "réseau. Continuer ?",
                                       QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                       QMessageBox.StandardButton.No)
            if rep != QMessageBox.StandardButton.Yes:
                return
        ca = self.ca.text().strip()
        self.config.set("caFile", os.path.expanduser(ca) if ca else "")
        self.config.set("proxyMode", self.proxy_mode.currentData())
        self.config.set("proxy", self.proxy.text().strip())
        api = AapApi(url, jeton, self.net)
        self._occupe = True
        self.btn_ok.setEnabled(False)
        # >>> DEMO
        self.btn_demo.setEnabled(False)
        # <<< DEMO
        self.erreur.setStyleSheet("color:%s" % C["texte2"])
        self.erreur.setText("Connexion à %s…" % api.hote)

        def ok(moi):
            self._occupe = False
            self.api, self.moi = api, moi
            self.config.set("url", url)
            self.config.enregistrer()
            self.accept()

        def ko(e):
            self._occupe = False
            self.btn_ok.setEnabled(True)
            # >>> DEMO
            self.btn_demo.setEnabled(True)
            # <<< DEMO
            self.erreur.setStyleSheet("")
            self.erreur.setText(message_erreur(e))
            if isinstance(e, HttpError) and e.status in (401, 403):
                # Le serveur AAP a répondu : l'adresse est bonne, seul le jeton pose problème.
                self.config.set("url", url)
                self.config.enregistrer()
        lancer(api.detecter, ok, ko)


class FenetrePrincipale(QMainWindow):
    def __init__(self, config, net, api, moi):
        QMainWindow.__init__(self)
        self.config = config
        self.net = net
        self.session = Session(api, moi, config)
        self.session.jetonRefuse.connect(self._jeton_refuse)
        self.deconnexion_demandee = False
        self._reconnexion_en_cours = False
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(icone("app"))
        self.resize(1440, 900)
        geo = config.get("geometrie")
        if geo:
            try:
                import base64
                self.restoreGeometry(base64.b64decode(geo))
            except Exception:
                pass

        central = QWidget()
        cl = QVBoxLayout(central)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)
        entete = QFrame()
        entete.setObjectName("entete")
        el = QHBoxLayout(entete)
        el.setContentsMargins(16, 10, 16, 10)
        el.setContentsMargins(12, 6, 16, 6)
        el.setSpacing(6)
        logo = QLabel()
        logo.setPixmap(icone("app", taille=26).pixmap(26, 26))
        logo.setToolTip("%s %s" % (APP_NAME, VERSION))
        el.addWidget(logo)
        el.addSpacing(8)
        self.vues = [VueModeles(self.session), VueUtilisateurs(self.session), VueProjets(self.session)]
        self.boutons_vues = []
        for k, (vue, ic) in enumerate(zip(self.vues, ("modeles", "utilisateurs", "projets"))):
            b = QToolButton()
            b.setObjectName("ongletVue")
            b.setText(vue.titre_court)
            b.setIcon(icone(ic, C["accent"], 24))
            b.setIconSize(QSize(24, 24))
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            b.setCheckable(True)
            b.setAutoExclusive(True)
            b.setFixedSize(96, 58)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setToolTip("%s (Ctrl+%d)" % (vue.titre_vue, k + 1))
            b.clicked.connect(lambda _c=False, k=k: self.aller_vue(k))
            el.addWidget(b)
            self.boutons_vues.append(b)
        el.addStretch(1)
        # >>> DEMO
        self.badge = etiquette("DÉMO", "badgeDemo")
        self.badge.setToolTip("Données de test : aucune connexion à un vrai AAP")
        el.addWidget(self.badge, 0, Qt.AlignmentFlag.AlignVCenter)
        # <<< DEMO
        self.connexion = etiquette("", "sousTitre")
        el.addWidget(self.connexion)
        b_act = bouton("Actualiser", infobulle="Recharger la vue (F5)")
        b_act.setIcon(icone("actualiser", C["texte2"], 16))
        b_act.clicked.connect(self.actualiser)
        el.addWidget(b_act)
        b_dec = bouton("Déconnexion")
        b_dec.setIcon(icone("deconnexion", C["texte2"], 16))
        b_dec.clicked.connect(self.deconnecter)
        el.addWidget(b_dec)
        cl.addWidget(entete)

        self.pile = QStackedWidget()
        for vue in self.vues:
            conteneur = QWidget()
            lc = QVBoxLayout(conteneur)
            lc.setContentsMargins(12, 10, 12, 6)
            lc.addWidget(vue)
            self.pile.addWidget(conteneur)
        cl.addWidget(self.pile, 1)
        self.setCentralWidget(central)
        self.index_vue = -1
        self._charges = set()
        self._menus()
        self.statusBar().addPermanentWidget(etiquette("%s %s · %s" % (APP_NAME, VERSION, VERSION_DATE), "discret"))
        self._maj_connexion()
        self.aller_vue(0)

    def aller_vue(self, k):
        self.boutons_vues[k].setChecked(True)
        self._vue_changee(k)

    def _action(self, menu, texte, raccourci, fn):
        a = QAction(texte, self)
        if raccourci:
            a.setShortcut(QKeySequence(raccourci))
        a.setMenuRole(QAction.MenuRole.NoRole)
        a.triggered.connect(fn)
        menu.addAction(a)
        return a

    def _menus(self):
        mb = self.menuBar()
        m = mb.addMenu("Fichier")
        self._action(m, "Changer de jeton…", "", lambda: self._jeton_refuse(""))
        self._action(m, "Déconnexion", "", self.deconnecter)
        m.addSeparator()
        self._action(m, "Quitter", "Ctrl+Q", self.close)
        m = mb.addMenu("Affichage")
        for k, vue in enumerate(self.vues):
            self._action(m, vue.titre_vue, "Ctrl+%d" % (k + 1), lambda _c=False, k=k: self.aller_vue(k))
        m.addSeparator()
        self._action(m, "Actualiser", "F5", self.actualiser)
        self._action(m, "Rechercher", "Ctrl+F", lambda: self._vue_courante().focus_recherche())
        self._action(m, "Erreurs seulement (sortie)", "Ctrl+E", self._basculer_erreurs)
        m = mb.addMenu("Aide")
        self._action(m, "À propos de %s" % APP_NAME, "", self._a_propos)

    def _vue_courante(self):
        return self.vues[max(0, self.index_vue)]

    def _vue_changee(self, k):
        if k < 0:
            return
        self.index_vue = k
        self.pile.setCurrentIndex(k)
        self.setWindowTitle("%s - %s" % (APP_NAME, self.vues[k].titre_vue))
        if k not in self._charges:
            self._charges.add(k)
            self.vues[k].actualiser()

    def _basculer_erreurs(self):
        if self.index_vue != 0:
            self.aller_vue(0)
        self.vues[0].basculer_erreurs()

    def actualiser(self):
        self._vue_courante().actualiser()

    def _maj_connexion(self):
        api, moi = self.session.api, self.session.moi
        # >>> DEMO
        self.badge.setVisible(api.demo)
        # <<< DEMO
        version = (" · AAP %s" % api.version) if api.version else ""
        self.connexion.setText("%s @ %s%s" % (moi.get("username", "?"), api.hote, version))
        self.statusBar().showMessage("Connecté à %s%s" % (api.hote, " (données de démonstration)" if api.demo else ""))

    def _jeton_refuse(self, message):
        if self._reconnexion_en_cours:
            return
        self._reconnexion_en_cours = True
        try:
            # >>> DEMO
            if self.session.api.demo:
                QMessageBox.information(self, APP_NAME, "Mode démo : pas de jeton à changer. "
                                                        "Utilisez « Déconnexion » pour vous connecter à un vrai AAP.")
                return
            # <<< DEMO
            d = DialogueConnexion(self.config, self.net, self,
                                  reconnexion_msg=message or "Saisissez un nouveau jeton.")
            # >>> DEMO
            d.btn_demo.hide()
            # <<< DEMO
            if d.exec() == QDialog.DialogCode.Accepted and d.api is not None and not d.api.demo:
                self.session.api, self.session.moi = d.api, d.moi
                self._maj_connexion()
                self._charges = {self.index_vue}
                self.actualiser()
        finally:
            self._reconnexion_en_cours = False

    def deconnecter(self):
        self.deconnexion_demandee = True
        self.close()

    def _a_propos(self):
        QMessageBox.about(self, APP_NAME, "%s\n\n%s\n\nConsole d'administration d'Ansible Automation Platform.\n"
                                          "Jeton en mémoire seulement ; certificats toujours vérifiés."
                          % (version_details(), verifier_integrite()[1]))

    def closeEvent(self, ev):
        try:
            import base64
            self.config.set("geometrie", base64.b64encode(bytes(self.saveGeometry())).decode("ascii"))
            self.config.enregistrer()
        except Exception:
            pass
        QMainWindow.closeEvent(self, ev)


def avertir_si_abime(parent):
    etat, msg = verifier_integrite()
    if etat in ("modifie", "illisible"):
        QMessageBox.warning(parent, APP_NAME, "%s\n\nRecopiez le fichier livré en entier, ou lancez\n"
                                              "python3 %s --tamponner\naprès une modification voulue."
                            % (msg, os.path.basename(os.path.abspath(__file__))))


def main():
    # Avant le verrou : certificats du trousseau Mac et proxy du système.
    exporter_certificats_mac()
    detecter_proxy()
    installer_verrou()

    app = QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(ORG_NAME)
    apply_theme(app)
    app.setWindowIcon(icone("app"))
    config = Config()
    net = Network(config)
    averti = False
    # >>> DEMO
    demo = "--demo" in sys.argv[1:]
    # <<< DEMO
    while True:
        api = moi = None
        # >>> DEMO
        if demo:
            api = DemoApi()
            moi = api.get("me/")["results"][0]
            demo = False
        # <<< DEMO
        if api is None:
            d = DialogueConnexion(config, net)
            if d.exec() != QDialog.DialogCode.Accepted or d.api is None:
                return 0
            api, moi = d.api, d.moi
        fen = FenetrePrincipale(config, net, api, moi)
        fen.show()
        if not averti:
            averti = True
            QTimer.singleShot(500, lambda: avertir_si_abime(fen))
        app.exec()
        if not fen.deconnexion_demandee:
            return 0
        fen.deleteLater()


if __name__ == "__main__":
    sys.exit(main())
