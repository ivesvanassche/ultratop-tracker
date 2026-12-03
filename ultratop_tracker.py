#!/usr/bin/env python3
"""Haalt wekelijks de Ultratop-lijsten op en houdt een cumulatieve totaalscore bij.

Score per week: plaats 1 krijgt evenveel punten als de lijst lang is
(Top 50: 50 punten, Albums 200: 200 punten), de laatste plaats 1 punt.

Resultaat in data/:
  history.csv  -> elke week, elke notering
  totals.csv   -> totaalscore per nummer/album (per lijst)
  items.json   -> per nummer/album: artiest, titel, hoes, YouTube-video
  site.json    -> compacte versie voor de website
"""
import csv
import datetime
import html
import json
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

import requests

from genres import Genres

# Zet "actief" op False voor lijsten die je niet wilt volgen.
CHARTS = {
    "vl-singles":     {"lang": "nl", "cat": "ultratop50",     "naam": "Singles Vlaanderen",        "actief": True},
    "vl-albums":      {"lang": "nl", "cat": "albums",         "naam": "Albums Vlaanderen",         "actief": True},
    "vl-top30":       {"lang": "nl", "cat": "vlaamse-top-30", "naam": "Vlaamse Top 30",            "actief": True},
    "vl-compilaties": {"lang": "nl", "cat": "compilaties",    "naam": "Compilaties Vlaanderen",    "actief": True},
    "vl-klassiek":    {"lang": "nl", "cat": "klassiek",       "naam": "Klassieke Albums",          "actief": True},
    "wal-singles":    {"lang": "fr", "cat": "ultratop50",     "naam": "Singles Wallonië",          "actief": True},
    "wal-albums":     {"lang": "fr", "cat": "albums",         "naam": "Albums Wallonië",           "actief": True},
}
BASE = "https://www.ultratop.be"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "nl-BE,nl;q=0.9,fr;q=0.8,en;q=0.7",
    "Accept-Encoding": "gzip, deflate",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "same-origin",
    "Referer": "https://www.ultratop.be/nl/",
}


class Geblokkeerd(Exception):
    """Ultratop weigert de toegang (403)."""


_sessie = None


def sessie() -> requests.Session:
    """Eén sessie voor alle verzoeken, met cookies zoals een browser."""
    global _sessie
    if _sessie is None:
        _sessie = requests.Session()
        _sessie.headers.update(HEADERS)
        try:  # eerst de beginpagina bezoeken, zoals een gewone bezoeker
            _sessie.get(f"{BASE}/nl/", timeout=30)
            time.sleep(1)
        except requests.RequestException:
            pass
    return _sessie


def diagnose(r) -> str:
    tekst = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", r.text or ""))[:200]
    server = r.headers.get("server", "?")
    extra = " (Cloudflare)" if "cf-ray" in r.headers or "cloudflare" in server.lower() else ""
    return f"server: {server}{extra} | antwoord: {tekst.strip()}"
DATA = Path("data")
HISTORY = DATA / "history.csv"
TOTALS = DATA / "totals.csv"
ITEMS = DATA / "items.json"
GENRES = DATA / "genres.json"
GENRES_PER_RUN = 1500   # zoveel nieuwe titels per wekelijkse run opzoeken bij Deezer (genres.bat doet de rest)
SITE = DATA / "site.json"
HIST_FIELDS = ["week", "chart", "rank", "points", "id", "artist", "title"]


def actieve_lijsten() -> dict:
    return {k: v for k, v in CHARTS.items() if v["actief"]}


def url_voor(chart: str, datum: str | None = None) -> str:
    c = CHARTS[chart]
    if not datum:
        return f"{BASE}/{c['lang']}/{c['cat']}"
    d = datum.replace("-", "")
    return f"{BASE}/{c['lang']}/{c['cat']}/{d[:4]}/{d}"


# ---------- Ophalen en herkennen ----------

def haal(url: str, tries: int = 4) -> str | None:
    geweigerd = 0
    for i in range(tries):
        wacht = 10 * (i + 1)
        try:
            r = sessie().get(url, timeout=45)
            if r.status_code == 200:
                r.encoding = "utf-8"
                return r.text
            if r.status_code == 404:
                return None
            if r.status_code == 403:
                geweigerd += 1
                if geweigerd == 1:
                    print(f"    status 403 (toegang geweigerd) -> {diagnose(r)}")
                if geweigerd >= 2:
                    raise Geblokkeerd()
                wacht = 15
            elif r.status_code in (429, 503):
                wacht = 60 * (i + 1)
            print(f"    status {r.status_code}, over {wacht}s opnieuw...")
        except requests.RequestException as e:
            print(f"    fout: {type(e).__name__}, over {wacht}s opnieuw...")
        time.sleep(wacht)
    return None


def _schoon(x: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", x)).strip()


def lijstdatum(page: str) -> str | None:
    """Datum van de getoonde lijst (JJJJ-MM-DD)."""
    m = re.search(r"print\.asp\?[^\"']*date=(\d{8})", page)
    if not m:
        m = re.search(r'<option value="(\d{8})"[^>]*selected', page)
    if not m:
        return None
    d = m.group(1)
    return f"{d[:4]}-{d[4:6]}-{d[6:]}"


def datums_in_pagina(page: str) -> list[str]:
    """Alle lijstdatums uit de datumkeuze van de pagina (JJJJ-MM-DD)."""
    m = re.search(r'<select[^>]*id="chartdate".*?</select>', page, re.S)
    if not m:
        return []
    return sorted({f"{d[:4]}-{d[4:6]}-{d[6:]}" for d in re.findall(r'value="(\d{8})"', m.group(0))})


def parse_lijst(page: str) -> list[dict]:
    rows, seen = [], set()
    for blok in page.split('<div class="content chartitem">')[1:]:
        pos = re.search(r'class="chart_pos">\s*(\d+)', blok)
        a = re.search(
            r'class="chart_title">\s*<a href="(/(?:nl|fr)/([a-z]+)/([0-9a-z]+)/[^"]*)"[^>]*>(.*?)</a>',
            blok, re.S,
        )
        if not pos or not a:
            continue
        item_id = f"{a.group(2)}-{a.group(3)}"
        if item_id in seen:
            continue
        seen.add(item_id)
        binnen = a.group(4)
        artiest = re.search(r"<b>(.*?)</b>", binnen, re.S)
        delen = re.split(r"<br\s*/?>", binnen, maxsplit=1)
        hoes = re.search(r"chart_cover\"[^>]*url\('([^']+)'", blok)
        yt = re.search(r"youtube\.com/embed/([A-Za-z0-9_-]{6,})", blok)
        rows.append({
            "rank": int(pos.group(1)),
            "id": item_id,
            "artist": _schoon(artiest.group(1)) if artiest else "",
            "title": _schoon(delen[1]) if len(delen) > 1 else _schoon(binnen),
            "cover": hoes.group(1) if hoes else "",
            "youtube": yt.group(1) if yt else "",
            "path": html.unescape(a.group(1)),
        })
    rows.sort(key=lambda r: r["rank"])
    return rows


# ---------- Opslaan ----------

def load_history() -> list[dict]:
    if not HISTORY.exists():
        return []
    with HISTORY.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_items() -> dict:
    return json.loads(ITEMS.read_text(encoding="utf-8")) if ITEMS.exists() else {}


def bewaar(nieuwe_rijen: list[dict], items: dict) -> None:
    """Voegt rijen toe aan history.csv en werkt items.json bij."""
    DATA.mkdir(exist_ok=True)
    is_new = not HISTORY.exists()
    with HISTORY.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=HIST_FIELDS, extrasaction="ignore")
        if is_new:
            w.writeheader()
        w.writerows(nieuwe_rijen)
    ITEMS.write_text(json.dumps(items, ensure_ascii=False, separators=(",", ":"), sort_keys=True),
                     encoding="utf-8")


def verwerk_lijst(chart: str, datum: str, rows: list[dict], items: dict) -> list[dict]:
    """Zet herkende rijen om naar historiekrijen en werkt de itemgegevens bij."""
    lengte = max(r["rank"] for r in rows)
    uit = []
    for r in rows:
        it = items.setdefault(r["id"], {})
        it["artist"], it["title"] = r["artist"], r["title"]
        if r["cover"]:
            it["cover"] = r["cover"]
        if r["youtube"]:
            it["youtube"] = r["youtube"]
        it["path"] = r["path"]
        uit.append({"week": datum, "chart": chart, "rank": r["rank"],
                    "points": lengte + 1 - r["rank"], "id": r["id"],
                    "artist": r["artist"], "title": r["title"]})
    return uit


def write_totals(history: list[dict]) -> None:
    # Vaste punten: plaats 1 krijgt altijd evenveel punten als de langste lijst ooit
    # (bv. 200 bij de albums), ongeacht hoe lang de lijst die week was.
    # "points" blijft de telling volgens de lijstlengte van die week.
    max_lengte: dict = defaultdict(int)
    for h in history:
        max_lengte[h["chart"]] = max(max_lengte[h["chart"]], int(h["rank"]))
    agg = defaultdict(lambda: {"points_vast": 0, "points": 0, "weeks": 0, "best": 9999, "last_rank": "", "last_week": ""})
    for h in sorted(history, key=lambda x: x["week"]):
        a = agg[(h["chart"], h["id"])]
        a["artist"], a["title"] = h["artist"], h["title"]
        a["points_vast"] += max_lengte[h["chart"]] + 1 - int(h["rank"])
        a["points"] += int(h["points"])
        a["weeks"] += 1
        a["best"] = min(a["best"], int(h["rank"]))
        a["last_rank"], a["last_week"] = h["rank"], h["week"]
    rows = [{"chart": c, "id": i, **a} for (c, i), a in agg.items()]
    # per lijst: meeste vaste punten eerst, bij gelijke stand het laatst genoteerde
    rows.sort(key=lambda x: (x["points_vast"], x["last_week"]), reverse=True)
    rows.sort(key=lambda x: x["chart"])
    fields = ["chart", "points_vast", "points", "artist", "title", "weeks", "best", "last_rank", "last_week", "id"]
    DATA.mkdir(exist_ok=True)
    with TOTALS.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    write_site(history)


def write_site(history: list[dict]) -> None:
    """Compacte versie voor de website: per lijst de weken en per week de
    ids op volgorde van plaats (index 0 = plaats 1, null = lege plaats)."""
    out = {"generated": datetime.date.today().isoformat(),
           "names": {k: v["naam"] for k, v in CHARTS.items()}, "charts": {}}
    per_chart: dict = {}
    for h in history:
        c = per_chart.setdefault(h["chart"], {})
        c.setdefault(h["week"], {})[int(h["rank"])] = h["id"]
    for chart, weeks in per_chart.items():
        lijst = sorted(weeks)
        ranks = []
        for w in lijst:
            arr = [None] * max(weeks[w])
            for rank, iid in weeks[w].items():
                arr[rank - 1] = iid
            ranks.append(arr)
        out["charts"][chart] = {"weeks": lijst, "ranks": ranks}
    SITE.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


# ---------- Huidige week ----------

def vul_genres(max_nieuw: int = GENRES_PER_RUN) -> None:
    """Genres opzoeken bij Deezer (recentste titels eerst) en in items.json zetten."""
    history, items = load_history(), load_items()
    laatst: dict = {}
    for h in history:
        if h["week"] > laatst.get(h["id"], ""):
            laatst[h["id"]] = h["week"]
    soort = lambda iid: "nummer" if iid.startswith("song") else "album"
    volgorde = sorted((i for i in items if i in laatst), key=lambda i: laatst[i], reverse=True)
    g = Genres(GENRES)
    try:
        g.vul([(items[i].get("artist", ""), items[i].get("title", ""), soort(i)) for i in volgorde], max_nieuw=max_nieuw)
    except Exception as e:   # genres zijn extra: een probleem bij Deezer mag de rest niet tegenhouden
        print(f"Genres ophalen lukte niet ({type(e).__name__}); volgende keer opnieuw.")
    for i, it in items.items():
        gl = g.voor(it.get("artist", ""), it.get("title", ""), soort(i))
        if gl:
            it["genres"] = gl
        else:
            it.pop("genres", None)
    ITEMS.write_text(json.dumps(items, ensure_ascii=False, separators=(",", ":"), sort_keys=True), encoding="utf-8")


def main() -> int:
    if len(sys.argv) > 2 and sys.argv[1] == "--genres":   # alleen genres: python ultratop_tracker.py --genres 0
        vul_genres(int(sys.argv[2]))
        return 0
    DATA.mkdir(exist_ok=True)
    history = load_history()
    done = {(h["week"], h["chart"]) for h in history}
    items = load_items()
    nieuw, fouten = [], []

    for chart in actieve_lijsten():
        print(f"{chart}: ophalen ...")
        try:
            page = haal(url_voor(chart))
        except Geblokkeerd:
            print("\nUltratop weigert de toegang vanaf deze computer (403). Stoppen.")
            return 1
        if not page:
            print("  niet bereikbaar")
            fouten.append(chart)
            continue
        datum = lijstdatum(page)
        rows = parse_lijst(page)
        if not datum or len(rows) < 10:
            print(f"  pagina niet herkend (datum={datum}, {len(rows)} items)")
            fouten.append(chart)
            continue
        if (datum, chart) in done:
            print(f"  lijst van {datum} staat er al in, overgeslagen")
            continue
        nieuw += verwerk_lijst(chart, datum, rows, items)
        print(f"  {datum}: {len(rows)} items")
        time.sleep(2)

    if nieuw:
        bewaar(nieuw, items)
        history = load_history()
    write_totals(history)
    vul_genres()
    print(f"Klaar: {len(nieuw)} noteringen toegevoegd.")
    if fouten and not nieuw and len(fouten) == len(actieve_lijsten()):
        print("Geen enkele lijst kon opgehaald worden.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
