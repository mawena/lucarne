import os
import unittest
from fractions import Fraction

from lucarne.appareils import Carte
from lucarne import APP_ID
from lucarne.commandes import commande_mpv, commande_son, options_fenetre
from lucarne.modes import Mode

CARTE = Carte("MACROSILICON 2109", "/dev/video0")


WAYLAND = {"WAYLAND_DISPLAY": "wayland-0", "DISPLAY": ":0"}


class BarreDeTitre(unittest.TestCase):
    def test_fenetre_sous_wayland_passe_par_xwayland(self):
        self.assertEqual(options_fenetre(False, WAYLAND), ["--gpu-context=x11egl", f"--x11-name={APP_ID}"])

    def test_plein_ecran_reste_en_wayland(self):
        self.assertEqual(options_fenetre(True, WAYLAND), [])

    def test_sans_xwayland_ou_en_x11(self):
        self.assertEqual(options_fenetre(False, {"WAYLAND_DISPLAY": "wayland-0"}), [])
        self.assertEqual(options_fenetre(False, {"DISPLAY": ":0"}), [])

    def test_dans_la_commande(self):
        mode = Mode("mjpeg", 1280, 720, Fraction(60))
        self.assertIn("--gpu-context=x11egl", commande_mpv(CARTE, mode, environ=WAYLAND))
        self.assertNotIn("--gpu-context=x11egl", commande_mpv(CARTE, mode, plein_ecran=True, environ=WAYLAND))


class CommandeMpv(unittest.TestCase):
    def test_options_de_faible_latence(self):
        argv = commande_mpv(CARTE, Mode("mjpeg", 1280, 720, Fraction(60)))
        self.assertEqual(argv[:2], ["mpv", "av://v4l2:/dev/video0"])
        self.assertIn("--demuxer-lavf-o=video_size=1280x720,input_format=mjpeg,framerate=60,fflags=+nobuffer", argv)
        for option in ("--untimed", "--no-audio", "--profile=low-latency", "--swapchain-depth=1", "--hwdec=no"):
            self.assertIn(option, argv)
        self.assertNotIn("--fs", argv)

    def test_options_v4l2_apres_le_profil(self):
        # Le profil low-latency ajoute fflags=+nobuffer : notre liste doit venir après et le reprendre
        argv = commande_mpv(CARTE, Mode("mjpeg", 1280, 720, Fraction(60)))
        profil = argv.index("--profile=low-latency")
        options = next(i for i, a in enumerate(argv) if a.startswith("--demuxer-lavf-o="))
        self.assertLess(profil, options)

    def test_brut_fractionnaire_et_plein_ecran(self):
        argv = commande_mpv(CARTE, Mode("yuyv422", 640, 480, Fraction(30000, 1001)), plein_ecran=True)
        self.assertIn("--demuxer-lavf-o=video_size=640x480,input_format=yuyv422,framerate=30000/1001,"
                      "fflags=+nobuffer", argv)
        self.assertIn("--fs", argv)


class CommandeSon(unittest.TestCase):
    def test_vers_une_sortie(self):
        self.assertEqual(commande_son("src", "bluez_output.X", 40),
                         ["pw-loopback", "-n", "lucarne", "-C", "src", "-l", "40", "-P", "bluez_output.X"])

    def test_sortie_du_systeme_et_bornes(self):
        self.assertNotIn("-P", commande_son("src"))
        self.assertIn("10", commande_son("src", None, 1))
        self.assertIn("300", commande_son("src", None, 5000))


if __name__ == "__main__":
    unittest.main()


class CommandeMpvPrise(unittest.TestCase):
    def test_avec_prise(self):
        argv = commande_mpv(CARTE, Mode("mjpeg", 1280, 720, Fraction(60)), prise="/tmp/x.sock")
        self.assertIn("--input-ipc-server=/tmp/x.sock", argv)
        conf = next(a for a in argv if a.startswith("--input-conf="))
        chemin = conf.split("=", 1)[1]
        self.assertEqual(os.path.basename(chemin), "input.conf")
        self.assertTrue(os.path.isfile(chemin))

    def test_sans_prise(self):
        argv = commande_mpv(CARTE, Mode("mjpeg", 1280, 720, Fraction(60)))
        self.assertFalse(any(a.startswith(("--input-ipc-server", "--input-conf")) for a in argv))


class LatenceMinimale(unittest.TestCase):
    MODE = Mode("yuyv422", 1920, 1080, Fraction(60))
    BUREAU = {"WAYLAND_DISPLAY": "wayland-0", "DISPLAY": ":0"}

    def test_rendu_et_presentation_rapides(self):
        argv = commande_mpv(CARTE, self.MODE, environ={})
        for option in ("--vulkan-swap-mode=mailbox", "--opengl-swapinterval=0", "--wayland-content-type=game",
                       "--scale=bilinear", "--dither=no", "--deband=no"):
            self.assertIn(option, argv)

    def test_sans_barre_de_titre_wayland_direct(self):
        argv = commande_mpv(CARTE, self.MODE, environ=self.BUREAU, barre_titre=False)
        self.assertNotIn("--gpu-context=x11egl", argv)
        self.assertIn("--gpu-context=x11egl", commande_mpv(CARTE, self.MODE, environ=self.BUREAU))

    def test_console(self):
        argv = commande_mpv(CARTE, self.MODE, environ=self.BUREAU, console=True)
        for option in ("--gpu-context=drm", "--drm-vrr-enabled=auto", "--vulkan-swap-mode=immediate"):
            self.assertIn(option, argv)
        self.assertNotIn("--vulkan-swap-mode=mailbox", argv)
        self.assertNotIn("--gpu-context=x11egl", argv)


class Informations(unittest.TestCase):
    def test_options_infos(self):
        from lucarne.commandes import INFOS, options_infos
        argv = options_infos(True, 61.7, "MJPEG 1280×720, 60 i/s")
        self.assertEqual(argv[0], f"--scripts-append={INFOS}")
        self.assertIn("--script-opts-append=lucarne_infos-visible=yes", argv)
        self.assertIn("--script-opts-append=lucarne_infos-retard=62", argv)
        self.assertIn("--script-opts-append=lucarne_infos-mode=MJPEG 1280×720, 60 i/s", argv)
        self.assertEqual(options_infos(), [f"--scripts-append={INFOS}",
                                           "--script-opts-append=lucarne_infos-visible=no"])
        self.assertTrue(os.path.isfile(INFOS))

    def test_commande_mpv_avec_infos(self):
        argv = commande_mpv(CARTE, Mode("mjpeg", 1280, 720, Fraction(60)), infos=True, retard_ms=50)
        self.assertIn("--script-opts-append=lucarne_infos-visible=yes", argv)
        self.assertIn("--script-opts-append=lucarne_infos-retard=50", argv)
