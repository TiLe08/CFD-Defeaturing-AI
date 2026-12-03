@echo off
chcp 65001 >nul
rem Erstellt den Bericht der Realfaelle neu aus den vorhandenen Ergebnissen. Es wird nichts neu gerechnet.
echo === Realfaelle: nur Bericht neu erstellen (ca. 1 Minute)
echo Das Fenster offen lassen, bis FERTIG erscheint.
echo.
wsl -d Ubuntu-24.04 --cd "%~dp0.." -- bash -c "tr -d '\r' < scripts/run_real.sh > /tmp/fad_real.sh && bash /tmp/fad_real.sh bericht"
echo.
pause
