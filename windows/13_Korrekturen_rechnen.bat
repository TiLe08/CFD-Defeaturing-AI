@echo off
chcp 65001 >nul
rem Korrekturen nach der Pruefung vom 11.12.2026: GCI, F3-Neurechnung, Modelle, LLM, Realfaelle.
echo === Korrekturen rechnen (ca. 1,5-3 Stunden)
echo Das Fenster offen lassen, bis FERTIG erscheint.
echo Abbrechen mit Strg+C ist moeglich; ein neuer Start macht dort weiter.
echo.
wsl -d Ubuntu-24.04 --cd "%~dp0.." -- bash -c "tr -d '\r' < scripts/run_korrekturen.sh > /tmp/fad_korr.sh && bash /tmp/fad_korr.sh"
echo.
pause
