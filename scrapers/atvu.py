"""AtVU (Letná) – kurzy kresby a malby. Vše je na jedné stránce volným textem, čtyři druhy:

  „JARNÍ KURZY od 12.1.2027 do 19.3.2027“                    kurz = jedna akce v den začátku
  „OLEJOMALBA - ÚTERNÍ KURZ od … do … od 18:15 do 20:45“     totéž, víc běhů za sebou
  „víkendových kurzů … Aktuální termíny: SO 2.1. 2027 od 10:00 do 13:30 …“   každý termín zvlášť
  „lekcí sketchingu: ÚT 22.12. 2026 od 19:00 do 21:00 …“     každý termín zvlášť
"""
import datetime as dt
import re

from bs4 import BeautifulSoup

from .spolecne import akce, cisty

MISTO = "AtVU, Milady Horákové 56, Praha 7"
D = r"(\d{1,2})\.\s*(\d{1,2})\.\s*(20\d\d)"
CAS = r"od\s+(\d{1,2}:\d\d)\s+do\s+(\d{1,2}:\d\d)"
USEK = re.compile(r"(?P<sezona>ZIMNÍ|JARNÍ|LETNÍ|PODZIMNÍ) KURZY|OLEJOMALBA - (?P<den>\w+) KURZ|"
                  r"(?P<vikend>Kurzy o víkendu jsou)|(?P<sketch>termíny lekcí sketchingu)")
BEH = re.compile(rf"od\s+{D}\s+do\s+{D}(?:\s+{CAS})?")
TERMIN = re.compile(rf"\b(?:PO|ÚT|ST|ČT|PÁ|SO|NE)\s+{D}\s+{CAS}")


def ziskej(stahni, zdroj, dnes):
    vysledek = []
    for url in zdroj["urls"]:
        s = BeautifulSoup(stahni(url), "lxml")
        for t in s(["script", "style", "form", "header", "footer", "nav"]):
            t.decompose()
        text = cisty(s.get_text(" "))
        useky = list(USEK.finditer(text))
        for i, m in enumerate(useky):
            cast = text[m.end():min(m.end() + 900, useky[i + 1].start() if i + 1 < len(useky) else len(text))]
            if m["sezona"] or m["den"]:
                nazev = f"Kurz figurální kresby (AtVU) – {m['sezona'].lower()} kurzy" if m["sezona"] else \
                    f"Kurz olejomalby (AtVU) – {m['den'].lower()}"
                for b in BEH.finditer(cast):
                    od, do = (dt.date(int(b[k + 2]), int(b[k + 1]), int(b[k])) for k in (1, 4))
                    if od >= dnes:  # už běžící kurz se nenabízí
                        vysledek.append(akce(
                            nazev=f"{nazev} (kurz od {od.day}. {od.month}. do {do.day}. {do.month}.)", datum=od,
                            cas=b[7], konec_cas=b[8], misto=MISTO, url=url, typ="workshop"))
            else:
                nazev = "Víkendová figurální kresba (AtVU)" if m["vikend"] else "Sketching – rychlé skici podle modelu (AtVU)"
                for b in TERMIN.finditer(cast):
                    od = dt.date(int(b[3]), int(b[2]), int(b[1]))
                    if od >= dnes:
                        vysledek.append(akce(nazev=nazev, datum=od, cas=b[4], konec_cas=b[5], misto=MISTO, url=url,
                                             typ="workshop"))
    return vysledek
