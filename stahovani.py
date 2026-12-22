"""Šetrné stahování stránek pro všechny zdroje.

- poctivý User-Agent, žádné předstírání prohlížeče; 401/403 = web nás nechce (run.py zdroj na 7 dní pozastaví),
  429 = dost pro dnešek (další pokus až zítra)
- robots.txt každého webu se načte jednou za běh a dodržuje se (i Crawl-delay)
- mezi dotazy na stejný web je pauza s náhodnou odchylkou
"""
import random
import re
import sys
import threading
import time
from urllib.parse import parse_qsl, unquote, urlsplit

import requests

UA = "Mozilla/5.0 (X11; Linux x86_64) KulturniVlozky/1.0 (+https://gitlab.com/michal.tomasek/kulturni-vlozky)"
JMENO = "kulturnivlozky"  # jméno, pod kterým se hledají pravidla v robots.txt
PAUZA = (0.2, 0.6)        # sekundy mezi začátky dotazů na jeden web (delší Crawl-delay má přednost)
LIMIT = (30, 30)          # čekání na spojení / na odpověď
# Oficiální rozhraní určená pro programy: robots.txt tu míří na vyhledávače, ne na odběr dat.
#   calendar.google.com – veřejný kalendář ve formátu iCal, který pořadatel nabízí k odběru
ROZHRANI = {"calendar.google.com"}


class ZakazRobotu(requests.RequestException):
    """Web stahování této adresy v robots.txt zakazuje."""


def pravidla_robots(text):
    """Z robots.txt vrátí ([(povoleno, vzor)], crawl_delay) platné pro nás (vlastní skupina, jinak *)."""
    if text.lstrip()[:1] == "<":
        return [], 0  # místo robots.txt přišla běžná stránka
    skupiny, jmena, v_pravidlech = {}, [], False
    for radek in text.splitlines():
        radek = radek.split("#")[0].strip().lstrip("\ufeff")
        if ":" not in radek:
            continue
        klic, hodnota = (x.strip() for x in radek.split(":", 1))
        klic = klic.lower()
        if klic == "user-agent":
            if v_pravidlech:
                jmena, v_pravidlech = [], False
            jmena.append(hodnota.lower())
            skupiny.setdefault(hodnota.lower(), ([], [0]))
        elif klic in ("allow", "disallow"):
            v_pravidlech = True
            if hodnota:
                for j in jmena:
                    skupiny[j][0].append((klic == "allow", hodnota))
        elif klic == "crawl-delay":
            v_pravidlech = True
            try:
                for j in jmena:
                    skupiny[j][1][0] = float(hodnota)
            except ValueError:
                pass
    moje = skupiny.get(JMENO) or skupiny.get("*") or ([], [0])
    return moje[0], moje[1][0]


def povoleno(pravidla, url):
    """Platí nejdelší odpovídající vzor, při shodě délky má přednost povolení (RFC 9309)."""
    u = urlsplit(url)
    cesta = unquote((u.path or "/") + (f"?{u.query}" if u.query else ""))
    nej = (-1, True)
    for ano, vzor in pravidla:
        rx = "".join(".*" if c == "*" else re.escape(c) for c in unquote(vzor.rstrip("$")))
        if re.match(rx + ("$" if vzor.endswith("$") else ""), cesta):
            nej = max(nej, (len(vzor), ano))
    return nej[1]


def vytvor_stahovac():
    # Zdroje se stahují souběžně: každé vlákno má vlastní spojení (Session není mezi vlákny bezpečná),
    # mezipaměť stránek, pravidla webů a pauzy jsou společné.
    mistni = threading.local()
    cache, weby, zamek = {}, {}, threading.Lock()

    def sezeni():
        if not hasattr(mistni, "s"):
            mistni.s = requests.Session()
            mistni.s.headers["User-Agent"] = UA
        return mistni.s

    def web(host):
        with zamek:
            return weby.setdefault(host, {"zamek": threading.Lock(), "dalsi": 0.0, "robots": None, "pauza": 0.0})

    def robots(w, schema, host):
        with w["zamek"]:
            if w["robots"] is None:
                r = sezeni().get(f"{schema}://{host}/robots.txt", timeout=LIMIT)
                if r.status_code >= 500 or r.status_code == 429:
                    r.raise_for_status()  # web má potíže – zkusí se znovu na konci běhu
                w["robots"], w["pauza"] = pravidla_robots(r.text) if r.ok else ([], 0)
            return w["robots"]

    def pockej(w):
        with w["zamek"]:
            ted = time.monotonic()
            zacatek = max(ted, w["dalsi"])
            w["dalsi"] = zacatek + max(w["pauza"], random.uniform(*PAUZA))
        time.sleep(max(0, zacatek - ted))

    def stahni(url):
        if url in cache:
            return cache[url]
        post = url.startswith("POST ")  # "POST adresa?parametry" – web načítá program formulářem
        cil = url[5:].strip() if post else url
        u = urlsplit(cil)
        w = web(u.netloc)
        if u.netloc not in ROZHRANI and not povoleno(robots(w, u.scheme, u.netloc), cil):
            raise ZakazRobotu(f"robots.txt zakazuje {cil}")
        for pokus in range(3):
            pockej(w)
            if post:
                r = sezeni().post(f"{u.scheme}://{u.netloc}{u.path}", data=parse_qsl(u.query, keep_blank_values=True),
                                  headers={"X-Requested-With": "XMLHttpRequest"}, timeout=LIMIT)
            else:
                r = sezeni().get(cil, timeout=LIMIT)
            if r.status_code < 500 or pokus == 2:
                break  # opakuje se jen chyba serveru; nedostupný web dostane druhý pokus na konci běhu
            print(f"{u.netloc}: chyba {r.status_code}, zkusím znovu", file=sys.stderr)
            time.sleep(2 * (pokus + 1))
        r.raise_for_status()
        r.encoding = r.encoding if r.encoding and r.encoding.lower() != "iso-8859-1" else r.apparent_encoding
        cache[url] = r.text
        return r.text

    return stahni
