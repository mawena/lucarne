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
INFOS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "infos.lua")


def options_fenetre(plein_ecran, environ=None, barre_titre=True):
    """Options de fenêtre de mpv : une barre de titre quand l'image n'est pas en plein écran.

    Sous GNOME en Wayland, le compositeur ne dessine pas la barre de titre des fenêtres : chaque programme dessine la
    sienne, et mpv ne le fait pas (il lui faudrait libdecor). En fenêtre, mpv passe donc par XWayland : GNOME lui
    dessine alors la même barre que celle des applications GTK (titre, réduire, agrandir, fermer). En plein écran la
    barre ne sert à rien : mpv reste en Wayland, le chemin le plus court vers l'écran. Sans barre de titre
    (barre_titre faux), mpv reste aussi en Wayland en fenêtre : un intermédiaire de moins.
    """
    environ = os.environ if environ is None else environ
    if plein_ecran or not barre_titre or not environ.get("WAYLAND_DISPLAY") or not environ.get("DISPLAY"):
        return []
    return ["--gpu-context=x11egl", f"--x11-name={APP_ID}"]


# Affichage sans attente : chaque image part vers l'écran dès qu'elle est prête, sans bloquer mpv jusqu'au
# rafraîchissement suivant (en FIFO, mpv attendrait et les images de la carte s'accumuleraient derrière).
OPTIONS_PRESENTATION = [
    "--vulkan-swap-mode=mailbox",       # Vulkan : la dernière image remplace celle en attente
    "--opengl-swapinterval=0",          # OpenGL (XWayland, repli) : pas d'attente de la synchronisation verticale
    "--wayland-content-type=game",      # dit au compositeur (et à l'écran s'il le gère) que le retard compte
]

# Rendu le plus court : mise à l'échelle bilinéaire, ni tramage ni débandage (l'image d'une carte n'en a pas besoin).
OPTIONS_RENDU = [
    "--scale=bilinear", "--dscale=bilinear", "--cscale=bilinear",
    "--dither=no", "--deband=no", "--correct-downscaling=no", "--linear-downscaling=no", "--sigmoid-upscaling=no",
    "--hdr-compute-peak=no", "--tone-mapping=clip",
]

# Mode console : mpv affiche directement sur l'écran, sans compositeur (lancé depuis une console texte, Ctrl+Alt+F3).
OPTIONS_CONSOLE = [
    "--vo=gpu-next", "--gpu-context=drm",
    "--drm-vrr-enabled=auto",           # rafraîchissement variable si l'écran le gère : l'image s'affiche à son arrivée
    "--vulkan-swap-mode=immediate",     # sans compositeur, l'image peut être remplacée en cours de balayage
]


def options_infos(visible=False, retard_ms=None, libelle=""):
    """Script des informations à l'écran (touche I) : affichées dès le lancement si visible."""
    valeurs = [f"lucarne_infos-visible={'yes' if visible else 'no'}"]
    if retard_ms is not None:
        valeurs.append(f"lucarne_infos-retard={retard_ms:.0f}")
    if libelle:
        valeurs.append(f"lucarne_infos-mode={libelle}")     # -append : une seule valeur, virgules comprises
    return [f"--scripts-append={INFOS}"] + [f"--script-opts-append={v}" for v in valeurs]


def commande_mpv(carte, mode, plein_ecran=False, prise=None, environ=None, barre_titre=True, console=False,
                 infos=False, retard_ms=None):
    """mpv réglé pour le moins de retard possible sur une source vidéo en direct.

    prise : chemin de la prise de commande (capture, enregistrement, touches S et R de Lucarne).
    barre_titre : en fenêtre sous Wayland, passer par XWayland pour avoir la barre de titre de GNOME.
    console : afficher directement sur l'écran, sans bureau (toujours en plein écran).
    infos : informations par-dessus l'image dès le lancement (la touche I les affiche ou les cache) ;
    retard_ms : retard mesuré pour ce mode, affiché avec elles.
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
    commande += OPTIONS_RENDU
    commande += options_infos(infos, retard_ms, mode.libelle)
    if prise:
        commande += [f"--input-ipc-server={prise}", f"--input-conf={TOUCHES}"]
    if console:
        return commande + OPTIONS_CONSOLE + ["--opengl-swapinterval=0"]
    commande += OPTIONS_PRESENTATION
    if plein_ecran:
        commande.append("--fs")
    return commande + options_fenetre(plein_ecran, environ, barre_titre)


def commande_son(source, sortie=None, tampon_ms=TAMPON_SON_MS):
    """pw-loopback de la source audio de la carte vers la sortie (la sortie par défaut si sortie est None)."""
    tampon_ms = max(TAMPON_SON_MIN, min(TAMPON_SON_MAX, int(tampon_ms)))
    commande = ["pw-loopback", "-n", "lucarne", "-C", source, "-l", str(tampon_ms)]
    if sortie:
        commande += ["-P", sortie]
    return commande
