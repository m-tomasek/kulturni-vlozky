"""Kino Ponrepo (Národní filmový archiv) – program aktuálního měsíce.

Další měsíce mají adresu s parametrem (?month=…), kterou web robotům zakazuje, proto se nečtou; akce z nich
uložené dřív zůstávají (zdroj["_overeno"]). Stránka …/program/program: bloky div.event-group s id = datum („2026-12-01“),
v nich projekce .event-item--main-list s časem (.event-item__date), názvem (h3 s odkazem)
a údaji „Francie 1944 / české / 35 mm / English Friendly“.
"""
import datetime as dt
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from .spolecne import akce, cisty

MISTO = "Kino Ponrepo"


def ziskej(stahni, zdroj, dnes):
    vysledek, videno = [], set()
    for url in zdroj["urls"]:
        s = BeautifulSoup(stahni(url), "lxml")
        for g in s.select("div.event-group[id]"):
            try:
                datum = dt.date.fromisoformat(g["id"])
            except ValueError:
                continue
            if datum < dnes:
                continue
            for it in g.select(".event-item--main-list"):
                n = it.select_one(".event-item__title")
                if not n:
                    continue
                cas_ = it.select_one(".event-item__date")
                m = re.search(r"(\d{1,2}):(\d\d)", cas_.get_text(" ") if cas_ else "")
                cas = f"{int(m.group(1)):02d}:{m.group(2)}" if m else None
                nazev = cisty(n.get_text(" "))
                if (nazev, datum, cas) in videno:
                    continue
                videno.add((nazev, datum, cas))
                a = n.find("a", href=True)
                detail = it.select_one(".event-item__details")
                popis = cisty(detail.get_text(" ")) if detail else ""
                vst = next((x["href"] for x in it.select(".event-item__btn-wrap a[href]")), None)
                tl = " ".join(x.get_text(" ") for x in it.select(".event-item__btn-wrap a")).lower()
                stav = "zruseno" if "zrušen" in f"{nazev} {tl}".lower() else (
                    "vyprodano" if "vyprodáno" in tl else "neznamo")
                vysledek.append(akce(nazev=nazev, datum=datum, cas=cas, misto=MISTO,
                                     url=urljoin(url, a["href"]) if a else url, vstupenky=vst,
                                     popis=popis or None, typ="film", stav=stav,
                                     znacky="english friendly" if "english friendly" in popis.lower() else None))
    mesic = max([a["datum"][:7] for a in vysledek] + [dnes.isoformat()[:7]])
    zdroj["_overeno"] = lambda b: b["datum"][:7] <= mesic
    return vysledek
