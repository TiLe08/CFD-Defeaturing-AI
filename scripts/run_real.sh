#!/usr/bin/env bash
# Realfälle R1-R3 (H4) und Additivität: rechnen, KI-Entscheidung, Auswertung.
# Aufruf: bash scripts/run_real.sh            (alles, was fehlt, rechnen)
#        bash scripts/run_real.sh bericht    (nichts rechnen, nur Bericht neu erstellen)
# Wird von windows/11_Realfaelle_rechnen.bat aufgerufen. Abbrechen ist jederzeit
# möglich; ein erneuter Start rechnet nur, was noch fehlt.
set -euo pipefail

REPO_DIR="$HOME/CFD-Defeaturing-AI"
ENV_FILE="$HOME/.fad_env"
[ -f "$ENV_FILE" ] || { echo "Bitte zuerst 2_Einrichten.bat ausführen."; exit 1; }
# shellcheck disable=SC1090
source "$ENV_FILE"
cd "$REPO_DIR"
git pull --ff-only -q || echo "(Hinweis: Code konnte nicht aktualisiert werden, rechne mit dem vorhandenen Stand)"
.venv/bin/pip install -q -r env/requirements.txt
PY=.venv/bin/python
NO_FO_FLAG=""
[ "${FAD_NO_FO:-0}" = "1" ] && NO_FO_FLAG="--no-function-objects"  # nur für Tests

WIN_HOME=""
if command -v cmd.exe >/dev/null 2>&1; then
    WIN_HOME="$(wslpath "$(cmd.exe /c 'echo %USERPROFILE%' 2>/dev/null | tr -d '\r')" 2>/dev/null || true)"
fi

echo "=== Datensätze für das Training suchen (F1-F5)"
DATA="$REPO_DIR/data/real_input"
mkdir -p "$DATA"
missing=""
for ds in f1_alle f2_alle f3 f4 f5; do
    f="data/processed/dataset_${ds}.parquet"
    if [ ! -f "$f" ] && [ -n "$WIN_HOME" ]; then
        f="$(ls -t "$WIN_HOME"/CFD-Ergebnisse/*/dataset_${ds}.parquet 2>/dev/null | head -1 || true)"
    fi
    if [ -n "$f" ] && [ -f "$f" ]; then
        cp "$f" "$DATA/dataset_${ds}.parquet"
    else
        missing="$missing $ds"
    fi
done
if [ -n "$missing" ]; then
    echo "FEHLER: Datensatz fehlt:$missing"
    echo "Lege die Datei(en) dataset_<name>.parquet in einen Unterordner von CFD-Ergebnisse"
    echo "in deinem Windows-Benutzerordner und starte das Skript neu."
    exit 1
fi

RAW="data/raw_real"
if [ "${1:-}" = "bericht" ]; then
    echo "=== Nur Bericht: es wird nichts neu gerechnet"
    [ -f "$RAW/decisions.json" ] || { echo "FEHLER: Keine Ergebnisse gefunden. Bitte zuerst 11_Realfaelle_rechnen starten."; exit 1; }
    $PY -m pipeline.additivity --raw data/raw_add --out "$RAW/additivitaet.md" >/dev/null
else
echo "=== 1/4 Additivität (ca. 70 kleine 2D-Fälle)"
$PY -m pipeline.sweep --design additivity --out data/raw_add --workers "$FAD_WORKERS" $NO_FO_FLAG
mkdir -p "$RAW"
$PY -m pipeline.additivity --raw data/raw_add --out "$RAW/additivitaet.md" >/dev/null

echo "=== 2/4 Realfälle Stufe 1: Original, voll defeatured, Kontrolle, Einzel-Features"
for d in r1 r2 r3; do
    $PY -m pipeline.sweep --design "$d" --out "$RAW" --workers "$FAD_WORKERS" $NO_FO_FLAG
done

echo "=== 3/4 KI-Entscheidung (Training auf F1-F5)"
$PY -m models.apply_real --data "$DATA" --raw "$RAW" --cases r1 r2 r3 > "$RAW/entscheidungen.txt"

echo "=== 4/4 Realfälle Stufe 2: KI-defeaturte Varianten"
for d in r1 r2 r3; do
    $PY -m pipeline.sweep --design "$d" --out "$RAW" --workers "$FAD_WORKERS" $NO_FO_FLAG
done
fi
$PY -m pipeline.h4_report --raw "$RAW" --cases r1 r2 r3 >/dev/null

OUT="${WIN_HOME:-$HOME}/CFD-Ergebnisse/realfaelle_$(date +%Y-%m-%d_%H%M)"
mkdir -p "$OUT"
cp "$RAW"/h4.md "$RAW"/additivitaet.md "$RAW"/additivitaet.csv "$RAW"/decisions.json "$RAW"/regeln.json \
   "$RAW"/*_deskriptoren.csv "$RAW"/*_entscheidungen.csv "$OUT/"
{
    echo "Für Claude (Datei hochladen)"
    echo
    echo "OpenFOAM: $(bash -c "source '$FOAM_BASHRC' >/dev/null 2>&1; echo \$WM_PROJECT_VERSION")"
    echo "Code-Stand: $(git rev-parse --short HEAD)"
    echo "Worker: $FAD_WORKERS"
    echo
    cat "$RAW/h4.md"
    echo
    cat "$RAW/additivitaet.md"
    echo
    echo "## Laufzeiten"
    for st in "$RAW"/*/status.json data/raw_add/*/status.json; do
        python3 -c "import json,sys; s=json.load(open(sys.argv[1])); print(sys.argv[1].split('/')[-2], s['state'], round(sum(s.get('times',{}).values())))" "$st"
    done
} > "$OUT/fuer_claude.txt"
for st in "$RAW"/*/status.json data/raw_add/*/status.json; do
    if grep -q '"state": "failed"' "$st"; then
        d="$(dirname "$st")"
        mkdir -p "$OUT/fehler/$(basename "$d")"
        cp "$d"/status.json "$d"/log.* "$OUT/fehler/$(basename "$d")/" 2>/dev/null || true
    fi
done

echo
echo "FERTIG. Ergebnisse liegen in:"
if [ -n "$WIN_HOME" ]; then
    wslpath -w "$OUT"
    explorer.exe "$(wslpath -w "$OUT")" || true
else
    echo "$OUT"
fi
echo "Bitte die Datei fuer_claude.txt an Claude schicken."
