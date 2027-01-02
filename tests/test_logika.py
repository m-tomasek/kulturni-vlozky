"""Testy čisté logiky (bez sítě). Spouští se v CI před sběrem: python -m unittest discover -s tests"""
import datetime as dt
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import run  # noqa: E402
from scrapers import dox, obecny, spolecne  # noqa: E402

D = dt.date(2026, 11, 16)


def a(zdroj, nazev, misto, cas="20:00", datum="2026-11-20", **kw):
    return dict({"zdroj": zdroj, "nazev": nazev, "misto": misto, "cas": cas, "datum": datum, "stav": "neznamo"}, **kw)


class Slouceni(unittest.TestCase):
    TYPY = {"jazzdock": "primarni", "kis": "primarni", "goout": "agregator"}

    def test_stejny_nazev_na_jinych_scenach_zustane(self):
        v, _ = run.slouc({"goout": [a("goout", "Vernisáž", "Galerie A"), a("goout", "Vernisáž", "Galerie B")]}, self.TYPY)
        self.assertEqual(len(v), 2)

    def test_agregator_se_neslouci_s_jinou_scenou(self):
        v, _ = run.slouc({"jazzdock": [a("jazzdock", "Jam Session", "Jazz Dock")],
                          "goout": [a("goout", "Jam Session", "Reduta Jazz Club"), a("goout", "Jam Session", "Jazz Dock")]},
                         self.TYPY)
        self.assertEqual(sorted(x["misto"] for x in v), ["Jazz Dock", "Reduta Jazz Club"])
        self.assertEqual(next(x for x in v if x["zdroj"] == "jazzdock")["dalsi_zdroje"], ["goout"])

    def test_shodny_dlouhy_nazev_se_slouci_i_pri_jinem_nazvu_mista(self):
        v, _ = run.slouc({"kis": [a("kis", "Večer deskových her pro dospělé", "KIŠ")],
                          "goout": [a("goout", "Večer deskových her pro dospělé", "Karlínské Spektrum")]}, self.TYPY)
        self.assertEqual(len(v), 1)

    def test_jiny_nazev_na_stejne_scene_ve_stejny_cas_je_tataz_akce(self):
        v, _ = run.slouc({"jazzdock": [a("jazzdock", "Krystof Trio", "Jazz Dock", "21:00")],
                          "goout": [a("goout", "Večer mladého jazzu", "Jazz Dock", "21:00"),
                                    a("goout", "Úplně jiná akce", "Jazz Dock", "18:00")]}, self.TYPY)
        self.assertEqual(sorted((x["zdroj"], x["cas"]) for x in v), [("goout", "18:00"), ("jazzdock", "21:00")])

    def test_prekryv_s_agregatorem(self):
        zdroje = {"jazzdock": [a("jazzdock", "Koncert A", "Jazz Dock", "19:00"), a("jazzdock", "Koncert B", "Jazz Dock", "22:00"),
                               a("jazzdock", "Daleko", "Jazz Dock", datum="2027-03-01")],
                  "goout": [a("goout", "Koncert A", "Jazz Dock", "19:00"), a("goout", "Workshop", "Jazz Dock", "10:00"),
                            a("goout", "Jinde", "Reduta Jazz Club", "19:00")]}
        v, _ = run.slouc(zdroje, self.TYPY)
        self.assertEqual(run.pokryti_agregatorem(v, zdroje, self.TYPY, "2026-12-06"),
                         {"jazzdock": {"z": 2, "shoda": 1, "navic": 1}})

    def test_jiny_cas_neni_duplicita(self):
        v, _ = run.slouc({"goout": [a("goout", "Film X", "Bio Oko", "17:00"), a("goout", "Film X", "Bio Oko", "20:30")]}, self.TYPY)
        self.assertEqual(len(v), 2)


class Porovnani(unittest.TestCase):
    def nova(self, **kw):
        x = a("x", "Akce", "Scéna", **kw)
        x["id"] = run.ident(x)
        return x

    def test_nova_akce(self):
        v, s = run.porovnej([self.nova()], [], {"x"}, D)
        self.assertEqual((s["nove"], v[0]["poprve_videno"]), (1, D.isoformat()))

    def test_prvni_sber_noveho_zdroje_neni_novinka(self):
        v, _ = run.porovnej([self.nova()], [], {"x"}, D, nove_zdroje={"x"}, zalozeno="2026-10-01")
        self.assertEqual(v[0]["poprve_videno"], "2026-10-01")

    def test_zmizela_akce_se_nejdriv_oznaci_a_pak_odstrani(self):
        minule = [dict(self.nova(), poprve_videno="2026-11-01")]
        for den in range(1, run.ZMIZELA_ZRUSENO_PO):
            for _ in range(3):  # víc běhů za den se počítá jednou
                minule, s = run.porovnej([], minule, {"x"}, D + dt.timedelta(days=den))
                self.assertEqual((len(minule), minule[0]["chybi_behu"]), (1, den))
        minule, s = run.porovnej([], minule, {"x"}, D + dt.timedelta(days=run.ZMIZELA_ZRUSENO_PO))
        self.assertEqual((minule, s["odstranene"]), ([], 1))

    def test_nenacteny_zdroj_nic_nerusi(self):
        minule = [dict(self.nova(), poprve_videno="2026-11-01")]
        v, _ = run.porovnej([], minule, set(), D)
        self.assertNotIn("chybi_behu", v[0])


class RokZNadpisu(unittest.TestCase):
    def test_probehle_akce_bez_roku_nejdou_do_pristiho_roku(self):
        html = ("<table><tr><td>PROBĚHLÉ AKCE BŘEZEN 2026</td></tr><tr><td>3. 3.</td><td>Praha 2</td><td>Stará</td></tr>"
                "<tr><td>18.12.-28.2.</td><td>Praha 6</td><td>Výstava</td></tr>"
                "<tr><td>LEDEN 2027</td></tr><tr><td>15. 1.</td><td>Praha 2</td><td>Nová</td></tr></table>")
        zdroj = {"urls": ["https://x.cz/"], "blok": "tr", "nazev_css": "td:nth-of-type(3)",
                 "datum": "td:nth-of-type(1)", "rok_z_nadpisu": True}
        nalez = {x["nazev"]: str(x["datum"]) for x in obecny.ziskej(lambda u: html, zdroj, dt.date(2027, 1, 2))}
        self.assertEqual(nalez.get("Stará", "2026-03-03"), "2026-03-03")
        self.assertEqual(nalez.get("Výstava", "2025-12-18"), "2025-12-18")
        self.assertEqual(nalez["Nová"], "2027-01-15")

    def test_chybne_ulozene_akce_se_zahodi(self):
        stare = [{"id": "1", "zdroj": "m", "poprve_videno": "2026-11-14"},
                 {"id": "2", "zdroj": "m", "poprve_videno": "2026-11-14"},
                 {"id": "3", "zdroj": "m", "poprve_videno": "2027-01-02"}]
        zdroje = [{"id": "m", "zapomenout_pred": "2027-01-01"}]
        zbytek = run.bez_chybnych(stare, [{"id": "1", "zdroj": "m"}], zdroje)
        self.assertEqual([x["id"] for x in zbytek], ["1", "3"])
        self.assertEqual(run.bez_chybnych(stare, [], zdroje), stare)


class Data(unittest.TestCase):
    def test_odvod_rok(self):
        self.assertEqual(spolecne.odvod_rok(5, 1, dt.date(2026, 12, 20)), dt.date(2027, 1, 5))
        self.assertEqual(spolecne.odvod_rok(20, 12, dt.date(2027, 1, 5)), dt.date(2026, 12, 20))
        self.assertEqual(spolecne.odvod_rok(20, 11, D), dt.date(2026, 11, 20))

    def test_zacatek_dlouheho_rozsahu(self):
        konec = spolecne.odvod_rok(30, 11, D)
        self.assertEqual((spolecne.zacatek_pred(1, 6, konec), konec), (dt.date(2026, 6, 1), dt.date(2026, 11, 30)))
        self.assertEqual(spolecne.zacatek_pred(20, 12, dt.date(2027, 1, 10)), dt.date(2026, 12, 20))

    def test_dox_rozsah(self):
        self.assertEqual(dox.rozsah("4. 9. 2026 – 24. 1. 2027"), (dt.date(2026, 9, 4), dt.date(2027, 1, 24)))
        self.assertEqual(dox.rozsah("28. 12. – 3. 1. 2027"), (dt.date(2026, 12, 28), dt.date(2027, 1, 3)))
        self.assertEqual(dox.rozsah("18. 11. 2026, 17:30"), (dt.date(2026, 11, 18), None))

    def test_cas(self):
        self.assertEqual(spolecne.cas("začátek v 19.30 hod"), "19:30")
        self.assertIsNone(spolecne.cas("bez času"))


class Odolnost(unittest.TestCase):
    def test_jedna_spatna_adresa_neshodi_zdroj(self):
        import requests

        def stahni(url):
            if url == "b":
                raise requests.ConnectionError("x")
            return "obsah " + url

        m = run.mekky_stahovac(stahni, ["a", "b", "c"])
        self.assertEqual([m("a"), m("b"), m("c")], ["obsah a", "", "obsah c"])
        self.assertEqual((m.uspechy, len(m.chyby)), (2, 1))
        with self.assertRaises(requests.ConnectionError):
            run.mekky_stahovac(stahni, ["b"])("b")  # jediná adresa: chyba je chyba zdroje
        with self.assertRaises(requests.ConnectionError):
            run.mekky_stahovac(lambda u: stahni("b"), ["a", "c"])("detail")  # vedlejší adresa (detail akce)

    def test_ulozeni_akci_po_radcich(self):
        import json
        import tempfile
        akce = [a("x", 'Název s "uvozovkami"', "Scéna"), a("x", "Druhá", "Scéna")]
        with tempfile.TemporaryDirectory() as d:
            c = pathlib.Path(d) / "akce.json"
            run.uloz_akce(c, {"zalozeno": "2026-11-01"}, akce)
            self.assertEqual(json.loads(c.read_text(encoding="utf-8")), {"meta": {"zalozeno": "2026-11-01"}, "akce": akce})
            self.assertEqual(len(c.read_text(encoding="utf-8").splitlines()), 5)

    def test_posun_okna_agregatoru_neni_novinka(self):
        x = a("goout", "Akce", "Scéna", _okraj=True)
        x["id"] = run.ident(x)
        v, _ = run.porovnej([x], [], {"goout"}, D, zalozeno="2026-10-01")
        self.assertEqual(v[0]["poprve_videno"], "2026-10-01")


class CelyBeh(unittest.TestCase):
    """Celý běh run.main() nanečisto: bez sítě, v dočasné složce, se třemi vymyšlenými zdroji."""

    def beh(self, slozka, pokusy):
        import json
        import types
        from unittest import mock

        import requests

        def chyba500():
            r = requests.Response()
            r.status_code = 500
            return requests.HTTPError(response=r)

        def modul(zid):
            def ziskej(stahni, zdroj, dnes):
                pokusy[zid] = pokusy.get(zid, 0) + 1
                if zid == "mrtvy" or (zid == "kolisavy" and pokusy[zid] == 1):
                    raise chyba500()
                return [spolecne.akce(nazev=f"Akce {zid} {i}", datum=dnes + dt.timedelta(days=i + 1), cas="19:00",
                                      misto=zid, url="https://x.cz/") for i in range(3)]
            return types.SimpleNamespace(ziskej=ziskej)

        with mock.patch.object(run, "KOREN", slozka), mock.patch.object(run, "DATA", slozka / "data"), \
                mock.patch.object(run, "nacti", modul), mock.patch.object(run, "vytvor_stahovac", lambda: None), \
                mock.patch("builtins.print"):
            run.main()
        return (json.loads((slozka / "data" / "akce.json").read_text(encoding="utf-8")),
                json.loads((slozka / "data" / "zdravi.json").read_text(encoding="utf-8")),
                (slozka / "data" / "problemy.md").read_text(encoding="utf-8"))

    def test_vypadky(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            slozka = pathlib.Path(d)
            (slozka / "zdroje.yml").write_text("zdroje:\n" + "".join(
                f"  - {{id: {z}, nazev: {z}, urls: ['https://{z}.cz/']}}\n" for z in ("dobry", "kolisavy", "mrtvy")), encoding="utf-8")
            (slozka / "pravidla.yml").write_text((run.KOREN / "pravidla.yml").read_text(encoding="utf-8"), encoding="utf-8")
            pokusy = {}
            akce, zdravi, problemy = self.beh(slozka, pokusy)
            # kolísavý zdroj dostal druhý pokus a prošel; mrtvý se první den nehlásí
            self.assertEqual(pokusy, {"dobry": 1, "kolisavy": 2, "mrtvy": 2})
            self.assertEqual(sorted({a["zdroj"] for a in akce["akce"]}), ["dobry", "kolisavy"])
            self.assertTrue(zdravi["kolisavy"]["ok"])
            self.assertEqual((zdravi["mrtvy"]["ok"], zdravi["mrtvy"]["hlasit"], problemy.strip()), (False, False, ""))
            # další běh týž den nic nemění, druhý den po sobě už se mrtvý zdroj hlásí
            _, zdravi, _ = self.beh(slozka, {})
            self.assertFalse(zdravi["mrtvy"]["hlasit"])
            soubor = slozka / "data" / "zdravi.json"
            soubor.write_text(soubor.read_text(encoding="utf-8").replace(
                f'"nefunguje_od": "{dt.date.today()}"', f'"nefunguje_od": "{dt.date.today() - dt.timedelta(days=1)}"'), encoding="utf-8")
            akce, zdravi, problemy = self.beh(slozka, {})
            self.assertTrue(zdravi["mrtvy"]["hlasit"])
            self.assertIn("mrtvy", problemy)
            self.assertEqual(len(akce["akce"]), 6)

    def test_varovani_se_pocita_po_dnech(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            slozka = pathlib.Path(d)
            (slozka / "data").mkdir()
            (slozka / "zdroje.yml").write_text("zdroje:\n  - {id: dobry, nazev: dobry, urls: ['https://dobry.cz/']}\n", encoding="utf-8")
            (slozka / "pravidla.yml").write_text("{}", encoding="utf-8")
            soubor = slozka / "data" / "zdravi.json"
            soubor.write_text(json.dumps({"dobry": {"ok": True, "pocet": 50}}), encoding="utf-8")
            for _ in range(3):  # ruční běhy týž den nejsou „několik dní po sobě“
                _, zdravi, problemy = self.beh(slozka, {})
                self.assertEqual((zdravi["dobry"]["varovani_behu"], zdravi["dobry"]["hlasit"], problemy), (1, False, ""))
            zdravi["dobry"]["varovani_den"] = (dt.date.today() - dt.timedelta(days=1)).isoformat()
            soubor.write_text(json.dumps(zdravi), encoding="utf-8")
            _, zdravi, problemy = self.beh(slozka, {})
            self.assertEqual((zdravi["dobry"]["varovani_behu"], zdravi["dobry"]["hlasit"]), (2, True))
            self.assertIn("dobry", problemy)


class OdmitnutyZdroj(unittest.TestCase):
    def test_preskoceny_na_githubu_nehlasi_pokles(self):
        """Web odmítá GitHub (403): zdroj se přeskočí, nevaruje o poklesu a pamatuje si minulý počet."""
        import json
        import tempfile
        import types
        from unittest import mock

        import requests

        def ziskej(stahni, zdroj, dnes):
            r = requests.Response()
            r.status_code = 403
            raise requests.HTTPError(response=r)

        with tempfile.TemporaryDirectory() as d:
            slozka = pathlib.Path(d)
            (slozka / "data").mkdir()
            (slozka / "zdroje.yml").write_text(
                "zdroje:\n  - {id: z, nazev: z, odmita_github: true, urls: ['https://z.cz/']}\n", encoding="utf-8")
            (slozka / "pravidla.yml").write_text("{}", encoding="utf-8")
            (slozka / "data" / "zdravi.json").write_text(
                json.dumps({"z": {"ok": True, "pocet": 50, "varovani_behu": 3}}), encoding="utf-8")
            with mock.patch.object(run, "KOREN", slozka), mock.patch.object(run, "DATA", slozka / "data"), \
                    mock.patch.object(run, "nacti", lambda zid: types.SimpleNamespace(ziskej=ziskej)), \
                    mock.patch.object(run, "vytvor_stahovac", lambda: None), \
                    mock.patch.dict(run.os.environ, {"GITHUB_ACTIONS": "true"}), mock.patch("builtins.print"):
                run.main()
            z = json.loads((slozka / "data" / "zdravi.json").read_text(encoding="utf-8"))["z"]
            self.assertEqual((z["varovani"], z["pocet"], z["hlasit"]), (None, 50, False))
            self.assertEqual((slozka / "data" / "problemy.md").read_text(encoding="utf-8"), "")


class KratkeNazvy(unittest.TestCase):
    def test_stejny_kratky_nazev_je_tataz_akce(self):
        for nazev in ("Akt", "The Act"):
            v, _ = run.slouc({"web": [a("web", nazev, "Žižkovské divadlo J. C. – Hlavní sál")],
                              "goout": [a("goout", nazev, "Žižkovské divadlo Járy Cimrmana")]},
                             {"web": "primarni", "goout": "agregator"})
            self.assertEqual(len(v), 1, nazev)


class Stranka(unittest.TestCase):
    def test_vyber_mista_neroztahne_mobil(self):
        html = (run.KOREN / "index.html").read_text(encoding="utf-8")
        self.assertIn(".filters select{max-width:100%;min-width:0}", html)

    def test_neuplne_zdroje_zvlast(self):
        html = (run.KOREN / "index.html").read_text(encoding="utf-8")
        self.assertIn("Možná neúplné:", html)


class Rozdeleni(unittest.TestCase):
    def test_tydny_a_prubezne(self):
        from nastroje import rozdel
        akce = [a("x", "Dnes", "S", datum="2026-11-16"), a("x", "Příští týden", "S", datum="2026-11-24"),
                a("x", "Výstava", "S", datum="2026-11-01", konec_datum="2026-12-31"),
                a("x", "Festival", "S", datum="2026-11-20", konec_datum="2026-11-22"),
                a("x", "Proběhlo", "S", datum="2026-11-10")]
        p, t = rozdel.rozdel(akce, D)
        self.assertEqual(sorted(x["nazev"] for x in p), ["Festival", "Výstava"])
        self.assertEqual({k: [x["nazev"] for x in v] for k, v in t.items()}, {"2026-47": ["Dnes"], "2026-48": ["Příští týden"]})


class PrevzetiJinymZdrojem(unittest.TestCase):
    def test_goout_akci_prevezme_web_mista(self):
        stara = a("goout", "Musí se žít", "Kino Atlas – Modrý sál", cas="19:15", datum="2026-12-10",
                  id="g1", poprve_videno="2026-11-14")
        nova = a("atlas", "Musí se žít", "Kino Atlas – Modrý sál", cas="19:15", datum="2026-12-10", id="a1")
        v, s = run.porovnej([nova], [stara], {"goout", "atlas"}, D)
        self.assertEqual([(x["id"], x["poprve_videno"]) for x in v], [("a1", "2026-11-14")])
        self.assertEqual((s["nove"], s["zmizele"]), (0, 0))
        # další den: stará GoOut akce už nemá být mezi zmizelými
        v, s = run.porovnej([dict(nova)], [dict(nova), dict(stara, chybi_behu=1)], {"goout", "atlas"}, D)
        self.assertEqual([x["id"] for x in v], ["a1"])
        self.assertEqual(s["zmizele"], 0)


class DivadloSklep(unittest.TestCase):
    def test_terminy(self):
        from scrapers import sklep
        h = ('<div class="shows-list"><h3>Listopad 2026</h3><div class="row"><div class="col-lg-5"><span>Po</span>'
             '30. 11. Výběr z Besídek</div><div class="col-lg-7 place">Praha, Dobeška, VYPRODÁNO - 19:30</div></div>'
             '<h3>Leden 2027</h3><div class="row"><div class="col-lg-5"><span>Ne</span>24. 1. Besídka 2027</div>'
             '<div class="col-lg-7 place">Praha, Dobeška - 19:30 <a href="https://1url.cz/x">Koupit</a></div></div></div>')
        v = sklep.ziskej(lambda u: h, {"urls": ["x"]}, D)
        self.assertEqual([(x["nazev"], x["datum"], x["cas"], x["misto"], x["stav"]) for x in v],
                         [("Výběr z Besídek", "2026-11-30", "19:30", "Divadlo Dobeška", "vyprodano"),
                          ("Besídka 2027", "2027-01-24", "19:30", "Divadlo Dobeška", "volno")])


class Opakovani(unittest.TestCase):
    def test_sbaleni_prohlidek(self):
        xs = [a("goout", "Neviditelná výstava", "Novoměstská radnice", cas=f"{h:02d}:{m:02d}", datum="2026-12-03")
              for h in range(12, 15) for m in (0, 30)]
        xs.append(a("goout", "Koncert", "Novoměstská radnice", cas="19:00", datum="2026-12-03"))
        v = run.sbal_opakovani(xs)
        self.assertEqual(len(v), 2)
        s = next(x for x in v if x.get("opakovani"))
        self.assertEqual((s["cas"], s["posledni_cas"], s["opakovani"]), ("12:00", "14:30", 6))

    def test_stare_casy_nejsou_zmizele(self):
        stare = [a("goout", "Neviditelná výstava", "Radnice", cas=c, datum="2026-12-03", id=f"s{i}", poprve_videno="2026-11-14")
                 for i, c in enumerate(["12:00", "12:30", "13:00"])]
        nova = a("goout", "Neviditelná výstava", "Radnice", cas="12:00", datum="2026-12-03", id="s0", opakovani=3,
                 posledni_cas="13:00")
        v, st = run.porovnej([nova], stare, {"goout"}, D)
        self.assertEqual([x["id"] for x in v], ["s0"])
        self.assertEqual(st["zmizele"], 0)


class Uplnost(unittest.TestCase):
    def test_dny_bez_akci(self):
        html = ('<div><time datetime="2026-12-01">1</time> Čt 10. 12. a 12. prosince'
                '<script type="application/ld+json">{"startDate":"2026-12-20T19:00"}</script> 1.1.2020</div>')
        akce = [a("x", "Film", "S", datum="2026-12-10")]
        self.assertEqual(run.kontrola_uplnosti([html], akce, D, D + dt.timedelta(days=120)),
                         (3, ["2026-12-12", "2026-12-20"], False))


class KinoAtlas(unittest.TestCase):
    def test_davky_a_detske(self):
        from scrapers import atlas
        h1 = ('<div class="batch"><div class="line date"><span>Čt</span>&nbsp;10. 12. </div>'
              '<div class="line event"><div class="time">19:15</div><div class="location">Modrý sál</div>'
              '<div class="title"><a href="?program=9980">Musí se žít</a></div></div>'
              '<div class="line event"><div class="time">10:00</div><div class="title"><a href="?program=1">Mia</a></div>'
              '<div class="tags"><span title="Dětský Atlas" class="tag cyklus">Dětský Atlas</span></div></div></div>'
              '<div class="variables" data-next-cnt="5" data-last-date="2026-12-10"></div>')
        h2 = ('<div class="batch"><div class="line date">So 12. 12.</div><div class="line event"><div class="time">17:30</div>'
              '<div class="title"><a href="?program=9983">Musí se žít</a></div></div></div>'
              '<div class="variables" data-next-cnt="0" data-last-date="2026-12-12"></div>')
        dotazy = []

        def stahni(url):
            dotazy.append(url)
            return h1 if len(dotazy) == 1 else h2
        vysledek = atlas.ziskej(stahni, {}, D)
        self.assertEqual([(x["nazev"], x["datum"], x["cas"]) for x in vysledek],
                         [("Musí se žít", "2026-12-10", "19:15"), ("Musí se žít", "2026-12-12", "17:30")])
        self.assertIn("date=2026-12-11", dotazy[1])


class CasyZWebu(unittest.TestCase):
    def test_dva_casy_pred_nazvem(self):
        from scrapers import obecny
        h = """<div class="a"><a href="/x"><p>Čt 21. 1. 2027,
            11–14 h a&nbsp;15–18 h<br>Výtvarná dílna pro seniory</p></a></div>"""
        zdroj = {"urls": ["https://x.cz/"], "blok": "div.a", "nazev_css": "p", "nazev_bez_data": True}
        v = obecny.ziskej(lambda u: h, zdroj, D)
        self.assertEqual((v[0]["nazev"], v[0]["cas"]), ("Výtvarná dílna pro seniory", "11:00"))

    def test_hrdinu_pulnoc_je_bez_casu(self):
        from scrapers import hrdinu
        h = """<ul><li itemtype="http://schema.org/Event" data-date="2027-02-17 00:00:00"><h2>Festival</h2></li></ul>"""
        v = hrdinu.ziskej(lambda u: h, {"urls": ["https://x.cz/"]}, D)
        self.assertEqual((v[0]["datum"], v[0]["cas"]), ("2027-02-17", None))


if __name__ == "__main__":
    unittest.main()
