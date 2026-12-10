import io
import struct
import unittest
from fractions import Fraction

from lucarne import ecran_dedie as ed
from lucarne.modes import Mode


def logique(x, y, conns, principal=False):
    return (x, y, 1.0, 0, principal, [(c, "", "", "") for c in conns], {})


class TestOptions(unittest.TestCase):
    def test_analyse(self):
        o = ed.analyser(["--ecran", "HDMI-1", "--mode=nv12-1920x1080-60", "--sans-son"])
        self.assertEqual((o["ecran"], o["mode"], o["sans_son"]), ("HDMI-1", "nv12-1920x1080-60", True))

    def test_erreurs(self):
        with self.assertRaises(ed.ErreurOptions):
            ed.analyser(["--ecran"])
        with self.assertRaises(ed.ErreurOptions):
            ed.analyser(["--truc"])

    def test_commande(self):
        argv = ed.commande("HDMI-1", carte="USB3 Video", mode="yuyv422-1920x1080-60", sans_son=True)
        self.assertEqual(argv[2:], ["--ecran-dedie", "--ecran", "HDMI-1", "--carte", "USB3 Video",
                                    "--mode", "yuyv422-1920x1080-60", "--sans-son"])
        self.assertEqual(ed.analyser(argv[3:])["carte"], "USB3 Video")


class TestConfig(unittest.TestCase):
    logiques = [logique(0, 0, ["HDMI-1"]), logique(0, 1080, ["eDP-1"], principal=True)]
    modes = {"HDMI-1": "1920x1080@60", "eDP-1": "1920x1200@60"}

    def test_retire_et_recale(self):
        config = ed.config_sans(self.logiques, self.modes, "HDMI-1")
        self.assertEqual(config, [(0, 0, 1.0, 0, True, [("eDP-1", "1920x1200@60", {})])])

    def test_principal_force(self):
        config = ed.config_sans(self.logiques, self.modes, "eDP-1")
        self.assertTrue(config[0][4])

    def test_dernier_ecran_refuse(self):
        with self.assertRaises(ed.ErreurEcran):
            ed.config_sans([logique(0, 0, ["eDP-1"])], self.modes, "eDP-1")

    def test_resume_aller_retour(self):
        resume = ed.resume_logiques(self.logiques)
        config = ed.config_depuis_resume(resume, self.modes)
        self.assertEqual(config[1], (0, 1080, 1.0, 0, True, [("eDP-1", "1920x1200@60", {})]))

    def test_resume_deux_principaux(self):
        resume = [[0, 0, 1.0, 0, True, ["HDMI-1"]], [0, 1080, 1.0, 0, True, ["eDP-1"]]]
        config = ed.config_depuis_resume(resume, self.modes)
        self.assertEqual([l[4] for l in config], [True, False])

    def test_resume_ecran_disparu(self):
        resume = [[0, 0, 1.0, 0, True, ["DP-9"]], [0, 1080, 1.0, 0, False, ["eDP-1"]]]
        config = ed.config_depuis_resume(resume, self.modes)
        self.assertEqual(config, [(0, 1080, 1.0, 0, True, [("eDP-1", "1920x1200@60", {})])])

    def test_sans_deux_principaux(self):
        logiques = [logique(0, 0, ["HDMI-1"], principal=True), logique(0, 1080, ["eDP-1"], principal=True),
                    logique(1920, 0, ["DP-1"], principal=True)]
        config = ed.config_sans(logiques, dict(self.modes, **{"DP-1": "1920x1080@60"}), "HDMI-1")
        self.assertEqual([l[4] for l in config], [True, False])

    def test_ecrans(self):
        ecrans = [(("HDMI-1", "DEL", "DELL SE2222H", "X"), [], {"display-name": "Dell 22\""}),
                  (("eDP-1", "BOE", "", ""), [], {"is-builtin": True})]
        e = ed.ecrans_depuis_etat(ecrans, [logique(0, 0, ["eDP-1"])])
        self.assertEqual(e[0], ed.Ecran("HDMI-1", "Dell 22\"", False, False))
        self.assertTrue(e[1].actif and e[1].integre)


class TestRetour(unittest.TestCase):
    """Après le bail, GNOME met un instant à reprendre l'écran : retablir doit l'attendre."""
    resume = [[0, 0, 1.0, 0, False, ["HDMI-1"]], [0, 1080, 1.0, 0, True, ["eDP-1"]]]

    def ecran(self, c, a_louer=False):
        return ((c, "", "", ""), [], {"is-for-lease": a_louer})

    def test_manquants(self):
        self.assertEqual(ed._manquants(self.resume, [self.ecran("eDP-1")]), {"HDMI-1"})
        self.assertEqual(ed._manquants(self.resume, [self.ecran("eDP-1"), self.ecran("HDMI-1", True)]), {"HDMI-1"})
        self.assertEqual(ed._manquants(self.resume, [self.ecran("eDP-1"), self.ecran("HDMI-1")]), set())

    def test_attente(self):
        etats = [[self.ecran("eDP-1")], [self.ecran("eDP-1"), self.ecran("HDMI-1", True)],
                 [self.ecran("eDP-1"), self.ecran("HDMI-1")]]
        appels = []
        def faux_etat():
            appels.append(1)
            return len(appels), etats[min(len(appels), 3) - 1], [], {}
        ancien, ed.etat = ed.etat, faux_etat
        try:
            serie, ecrans = ed.attendre_retour(self.resume, delai=2, pause=0)
        finally:
            ed.etat = ancien
        self.assertEqual(serie, 3)
        self.assertEqual(len(ecrans), 2)

    def test_delai_depasse(self):
        ancien, ed.etat = ed.etat, lambda: (7, [self.ecran("eDP-1")], [], {})
        try:
            serie, _e = ed.attendre_retour(self.resume, delai=0, pause=0)
        finally:
            ed.etat = ancien
        self.assertEqual(serie, 7)


class TestDemande(unittest.TestCase):
    ecrans = [ed.Ecran("eDP-1", "Intégré", True, True), ed.Ecran("HDMI-1", "Dell", True, False)]

    def test_defaut_externe(self):
        self.assertEqual(ed.demander_ecran(self.ecrans, entree=lambda _: "", sortie=io.StringIO()), "HDMI-1")

    def test_numero_et_dernier(self):
        reponses = iter(["9", "1"])
        self.assertEqual(ed.demander_ecran(self.ecrans, "HDMI-1", entree=lambda _: next(reponses),
                                           sortie=io.StringIO()), "eDP-1")

    def test_un_seul_ecran(self):
        with self.assertRaises(ed.ErreurEcran):
            ed.demander_ecran(self.ecrans[:1], entree=lambda _: "", sortie=io.StringIO())


class TestWayland(unittest.TestCase):
    def test_chaine(self):
        b = ed.chaine_wayland("HDMI-1")
        self.assertEqual(len(b) % 4, 0)
        self.assertEqual(ed.lire_chaine(b + b"zzzz"), ("HDMI-1", len(b)))

    def test_decoupage(self):
        tampon = ed.message_wayland(3, 2, struct.pack("<I", 7)) + ed.message_wayland(4, 0)[:5]
        messages, reste = ed.decouper_messages(tampon)
        self.assertEqual(messages, [(3, 2, struct.pack("<I", 7))])
        self.assertEqual(len(reste), 5)


class TestPipeline(unittest.TestCase):
    def test_brut(self):
        p = ed.description_pipeline("/dev/video2", Mode("yuyv422", 1920, 1080, Fraction(60)), 42)
        self.assertIn("format=YUY2,width=1920,height=1080,framerate=60/1", p)
        self.assertIn("connector-id=42", p)
        self.assertNotIn("jpegdec", p)
        # Le plan loué n'affiche que du RGB : conversion obligatoire avant kmssink.
        self.assertIn("videoconvert n-threads=0 ! video/x-raw,format=BGRx ! kmssink", p)

    def test_mjpeg(self):
        p = ed.description_pipeline("/dev/video2", Mode("mjpeg", 1280, 720, Fraction(30)), 1)
        self.assertIn("image/jpeg", p)
        self.assertIn("jpegdec", p)


if __name__ == "__main__":
    unittest.main()


class TestAmorce:
    def test_description(self):
        d = ed.description_amorce(516)
        assert "pattern=black" in d and "format=BGRx" in d and "connector-id=516" in d

    def test_amorcer_ouvre_puis_ferme(self, monkeypatch):
        etats = []

        class Sortie:
            def set_property(self, nom, valeur):
                etats.append((nom, valeur))

        class Pipeline:
            def get_by_name(self, nom):
                return Sortie()

            def set_state(self, etat):
                etats.append(etat)

        class FauxGst:
            class State:
                PLAYING, NULL = "lecture", "arret"

            @staticmethod
            def parse_launch(description):
                return Pipeline()

        class Bail:
            connecteur_id, fd = 516, 42

        monkeypatch.setattr(ed.time, "sleep", lambda s: None)
        ed.amorcer(FauxGst, Bail())
        assert etats == [("fd", 42), "lecture", "arret"]
