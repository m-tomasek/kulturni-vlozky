"""Šetrné stahování: robots.txt, žádné předstírání prohlížeče, pauza po odmítnutí. Bez internetu."""
import datetime as dt
import json
import pathlib
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import requests  # noqa: E402

import run  # noqa: E402
import stahovani  # noqa: E402
from scrapers import atvu, colosseum, obecny, spolecne  # noqa: E402

DNES = dt.date(2026, 12, 22)


class Robots(unittest.TestCase):
    def test_pravidla(self):
        p, _ = stahovani.pravidla_robots("User-Agent: *\nAllow: /\nDisallow: /api/\n\nUser-agent: Jiny\nDisallow: /")
        self.assertTrue(stahovani.povoleno(p, "https://x.cz/cs/vypis"))
        self.assertFalse(stahovani.povoleno(p, "https://x.cz/api/title?a=1"))
        p, pauza = stahovani.pravidla_robots("User-agent: a\nUser-agent: *\nDisallow: /*?*\nDisallow: /k$\nCrawl-delay: 5")
        self.assertFalse(stahovani.povoleno(p, "https://x.cz/program?month=2027-01"))
        self.assertTrue(stahovani.povoleno(p, "https://x.cz/program"))
        self.assertFalse(stahovani.povoleno(p, "https://x.cz/k"))
        self.assertTrue(stahovani.povoleno(p, "https://x.cz/kino"))
        self.assertEqual(pauza, 5)
        self.assertEqual(stahovani.pravidla_robots("<!DOCTYPE html>Disallow: /"), ([], 0))
        self.assertTrue(stahovani.povoleno(stahovani.pravidla_robots("User-agent: *\nDisallow:")[0], "https://x.cz/"))

    def test_stahovac(self):
        dotazy = []

        def get(s, url, **kw):
            dotazy.append((url, kw, s.headers["User-Agent"]))
            r = requests.Response()
            r.status_code = 403 if "odmitne" in url and "robots" not in url else 200
            r._content = b"User-agent: *\nDisallow: /tajne" if "robots" in url else b"obsah"
            return r

        with mock.patch.object(requests.Session, "get", get), mock.patch.object(stahovani.time, "sleep"):
            s = stahovani.vytvor_stahovac()
            self.assertEqual(s("https://x.cz/a"), "obsah")
            s("https://x.cz/b")
            with self.assertRaises(stahovani.ZakazRobotu):
                s("https://x.cz/tajne/1")
            with self.assertRaises(requests.HTTPError):
                s("https://odmitne.cz/a")
        self.assertEqual([u for u, _, _ in dotazy], ["https://x.cz/robots.txt", "https://x.cz/a", "https://x.cz/b",
                                                     "https://odmitne.cz/robots.txt", "https://odmitne.cz/a"])
        self.assertTrue(all("KulturniVlozky" in ua and "headers" not in kw for _, kw, ua in dotazy))


class Pauza(unittest.TestCase):
    def test_odmitnuty_web_ma_tyden_pauzu(self):
        pokusy = []

        def ziskej(stahni, zdroj, dnes):
            pokusy.append(1)
            r = requests.Response()
            r.status_code = 403
            raise requests.HTTPError(response=r)

        with tempfile.TemporaryDirectory() as d:
            s = pathlib.Path(d)
            (s / "data").mkdir()
            (s / "zdroje.yml").write_text("zdroje:\n  - {id: z, nazev: z, urls: ['https://z.cz/']}\n", encoding="utf-8")
            (s / "pravidla.yml").write_text("{}", encoding="utf-8")
            zitra = (dt.date.today() + dt.timedelta(days=2)).isoformat()
            (s / "data" / "akce.json").write_text(json.dumps({"meta": {}, "akce": [
                {"id": "1", "nazev": "A", "datum": zitra, "cas": "19:00", "misto": "M", "zdroj": "z"}]}), encoding="utf-8")
            with mock.patch.object(run, "KOREN", s), mock.patch.object(run, "DATA", s / "data"), \
                    mock.patch.object(run, "nacti", lambda zid: types.SimpleNamespace(ziskej=ziskej)), \
                    mock.patch.object(run, "vytvor_stahovac", lambda: None), mock.patch("builtins.print"):
                run.main()
                run.main()
            z = json.loads((s / "data" / "zdravi.json").read_text(encoding="utf-8"))["z"]
            self.assertEqual(len(pokusy), 1)  # druhý běh už web neobtěžoval
            self.assertGreater(z["pauza_do"], dt.date.today().isoformat())
            self.assertIn("403", (s / "data" / "problemy.md").read_text(encoding="utf-8"))
            self.assertEqual(len(json.loads((s / "data" / "akce.json").read_text(encoding="utf-8"))["akce"]), 1)


def film(misto, datum="2026-12-24", **kw):
    x = spolecne.akce(nazev="Cizinec", datum=dt.date.fromisoformat(datum), cas="18:00", misto=misto)
    x["zdroj"] = "kina"
    x["id"] = run.ident(x)
    return {**x, **kw}


class Porovnani(unittest.TestCase):
    def test_stejny_film_ve_dvou_kinech(self):
        stara = [{"kdy": "2026-12-20", "co": "změna místa (původně Kino Pilotů)"}]
        minule = [film("Kino Aero", zmeny=stara, poprve_videno="2026-12-01"), film("Kino Pilotů", poprve_videno="2026-12-01")]
        v, s = run.porovnej([film("Kino Pilotů"), film("Kino Aero")], minule, {"kina"}, DNES)
        self.assertEqual((len(v), s["zmeny"], s["nove"]), (2, 0, 0))
        self.assertTrue(all(x["zmeny"] == [] and x["poprve_videno"] == "2026-12-01" for x in v))
        # skutečná změna místa jediné akce se dál hlásí
        v, s = run.porovnej([film("Kino Aero")], [film("Kino Pilotů")], {"kina"}, DNES)
        self.assertEqual(s["zmeny"], 1)

    def test_castecny_zdroj_nerusi_co_neukazuje(self):
        minule = [film("Kino Aero"), film("Kino Aero", datum="2027-02-01")]
        v, s = run.porovnej([], minule, {"kina"}, DNES, overeno={"kina": lambda b: b["datum"] < "2027-01-01"})
        self.assertEqual({x["datum"]: x.get("chybi_behu") for x in v}, {"2026-12-24": 1, "2027-02-01": None})


class Uplnost(unittest.TestCase):
    def test_podezreni_jen_z_dat_s_rokem(self):
        s_rokem = " ".join(f"{d}. 1. 2027" for d in range(4, 14))
        self.assertTrue(run.kontrola_uplnosti([s_rokem], [], DNES, dt.date(2027, 4, 1))[2])
        self.assertFalse(run.kontrola_uplnosti([s_rokem.replace(" 2027", "")], [], DNES, dt.date(2027, 4, 1))[2])


class Ctecky(unittest.TestCase):
    def test_rozsah_pres_novy_rok(self):
        self.assertEqual(obecny.najdi_data("2. 12. 18:00 - 28. 2. 2027", DNES), (dt.date(2026, 12, 2), dt.date(2027, 2, 28)))
        self.assertEqual(obecny.najdi_data("5. 1. - 28. 2. 2027", DNES)[0], dt.date(2027, 1, 5))

    def test_atvu(self):
        html = """<body>JARNÍ KURZY od <b>12.1.2027</b> do 19.3.2027 ( 10 lekcí ) Kurzy o víkendu jsou o blok delší.
        Aktuální termíny: SO 19.12. 2026 od 10:00 do 13:30 SO 2.1. 2027 od 10:00 do 13:30
        OLEJOMALBA - ÚTERNÍ KURZ od 8.12.2026 do 9.2.2027 od 18:15 do 20:45 hod, od 5.1.2027 do 23.2.2027 od 18:15 do 20:45
        Aktuální termíny lekcí sketchingu: ÚT 29.12. 2026 od 19:00 do 21:00 <form>SO 9.1. 2027 od 10:00 do 13:30</form></body>"""
        v = atvu.ziskej(lambda u: html, {"urls": ["https://www.atvu.cz/"]}, DNES)
        self.assertEqual([(a["datum"], a["cas"]) for a in v],
                         [("2027-01-12", None), ("2027-01-02", "10:00"), ("2027-01-05", "18:15"), ("2026-12-29", "19:00")])
        self.assertEqual(v[0]["nazev"], "Kurz figurální kresby (AtVU) – jarní kurzy (kurz od 12. 1. do 19. 3.)")

    def test_colosseum(self):
        misto = {"title": "Divadlo X", "municipality": {"title": "Praha"}, "gps": {"latitude": 50.1, "longitude": 14.4}}
        data = {"titles": {"count": 1, "data": [{"id": "7", "slug": "hra", "title": "Hra „A“", "category": [
            {"slug": "divadlo", "title": "Divadlo"}], "events": [
                {"id": "1", "start": "2027-01-05T19:00:00+01:00", "vacancies": 0, "venue": misto},
                {"id": "2", "start": "2027-01-06T19:00:00+01:00", "vacancies": 9,
                 "venue": {**misto, "municipality": {"title": "Brno"}}}]}]}}
        kus = json.dumps("5:" + json.dumps(data))[1:-1]
        z = {"urls": ["https://x/"]}
        v = colosseum.ziskej(lambda u: f'<script>self.__next_f.push([1,"{kus}"])</script>', z, DNES)
        self.assertEqual([(a["datum"], a["cas"], a["stav"], a["misto"]) for a in v], [("2027-01-05", "19:00", "vyprodano", "Divadlo X")])
        self.assertTrue(z["_overeno"]({"url": colosseum.WEB + "7-hra"}))
        self.assertFalse(z["_overeno"]({"url": colosseum.WEB + "8-jina"}))
        with self.assertRaises(ValueError):
            colosseum.ziskej(lambda u: "<html></html>", {"urls": ["https://x/"]}, DNES)


if __name__ == "__main__":
    unittest.main()
