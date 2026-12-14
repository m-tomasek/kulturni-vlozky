"""Bio Oko – projekce z HTML programu (odpověď na api_program: dny `a.program__day` a pod nimi řádky projekcí).

Dřív se četla strukturovaná data (JSON-LD), ta už v odpovědi nejsou.
"""
import datetime as dt
import html
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from .spolecne import akce, cisty

ZAKLAD = "https://www.biooko.net/"


def ziskej(stahni, zdroj, dnes):
    vysledek, videno = [], set()
    for url in zdroj["urls"]:
        s = BeautifulSoup(stahni(url), "lxml")
        den = None
        for el in s.select("a.program__day, div.program__info-row"):
            if "program__day" in (el.get("class") or []):
                t = el.select_one("time[datetime]")
                den = dt.date.fromisoformat(t["datetime"][:10]) if t else None
                continue
            hod = el.select_one(".program__hour")
            film = el.select_one(".program__movie-name")
            if den is None or not hod or not film:
                continue
            nazev = html.unescape(cisty(film.get_text(" ")))
            cas = cisty(hod.get_text(" "))
            klic = (nazev, den, cas)
            if not nazev or klic in videno:
                continue
            videno.add(klic)
            vysledek.append(akce(
                nazev=nazev, datum=den, cas=cas, misto="Bio Oko",
                url=urljoin(ZAKLAD, film.get("href") or ""), typ="film",
                znacky=", ".join(cisty(x.get_text(" ")) for x in el.select(".program__tag")) or None,
            ))
    return vysledek
