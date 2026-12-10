import os
import unittest
from fractions import Fraction

from lucarne.modes import Mode, mode_depuis_cle, mode_par_defaut, parser_caps

# Extrait réel des caps d'une MS2109 (MACROSILICON 345f:2109) vue par le moniteur GStreamer de PipeWire
CAPS_MS2109 = (
    "image/jpeg, width=(int)1920, height=(int)1080, framerate=(fraction){ 60/1, 50/1, 30/1, 20/1, 10/1 }; "
    "image/jpeg, width=(int)1280, height=(int)720, framerate=(fraction){ 60/1, 50/1, 30/1, 20/1, 10/1 }; "
    "video/x-raw, format=(string)YUY2, width=(int)1920, height=(int)1080, framerate=(fraction){ 5/1 }; "
    "video/x-raw, format=(string)YUY2, width=(int)640, height=(int)480, framerate=(fraction){ 60/1, 30/1 }; "
    "video/x-raw, format=(string)YUY2, width=(int)1280, height=(int)720, framerate=(fraction)10/1"
)

# Caps réelles d'une MS2130 (UltraSemi 345f:2131, USB 3) sous Ubuntu 26.04, relevées sur lp-work : ligne 1 vue par
# PipeWire (chaque mode YUY2 annoncé deux fois, en DMABuf puis en mémoire), ligne 2 par v4l2src (tailles regroupées
# en listes, « width=(int){ 720, 640 } »). 11 résolutions en MJPEG et en YUY2, toutes à 60 i/s.
with open(os.path.join(os.path.dirname(__file__), "caps_ms2130.txt")) as f:
    CAPS_MS2130_PIPEWIRE, CAPS_MS2130_V4L2 = f.read().splitlines()[:2]
TAILLES_MS2130 = [(1920, 1080), (1600, 1200), (1360, 768), (1280, 1024), (1280, 960), (1280, 720), (1024, 768),
                  (800, 600), (720, 576), (720, 480), (640, 480)]


class ParserCaps(unittest.TestCase):
    def test_un_mode_par_format_et_resolution_a_la_cadence_la_plus_haute(self):
        modes = parser_caps(CAPS_MS2109)
        self.assertEqual(len(modes), 5)
        self.assertIn(Mode("mjpeg", 1920, 1080, Fraction(60)), modes)
        self.assertIn(Mode("yuyv422", 1920, 1080, Fraction(5)), modes)
        self.assertIn(Mode("yuyv422", 1280, 720, Fraction(10)), modes)

    def test_ordre_mjpeg_puis_cadence_puis_resolution(self):
        cles = [m.cle for m in parser_caps(CAPS_MS2109)]
        self.assertEqual(cles, ["mjpeg-1920x1080-60", "mjpeg-1280x720-60", "yuyv422-640x480-60",
                                "yuyv422-1280x720-10", "yuyv422-1920x1080-5"])

    def test_intervalle_et_cadence_fractionnaire(self):
        modes = parser_caps("image/jpeg, width=(int)800, height=(int)600, framerate=(fraction)[ 1/1, 30000/1001 ]")
        self.assertEqual(modes[0].ips, Fraction(30000, 1001))
        self.assertEqual(modes[0].cle, "mjpeg-800x600-29_97")
        self.assertIn("29,97 i/s", modes[0].libelle)

    def test_formats_inconnus_et_structures_incompletes_ignores(self):
        texte = ("video/x-h264, width=(int)1920, height=(int)1080, framerate=(fraction)30/1; "
                 "image/jpeg, width=(int)640; video/x-raw, format=(string)RGB, width=(int)2, height=(int)2, "
                 "framerate=(fraction)1/1; image/jpeg, width=(int)640, height=(int)480, framerate=(fraction)0/1")
        self.assertEqual(parser_caps(texte), [])

    def test_mode_depuis_cle_et_par_defaut(self):
        modes = parser_caps(CAPS_MS2109)
        self.assertEqual(mode_depuis_cle("mjpeg-1280x720-60", modes), Mode("mjpeg", 1280, 720, Fraction(60)))
        self.assertIsNone(mode_depuis_cle("absent", modes))
        self.assertEqual(mode_par_defaut(modes).cle, "mjpeg-1920x1080-60")
        self.assertIsNone(mode_par_defaut([]))


class CapsMS2130(unittest.TestCase):
    def attendus(self):
        return {Mode(f, l, h, Fraction(60)) for f in ("mjpeg", "yuyv422") for l, h in TAILLES_MS2130}

    def test_22_modes_sans_doublon_dmabuf(self):
        modes = parser_caps(CAPS_MS2130_PIPEWIRE)
        self.assertEqual(len(modes), 22)
        self.assertEqual(set(modes), self.attendus())

    def test_tailles_en_liste_de_v4l2src(self):
        self.assertEqual(set(parser_caps(CAPS_MS2130_V4L2)), self.attendus())

    def test_dmabuf_seul_ignore(self):
        dmabuf = ("video/x-raw(memory:DMABuf), drm-format=(string)YUYV, format=(string)DMA_DRM, "
                  "width=(int)1920, height=(int)1080, framerate=(fraction)60/1")
        self.assertEqual(parser_caps(dmabuf), [])

    def test_par_defaut_yuyv_1080p60(self):
        self.assertEqual(mode_par_defaut(parser_caps(CAPS_MS2130_PIPEWIRE)).cle, "yuyv422-1920x1080-60")


if __name__ == "__main__":
    unittest.main()
