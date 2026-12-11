# ultratop-tracker

Houdt elke week de Ultratop-lijsten bij en telt een totaalscore op.
Plaats 1 krijgt evenveel punten als de lijst lang is (Top 50: 50 punten,
Albums 200: 200 punten), de laatste plaats krijgt 1 punt.

## Lijsten

| Code | Lijst |
|---|---|
| `vl-singles` | Ultratop 50 Singles Vlaanderen |
| `vl-albums` | Ultratop 200 Albums Vlaanderen |
| `vl-top30` | Vlaamse Top 30 |
| `vl-compilaties` | Compilaties Vlaanderen |
| `vl-klassiek` | Klassieke Albums |
| `wal-singles` | Ultratop 50 Singles Wallonië |
| `wal-albums` | Ultratop 200 Albums Wallonië |

Een lijst uitzetten: zet `"actief": False` bij die lijst bovenaan `ultratop_tracker.py`.

## Bestanden

- `ultratop_tracker.py`: haalt de lijsten van deze week op.
- `backfill.py`: haalt oude weken op uit het archief van Ultratop.
- `index.html`: de website (GitHub Pages).
- `data/history.csv`: alle wekelijkse noteringen.
- `data/totals.csv`: totaalstand per nummer/album en per lijst.
- `data/items.json`: artiest, titel, hoes en YouTube-video per nummer/album.
- `data/site.json`: compacte versie voor de website.
- `data/genres.json`: genres per titel (van Deezer).

## Workflows (tab Actions)

- **Ultratop wekelijks**: draait vanzelf elke zondag, of handmatig via Run workflow.
- **Ultratop historische data ophalen**: handmatig, met begin en einde als jaar (`2015`)
  of jaar-maand (`2015-03`), en optioneel welke lijsten (bv. `vl-singles,vl-albums`).

## Draaien op je eigen pc

Ultratop blokkeert de servers van GitHub, daarom draait het ophalen op een pc thuis:

- `update.bat`: haalt de lijsten van deze week op en zet ze op GitHub (wekelijks via de Taakplanner).
- `historiek.bat`: vraagt een periode en haalt oude weken op (dubbelklikken).
- Het logboek van de wekelijkse run staat in `update-log.txt` (wordt niet naar GitHub gestuurd).

## Spotify-playlist van je selectie

Knop "Spotify-playlist van deze selectie": maakt van de lijst zoals je ze ziet een privé-playlist.
Kies "In de volgorde van de lijst" of "Willekeurig": dan worden de nummers gewogen geloot; wie meer punten
heeft (totaalstand, of hoger in de lijst van die week) maakt veel meer kans. Elke keer een andere playlist.
Bij singles de nummers; bij albumlijsten alle nummers van elk album. Gebruikt dezelfde Spotify-app
als de VRT-site: voeg in je Spotify-app ook de Redirect URI `https://ivesvanassche.github.io/ultratop-tracker/` toe.

## Genres

`genres.py` zoekt genres op bij Deezer (gratis, geen sleutel nodig). Deezer kent genres per album;
een nummer krijgt de genres van het album waarop het staat. Alles wordt onthouden in `data/genres.json`,
zodat elke titel maar één keer opgezocht wordt. Per run worden maximaal 1500 nieuwe titels opgezocht,
de recentste eerst; de rest volgt in de volgende runs.
Voor het hele archief in één keer: dubbelklik op `genres.bat` (kan een nacht duren; je mag het
venster sluiten en later opnieuw starten).
