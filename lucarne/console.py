"""Mode console : ``lucarne --console`` regarde la carte depuis une console texte (Ctrl+Alt+F3), sans bureau.

Sans compositeur, mpv affiche directement sur l'écran par DRM/KMS : c'est le chemin le plus court entre la carte et
l'écran. Le son passe comme dans l'interface par pw-loopback. Ni GTK ni GLib : seulement GStreamer pour trouver les
cartes, puis deux processus (pw-loopback et mpv) qu'on attend.
"""
import os
import signal
import subprocess
import sys

from . import appareils
from .commandes import commande_mpv, commande_son
from .config import Reglages, identifiant_carte, retard_mesure
from .modes import mode_automatique, mode_depuis_cle, resultats_gardes

AIDE = """\
Utilisation : lucarne --console [options]

Regarde la carte de capture depuis une console texte (Ctrl+Alt+F3, connecté), sans bureau :
mpv affiche directement sur l'écran (DRM/KMS), avec le moins de retard possible.
Sans option, la carte, le mode, la sortie audio et le tampon du son sont ceux des réglages de Lucarne.

Options :
  --carte NOM   carte à utiliser (sinon celle des réglages, sinon la première trouvée)
  --mode CLE    mode à utiliser, par exemple mjpeg-1920x1080-60 (sinon celui des réglages, ou automatique)
  --sans-son    l'image seule, sans pw-loopback
  --forcer      lancer même sous un bureau (WAYLAND_DISPLAY ou DISPLAY défini)
  -h, --aide    affiche cette aide

Dans l'image : I affiche ou cache les informations (images par seconde, retard mesuré).
Pour quitter : q dans l'image, ou Ctrl+C.
"""

ATTENTE_ARRET_S = 2


class ErreurOptions(Exception):
    pass


def analyser(argv):
    """Options de la ligne de commande -> dict (carte, mode, sans_son, forcer, aide)."""
    options = {"carte": None, "mode": None, "sans_son": False, "forcer": False, "aide": False}
    arguments = list(argv)
    while arguments:
        arg = arguments.pop(0)
        if arg in ("-h", "--aide", "--help"):
            options["aide"] = True
        elif arg == "--sans-son":
            options["sans_son"] = True
        elif arg == "--forcer":
            options["forcer"] = True
        elif arg in ("--carte", "--mode") or arg.startswith(("--carte=", "--mode=")):
            nom, egal, valeur = arg.partition("=")
            if not egal:
                if not arguments:
                    raise ErreurOptions(f"il manque une valeur après {nom}")
                valeur = arguments.pop(0)
            options[nom[2:]] = valeur
        else:
            raise ErreurOptions(f"option inconnue : {arg}")
    return options


def sous_un_bureau(environ=None):
    environ = os.environ if environ is None else environ
    return bool(environ.get("WAYLAND_DISPLAY") or environ.get("DISPLAY"))


def trouver_cartes():
    """Cartes vues par le moniteur de périphériques GStreamer (comme l'interface), sans boucle GLib."""
    import gi
    gi.require_version("Gst", "1.0")
    from gi.repository import Gst
    Gst.init(None)
    moniteur = Gst.DeviceMonitor()
    moniteur.add_filter("Video/Source", None)
    moniteur.start()
    try:
        return appareils.lister_cartes(moniteur)
    finally:
        moniteur.stop()


def choisir_carte(cartes, nom_voulu, nom_reglages, sources):
    """Carte demandée (None si --carte ne correspond à aucune), sinon celle des réglages, sinon la première."""
    cartes = appareils.trier_cartes(cartes, sources)
    if nom_voulu:
        return next((c for c in cartes if c.nom == nom_voulu), None)
    return next((c for c in cartes if c.nom == nom_reglages), cartes[0] if cartes else None)


def choisir_mode(carte, cle, reglages):
    """Mode demandé (None si --mode ne correspond à aucun), sinon celui des réglages, sinon l'automatique."""
    if cle:
        return mode_depuis_cle(cle, carte.modes)
    mode = mode_depuis_cle(reglages.mode, carte.modes) if reglages.mode else None
    return mode or mode_automatique(carte.modes, resultats_gardes(reglages.tests, identifiant_carte(carte)))


def arreter(processus, attente=ATTENTE_ARRET_S):
    """SIGTERM, puis kill si le processus ne s'est pas arrêté au bout de ``attente`` secondes."""
    if processus is None or processus.poll() is not None:
        return
    processus.terminate()
    try:
        processus.wait(timeout=attente)
    except subprocess.TimeoutExpired:
        processus.kill()
        processus.wait()


_bus_performance = None


def _tenir_performance():
    """Profil Performance tenu jusqu'à la fin du processus (voir performance). Sans effet si absent."""
    global _bus_performance
    try:
        from .performance import tenir_sans_boucle
        _bus_performance = tenir_sans_boucle()
    except ImportError:
        pass


def _erreur(texte):
    print(f"lucarne --console : {texte}", file=sys.stderr)
    return 1


def main(argv):
    try:
        options = analyser(argv)
    except ErreurOptions as e:
        return _erreur(f"{e} (voir lucarne --console --aide)")
    if options["aide"]:
        print(AIDE, end="")
        return 0
    if sous_un_bureau() and not options["forcer"]:
        return _erreur("un bureau est ouvert (WAYLAND_DISPLAY ou DISPLAY défini).\n"
                       "À lancer depuis une console texte : Ctrl+Alt+F3, puis se connecter "
                       "(ou --forcer pour essayer quand même).")

    reglages = Reglages.charger()
    sources = [] if options["sans_son"] else appareils.lister_sources()
    cartes = trouver_cartes()
    if not cartes:
        return _erreur("aucune carte de capture trouvée.")
    carte = choisir_carte(cartes, options["carte"], reglages.carte, sources)
    if carte is None:
        return _erreur(f"carte « {options['carte']} » introuvable. Cartes : "
                       + ", ".join(c.nom for c in cartes))
    mode = choisir_mode(carte, options["mode"], reglages)
    if mode is None:
        return _erreur(f"mode « {options['mode']} » introuvable pour {carte.nom}. Modes : "
                       + ", ".join(m.cle for m in carte.modes))

    source = None if options["sans_son"] else appareils.associer_son(carte, sources)
    sortie = None
    if source and reglages.sortie:
        sortie = next((s.nom for s in appareils.lister_sorties() if s.nom == reglages.sortie), None)

    print(f"Lucarne : {carte.nom} · {mode.libelle}" + ("" if source else " · sans son"), file=sys.stderr)
    son = mpv = None
    try:
        if source:
            try:
                son = subprocess.Popen(commande_son(source.nom, sortie, reglages.tampon_son_ms))
            except OSError as e:
                _erreur(f"son impossible ({e}) : l'image seule.")
        if reglages.performance:
            _tenir_performance()
        try:
            mpv = subprocess.Popen(commande_mpv(carte, mode, plein_ecran=True, console=True, infos=reglages.infos,
                                                retard_ms=retard_mesure(reglages, carte, mode)))
        except OSError as e:
            return _erreur(f"impossible de lancer mpv ({e}).")
        return mpv.wait()
    except KeyboardInterrupt:           # Ctrl+C : le bloc finally arrête mpv et le son
        return 128 + signal.SIGINT
    finally:
        arreter(mpv)
        arreter(son)
