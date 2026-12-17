#!/usr/bin/env bash
# Abweichung 6 (explorativ): dieselben LLM-Abfragen wie Schritt 9, aber mit
# Gemini über die Google-API, auf einer Stichprobe von 120 Features (480 Abfragen).
# Aufruf: bash scripts/run_llm_gemini.sh   (von windows/15_LLM_Gemini.bat)
# Der API-Schlüssel wird nur abgefragt und nirgends gespeichert.
# Abbrechen ist jederzeit möglich; ein neuer Start fragt nur die fehlenden Antworten ab.
set -euo pipefail

REPO_DIR="$HOME/CFD-Defeaturing-AI"
ENV_FILE="$HOME/.fad_env"
[ -f "$ENV_FILE" ] || { echo "Bitte zuerst 2_Einrichten.bat ausführen."; exit 1; }
cd "$REPO_DIR"
git pull --ff-only -q || echo "(Hinweis: Code konnte nicht aktualisiert werden, rechne mit dem vorhandenen Stand)"
.venv/bin/pip install -q -r env/requirements.txt
PY=.venv/bin/python

WIN_HOME=""
if command -v cmd.exe >/dev/null 2>&1; then
    WIN_HOME="$(wslpath "$(cmd.exe /c 'echo %USERPROFILE%' 2>/dev/null | tr -d '\r')" 2>/dev/null || true)"
fi
find_file() {  # $1 = Pfad im Repo, $2 = Dateiname in CFD-Ergebnisse
    if [ -f "$1" ]; then echo "$1"; return; fi
    if [ -n "$WIN_HOME" ]; then
        ls -t "$WIN_HOME"/CFD-Ergebnisse/*/$2 2>/dev/null | head -1 || true
    fi
}

echo "=== Datensätze suchen (Stand nach den Korrekturen)"
DATA="$REPO_DIR/data/gemini_input"
mkdir -p "$DATA"
for ds in f1_alle f2_alle f3 f4; do
    f="$(find_file "data/korrektur_input/dataset_${ds}.parquet" "dataset_${ds}.parquet")"
    [ -n "$f" ] && [ -f "$f" ] || f="$(find_file "data/processed/dataset_${ds}.parquet" "dataset_${ds}.parquet")"
    [ -n "$f" ] && [ -f "$f" ] || { echo "FEHLER: dataset_${ds}.parquet nicht gefunden"; exit 1; }
    cp "$f" "$DATA/dataset_${ds}.parquet"
    echo "  $ds: $f"
done
QWEN="$(find_file results/korrektur/llm/antworten_qwen2.5_7b.jsonl antworten_qwen2.5_7b.jsonl)"
[ -n "$QWEN" ] || QWEN="$(find_file results/ap6_llm/antworten_qwen2.5_7b.jsonl antworten_qwen2.5_7b.jsonl)"
echo "  qwen-Antworten: ${QWEN:-nicht gefunden (Vergleich dann ohne qwen)}"

echo
echo "=== Modell wählen"
echo "  1 = gemini-4-carbon   (stärkstes Modell, etwa 5-15 USD für den ganzen Lauf)"
echo "  2 = gemini-4-hydrogen (günstiger, etwa 2-5 USD, auch mit Gratis-Schlüssel)"
read -r -p "Bitte 1 oder 2 eingeben und Enter drücken [1]: " CHOICE
case "${CHOICE:-1}" in
    2) MODEL="gemini-4-hydrogen"; MAXUSD=6 ;;
    *) MODEL="gemini-4-carbon"; MAXUSD=15 ;;
esac
echo "  Modell: $MODEL, Kostengrenze $MAXUSD USD (danach hält der Lauf an)"

echo
echo "=== API-Schlüssel"
echo "Füge deinen Gemini-API-Schlüssel ein (Rechtsklick fügt ein) und drücke Enter."
echo "Man sieht beim Einfügen nichts, das ist Absicht. Der Schlüssel wird nicht gespeichert."
read -r -s -p "Schlüssel: " GEMINI_API_KEY
echo
export GEMINI_API_KEY
[ -n "$GEMINI_API_KEY" ] || { echo "FEHLER: kein Schlüssel eingegeben"; exit 1; }

OUT_LOCAL="results/ap6_llm_gemini"
echo
echo "=== Testabfrage"
if ! $PY -m models.llm_gemini --data "$DATA" --out "$OUT_LOCAL" --model "$MODEL" --check; then
    echo
    echo "Die Testabfrage ging schief (Meldung von Google steht oben)."
    echo "- 'API key not valid': Schlüssel falsch kopiert, bitte neu starten."
    echo "- 'quota', 'limit: 0' oder 'billing': für dieses Modell fehlt Guthaben;"
    echo "  neu starten und Modell 2 wählen oder in Google AI Studio die Abrechnung einrichten."
    exit 1
fi

echo
echo "=== Gemini-Abfragen (480 Stück, etwa 15-40 min)"
$PY -m models.llm_gemini --data "$DATA" --out "$OUT_LOCAL" --model "$MODEL" \
    --qwen-cache "${QWEN:-/nonexistent}" --max-usd "$MAXUSD"
unset GEMINI_API_KEY

OUT="${WIN_HOME:-$HOME}/CFD-Ergebnisse/llm_gemini_$(date +%Y-%m-%d_%H%M)"
mkdir -p "$OUT"
cp "$OUT_LOCAL"/* "$OUT/"
{
    echo "Für Claude (Datei hochladen)"
    echo
    echo "LLM: $MODEL"
    echo "Code-Stand: $(git rev-parse --short HEAD)"
    echo
    cat "$OUT_LOCAL/auswertung_llm_gemini.md"
} > "$OUT/fuer_claude.txt"

echo
echo "FERTIG. Ergebnisse liegen in:"
if [ -n "$WIN_HOME" ]; then
    wslpath -w "$OUT"
    explorer.exe "$(wslpath -w "$OUT")" || true
else
    echo "$OUT"
fi
echo "Bitte fuer_claude.txt und die Datei antworten_gemini-*.jsonl an Claude schicken."
