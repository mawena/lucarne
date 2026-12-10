"""Écran dédié : ``lucarne --ecran-dedie`` réserve un écran auprès de GNOME et y affiche la carte directement.

GNOME garde les autres écrans et la session continue. L'écran choisi est retiré du bureau puis « loué » par le
protocole Wayland ``wp_drm_lease_device_v1`` (bail DRM) : GNOME nous passe un descripteur DRM qui ne commande que
cet écran, et GStreamer (kmssink) y pose les images de la carte sans compositeur, comme en mode console.

Étapes :
1. D-Bus ``org.gnome.Mutter.DisplayConfig`` : on retire l'écran des écrans logiques et on le déclare « à louer »
   (propriété ``monitors-for-lease`` d'``ApplyMonitorsConfig``, configuration temporaire) ;
2. Wayland : on demande le bail sur ce connecteur ; il dure tant que la connexion reste ouverte ;
3. GStreamer : ``v4l2src ! kmssink fd=<bail> connector-id=<id>`` ; le son passe par pw-loopback ;
4. à l'arrêt (Ctrl+C, SIGTERM, erreur) : la configuration d'origine est remise. Elle est aussi gardée dans
   ``$XDG_RUNTIME_DIR/lucarne-ecran-dedie.json`` pour la remettre au lancement suivant si le processus a été tué.
"""
from dataclasses import dataclass
import array
import json
import os
import select
import signal
import socket
import struct
import subprocess
import sys
import time

from . import appareils
from .commandes import commande_son
from .config import Reglages

AIDE = """\
Utilisation : lucarne --ecran-dedie [options]

Affiche la carte de capture sur un écran réservé, pendant que GNOME garde les autres écrans :
l'écran choisi quitte le bureau et Lucarne y affiche l'image directement (bail DRM), avec le
moins de retard possible. Sans --ecran, Lucarne demande quel écran utiliser.

Options :
  --ecran NOM   connecteur de l'écran à réserver, par exemple HDMI-1
  --carte NOM   carte à utiliser (sinon celle des réglages, sinon la première trouvée)
  --mode CLE    mode à utiliser, par exemple yuyv422-1920x1080-60 (sinon celui des réglages)
  --sans-son    l'image seule, sans pw-loopback
  --lister      liste les écrans et s'arrête
  --retablir    remet les écrans comme avant si un arrêt brutal les a laissés réservés
  -h, --aide    affiche cette aide

Pour arrêter : Ctrl+C dans le terminal (le clavier ne va pas à l'écran réservé).
L'écran revient alors au bureau.
"""

BUS = "org.gnome.Mutter.DisplayConfig"
CHEMIN = "/org/gnome/Mutter/DisplayConfig"
SIGNATURE_CONFIG = "(uua(iiduba(ssa{sv}))a{sv})"
METHODE_TEMPORAIRE = 1
ATTENTE_BAIL_S = 5
ATTENTE_ARRET_S = 2
ATTENTE_RETOUR_S = 5
AMORCE_S = 1

# Nom du format de Lucarne -> caps GStreamer de v4l2src
CAPS_FORMATS = {"yuyv422": "video/x-raw,format=YUY2", "nv12": "video/x-raw,format=NV12", "mjpeg": "image/jpeg"}


class ErreurEcran(Exception):
    pass


class ErreurOptions(Exception):
    pass


@dataclass(frozen=True)
class Ecran:
    connecteur: str     # « HDMI-1 »
    nom: str            # « Dell Inc. 21" »
    actif: bool         # allumé dans le bureau
    integre: bool       # écran du portable

    @property
    def libelle(self):
        return f"{self.nom} ({self.connecteur})"


# --- D-Bus : écrans de GNOME ---------------------------------------------------------------------------------------

def _appeler(methode, parametres=None):
    try:
        from gi.repository import Gio
        bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        return bus.call_sync(BUS, CHEMIN, BUS, methode, parametres, None, 0, -1, None).unpack()
    except Exception as e:      # GLib.Error, bus absent…
        raise ErreurEcran(f"GNOME ne répond pas ({getattr(e, 'message', e)}).") from e


def etat():
    """(série, écrans, écrans logiques, propriétés) de GetCurrentState."""
    return _appeler("GetCurrentState")


def ecrans_depuis_etat(ecrans, logiques):
    actifs = {m[0] for lm in logiques for m in lm[5]}
    resultat = []
    for (spec, _modes, props) in ecrans:
        connecteur = spec[0]
        nom = props.get("display-name") or " ".join(p for p in spec[1:3] if p) or connecteur
        resultat.append(Ecran(connecteur, nom, connecteur in actifs, bool(props.get("is-builtin"))))
    return resultat


def lister_ecrans():
    _serie, ecrans, logiques, _props = etat()
    return ecrans_depuis_etat(ecrans, logiques)


def _modes_courants(ecrans):
    """Connecteur -> identifiant du mode courant (ou préféré, pour un écran éteint)."""
    modes = {}
    for (spec, liste, _p) in ecrans:
        choix = ([m[0] for m in liste if m[6].get("is-current")]
                 or [m[0] for m in liste if m[6].get("is-preferred")] or [m[0] for m in liste])
        if choix:
            modes[spec[0]] = choix[0]
    return modes


def config_sans(logiques, modes, connecteur):
    """Écrans logiques sans ``connecteur``, recalés en (0, 0), avec un écran principal (exigences de mutter)."""
    nouveaux = []
    for (x, y, echelle, rotation, principal, moniteurs, *_reste) in logiques:
        garde = [(m[0], modes[m[0]], {}) for m in moniteurs if m[0] != connecteur]
        if garde:
            nouveaux.append([x, y, echelle, rotation, principal, garde])
    if not nouveaux:
        raise ErreurEcran("il faut au moins un autre écran allumé : GNOME doit en garder un.")
    mx = min(l[0] for l in nouveaux)
    my = min(l[1] for l in nouveaux)
    for l in nouveaux:
        l[0] -= mx
        l[1] -= my
    _un_principal(nouveaux)
    return [tuple(l) for l in nouveaux]


def _un_principal(logiques):
    """Garde exactement un écran principal (le premier marqué, sinon le premier) : mutter refuse zéro ou plusieurs."""
    vu = False
    for l in logiques:
        l[4] = bool(l[4]) and not vu
        vu = vu or l[4]
    if logiques and not vu:
        logiques[0][4] = True


def resume_logiques(logiques):
    """Forme JSON des écrans logiques : [x, y, échelle, rotation, principal, [connecteurs]]."""
    return [[lm[0], lm[1], lm[2], lm[3], lm[4], [m[0] for m in lm[5]]] for lm in logiques]


def config_depuis_resume(resume, modes):
    config = [[x, y, ech, rot, pr, [(c, modes[c], {}) for c in conns if c in modes]]
              for (x, y, ech, rot, pr, conns) in resume]
    config = [l for l in config if l[5]]
    _un_principal(config)
    return [tuple(l) for l in config]


def _appliquer(serie, config, proprietes=None):
    from gi.repository import GLib
    _appeler("ApplyMonitorsConfig",
             GLib.Variant(SIGNATURE_CONFIG, (serie, METHODE_TEMPORAIRE, config, proprietes or {})))


def chemin_sauvegarde(environ=None):
    environ = os.environ if environ is None else environ
    base = environ.get("XDG_RUNTIME_DIR") or "/tmp"
    return os.path.join(base, "lucarne-ecran-dedie.json")


def reserver(connecteur):
    """Retire l'écran du bureau et le déclare « à louer ». Renvoie le résumé de la configuration d'origine."""
    from gi.repository import GLib
    serie, ecrans, logiques, _p = etat()
    specs = {e[0][0]: e[0] for e in ecrans}
    if connecteur not in specs:
        raise ErreurEcran(f"écran « {connecteur} » introuvable. Écrans : " + ", ".join(specs))
    config = config_sans(logiques, _modes_courants(ecrans), connecteur)
    resume = resume_logiques(logiques)
    with open(chemin_sauvegarde(), "w", encoding="utf-8") as f:
        json.dump(resume, f)
    _appliquer(serie, config, {"monitors-for-lease": GLib.Variant("a(ssss)", [specs[connecteur]])})
    return resume


def _manquants(resume, ecrans):
    """Connecteurs du résumé que GNOME ne propose pas encore (absents ou toujours « à louer »)."""
    prets = {spec[0] for (spec, _modes, props) in ecrans if not props.get("is-for-lease")}
    return {c for (*_r, conns) in resume for c in conns} - prets


def attendre_retour(resume, delai=ATTENTE_RETOUR_S, pause=0.2):
    """Juste après la fin du bail, GNOME n'a pas encore repris l'écran : sans cette attente, il serait
    omis de la configuration remise et resterait noir, hors du bureau. Renvoie (série, écrans)."""
    fin = time.monotonic() + delai
    while True:
        serie, ecrans, _l, _p = etat()
        if not _manquants(resume, ecrans) or time.monotonic() >= fin:
            return serie, ecrans
        time.sleep(pause)


def retablir(resume=None):
    """Remet la configuration d'origine (celle passée, sinon celle sauvegardée). Vrai si quelque chose a été remis."""
    chemin = chemin_sauvegarde()
    if resume is None:
        try:
            with open(chemin, encoding="utf-8") as f:
                resume = json.load(f)
        except (OSError, ValueError):
            return False
    serie, ecrans = attendre_retour(resume)
    _appliquer(serie, config_depuis_resume(resume, _modes_courants(ecrans)))
    try:
        os.remove(chemin)
    except OSError:
        pass
    return True


# --- Wayland : bail DRM (wp_drm_lease_device_v1), écrit à la main --------------------------------------------------

def chaine_wayland(texte):
    b = texte.encode() + b"\0"
    return struct.pack("<I", len(b)) + b + b"\0" * (-len(b) % 4)


def lire_chaine(donnees, position=0):
    """(texte, position suivante) d'une chaîne Wayland."""
    longueur, = struct.unpack_from("<I", donnees, position)
    texte = donnees[position + 4:position + 4 + max(longueur - 1, 0)].decode(errors="replace")
    return texte, position + 4 + longueur + (-longueur % 4)


def message_wayland(objet, opcode, charge=b""):
    return struct.pack("<II", objet, ((8 + len(charge)) << 16) | opcode) + charge


def decouper_messages(tampon):
    """(liste de (objet, opcode, charge), reste du tampon)."""
    messages = []
    while len(tampon) >= 8:
        objet, mot = struct.unpack_from("<II", tampon)
        taille = mot >> 16
        if taille < 8 or len(tampon) < taille:
            break
        messages.append((objet, mot & 0xFFFF, tampon[8:taille]))
        tampon = tampon[taille:]
    return messages, tampon


class Bail:
    """Connexion Wayland qui tient le bail : le fermer rend l'écran à GNOME."""

    def __init__(self, environ=None):
        environ = os.environ if environ is None else environ
        nom = environ.get("WAYLAND_DISPLAY") or "wayland-0"
        chemin = nom if os.path.isabs(nom) else os.path.join(environ.get("XDG_RUNTIME_DIR", ""), nom)
        self.prise = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            self.prise.connect(chemin)
        except OSError as e:
            self.prise.close()
            raise ErreurEcran(f"pas de bureau Wayland joignable ({e}).") from e
        self.suivant = 2
        self.tampon = b""
        self.fds = []
        self.fd = None              # descripteur DRM du bail
        self.connecteur_id = None   # identifiant KMS du connecteur loué
        self.objet_bail = None
        self.fini = False

    def _nouvel(self):
        i = self.suivant
        self.suivant += 1
        return i

    def _envoyer(self, objet, opcode, charge=b""):
        self.prise.sendall(message_wayland(objet, opcode, charge))

    def _lire(self, delai=None):
        if delai is not None and not select.select([self.prise], [], [], delai)[0]:
            return []
        fds = array.array("i")
        donnees, annexes, _d, _a = self.prise.recvmsg(65536, socket.CMSG_LEN(28 * fds.itemsize))
        if not donnees:
            raise ErreurEcran("GNOME a fermé la connexion Wayland.")
        for niveau, type_, d in annexes:
            if niveau == socket.SOL_SOCKET and type_ == socket.SCM_RIGHTS:
                fds.frombytes(d[:len(d) - len(d) % fds.itemsize])
        self.fds += list(fds)
        messages, self.tampon = decouper_messages(self.tampon + donnees)
        for objet, opcode, charge in messages:
            if objet == 1 and opcode == 0:      # wl_display.error
                _o, _code = struct.unpack_from("<II", charge)
                raise ErreurEcran(f"erreur Wayland : {lire_chaine(charge, 8)[0]}")
        return messages

    def _aller_retour(self, traiter):
        """wl_display.sync puis traite les messages jusqu'au callback."""
        rappel = self._nouvel()
        self._envoyer(1, 0, struct.pack("<I", rappel))
        while True:
            for objet, opcode, charge in self._lire(ATTENTE_BAIL_S) or self._delai():
                if objet == rappel:
                    return
                traiter(objet, opcode, charge)

    @staticmethod
    def _delai():
        raise ErreurEcran("GNOME ne répond pas sur Wayland.")

    def connecteurs(self):
        """Connecteurs proposés à la location : {objet: {nom, description, id}} ; garde l'appareil pour louer."""
        registre = self._nouvel()
        self._envoyer(1, 1, struct.pack("<I", registre))
        globaux = []

        def global_(objet, opcode, charge):
            if objet == registre and opcode == 0:
                nom, = struct.unpack_from("<I", charge)
                interface, pos = lire_chaine(charge, 4)
                version, = struct.unpack_from("<I", charge, pos)
                globaux.append((nom, interface, version))
        self._aller_retour(global_)
        appareils_bail = [g for g in globaux if g[1] == "wp_drm_lease_device_v1"]
        if not appareils_bail:
            raise ErreurEcran("GNOME ne propose pas de bail DRM (wp_drm_lease_device_v1 absent).")
        proposes = {}
        for nom, interface, _version in appareils_bail:
            appareil = self._nouvel()
            self._envoyer(registre, 0, struct.pack("<I", nom) + chaine_wayland(interface)
                          + struct.pack("<II", 1, appareil))
            fini = []

            def evenement(objet, opcode, charge, appareil=appareil, fini=fini):
                if objet == appareil:
                    if opcode == 0:             # drm_fd : inutile ici, on le ferme
                        os.close(self.fds.pop(0))
                    elif opcode == 1:           # connector
                        nouveau, = struct.unpack_from("<I", charge)
                        proposes[nouveau] = {"appareil": appareil}
                    elif opcode == 2:           # done
                        fini.append(True)
                elif objet in proposes:
                    if opcode in (0, 1):
                        proposes[objet]["nom" if opcode == 0 else "description"] = lire_chaine(charge)[0]
                    elif opcode == 2:
                        proposes[objet]["id"], = struct.unpack_from("<I", charge)
            while not fini:
                self._aller_retour(evenement)
        return proposes

    def louer(self, connecteur, attente=ATTENTE_BAIL_S):
        """Loue le connecteur (nom « HDMI-1 »). GNOME peut mettre un instant à le proposer : on réessaie."""
        fin = time.monotonic() + attente
        while True:
            proposes = self.connecteurs()
            choix = [o for o, v in proposes.items() if v.get("nom") == connecteur]
            if choix:
                break
            if time.monotonic() > fin:
                raise ErreurEcran(f"GNOME ne propose pas l'écran {connecteur} à la location.")
            time.sleep(0.3)
        objet = choix[0]
        requete = self._nouvel()
        self._envoyer(proposes[objet]["appareil"], 0, struct.pack("<I", requete))
        self._envoyer(requete, 0, struct.pack("<I", objet))
        self.objet_bail = self._nouvel()
        self._envoyer(requete, 1, struct.pack("<I", self.objet_bail))
        fin = time.monotonic() + attente
        while self.fd is None:
            if time.monotonic() > fin:
                raise ErreurEcran("le bail n'est pas arrivé.")
            for o, opcode, _c in self._lire(0.5):
                if o == self.objet_bail and opcode == 0:
                    self.fd = self.fds.pop(-1)
                elif o == self.objet_bail and opcode == 1:
                    raise ErreurEcran("GNOME a refusé le bail.")
        self.connecteur_id = proposes[objet]["id"]
        return self.fd, self.connecteur_id

    def surveiller(self):
        """À appeler de temps en temps : faux si GNOME a repris l'écran (événement finished)."""
        for o, opcode, _c in self._lire(0):
            if o == self.objet_bail and opcode == 1:
                self.fini = True
        return not self.fini

    def fermer(self):
        if self.fd is not None:
            try:
                os.close(self.fd)
            except OSError:
                pass
            self.fd = None
        for fd in self.fds:
            try:
                os.close(fd)
            except OSError:
                pass
        self.fds = []
        self.prise.close()


# --- Image : GStreamer vers l'écran loué ---------------------------------------------------------------------------

def description_pipeline(chemin, mode, connecteur_id):
    """Pipeline GStreamer de la carte vers kmssink, sans tampon ni attente (sync=false, skip-vsync)."""
    source = f"v4l2src device={chemin} io-mode=mmap"
    if mode is not None:
        caps = f"{CAPS_FORMATS[mode.format]},width={mode.largeur},height={mode.hauteur}," \
               f"framerate={mode.ips.numerator}/{mode.ips.denominator}"
        source += f" ! {caps}"
        if mode.compresse:
            source += " ! jpegdec"
    # Le plan principal loué n'accepte pas le YUY2 ni l'I420 (kmssink ne pose aucune image : écran noir) :
    # conversion en BGRx, réparties sur tous les cœurs.
    return (f"{source} ! queue max-size-buffers=1 leaky=downstream ! "
            f"videoconvert n-threads=0 ! video/x-raw,format=BGRx ! "
            f"kmssink name=sortie connector-id={connecteur_id} can-scale=true skip-vsync=true sync=false")


def commande(connecteur, carte=None, mode=None, sans_son=False):
    """Commande du sous-processus pour l'interface : tourne jusqu'à SIGTERM, puis rend l'écran à GNOME."""
    lanceur = os.path.realpath(sys.argv[0]) if sys.argv and sys.argv[0] else "lucarne"
    argv = [sys.executable, lanceur, "--ecran-dedie", "--ecran", connecteur]
    if carte:
        argv += ["--carte", carte]
    if mode:
        argv += ["--mode", mode]
    if sans_son:
        argv.append("--sans-son")
    return argv


# --- Ligne de commande ---------------------------------------------------------------------------------------------

def analyser(argv):
    options = {"ecran": None, "carte": None, "mode": None, "sans_son": False, "lister": False,
               "retablir": False, "aide": False}
    arguments = list(argv)
    while arguments:
        arg = arguments.pop(0)
        if arg in ("-h", "--aide", "--help"):
            options["aide"] = True
        elif arg in ("--sans-son", "--lister", "--retablir"):
            options[arg[2:].replace("-", "_")] = True
        elif arg in ("--ecran", "--carte", "--mode") or arg.startswith(("--ecran=", "--carte=", "--mode=")):
            nom, egal, valeur = arg.partition("=")
            if not egal:
                if not arguments:
                    raise ErreurOptions(f"il manque une valeur après {nom}")
                valeur = arguments.pop(0)
            options[nom[2:]] = valeur
        else:
            raise ErreurOptions(f"option inconnue : {arg}")
    return options


def demander_ecran(ecrans, dernier="", entree=input, sortie=sys.stderr):
    """Demande dans le terminal quel écran réserver. Renvoie le connecteur, ou None si abandon."""
    actifs = [e for e in ecrans if e.actif]
    if len(actifs) < 2:
        raise ErreurEcran("il faut au moins deux écrans allumés : GNOME doit en garder un.")
    defaut = next((i for i, e in enumerate(actifs) if e.connecteur == dernier),
                  next((i for i, e in enumerate(actifs) if not e.integre), 0))
    print("Quel écran réserver pour Lucarne ?", file=sortie)
    for i, e in enumerate(actifs):
        print(f"  {i + 1}. {e.libelle}" + ("  (par défaut)" if i == defaut else ""), file=sortie)
    while True:
        try:
            reponse = entree(f"Numéro [{defaut + 1}] : ").strip()
        except EOFError:
            return None
        if not reponse:
            return actifs[defaut].connecteur
        if reponse.isdigit() and 1 <= int(reponse) <= len(actifs):
            return actifs[int(reponse) - 1].connecteur
        print(f"Réponds par un numéro de 1 à {len(actifs)}.", file=sortie)


def _erreur(texte):
    print(f"lucarne --ecran-dedie : {texte}", file=sys.stderr)
    return 1


def _sigterm(_signum, _frame):
    raise KeyboardInterrupt


def description_amorce(connecteur_id):
    """Image noire brève posée avant la capture (voir amorcer)."""
    return ("videotestsrc pattern=black ! video/x-raw,format=BGRx,width=1920,height=1080,framerate=30/1 ! "
            f"kmssink name=sortie connector-id={connecteur_id} can-scale=true skip-vsync=true sync=false")


def amorcer(Gst, bail, duree=AMORCE_S):
    """Le premier kmssink ouvert sur un écran fraîchement loué règle le mode mais ne pose jamais
    d'image (écran noir, sans erreur) ; le suivant marche. On en ouvre donc un brièvement d'abord."""
    amorce = Gst.parse_launch(description_amorce(bail.connecteur_id))
    amorce.get_by_name("sortie").set_property("fd", bail.fd)
    amorce.set_state(Gst.State.PLAYING)
    try:
        time.sleep(duree)
    finally:
        amorce.set_state(Gst.State.NULL)


def afficher(bail, carte, mode, avec_performance):
    """Lit la carte vers l'écran loué jusqu'à Ctrl+C, SIGTERM, erreur ou reprise de l'écran par GNOME."""
    import gi
    gi.require_version("Gst", "1.0")
    from gi.repository import Gst
    Gst.init(None)
    if Gst.ElementFactory.find("kmssink") is None:
        raise ErreurEcran("kmssink manque : sudo apt install gstreamer1.0-plugins-bad")
    amorcer(Gst, bail)
    pipeline = Gst.parse_launch(description_pipeline(carte.chemin, mode, bail.connecteur_id))
    pipeline.get_by_name("sortie").set_property("fd", bail.fd)
    if avec_performance:
        from .console import _tenir_performance
        _tenir_performance()
    bus = pipeline.get_bus()
    pipeline.set_state(Gst.State.PLAYING)
    try:
        while bail.surveiller():
            message = bus.timed_pop_filtered(250 * Gst.MSECOND, Gst.MessageType.ERROR | Gst.MessageType.EOS)
            if message is None:
                continue
            if message.type == Gst.MessageType.ERROR:
                erreur, _detail = message.parse_error()
                raise ErreurEcran(f"GStreamer : {erreur.message}")
            raise ErreurEcran("la carte a cessé d'envoyer des images.")
        print("GNOME a repris l'écran.", file=sys.stderr)
    finally:
        pipeline.set_state(Gst.State.NULL)


def main(argv):
    try:
        options = analyser(argv)
    except ErreurOptions as e:
        return _erreur(f"{e} (voir lucarne --ecran-dedie --aide)")
    if options["aide"]:
        print(AIDE, end="")
        return 0
    signal.signal(signal.SIGTERM, _sigterm)
    try:
        if options["retablir"]:
            print("Écrans remis comme avant." if retablir() else "Rien à remettre.", file=sys.stderr)
            return 0
        try:
            if retablir():
                print("Écrans laissés réservés par un arrêt brutal : remis comme avant.", file=sys.stderr)
                time.sleep(1)
        except ErreurEcran as e:    # sauvegarde périmée ou refusée : on l'oublie et on continue
            print(f"Ancienne disposition des écrans ignorée : {e}", file=sys.stderr)
            try:
                os.remove(chemin_sauvegarde())
            except OSError:
                pass
        ecrans = lister_ecrans()
        if options["lister"]:
            for e in ecrans:
                print(f"{e.connecteur}\t{e.nom}" + ("" if e.actif else "\t(éteint)"))
            return 0
        reglages = Reglages.charger()
        connecteur = options["ecran"]
        if connecteur is None:
            if not sys.stdin.isatty():
                return _erreur("précise l'écran avec --ecran (voir --lister).")
            connecteur = demander_ecran(ecrans, reglages.ecran_dedie)
            if connecteur is None:
                return 1
        ecran = next((e for e in ecrans if e.connecteur == connecteur), None)
        if ecran is None:
            return _erreur(f"écran « {connecteur} » introuvable. Écrans : "
                           + ", ".join(e.connecteur for e in ecrans))
        if sum(e.actif for e in ecrans if e.connecteur != connecteur) < 1:
            return _erreur("il faut au moins un autre écran allumé : GNOME doit en garder un.")

        from .console import choisir_carte, choisir_mode, trouver_cartes
        sources = [] if options["sans_son"] else appareils.lister_sources()
        cartes = trouver_cartes()
        if not cartes:
            return _erreur("aucune carte de capture trouvée.")
        carte = choisir_carte(cartes, options["carte"], reglages.carte, sources)
        if carte is None:
            return _erreur(f"carte « {options['carte']} » introuvable. Cartes : " + ", ".join(c.nom for c in cartes))
        mode = choisir_mode(carte, options["mode"], reglages)
        if mode is None:
            return _erreur(f"mode « {options['mode']} » introuvable pour {carte.nom}.")
        source = None if options["sans_son"] else appareils.associer_son(carte, sources)
        sortie = None
        if source and reglages.sortie:
            sortie = next((s.nom for s in appareils.lister_sorties() if s.nom == reglages.sortie), None)
    except ErreurEcran as e:
        return _erreur(str(e))
    except KeyboardInterrupt:
        return 128 + signal.SIGINT

    print(f"Lucarne : {carte.nom} · {mode.libelle} → {ecran.libelle}" + ("" if source else " · sans son"),
          file=sys.stderr)
    resume = bail = son = None
    try:
        resume = reserver(connecteur)
        bail = Bail()
        bail.louer(connecteur)
        if source:
            try:
                son = subprocess.Popen(commande_son(source.nom, sortie, reglages.tampon_son_ms))
            except OSError as e:
                _erreur(f"son impossible ({e}) : l'image seule.")
        print("Image sur l'écran réservé. Ctrl+C pour arrêter.", file=sys.stderr)
        afficher(bail, carte, mode, reglages.performance)
        return 0
    except ErreurEcran as e:
        return _erreur(str(e))
    except KeyboardInterrupt:
        return 0
    finally:
        signal.signal(signal.SIGINT, signal.SIG_IGN)    # ne pas interrompre la remise en état
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        from .console import arreter
        arreter(son, ATTENTE_ARRET_S)
        if bail is not None:
            bail.fermer()
        if resume is not None:
            try:
                time.sleep(0.3)
                retablir(resume)
                print("Écran rendu au bureau.", file=sys.stderr)
            except ErreurEcran as e:
                _erreur(f"{e} Pour remettre les écrans : lucarne --ecran-dedie --retablir")
