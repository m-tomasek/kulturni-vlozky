"""Souřadnice míst akcí, které web uvádí jen textem (městské části, kulturní domy).

Zdroj s `geokoduj: true` v zdroje.yml dostane u každé akce bez souřadnic pozici podle pole `misto`.
Hledá se v OpenStreetMap (Nominatim), jen uvnitř Prahy. Postup: celý popis místa, pak jen části
s číslem domu (ulice), pak první část; když nic nesedí, vezme se střed čtvrti (`geo_kontext`),
aby akce na mapě aspoň nechyběla (mapa je označená jako přibližná). Výsledek (i nenalezeno) se
ukládá do data/polohy.json, takže každé místo se hledá jen jednou.
Pravidla služby: poctivý User-Agent, nejvýš jeden dotaz za sekundu (zde 1,2–2 s s náhodnou
odchylkou) a omezený počet nových dotazů za běh.
"""
import random
import re
import time

import requests

ADRESA = "https://nominatim.openstreetmap.org/search"
# obdélník Prahy (západ, jih, východ, sever) – mimo něj se výsledek nebere
PRAHA_OKNO = (14.22, 49.94, 14.71, 50.18)
DOTAZU_ZA_BEH = 150
ORG = re.compile(r"^(?:DDM|KD|KC|ZŠ|MŠ|SŠ|ZUŠ)\s+")


def _cisty(misto):
    t = re.sub(r"\s+", " ", misto or "").strip(" ,;")
    t = re.sub(r",?\s*(?:Hlavní město Praha|Czechia|Czech Republic|\d{3}\s?\d{2})\b", "", t, flags=re.I)
    t = re.sub(r"\s*Praha\s*\d{1,2}-[\wÀ-ž]+(?: [\wÀ-ž]+)?", "", t)  # „Praha 14-Černý Most“ uprostřed adresy
    t = re.sub(r",?\s*(?:Praha|Prague)(?:\s*\d{1,2})?\s*$", "", t, flags=re.I)
    return t.strip(" ,;")


def kandidati(misto, kontext):
    """Dotazy od nejpřesnějšího; poslední je střed čtvrti (jen když je kontext konkrétní)."""
    t = _cisty(misto)
    if not t:
        return []
    k = f", {kontext}" if kontext else ", Praha"
    casti = [c.strip() for c in t.split(",") if c.strip()]
    out = [t + k, ORG.sub("", t) + k]
    for c in sorted(casti, key=lambda c: not re.search(r"\d{2,}", c)):  # nejdřív části s číslem domu
        if c != t and len(c) >= 5 and not c.isdigit():
            out.append(ORG.sub("", c) + k)
    out = out[:5]
    videne, vysl = set(), []
    for q in out:
        if q not in videne:
            videne.add(q)
            vysl.append(q)
    if kontext and kontext != "Praha":
        vysl.append(kontext)
    return vysl


def najdi(q, ua):
    r = requests.get(ADRESA, params={"q": q, "format": "jsonv2", "limit": 1, "countrycodes": "cz",
                                     "viewbox": "{},{},{},{}".format(PRAHA_OKNO[0], PRAHA_OKNO[3], PRAHA_OKNO[2], PRAHA_OKNO[1]),
                                     "bounded": 1},
                     headers={"User-Agent": ua, "Accept-Language": "cs"}, timeout=20)
    r.raise_for_status()
    v = r.json()
    if not v:
        return None
    lat, lon = round(float(v[0]["lat"]), 5), round(float(v[0]["lon"]), 5)
    if not (PRAHA_OKNO[0] <= lon <= PRAHA_OKNO[2] and PRAHA_OKNO[1] <= lat <= PRAHA_OKNO[3]):
        return None
    return [lat, lon]


def dotaz(misto, kontext):
    """Klíč do paměti: popis místa + čtvrť."""
    t = _cisty(misto)
    return f"{t}, {kontext or 'Praha'}" if t else None


def doplnit(akce, zdroj, cache, ua, pocitadlo):
    """Doplní a["poloha"] podle místa. cache: {klíč: [lat, lon] | None}; pocitadlo: [počet dotazů v tomto běhu]."""
    kontext = zdroj.get("geo_kontext")
    for a in akce:
        if a.get("poloha"):
            continue
        klic = dotaz(a.get("misto"), kontext)
        if not klic:
            continue
        if klic not in cache:
            vysledek, hotovo = None, True
            for q in kandidati(a.get("misto"), kontext):
                if pocitadlo[0] >= DOTAZU_ZA_BEH:
                    hotovo = False  # zbytek příště
                    break
                pocitadlo[0] += 1
                time.sleep(1.2 + random.random() * 0.8)
                try:
                    vysledek = najdi(q, ua)
                except requests.RequestException:
                    hotovo = False  # výpadek služby: příště znovu, nic se neukládá
                    break
                if vysledek:
                    break
            if not hotovo:
                continue
            cache[klic] = vysledek
        if cache[klic]:
            a["poloha"] = cache[klic]
