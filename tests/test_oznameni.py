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


class CastecnyBeh(unittest.TestCase):
    def test_problem_nenactenych_zdroju_zustava(self):
        zdravi = {"a": {"nazev": "A", "url": "u", "hlasit": True, "chyba": "nic", "nefunguje_od": "2026-12-21"},
                  "b": {"nazev": "B", "hlasit": False, "chyba": "nic"}}
        self.assertEqual(run.trvajici_problemy(zdravi, {"b"}), ["- **A**: nic (nefunguje od 21. 12.) – u"])
        self.assertEqual(run.trvajici_problemy(zdravi, {"a"}), [])
