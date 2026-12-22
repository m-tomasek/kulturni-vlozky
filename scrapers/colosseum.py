"""ColosseumTicket – prodej vstupenek (divadla, koncerty, muzikály) – agregátor jako GoOut.

Rozhraní /api/ web robotům zakazuje, proto se čtou běžné stránky výpisů pro Prahu (adresy z mapy stránek webu).
Každá má v sobě data 15 nejbližších titulů i se všemi jejich termíny. Vzdálenější tituly se objeví, až se
přiblíží; do té doby jejich dřív uložené akce zůstávají (zdroj["_overeno"]).
Prohlídky, kino a sport se nečtou. Kategorie a štítky jdou do značek, takže pravidla (pro děti…) platí i tady.
"""
import datetime as dt
import json
import re

from .spolecne import akce

WEB = "https://www.colosseumticket.cz/cs/akce/"
TYPY = {"divadlo": "divadlo", "hudba": "koncert", "muzikal": "divadlo", "festival": "festival"}
KUSY = re.compile(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)</script>', re.S)


def _tituly(html):
    text = "".join(json.loads(f'"{k}"') for k in KUSY.findall(html))
    vysledek, nalezeno = [], False
    for m in re.finditer(r'"titles":\s*(?=\{)', text):
        try:
            d, _ = json.JSONDecoder().raw_decode(text, m.end())
        except ValueError:
            continue
        if isinstance(d.get("data"), list):
            nalezeno = True
            vysledek += d["data"]
    if not nalezeno:
        raise ValueError("na stránce výpisu nejsou data titulů")
    return vysledek


def ziskej(stahni, zdroj, dnes):
    konec = dnes + dt.timedelta(days=int(zdroj.get("dni") or zdroj.get("_horizont") or 60))
    tituly = {}
    for url in zdroj["urls"]:
        html = stahni(url)
        if html:  # prázdná = stránka se nenačetla (ohlásí run.py)
            tituly.update({t["id"]: t for t in _tituly(html)})
    vysledek, videno, adresy = [], set(), set()
    for t in tituly.values():
        kategorie = [k.get("slug") for k in t.get("category") or []]
        adresa = f"{WEB}{t['id']}-{t.get('slug', '')}"
        adresy.add(adresa)
        if not kategorie or set(kategorie) <= {"prohlidky", "kino", "sport", "pro-deti"}:
            continue
        znacky = ", ".join([k.get("title") for k in t.get("category") or []] +
                           [s.get("title") for s in t.get("tags") or []][:6])
        typ = next((TYPY[k] for k in kategorie if k in TYPY), None)
        for e in t.get("events") or []:
            v = e.get("venue") or {}
            # stejné představení bývá prodávané pod dvěma tituly (česky / anglicky) – stačí jednou
            if ((v.get("municipality") or {}).get("title") or "") != "Praha" or (v.get("title"), e.get("start")) in videno:
                continue
            try:
                zac = dt.datetime.fromisoformat(e["start"])
            except (KeyError, ValueError):
                continue
            if not (dnes <= zac.date() <= konec):
                continue
            videno.add((v.get("title"), e.get("start")))
            kon = dt.datetime.fromisoformat(e["end"]) if e.get("end") else None
            pmin, pmax = e.get("priceMin"), e.get("priceMax")
            cena = (f"{pmin}–{pmax} Kč" if pmin and pmax and pmin != pmax else f"{pmin or pmax} Kč") \
                if (pmin or pmax) else None
            a = akce(nazev=t.get("title") or "", datum=zac.date(), cas=zac.strftime("%H:%M"),
                     konec_cas=kon.strftime("%H:%M") if kon and kon.date() == zac.date() else None,
                     misto=v.get("title"), url=adresa, typ=typ, cena=cena,
                     stav="zruseno" if e.get("cancelled") else "vyprodano" if e.get("vacancies") == 0 else "neznamo",
                     popis=t.get("claim"), znacky=znacky)
            gps = v.get("gps") or {}
            if gps.get("latitude") and gps.get("longitude"):
                a["poloha"] = [round(gps["latitude"], 4), round(gps["longitude"], 4)]
            if a["nazev"]:
                vysledek.append(a)
    zdroj["_overeno"] = lambda b: b.get("url") in adresy
    return vysledek
