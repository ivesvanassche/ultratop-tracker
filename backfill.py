#!/usr/bin/env python3
"""Haalt oude weken op uit het archief van Ultratop zelf.

Gebruik:  python backfill.py --van 2015 --tot 2016            (hele jaren)
          python backfill.py --van 2015-03 --tot 2015-05      (per maand)
          python backfill.py --van 2015 --tot 2015 --lijsten vl-singles,vl-albums
Weken die al in history.csv staan worden overgeslagen, dus je kunt
het script gerust meerdere keren draaien.
"""
import argparse
import calendar
import datetime
import re
import sys
import time

from ultratop_tracker import (
    CHARTS, actieve_lijsten, url_voor, haal, lijstdatum, datums_in_pagina,
    parse_lijst, load_history, load_items, bewaar, verwerk_lijst, write_totals,
)

PAUZE = 2               # seconden tussen pagina's
MAX_MISLUKT_OP_RIJ = 5  # daarna stoppen: Ultratop blokkeert ons tijdelijk


def periode(tekst: str, einde: bool) -> datetime.date:
    m = re.fullmatch(r"\s*(\d{4})(?:-(\d{1,2}))?\s*", tekst or "")
    if not m or (m.group(2) and not 1 <= int(m.group(2)) <= 12):
        raise SystemExit(f"Ongeldige periode '{tekst}'. Gebruik een jaar (2015) of jaar-maand (2015-03).")
    j = int(m.group(1))
    if m.group(2):
        mnd = int(m.group(2))
        return datetime.date(j, mnd, calendar.monthrange(j, mnd)[1] if einde else 1)
    return datetime.date(j, 12, 31) if einde else datetime.date(j, 1, 1)


def zaterdagen(van: datetime.date, tot: datetime.date) -> list[str]:
    d = van + datetime.timedelta(days=(5 - van.weekday()) % 7)
    uit = []
    while d <= tot:
        uit.append(d.isoformat())
        d += datetime.timedelta(days=7)
    return uit


class Geblokkeerd(Exception):
    """Te veel pagina's na elkaar niet bereikbaar."""


def main() -> int:
    ap = argparse.ArgumentParser()
    nu = datetime.date.today()
    ap.add_argument("--van", default=str(nu.year))
    ap.add_argument("--tot", default=f"{nu.year}-{nu.month:02d}")
    ap.add_argument("--lijsten", default="", help="komma-gescheiden, bv. vl-singles,vl-albums (leeg = alle actieve)")
    args = ap.parse_args()
    van, tot = periode(args.van, False), periode(args.tot, True)
    if van > tot:
        raise SystemExit("Het begin ligt na het einde.")
    lijsten = [x.strip() for x in args.lijsten.split(",") if x.strip()] or list(actieve_lijsten())
    onbekend = [x for x in lijsten if x not in CHARTS]
    if onbekend:
        raise SystemExit(f"Onbekende lijst(en): {', '.join(onbekend)}. Kies uit: {', '.join(CHARTS)}")

    done = {(h["week"], h["chart"]) for h in load_history()}
    items = load_items()
    buffer, totaal, op_rij = [], 0, 0

    def opslaan():
        nonlocal buffer, totaal
        if buffer:
            bewaar(buffer, items)
            totaal += len(buffer)
            buffer = []

    def haal_pagina(url):
        nonlocal op_rij
        time.sleep(PAUZE)
        page = haal(url)
        if page is None:
            op_rij += 1
            if op_rij >= MAX_MISLUKT_OP_RIJ:
                raise Geblokkeerd()
        else:
            op_rij = 0
        return page

    def neem(chart, page):
        """Verwerk een pagina als ze een nieuwe lijst binnen de periode bevat."""
        datum = lijstdatum(page)
        if not datum or not (van.isoformat() <= datum <= tot.isoformat()) or (datum, chart) in done:
            return datum, False
        rows = parse_lijst(page)
        if len(rows) < 5:
            return datum, False
        buffer.extend(verwerk_lijst(chart, datum, rows, items))
        done.add((datum, chart))
        print(f"  {datum}: {len(rows)} items")
        if len(buffer) >= 2000:
            opslaan()
        return datum, True

    try:
        for chart in lijsten:
            print(f"\n=== {chart} ({CHARTS[chart]['naam']}): {van} tot {tot} ===")
            for jaar in range(van.year, tot.year + 1):
                j_van = max(van, datetime.date(jaar, 1, 1))
                j_tot = min(tot, datetime.date(jaar, 12, 31))
                # Eén pagina uit dat jaar opvragen: geeft ook de lijst van alle datums
                proef = zaterdagen(j_van, j_tot)
                if not proef:
                    continue
                page = haal_pagina(url_voor(chart, proef[-1]))
                if not page:
                    print(f"  {jaar}: niet bereikbaar")
                    continue
                pdatum, _ = neem(chart, page)
                if not pdatum or pdatum[:4] != str(jaar):
                    print(f"  {jaar}: geen lijst gevonden (Ultratop toont {pdatum or 'niets'})")
                    continue
                datums = [d for d in datums_in_pagina(page) if d[:4] == str(jaar)]
                if not datums:
                    datums = proef  # terugval: elke zaterdag proberen
                todo = [d for d in datums
                        if j_van.isoformat() <= d <= j_tot.isoformat() and (d, chart) not in done]
                print(f"  {jaar}: {len(todo)} weken op te halen")
                for d in todo:
                    page = haal_pagina(url_voor(chart, d))
                    if not page:
                        print(f"  {d}: niet bereikbaar")
                        continue
                    datum, ok = neem(chart, page)
                    if not ok and datum != d:
                        print(f"  {d}: geen lijst (Ultratop toont {datum})")
            opslaan()
    except Geblokkeerd:
        print("\nUltratop is tijdelijk niet bereikbaar of blokkeert ons. Wat al binnen is"
              " wordt bewaard; start de workflow later opnieuw om de rest op te halen.")
    opslaan()
    write_totals(load_history())
    print(f"\nKlaar: {totaal} noteringen toegevoegd, totalen herberekend.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
