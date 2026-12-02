@echo off
rem Haalt oude weken op uit het archief van Ultratop en zet ze op GitHub.
cd /d "%~dp0"
echo Historische Ultratop-data ophalen
echo.
set /p VAN=Begin, jaar of jaar-maand (bv. 2015 of 2015-03): 
set /p TOT=Einde, jaar of jaar-maand (bv. 2015 of 2015-06): 
set LIJSTEN=
set /p LIJSTEN=Welke lijsten? (Enter = alle, of bv. vl-singles,vl-albums): 
echo.
git pull --rebase
python -u backfill.py --van %VAN% --tot %TOT% --lijsten "%LIJSTEN%"
git add data
git diff --cached --quiet || git commit -m "Historische Ultratop-data %VAN% tot %TOT%"
git push
echo.
echo Klaar.
pause
