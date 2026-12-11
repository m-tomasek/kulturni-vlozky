"""Souřadnice míst akcí, které web uvádí jen textem (městské části, kulturní domy).

Zdroj s `geokoduj: true` v zdroje.yml dostane u každé akce bez souřadnic pozici podle pole `misto`.
Hledá se v OpenStreetMap (Nominatim), jen uvnitř Prahy; výsledek (i nenalezeno) se ukládá do
data/polohy.json, takže každé místo se hledá jen jednou. Pravidla služby: poctivý User-Agent,
nejvýš jeden dotaz za sekundu (zde 1,2–2 s s náhodnou odchylkou) a omezený počet nových dotazů za běh.
"""
import random
import re
import time

import requests

ADRESA = "https://nominatim.openstreetmap.org/search"
# obdélník Prahy (západ, jih, východ, sever) – mimo něj se výsledek nebere
PRAHA_OKNO = (14.22, 49.94, 14.71, 50.18)
NOVYCH_ZA_BEH = 60


def _cisty(misto):
    t = re.sub(r"\s+", " ", misto or "").strip(" ,;")
    t = re.sub(r",?\s*(?:Praha|Prague)\s*\d{0,2}\s*(?:,\s*(?:Hlavní město Praha|Czechia|Czech Republic))?$", "", t, flags=re.I)
    t = re.sub(r",?\s*(?:Hlavní město Praha|Czechia|Czech Republic|\d{3}\s?\d{2})\b", "", t, flags=re.I)
    return t.strip(" ,;")


def dotaz(misto, kontext):
    t = _cisty(misto)
    return f"{t}, {kontext or 'Praha'}" if t else None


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


def doplnit(akce, zdroj, cache, ua, pocitadlo):
    """Doplní a["poloha"] podle místa. cache: {dotaz: [lat, lon] | None}; pocitadlo: [počet nových dotazů]."""
    for a in akce:
        if a.get("poloha"):
            continue
        q = dotaz(a.get("misto"), zdroj.get("geo_kontext"))
        if not q:
            continue
        if q not in cache:
            if pocitadlo[0] >= NOVYCH_ZA_BEH:
                continue  # zbytek příště
            pocitadlo[0] += 1
            time.sleep(1.2 + random.random() * 0.8)
            try:
                cache[q] = najdi(q, ua)
            except requests.RequestException:
                continue  # výpadek služby: příště znovu, nic se neukládá
        if cache[q]:
            a["poloha"] = cache[q]
