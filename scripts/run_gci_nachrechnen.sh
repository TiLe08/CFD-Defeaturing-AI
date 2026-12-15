#!/usr/bin/env bash
# Abweichung 5 (15.12.2026): GCI-Fälle mit checkMesh-Fehler minimal verschoben
# neu vernetzen und rechnen, GCI neu auswerten; dazu der explorative Vergleich
# bei gleicher Sicherheit (models/explore_recall.py).
# Aufruf: bash scripts/run_gci_nachrechnen.sh   (von windows/14_GCI_nachrechnen.bat)
# Abbrechen ist jederzeit möglich; ein neuer Start macht dort weiter.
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
WORK="results/gci_neu"
mkdir -p "$WORK"

echo
echo "=== 1/3 GCI-Fälle mit checkMesh-Fehler suchen"
ls data/raw/*_gci_without_n14 >/dev/null 2>&1 || {
    echo "FEHLER: keine GCI-Fälle in data/raw. Bitte Claude Bescheid geben."; exit 1; }
$PY -m pipeline.gci_repair plan --raw data/raw --out data/raw_gci_neu | tee "$WORK/gci_faelle.txt"

echo
echo "=== 2/3 Neu vernetzen und rechnen (ca. 30-90 min)"
$PY -m pipeline.gci_repair run --out data/raw_gci_neu --workers "$FAD_WORKERS" \
    --foam-bashrc "$FOAM_BASHRC" $NO_FO_FLAG | tee "$WORK/gci_nachrechnung.txt"
$PY -m pipeline.gci_repair merge --raw data/raw --rerun data/raw_gci_neu --merged data/raw_gci_merged
$PY -m pipeline.gci_report --raw data/raw_gci_merged --out "$WORK/gci.md" >/dev/null && echo "  ok: $WORK/gci.md"

echo
echo "=== 3/3 Vergleich bei gleicher Sicherheit (explorativ, ca. 10-20 min)"
DATA="$REPO_DIR/data/korrektur_input"
if ls "$DATA"/dataset_*.parquet >/dev/null 2>&1; then
    $PY -m models.explore_recall --data "$DATA" --out "$WORK/recall" >/dev/null && echo "  ok"
else
    echo "  übersprungen (Datensätze aus Schritt 13 fehlen; Claude rechnet das selbst)"
fi

echo
echo "=== Ergebnisse einsammeln"
OUT="${WIN_HOME:-$HOME}/CFD-Ergebnisse/gci_$(date +%Y-%m-%d_%H%M)"
mkdir -p "$OUT"
cp -r "$WORK"/. "$OUT/"
{
    echo "Für Claude (Datei hochladen)"
    echo
    echo "OpenFOAM: $(bash -c "source '$FOAM_BASHRC' >/dev/null 2>&1; echo \$WM_PROJECT_VERSION")"
    echo "Code-Stand: $(git rev-parse --short HEAD)"
    echo "Worker: $FAD_WORKERS"
    for f in gci_faelle.txt gci_nachrechnung.txt gci.md recall/recall_vorgabe.md; do
        echo; echo "----- $f"; [ -f "$WORK/$f" ] && cat "$WORK/$f" || echo "(fehlt)"
    done
} > "$OUT/fuer_claude.txt"

echo
echo "FERTIG. Ergebnisse liegen in:"
if [ -n "$WIN_HOME" ]; then
    wslpath -w "$OUT"
    explorer.exe "$(wslpath -w "$OUT")" || true
else
    echo "$OUT"
fi
echo "Bitte die Datei fuer_claude.txt an Claude schicken."
