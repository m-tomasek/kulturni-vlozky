"""Provozní oznámení není akce (bez sítě)."""
import pathlib
import sys
import unittest

import yaml

KOREN = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOREN))

import run  # noqa: E402

PRAVIDLA = run.priprav_pravidla(yaml.safe_load((KOREN / "pravidla.yml").read_text(encoding="utf-8")))


class Oznameni(unittest.TestCase):
    def test_klub_uzavren_se_vynecha(self):
        a = {"nazev": "Klub uzavřen", "stav": "neznamo", "mimo_prahu": False}
        self.assertIsNotNone(run.duvod_vynechani(a, PRAVIDLA))

    def test_sport_a_clenske_hodiny_se_vynechaji(self):
        def duvod(nazev, znacky):
            return run.duvod_vynechani({"nazev": nazev, "znacky": znacky, "stav": "neznamo", "mimo_prahu": False}, PRAVIDLA)
        self.assertIsNotNone(duvod("OKTAGON 100", "in_city · sport"))
        self.assertIsNotNone(duvod("Členská otevírací doba: Tragikomedie", "exhibitions"))
        self.assertIsNone(duvod("Fotbalový rytíř", "Divadlo, sportovní, fotbal"))
        self.assertIsNone(duvod("Olympijské plakáty", "exhibitions · sport"))

    def test_prani_a_cviceni_se_vynechaji(self):
        def duvod(nazev):
            return run.duvod_vynechani({"nazev": nazev, "stav": "neznamo", "mimo_prahu": False}, PRAVIDLA)
        self.assertIsNotNone(duvod("Krásné a pokojné Vánoce a nový rok, plný zdraví"))
        self.assertIsNotNone(duvod("Cvičení na židlích pro seniory: leden 2027"))
        self.assertIsNotNone(duvod("Sobotní hathajóga"))
        self.assertIsNone(duvod("Vánoce v Praze – koncert"))
        self.assertIsNotNone(duvod("Signal Yoga powered by ROSSMANN: 360° jóga × brunch"))
        self.assertIsNotNone(duvod("Zápis do MŠ Semínko na druhé pololetí"))
        self.assertIsNotNone(duvod("P*fest | Celofestivalová permanentka"))
        self.assertIsNotNone(duvod("New Year’s Flow: Beauty & Yoga Festival"))
        self.assertIsNotNone(duvod("Roční permanentka Na památky – projekt NPÚ pro rok 2027"))
        self.assertIsNotNone(duvod("Jemná jóga na Vikovce"))
        self.assertIsNotNone(duvod("Jóga & Brunch s Markét"))
        self.assertIsNone(duvod("Jóga s živou hudbou"))
        self.assertIsNotNone(duvod("Veřejná kluziště Prahy 8"))


class CastecnyBeh(unittest.TestCase):
    def test_problem_nenactenych_zdroju_zustava(self):
        zdravi = {"a": {"nazev": "A", "url": "u", "hlasit": True, "chyba": "nic", "nefunguje_od": "2026-12-21"},
                  "b": {"nazev": "B", "hlasit": False, "chyba": "nic"}}
        self.assertEqual(run.trvajici_problemy(zdravi, {"b"}), ["- **A**: nic (nefunguje od 21. 12.) – u"])
        self.assertEqual(run.trvajici_problemy(zdravi, {"a"}), [])
