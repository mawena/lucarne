"""Commandes lancées pour regarder la carte : mpv pour l'image, pw-loopback pour le son.

L'image et le son passent par deux chemins séparés : mpv lit la vidéo seule (sans tampon ni synchronisation, chaque
image est affichée dès qu'elle est décodée) et PipeWire renvoie directement le son de la carte vers la sortie
choisie. Les relier dans mpv fait attendre le son (le flux reste « bouchonné ») et ajoute du retard à l'image.
"""
import os

from . import APP_ID

TAMPON_SON_MS = 30          # tampon par défaut de pw-loopback : assez court pour ne pas s'entendre, sans craquements
TAMPON_SON_MIN, TAMPON_SON_MAX = 10, 300


def texte_ips(ips):
    """Cadence pour FFmpeg : « 60 » ou « 30000/1001 »."""
    return str(ips.numerator) if ips.denominator == 1 else f"{ips.numerator}/{ips.denominator}"


TOUCHES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "input.conf")


def options_fenetre(plein_ecran, environ=None):
    """Options de fenêtre de mpv : une barre de titre quand l'image n'est pas en plein écran.

    Sous GNOME en Wayland, le compositeur ne dessine pas la barre de titre des fenêtres : chaque programme dessine la
    sienne, et mpv ne le fait pas (il lui faudrait libdecor). En fenêtre, mpv passe donc par XWayland : GNOME lui
    dessine alors la même barre que celle des applications GTK (titre, réduire, agrandir, fermer). En plein écran la
    barre ne sert à rien : mpv reste en Wayland, le chemin le plus court vers l'écran.
    """
    environ = os.environ if environ is None else environ
    if plein_ecran or not environ.get("WAYLAND_DISPLAY") or not environ.get("DISPLAY"):
        return []
    return ["--gpu-context=x11egl", f"--x11-name={APP_ID}"]


def commande_mpv(carte, mode, plein_ecran=False, prise=None, environ=None):
    """mpv réglé pour le moins de retard possible sur une source vidéo en direct.

    prise : chemin de la prise de commande (capture, enregistrement, touches S et R de Lucarne).
    """
    options_v4l2 = ",".join((
        f"video_size={mode.largeur}x{mode.hauteur}",
        f"input_format={mode.format}",
        f"framerate={texte_ips(mode.ips)}",
        "fflags=+nobuffer",                 # pas de tampon à l'ouverture (repris du profil low-latency)
    ))
    commande = [
        "mpv", f"av://v4l2:{carte.chemin}",
        "--profile=low-latency",            # pas de cache, analyse minimale du flux, un seul fil de décodage
        f"--demuxer-lavf-o={options_v4l2}",  # après le profil : cette liste remplace la sienne, fflags compris
        "--untimed",                        # chaque image s'affiche dès qu'elle est décodée, sans attendre son heure
        "--no-audio",                       # le son passe par pw-loopback
        "--cache=no",
        "--hwdec=no",                       # le décodage MJPEG logiciel prend quelques ms et ne met rien en file
        "--swapchain-depth=1",              # une seule image d'avance côté carte graphique (3 par défaut)
        "--osc=no",
        "--cursor-autohide=1000",
        f"--title=Lucarne — {carte.nom}",
        "--force-window=immediate",
        "--msg-level=all=error",
        "--screenshot-format=png",
        "--screenshot-png-compression=3",   # rapide à écrire, à peine plus gros qu'en compression maximale
    ]
    if prise:
        commande += [f"--input-ipc-server={prise}", f"--input-conf={TOUCHES}"]
    if plein_ecran:
        commande.append("--fs")
    return commande + options_fenetre(plein_ecran, environ)


def commande_son(source, sortie=None, tampon_ms=TAMPON_SON_MS):
    """pw-loopback de la source audio de la carte vers la sortie (la sortie par défaut si sortie est None)."""
    tampon_ms = max(TAMPON_SON_MIN, min(TAMPON_SON_MAX, int(tampon_ms)))
    commande = ["pw-loopback", "-n", "lucarne", "-C", source, "-l", str(tampon_ms)]
    if sortie:
        commande += ["-P", sortie]
    return commande
