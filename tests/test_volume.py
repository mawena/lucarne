import json
import unittest

from lucarne.volume import borner, commandes_reglage, texte_volume, trouver_flux


def flux(index, nom, pid=""):
    return {"index": index, "properties": {"node.name": nom, "application.process.id": pid}}


class TrouverFlux(unittest.TestCase):
    def test_flux_de_lucarne(self):
        texte = json.dumps([flux(3, "firefox"), flux(7, "output.lucarne", "1234")])
        self.assertEqual(trouver_flux(texte, 1234), 7)
        self.assertEqual(trouver_flux(texte), 7)

    def test_prefere_le_processus_lance(self):
        texte = json.dumps([flux(7, "output.lucarne", "1234"), flux(9, "output.lucarne", "999")])
        self.assertEqual(trouver_flux(texte, "1234"), 7)
        self.assertEqual(trouver_flux(texte, 42), 9)          # inconnu : le plus récent

    def test_absent_ou_illisible(self):
        self.assertIsNone(trouver_flux(json.dumps([flux(3, "input.lucarne")])))
        self.assertIsNone(trouver_flux("pas du json"))
        self.assertIsNone(trouver_flux(""))
        self.assertIsNone(trouver_flux(json.dumps({"index": 1})))
        self.assertIsNone(trouver_flux(json.dumps(["x", {"index": "a", "properties": {"node.name": "output.lucarne"}}])))


class Reglage(unittest.TestCase):
    def test_commandes(self):
        self.assertEqual(commandes_reglage(7, 80, False),
                         [["pactl", "set-sink-input-volume", "7", "80%"], ["pactl", "set-sink-input-mute", "7", "0"]])
        self.assertEqual(commandes_reglage(7, 400, True)[0][-1], "150%")
        self.assertEqual(commandes_reglage(7, -5, True)[1][-1], "1")

    def test_bornes_et_texte(self):
        self.assertEqual(borner(72.6), 73)
        self.assertEqual(texte_volume(80, False), "Volume : 80 %")
        self.assertEqual(texte_volume(80, True), "Son coupé")
