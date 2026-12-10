import unittest
from fractions import Fraction

from lucarne.mesure import Resultat, caps_gst, choisir, modes_a_tester
from lucarne.modes import Mode, parser_caps
from tests.test_modes import CAPS_MS2109, CAPS_MS2130_PIPEWIRE

M1080 = Mode("mjpeg", 1920, 1080, Fraction(60))
M720 = Mode("mjpeg", 1280, 720, Fraction(60))
M480 = Mode("yuyv422", 640, 480, Fraction(60))
LENT = Mode("yuyv422", 1920, 1080, Fraction(5))


def res(mode, ips, attente=2.0, decodage=0.0, erreur=""):
    return Resultat(mode.cle, ips, attente, decodage, 100_000, erreur)


class Latence(unittest.TestCase):
    def test_intervalle_plus_attente_plus_decodage(self):
        self.assertAlmostEqual(res(M720, 60, 2.0, 3.0).latence_ms, 1000 / 60 + 5.0)

    def test_mode_sans_image(self):
        self.assertEqual(res(M720, 0).latence_ms, float("inf"))
        self.assertFalse(res(M720, 60, erreur="busy").valide)

    def test_aller_retour_dict(self):
        r = res(M720, 59.9, 1.5, 2.5)
        self.assertEqual(Resultat.depuis_dict(r.vers_dict()), r)


class Choisir(unittest.TestCase):
    def test_mode_qui_ne_tient_pas_sa_cadence_ecarte(self):
        # La carte annonce 60 i/s en 1080p mais n'en livre que 30 : le 720p à 60 i/s gagne
        resultats = [res(M1080, 30, 2, 4), res(M720, 60, 2, 2)]
        self.assertEqual(choisir([M1080, M720], resultats), M720)

    def test_plus_grande_resolution_a_moins_d_une_image_du_plus_rapide(self):
        resultats = [res(M1080, 60, 2, 12.0), res(M720, 60, 2, 2.0), res(M480, 60, 2, 0.0)]
        self.assertEqual(choisir([M1080, M720, M480], resultats), M1080)

    def test_au_dela_d_une_image(self):
        resultats = [res(M1080, 60, 2, 18.0), res(M720, 60, 2, 2.0), res(M480, 60, 2, 0.0)]
        self.assertEqual(choisir([M1080, M720, M480], resultats), M720)

    def test_a_resolution_egale_le_non_compresse(self):
        brut = Mode("yuyv422", 1920, 1080, Fraction(60))
        resultats = [res(M1080, 60, 2, 3.0), res(brut, 60, 2, 4.0)]
        self.assertEqual(choisir([M1080, brut], resultats), brut)

    def test_ms2130_yuyv_1080p60(self):
        # Retards mesurés sur lp-work (MS2130, USB 3) : le plus rapide est le MJPEG 640×480 (25,1 ms)
        modes = parser_caps(CAPS_MS2130_PIPEWIRE)
        mesures = {"mjpeg-640x480-60": 25.1, "mjpeg-720x480-60": 25.9, "mjpeg-1920x1080-60": 32.4,
                   "yuyv422-1920x1080-60": 32.8, "yuyv422-640x480-60": 32.0, "yuyv422-1280x720-60": 32.5}
        resultats = [Resultat(cle, 60, ms - 1000 / 60, 0.0, 1, "") for cle, ms in mesures.items()]
        self.assertEqual(choisir(modes, resultats).cle, "yuyv422-1920x1080-60")

    def test_ms2109_mjpeg_1080p60(self):
        # MS2109 (USB 2) : le YUYV 1080p ne donne que 10 i/s (196 ms), il est écarté
        modes = parser_caps(CAPS_MS2109)
        mesures = {"mjpeg-1920x1080-60": (60, 34.2), "mjpeg-1280x720-60": (60, 31.0),
                   "yuyv422-640x480-60": (60, 30.4), "yuyv422-1920x1080-5": (10, 196.0)}
        resultats = [Resultat(cle, ips, ms - 1000 / ips, 0.0, 1, "") for cle, (ips, ms) in mesures.items()]
        self.assertEqual(choisir(modes, resultats).cle, "mjpeg-1920x1080-60")

    def test_aucun_resultat_valide(self):
        self.assertIsNone(choisir([M720], [res(M720, 0)]))
        self.assertIsNone(choisir([M720], []))


class CapsGst(unittest.TestCase):
    def test_cadence_en_fraction(self):
        self.assertEqual(caps_gst(M720), "image/jpeg,width=1280,height=720,framerate=60/1")
        self.assertEqual(caps_gst(Mode("yuyv422", 640, 480, Fraction(30000, 1001))),
                         "video/x-raw,format=YUY2,width=640,height=480,framerate=30000/1001")


class ModesATester(unittest.TestCase):
    def test_seulement_les_plus_hautes_cadences(self):
        self.assertEqual(modes_a_tester([M1080, M720, LENT, M480]), [M1080, M720, M480])
        self.assertEqual(modes_a_tester([]), [])


if __name__ == "__main__":
    unittest.main()
