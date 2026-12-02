@echo off
rem Haalt de Ultratop-lijsten van deze week op en zet ze op GitHub.
rem Wordt wekelijks gestart door de Windows Taakplanner (of dubbelklik zelf).
cd /d "%~dp0"
echo. >> update-log.txt
echo === Ultratop bijwerken %date% %time% === >> update-log.txt
git pull --rebase >> update-log.txt 2>&1
python -u ultratop_tracker.py >> update-log.txt 2>&1
git add data
git diff --cached --quiet || git commit -m "Ultratop lijsten %date%" >> update-log.txt 2>&1
git push >> update-log.txt 2>&1
echo Klaar. Zie update-log.txt voor details.
