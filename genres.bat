@echo off
rem Zoekt genres op bij Deezer voor ALLE titels in het archief (kan enkele uren duren)
rem en zet ze op GitHub. Je kunt dit venster sluiten en later opnieuw starten:
rem wat al opgezocht is, wordt onthouden.
cd /d "%~dp0"
echo Genres opzoeken voor het hele archief. Dit kan enkele uren duren.
echo Je mag dit venster sluiten en later opnieuw starten.
echo.
git pull --rebase
python -u ultratop_tracker.py --genres 0
git add data
git diff --cached --quiet || git commit -m "Genres bijgewerkt"
git push
echo.
echo Klaar.
pause
