"""Zdroje z okraje Prahy: obecný scraper (kalendáře městských částí) a určení souřadnic míst."""
import datetime as dt

import geo
from scrapers import obecny

DNES = dt.date(2026, 12, 11)

PRAHA22 = """<div class="events"><div class="event"><a class="event-link" href="/volny-cas/a-1.html">
<h3 class="event-name">Vánoční pohádková noc</h3>
<div class="action_date"><span class="sr-only">Kdy:</span> 11. 12. 2026 - 12. 12. 2026 začátek od 18:00</div>
<div class="venues"><span class="sr-only">Kde:</span> DDM V Bytovkách 803, Praha</div></a></div></div>"""

PRAHA8 = """<ul><li class="mc"><div class="note"><h4><a href="/Adventni.html">Adventní taneční kalendář</a></h4>
<span class="date">11.12.2026<br/><span class="mc">Akce MČ Praha 8</span></span>
<span>V pátek 11. prosince 2026 od 18.30 hodin v KD Krakov, Těšínská 600, Praha 8. Kouzelný večer.</span></div></li></ul>"""


def _cti(html, **nastaveni):
    zdroj = {"urls": ["https://x.cz/a"], "scraper": "obecny", **nastaveni}
    return obecny.ziskej(lambda u: html, zdroj, DNES)


def test_kalendar_mestske_casti():
    a = _cti(PRAHA22, blok="a.event-link", nazev_css=".event-name", datum=".action_date", misto_css=".venues")
    assert len(a) == 1
    assert a[0]["nazev"] == "Vánoční pohádková noc"
    assert (a[0]["datum"], a[0]["konec_datum"], a[0]["cas"]) == ("2026-12-11", "2026-12-12", "18:00")
    assert a[0]["misto"] == "DDM V Bytovkách 803, Praha"  # bez předpony „Kde:“


def test_misto_z_textu():
    a = _cti(PRAHA8, blok="li.mc", nazev_css="h4 a", datum=".date", cas_z_textu=True,
             misto_regex=r"(?:hodin\s+(?:v|ve)\s+|hod\.(?:\s*\([^)]*\))?,\s*)([^.]+?)(?:\.\s|\.$|$)")
    assert a[0]["misto"] == "KD Krakov, Těšínská 600, Praha 8"
    assert a[0]["cas"] == "18:30"


def test_dotaz_na_souradnice():
    assert geo.dotaz("DDM V Bytovkách 803, Praha", "Uhříněves") == "DDM V Bytovkách 803, Uhříněves"
    assert geo.dotaz("KD Kyje, Šimanovská, Praha, Hlavní město Praha", "Praha 14") == "KD Kyje, Šimanovská, Praha 14"
    assert geo.dotaz("", "Praha") is None


def test_kandidati_od_nejpresnejsiho():
    k = geo.kandidati("DDM V Bytovkách 803, Praha", "Uhříněves")
    assert k == ["DDM V Bytovkách 803, Uhříněves", "V Bytovkách 803, Uhříněves", "Uhříněves"]
    assert geo.kandidati("KD Kyje, Šimanovská, Praha, Hlavní město Praha", "Praha 14")[:3] == [
        "KD Kyje, Šimanovská, Praha 14", "Kyje, Šimanovská, Praha 14", "Kyje, Praha 14"]
    assert geo.kandidati("Pertoldova 3346/10", "Praha") == ["Pertoldova 3346/10, Praha"]  # bez středu čtvrti


def test_polohy_se_berou_z_pameti():
    a = [{"misto": "Divadlo U22, Praha"}, {"misto": "Neznámo", "poloha": [50, 14]}]
    cache = {"Divadlo U22, Uhříněves": [50.03, 14.6]}
    pocet = [0]
    geo.doplnit(a, {"geo_kontext": "Uhříněves"}, cache, "test", pocet)
    assert a[0]["poloha"] == [50.03, 14.6] and a[1]["poloha"] == [50, 14] and pocet == [0]


def test_biooko_html_program():
    from scrapers import biooko
    h = """<a class="program__day" id="d" href="#d"><time datetime="2026-12-14">Dnes</time></a>
<div class="program__info"><div class="program__info-row"><div class="program__info-row-left">
<div class="program__info-row-left-top"><div class="program__hour">15:00</div></div>
<a href="/filmy/katalog/ministranti" class="program__movie-name">Ministranti</a></div>
<ul><li class="program__tag"> Bio Senior</li></ul></div></div>"""
    a = biooko.ziskej(lambda u: h, {"urls": ["u"]}, DNES)
    assert (a[0]["nazev"], a[0]["datum"], a[0]["cas"], a[0]["url"]) == (
        "Ministranti", "2026-12-14", "15:00", "https://www.biooko.net/filmy/katalog/ministranti")
