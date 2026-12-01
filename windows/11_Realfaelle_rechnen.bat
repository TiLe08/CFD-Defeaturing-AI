@echo off
chcp 65001 >nul
rem Rechnet die Realfaelle R1-R3 (Bipolarplatte, Endplatte, Zellrahmen) und die Additivitaet, mit KI-Entscheidung.
echo === Realfaelle rechnen (ca. 2-4 Stunden)
echo Das Fenster offen lassen, bis FERTIG erscheint.
echo Abbrechen mit Strg+C ist moeglich; ein neuer Start rechnet nur, was fehlt.
echo.
wsl -d Ubuntu-24.04 --cd "%~dp0.." -- bash -c "tr -d '\r' < scripts/run_real.sh > /tmp/fad_real.sh && bash /tmp/fad_real.sh"
echo.
pause
