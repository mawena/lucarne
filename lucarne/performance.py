"""Profil « Performance » tenu pendant la lecture, par power-profiles-daemon.

En profil équilibré ou économie d'énergie, le processeur et la carte graphique baissent leur fréquence entre deux
images, puis mettent un moment à remonter : chaque image peut arriver à l'écran quelques millisecondes plus tard, et
de façon irrégulière. Pendant la lecture, Lucarne demande donc le profil Performance (comme un jeu) ; la demande est
retirée à la fin de la lecture, ou d'elle-même si Lucarne s'arrête.

Sans power-profiles-daemon (ou s'il refuse), rien ne change : la lecture continue normalement.
"""
from gi.repository import Gio, GLib

from . import APP_ID

NOM = "org.freedesktop.UPower.PowerProfiles"
CHEMIN = "/org/freedesktop/UPower/PowerProfiles"
RAISON = "Lucarne : image de la carte de capture avec le moins de retard possible"


class ProfilPerformance:
    """tenir() demande le profil Performance, relacher() retire la demande. Sans effet si le service manque."""

    def __init__(self):
        self._cookie = None
        self._demande = False

    def _bus(self):
        try:
            return Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        except GLib.Error:
            return None

    def tenir(self):
        if self._demande:
            return
        bus = self._bus()
        if bus is None:
            return
        self._demande = True
        bus.call(NOM, CHEMIN, NOM, "HoldProfile", GLib.Variant("(sss)", ("performance", RAISON, APP_ID)),
                 GLib.VariantType("(u)"), Gio.DBusCallFlags.NONE, 2000, None, self._tenu, bus)

    def _tenu(self, bus, resultat, _donnee):
        try:
            cookie = bus.call_finish(resultat).unpack()[0]
        except GLib.Error:
            self._demande = False
            return
        if self._demande:
            self._cookie = cookie
        else:                                   # relâché pendant la demande
            self._liberer(bus, cookie)

    def relacher(self):
        self._demande = False
        cookie, self._cookie = self._cookie, None
        if cookie is not None:
            bus = self._bus()
            if bus is not None:
                self._liberer(bus, cookie)

    @staticmethod
    def _liberer(bus, cookie):
        bus.call(NOM, CHEMIN, NOM, "ReleaseProfile", GLib.Variant("(u)", (cookie,)),
                 None, Gio.DBusCallFlags.NONE, 2000, None, None, None)


def tenir_sans_boucle(raison=RAISON):
    """Pour le mode console (sans boucle GLib) : demande le profil Performance de façon synchrone.

    Rend la connexion au bus : tant qu'elle reste ouverte (jusqu'à la fin du processus), le profil est tenu ;
    power-profiles-daemon retire la demande quand elle se ferme. None si le service manque.
    """
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        bus.call_sync(NOM, CHEMIN, NOM, "HoldProfile", GLib.Variant("(sss)", ("performance", raison, APP_ID)),
                      GLib.VariantType("(u)"), Gio.DBusCallFlags.NONE, 2000, None)
        return bus
    except GLib.Error:
        return None
