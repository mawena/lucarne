import io
import subprocess
import unittest
from fractions import Fraction
from unittest import mock

from lucarne import console
from lucarne.appareils import Audio, Carte
from lucarne.config import Reglages
from lucarne.mesure import Resultat
from lucarne.modes import Mode

USB = "/devices/pci0000:00/0000:00:14.0/usb3/3-3"
RAPIDE = Mode("mjpeg", 1920, 1080, Fraction(60))
LENT = Mode("mjpeg", 1280, 720, Fraction(30))
BRUT = Mode("yuyv422", 640, 480, Fraction(60))
WEBCAM = Carte("Webcam", "/dev/video0", "/devices/autre/usb1/1-1", (LENT,))
CARTE = Carte("MACROSILICON USB Video", "/dev/video2", USB, (RAPIDE, LENT, BRUT))
SOURCE = Audio("alsa_input.usb-carte", "Carte (son)", USB)
SORTIE = Audio("alsa_output.casque", "Casque")


class Options(unittest.TestCase):
    def test_sans_option(self):
        self.assertEqual(console.analyser([]),
                         {"carte": None, "mode": None, "sans_son": False, "forcer": False, "aide": False})

    def test_toutes_les_options(self):
        o = console.analyser(["--carte", "Ma carte", "--mode=mjpeg-1920x1080-60", "--sans-son", "--forcer"])
        self.assertEqual((o["carte"], o["mode"], o["sans_son"], o["forcer"]),
                         ("Ma carte", "mjpeg-1920x1080-60", True, True))

    def test_aide(self):
        self.assertTrue(console.analyser(["-h"])["aide"])
        self.assertTrue(console.analyser(["--aide"])["aide"])

    def test_erreurs(self):
        with self.assertRaises(console.ErreurOptions):
            console.analyser(["--carte"])
        with self.assertRaises(console.ErreurOptions):
            console.analyser(["--inconnue"])

    def test_option_inconnue_code_1(self):
        with mock.patch("sys.stderr", io.StringIO()) as err:
            self.assertEqual(console.main(["--inconnue"]), 1)
        self.assertIn("option inconnue", err.getvalue())

    def test_aide_affichee(self):
        with mock.patch("sys.stdout", io.StringIO()) as out:
            self.assertEqual(console.main(["--aide"]), 0)
        self.assertIn("--sans-son", out.getvalue())


class Bureau(unittest.TestCase):
    def test_detection(self):
        self.assertTrue(console.sous_un_bureau({"WAYLAND_DISPLAY": "wayland-0"}))
        self.assertTrue(console.sous_un_bureau({"DISPLAY": ":0"}))
        self.assertFalse(console.sous_un_bureau({"TERM": "linux"}))

    def test_refus_sous_un_bureau(self):
        with mock.patch.dict("os.environ", {"WAYLAND_DISPLAY": "wayland-0"}), \
                mock.patch.object(console, "trouver_cartes") as trouver, \
                mock.patch("sys.stderr", io.StringIO()) as err:
            self.assertEqual(console.main([]), 1)
        trouver.assert_not_called()
        self.assertIn("Ctrl+Alt+F3", err.getvalue())


class Choix(unittest.TestCase):
    def test_carte_avec_son_d_abord(self):
        self.assertEqual(console.choisir_carte([WEBCAM, CARTE], None, "", [SOURCE]), CARTE)

    def test_carte_des_reglages(self):
        self.assertEqual(console.choisir_carte([WEBCAM, CARTE], None, "Webcam", [SOURCE]), WEBCAM)

    def test_carte_demandee(self):
        self.assertEqual(console.choisir_carte([WEBCAM, CARTE], "Webcam", "", [SOURCE]), WEBCAM)
        self.assertIsNone(console.choisir_carte([WEBCAM, CARTE], "Absente", "", [SOURCE]))

    def test_carte_des_reglages_absente(self):
        self.assertEqual(console.choisir_carte([WEBCAM, CARTE], None, "Absente", []), WEBCAM)

    def test_mode_demande_puis_reglages_puis_automatique(self):
        self.assertEqual(console.choisir_mode(CARTE, LENT.cle, Reglages()), LENT)
        self.assertIsNone(console.choisir_mode(CARTE, "mjpeg-1x1-1", Reglages()))
        self.assertEqual(console.choisir_mode(CARTE, None, Reglages(mode=BRUT.cle)), BRUT)
        # Sans test : la cadence la plus haute et la plus grande résolution
        self.assertEqual(console.choisir_mode(CARTE, None, Reglages()), RAPIDE)

    def test_mode_automatique_d_apres_le_test(self):
        tests = {CARTE.nom: [Resultat(LENT.cle, 30.0, 1.0, 2.0, 1000).vers_dict(),
                             Resultat(RAPIDE.cle, 0.0, 0.0, 0.0, 0, "rien reçu").vers_dict()]}
        self.assertEqual(console.choisir_mode(CARTE, None, Reglages(tests=tests)), LENT)


class Lancement(unittest.TestCase):
    def setUp(self):
        self.popens = []

        def popen(commande):
            p = mock.Mock(commande=commande)
            p.poll.return_value = None
            p.wait.return_value = 0
            self.popens.append(p)
            return p

        correctifs = [
            mock.patch.dict("os.environ", {}, clear=True),
            mock.patch.object(console.Reglages, "charger", return_value=Reglages(sortie=SORTIE.nom, tampon_son_ms=40)),
            mock.patch.object(console, "trouver_cartes", return_value=[WEBCAM, CARTE]),
            mock.patch.object(console.appareils, "lister_sources", return_value=[SOURCE]),
            mock.patch.object(console.appareils, "lister_sorties", return_value=[SORTIE]),
            mock.patch.object(console.subprocess, "Popen", side_effect=popen),
            mock.patch("sys.stderr", io.StringIO()),
        ]
        for c in correctifs:
            c.start()
            self.addCleanup(c.stop)

    def test_son_puis_mpv_en_console(self):
        self.assertEqual(console.main([]), 0)
        son, mpv = self.popens
        self.assertEqual(son.commande, ["pw-loopback", "-n", "lucarne", "-C", SOURCE.nom, "-l", "40",
                                        "-P", SORTIE.nom])
        self.assertEqual(mpv.commande[1], "av://v4l2:/dev/video2")
        self.assertIn("--gpu-context=drm", mpv.commande)
        self.assertIn("--drm-vrr-enabled=auto", mpv.commande)
        self.assertIn("video_size=1920x1080", " ".join(mpv.commande))
        son.terminate.assert_called_once()           # le son est arrêté à la fin de mpv

    def test_sans_son(self):
        self.assertEqual(console.main(["--sans-son"]), 0)
        self.assertEqual(len(self.popens), 1)
        self.assertEqual(self.popens[0].commande[0], "mpv")

    def test_code_de_mpv_rendu(self):
        def popen(commande):
            p = mock.Mock()
            p.wait.return_value = 3
            return p
        console.subprocess.Popen.side_effect = popen
        self.assertEqual(console.main(["--sans-son"]), 3)

    def test_aucune_carte(self):
        console.trouver_cartes.return_value = []
        self.assertEqual(console.main([]), 1)
        self.assertEqual(self.popens, [])

    def test_carte_ou_mode_introuvable(self):
        self.assertEqual(console.main(["--carte", "Absente"]), 1)
        self.assertEqual(console.main(["--mode", "mjpeg-1x1-1"]), 1)
        self.assertEqual(self.popens, [])

    def test_ctrl_c_arrete_tout(self):
        def popen(commande):
            p = mock.Mock(commande=commande)
            p.poll.return_value = None
            p.wait.side_effect = [KeyboardInterrupt, 0] if commande[0] == "mpv" else [0]
            self.popens.append(p)
            return p
        console.subprocess.Popen.side_effect = popen
        self.assertEqual(console.main([]), 130)
        for p in self.popens:
            p.terminate.assert_called_once()


class Arret(unittest.TestCase):
    def test_kill_apres_le_delai(self):
        p = mock.Mock()
        p.poll.return_value = None
        p.wait.side_effect = [subprocess.TimeoutExpired("x", 2), 0]
        console.arreter(p)
        p.terminate.assert_called_once()
        p.kill.assert_called_once()

    def test_deja_fini(self):
        p = mock.Mock()
        p.poll.return_value = 0
        console.arreter(p)
        p.terminate.assert_not_called()


if __name__ == "__main__":
    unittest.main()
