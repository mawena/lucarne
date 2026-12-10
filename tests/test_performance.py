import unittest
from unittest import mock

from lucarne import performance


class FauxBus:
    def __init__(self, cookie=7):
        self.appels = []
        self.cookie = cookie

    def call(self, nom, chemin, interface, methode, params, *args):
        self.appels.append((methode, params.unpack()))
        rappel, donnee = args[-2], args[-1]
        if rappel:
            self._rappel = (rappel, donnee)

    def call_finish(self, _resultat):
        from gi.repository import GLib
        return GLib.Variant("(u)", (self.cookie,))

    def repondre(self):
        rappel, donnee = self._rappel
        rappel(self, None, donnee)


class ProfilPerformanceTest(unittest.TestCase):
    def test_tenir_puis_relacher(self):
        bus = FauxBus()
        with mock.patch.object(performance.ProfilPerformance, "_bus", return_value=bus):
            profil = performance.ProfilPerformance()
            profil.tenir()
            profil.tenir()                      # une seule demande
            bus.repondre()
            profil.relacher()
        self.assertEqual([a[0] for a in bus.appels], ["HoldProfile", "ReleaseProfile"])
        self.assertEqual(bus.appels[0][1][0], "performance")
        self.assertEqual(bus.appels[1][1], (7,))

    def test_relache_avant_la_reponse(self):
        bus = FauxBus()
        with mock.patch.object(performance.ProfilPerformance, "_bus", return_value=bus):
            profil = performance.ProfilPerformance()
            profil.tenir()
            profil.relacher()
            bus.repondre()
        self.assertEqual([a[0] for a in bus.appels], ["HoldProfile", "ReleaseProfile"])

    def test_sans_bus_systeme(self):
        with mock.patch.object(performance.ProfilPerformance, "_bus", return_value=None):
            profil = performance.ProfilPerformance()
            profil.tenir()
            profil.relacher()


if __name__ == "__main__":
    unittest.main()
