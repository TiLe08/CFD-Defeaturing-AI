@echo off
chcp 65001 >nul
rem Abweichung 5 (15.12.2026): GCI-Faelle mit checkMesh-Fehler nachrechnen.
echo === GCI nachrechnen (ca. 1 Stunde)
echo Das Fenster offen lassen, bis FERTIG erscheint.
echo Abbrechen mit Strg+C ist moeglich; ein neuer Start macht dort weiter.
echo.
wsl -d Ubuntu-24.04 --cd "%~dp0.." -- bash -c "tr -d '\r' < scripts/run_gci_nachrechnen.sh > /tmp/fad_gci.sh && bash /tmp/fad_gci.sh"
echo.
pause
