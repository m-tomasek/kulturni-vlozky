"""Botanická zahrada hl. m. Prahy (Troja) – článek „Program akcí a výstav“.

Akce jsou v článku jako odkazy s datem v textu: „Křišťálová zahrada 27. 11. 2026–14. 2. 2027“,
„Svatomartinský přípitek ve Vinotéce sv. Kláry 11. 11. 2026“.
Od programu 2027 jsou v odrážkách bez odkazu a bez roku: „Víkend svařeného vína: 13.–14. 2.“,
rok je v nadpisu stránky.
"""
import datetime as dt
import re

from bs4 import BeautifulSoup

from .spolecne import akce, cisty

DATUM = re.compile(r"(\d{1,2})\.\s*(\d{1,2})\.\s*(20\d\d)?\s*(?:[–-]\s*(\d{1,2})\.\s*(\d{1,2})\.\s*(20\d\d))?\s*$")
# jeden termín v odrážce: „27. 2.“, „13.–14. 2.“, „18. 2. – 18. 3.“, „8.–10.“ (měsíc až u dalšího termínu)
TERMIN = re.compile(r"^(\d{1,2})\.(?:\s*(\d{1,2})\.)?(?:\s*(20\d\d))?"
                    r"(?:\s*[–-]\s*(\d{1,2})\.(?:\s*(\d{1,2})\.)?(?:\s*(20\d\d))?)?$")


def terminy(text, rok):
    """Dvojice (od, do) z textu za dvojtečkou, např. „8.–10. a 14.–17. 10.“."""
    vysledek, mesic = [], None
    for cast in reversed(re.split(r"\s+a\s+", text.split(", vždy")[0].strip())):
        m = TERMIN.match(cast.strip())
        if not m:
            return []
        d1, m1, r1, d2, m2, r2 = m.groups()
        m2 = m2 or (mesic if d2 else None)
        m1 = m1 or m2 or mesic
        if not m1 or (d2 and not m2):
            return []
        mesic = m1
        try:
            if d2:
                r2 = int(r2 or r1 or rok)
                od = dt.date(int(r1 or (r2 if int(m1) <= int(m2) else r2 - 1)), int(m1), int(d1))
                vysledek.append((od, dt.date(r2, int(m2), int(d2))))
            else:
                vysledek.append((dt.date(int(r1 or rok), int(m1), int(d1)), None))
        except ValueError:
            return []
    return vysledek[::-1]


def ziskej(stahni, zdroj, dnes):
    vysledek, videno = [], set()
    for url in zdroj["urls"]:
        s = BeautifulSoup(stahni(url), "lxml")
        # .article_detail je na stránce víckrát (záhlaví a pak tělo článku) – projdou se všechny
        for a in s.select(".article_detail p a[href]") or s.select("p a[href]"):
            t = cisty(a.get_text(" "))
            m = DATUM.search(t)
            if not m:
                continue
            d1, m1, r1, d2, m2, r2 = m.groups()
            r1 = int(r1 or r2 or dnes.year)
            try:
                od = dt.date(r1, int(m1), int(d1))
                do = dt.date(int(r2), int(m2), int(d2)) if d2 else None
            except ValueError:
                continue
            nazev = cisty(t[:m.start()]).rstrip(" –-,")
            if not nazev or (nazev, od) in videno:
                continue
            videno.add((nazev, od))
            vysledek.append(akce(nazev=nazev, datum=od, konec_datum=do if do and do != od else None,
                                 misto="Botanická zahrada Praha (Troja)", url=a["href"],
                                 typ="vystava" if do else None))
        nadpis = re.search(r"20\d\d", s.title.get_text() if s.title else "")
        rok = int(nadpis.group()) if nadpis else dnes.year
        for li in s.select(".article_detail li"):
            nazev, _, text = cisty(li.get_text(" ")).rpartition(":")
            a = li.select_one("a[href]")
            for od, do in terminy(text, rok):
                if not nazev or (nazev, od) in videno:
                    continue
                videno.add((nazev, od))
                typ = "prednaska" if "přednáš" in nazev.lower() else "vystava" if do and (do - od).days > 7 else None
                vysledek.append(akce(nazev=nazev, datum=od, konec_datum=do if do and do != od else None,
                                     misto="Botanická zahrada Praha (Troja)", url=a["href"] if a else url, typ=typ))
    return vysledek
