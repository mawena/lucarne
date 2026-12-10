"""Volume du son de Lucarne, réglé en direct sur le flux de lecture de pw-loopback (sans le relancer).

pw-loopback (``-n lucarne``) crée un flux de lecture nommé « output.lucarne ». pipewire-pulse le montre comme une
« sink-input » : on la retrouve par ``pactl -f json list sink-inputs`` (de préférence celle du processus
pw-loopback lancé), puis on règle son volume et sa coupure par ``pactl set-sink-input-volume`` / ``-mute``.
Seul le son de Lucarne change : le volume de la sortie (casque, haut-parleurs) n'est pas touché.
"""
import json

from gi.repository import Gio, GLib

VOLUME_MIN, VOLUME_MAX, VOLUME_DEFAUT = 0, 150, 100     # en %, 100 = son tel qu'il sort de la carte
PAS_VOLUME = 5
NOM_FLUX = "output.lucarne"
ESSAIS_RECHERCHE = 40           # le flux apparaît quelques dizaines de ms après le lancement de pw-loopback
DELAI_RECHERCHE_MS = 150


def borner(volume):
    return max(VOLUME_MIN, min(VOLUME_MAX, int(round(volume))))


def trouver_flux(texte_json, pid=None):
    """Index de la sink-input de Lucarne dans la sortie de ``pactl -f json list sink-inputs``, ou None.

    Si plusieurs flux portent le nom (deux Lucarne ouverts), celui du processus ``pid`` ; sinon le plus récent.
    """
    try:
        flux = json.loads(texte_json or "[]")
    except ValueError:
        return None
    candidats = []
    for f in flux if isinstance(flux, list) else []:
        proprietes = f.get("properties") or {} if isinstance(f, dict) else {}
        if proprietes.get("node.name") == NOM_FLUX and isinstance(f.get("index"), int):
            candidats.append((str(proprietes.get("application.process.id", "")), f["index"]))
    if not candidats:
        return None
    if pid is not None:
        for processus, index in candidats:
            if processus == str(pid):
                return index
    return max(index for _processus, index in candidats)


def commande_liste():
    return ["pactl", "-f", "json", "list", "sink-inputs"]


def commandes_reglage(index, volume, muet):
    """Commandes pactl qui appliquent volume (en %) et coupure à la sink-input index."""
    return [["pactl", "set-sink-input-volume", str(index), f"{borner(volume)}%"],
            ["pactl", "set-sink-input-mute", str(index), "1" if muet else "0"]]


def texte_volume(volume, muet):
    return "Son coupé" if muet else f"Volume : {borner(volume)} %"


class VolumeFlux:
    """Volume d'un flux pw-loopback : cherche sa sink-input puis applique le dernier réglage demandé.

    Les demandes rapprochées (curseur qu'on fait glisser) sont regroupées : une seule série de pactl à la fois,
    la dernière valeur gagne. Tout se passe dans le fil principal GLib, sans jamais attendre.
    """

    def __init__(self, pid, volume=VOLUME_DEFAUT, muet=False):
        self.pid = pid
        self.index = None
        self._volume, self._muet = borner(volume), bool(muet)
        self._occupe = False
        self._a_refaire = False
        self._ferme = False
        self._essais = 0
        self._chercher()

    def regler(self, volume, muet):
        self._volume, self._muet = borner(volume), bool(muet)
        if self.index is None or self._ferme:
            return                                  # appliqué dès que le flux sera trouvé
        if self._occupe:
            self._a_refaire = True
            return
        self._appliquer()

    def fermer(self):
        self._ferme = True

    def _chercher(self):
        if self._ferme:
            return
        self._essais += 1
        try:
            p = Gio.Subprocess.new(commande_liste(),
                                   Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE)
        except GLib.Error:
            return                                  # pas de pactl : volume laissé tel quel
        p.communicate_utf8_async(None, None, self._liste_lue)

    def _liste_lue(self, p, resultat):
        try:
            _ok, sortie, _err = p.communicate_utf8_finish(resultat)
        except GLib.Error:
            sortie = ""
        if self._ferme:
            return
        self.index = trouver_flux(sortie, self.pid)
        if self.index is not None:
            self._appliquer()
        elif self._essais < ESSAIS_RECHERCHE:
            GLib.timeout_add(DELAI_RECHERCHE_MS, lambda: self._chercher() and False)

    def _appliquer(self):
        self._occupe, self._a_refaire = True, False
        self._suite(commandes_reglage(self.index, self._volume, self._muet))

    def _suite(self, commandes):
        if not commandes or self._ferme:
            self._occupe = False
            if self._a_refaire and not self._ferme:
                self._appliquer()
            return
        try:
            p = Gio.Subprocess.new(commandes[0], Gio.SubprocessFlags.STDOUT_SILENCE | Gio.SubprocessFlags.STDERR_SILENCE)
        except GLib.Error:
            self._occupe = False
            return
        p.wait_async(None, lambda *_: self._suite(commandes[1:]))
