@echo off
chcp 65001 >nul
rem Abweichung 6 (explorativ): LLM-Vergleich mit Gemini ueber die Google-API (Stichprobe, 480 Abfragen).
echo === LLM-Vergleich mit Gemini (ca. 15-40 Minuten)
echo Du brauchst deinen Gemini-API-Schluessel. Das Skript fragt danach.
echo Das Fenster offen lassen, bis FERTIG erscheint.
echo Abbrechen mit Strg+C ist moeglich; ein neuer Start macht dort weiter.
echo.
wsl -d Ubuntu-24.04 --cd "%~dp0.." -- bash -c "tr -d '\r' < scripts/run_llm_gemini.sh > /tmp/fad_gemini.sh && bash /tmp/fad_gemini.sh"
echo.
pause
