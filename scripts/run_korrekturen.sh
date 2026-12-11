#!/usr/bin/env bash
# Korrekturen nach der Prüfung vom 11.12.2026 (Abweichung 4), alles in einem Lauf:
#   1. GCI aller Familien aus den vorhandenen Rechnungen (nichts wird neu gerechnet)
#   2. F3-Basen b013 und b001 neu rechnen (ohne Residuen-Stopp, lange Mittelung)
#      und den F3-Datensatz neu bauen
#   3. Modelle B0/B1/M1 neu auswerten (Teil 1, Abweichung 1, F5)
#   4. LLM: nur Zeitüberschreitungen und Abfragen mit geänderten Beispielen neu
#   5. Realfälle: Deskriptoren korrigiert (Betrag von U), neue KI-Entscheidung,
#      fehlende Varianten rechnen, H4-Bericht
# Aufruf: bash scripts/run_korrekturen.sh   (von windows/13_Korrekturen_rechnen.bat)
# Abbrechen ist jederzeit möglich; ein neuer Start macht dort weiter.
set -euo pipefail

MODEL="qwen2.5:7b"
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
NO_FO_PY="False"
[ "${FAD_NO_FO:-0}" = "1" ] && NO_FO_PY="True"

WIN_HOME=""
if command -v cmd.exe >/dev/null 2>&1; then
    WIN_HOME="$(wslpath "$(cmd.exe /c 'echo %USERPROFILE%' 2>/dev/null | tr -d '\r')" 2>/dev/null || true)"
fi
WORK="results/korrektur"
mkdir -p "$WORK"

# neueste Kopie einer Datei: erst im Repo, sonst in CFD-Ergebnisse (Windows)
find_file() {  # $1 = Pfad im Repo, $2 = Dateiname-Muster in CFD-Ergebnisse
    if [ -f "$1" ]; then echo "$1"; return; fi
    if [ -n "$WIN_HOME" ]; then
        ls -t "$WIN_HOME"/CFD-Ergebnisse/*/$2 2>/dev/null | head -1 || true
    fi
}

echo
echo "=== 1/5 GCI aller Familien (keine neue Rechnung)"
if ls data/raw/*_gci_without_n14 >/dev/null 2>&1; then
    $PY -m pipeline.gci_report --raw data/raw --out "$WORK/gci.md" >/dev/null && echo "  ok: $WORK/gci.md"
else
    echo "  WARNUNG: keine GCI-Fälle in data/raw gefunden, Schritt übersprungen"
fi

echo
echo "=== 2/5 F3: Basen b013 und b001 neu rechnen (22 Fälle, ca. 45-90 min)"
ls -d data/raw/f3_b013_without >/dev/null 2>&1 || {
    echo "FEHLER: Die F3-Rechnungen fehlen in data/raw. Bitte Claude Bescheid geben."; exit 1; }
$PY -m pipeline.rerun_unsteady plan --raw data/raw --out data/raw_f3_lang > "$WORK/f3_neu_faelle.txt"
$PY -c "
from pathlib import Path
from pipeline import sweep
ids = Path('$WORK/f3_neu_faelle.txt').read_text().split()
sweep.run(Path('data/raw_f3_lang'), ids, int('$FAD_WORKERS'), '$FOAM_BASHRC', $NO_FO_PY)
sweep.summary(Path('data/raw_f3_lang'), ids)
"
$PY -m pipeline.rerun_unsteady merge --raw data/raw --rerun data/raw_f3_lang --merged data/raw_f3_merged
mkdir -p data/processed
OLD_F3="$(find_file data/processed/dataset_f3.parquet dataset_f3.parquet)"
if [ -n "$OLD_F3" ] && [ ! -f "$WORK/dataset_f3_vor_korrektur.parquet" ]; then
    cp "$OLD_F3" "$WORK/dataset_f3_vor_korrektur.parquet"
fi
$PY -m pipeline.dataset_report --raw data/raw_f3_merged --design f3 \
    --out "$WORK/dataset_f3.parquet" > /dev/null
cp data/raw_f3_merged/dataset_f3.md "$WORK/dataset_f3.md"
cp "$WORK/dataset_f3.parquet" data/processed/dataset_f3.parquet

echo
echo "=== 3/5 Modelle neu auswerten"
DATA="$REPO_DIR/data/korrektur_input"
mkdir -p "$DATA"
for ds in f1_alle f2_alle f3 f4 f5; do
    f="$(find_file "data/processed/dataset_${ds}.parquet" "dataset_${ds}.parquet")"
    [ -n "$f" ] && [ -f "$f" ] || { echo "FEHLER: dataset_${ds}.parquet nicht gefunden"; exit 1; }
    cp "$f" "$DATA/dataset_${ds}.parquet"
done
$PY -m models.evaluate --data "$DATA" --out "$WORK/ap6" > /dev/null && echo "  ok: Teil 1"
$PY -m models.explore_h2 --data "$DATA" --out "$WORK/ap6_h2" > /dev/null && echo "  ok: Abweichung 1"
$PY -m models.transfer_f5 --data "$DATA" --out "$WORK/ap6_f5" > /dev/null && echo "  ok: F5"

echo
echo "=== 4/5 LLM: nur geänderte und fehlgeschlagene Abfragen (ca. 15-30 min)"
mkdir -p "$WORK/llm"
CACHE="$WORK/llm/antworten_qwen2.5_7b.jsonl"
if [ ! -f "$CACHE" ]; then
    OLD="$(find_file results/ap6_llm/antworten_qwen2.5_7b.jsonl antworten_qwen2.5_7b.jsonl)"
    if [ -n "$OLD" ]; then cp "$OLD" "$CACHE"; else
        echo "  WARNUNG: alte LLM-Antworten nicht gefunden, es wird alles neu abgefragt (2-4 h)"; fi
fi
if ! command -v ollama >/dev/null 2>&1; then
    echo "FEHLER: Ollama fehlt. Bitte zuerst einmal 9_LLM_auswerten.bat ausführen."; exit 1
fi
if ! curl -sf http://127.0.0.1:11434/api/tags >/dev/null; then
    nohup ollama serve > "$HOME/.ollama_serve.log" 2>&1 &
    for _ in $(seq 1 30); do
        curl -sf http://127.0.0.1:11434/api/tags >/dev/null && break
        sleep 1
    done
fi
curl -sf http://127.0.0.1:11434/api/tags >/dev/null || { echo "FEHLER: Ollama startet nicht, siehe ~/.ollama_serve.log"; exit 1; }
ollama pull "$MODEL" >/dev/null
$PY -m models.llm --data "$DATA" --out "$WORK/llm" --model "$MODEL" \
    --stale-bases f3_b013 f3_b001 > /dev/null && echo "  ok: LLM"

echo
echo "=== 5/5 Realfälle: neue KI-Entscheidung und fehlende Varianten"
RAW="data/raw_real"
[ -f "$RAW/decisions.json" ] || { echo "FEHLER: Realfälle fehlen in $RAW"; exit 1; }
mkdir -p "$WORK/realfaelle_vorher"
cp -n "$RAW"/decisions.json "$RAW"/h4.md "$RAW"/regeln.json "$RAW"/*_deskriptoren.csv \
   "$RAW"/*_entscheidungen.csv "$WORK/realfaelle_vorher/" 2>/dev/null || true
$PY -m models.apply_real --data "$DATA" --raw "$RAW" --cases r1 r2 r3 > "$RAW/entscheidungen.txt"
for d in r1 r2 r3; do
    $PY -m pipeline.sweep --design "$d" --out "$RAW" --workers "$FAD_WORKERS" $NO_FO_FLAG
done
$PY -m pipeline.h4_report --raw "$RAW" --cases r1 r2 r3 >/dev/null
mkdir -p "$WORK/realfaelle"
cp "$RAW"/h4.md "$RAW"/decisions.json "$RAW"/regeln.json "$RAW"/*_deskriptoren.csv \
   "$RAW"/*_entscheidungen.csv "$WORK/realfaelle/"

echo
echo "=== Ergebnisse einsammeln"
OUT="${WIN_HOME:-$HOME}/CFD-Ergebnisse/korrekturen_$(date +%Y-%m-%d_%H%M)"
mkdir -p "$OUT"
cp -r "$WORK"/. "$OUT/"
{
    echo "Für Claude (Datei hochladen)"
    echo
    echo "OpenFOAM: $(bash -c "source '$FOAM_BASHRC' >/dev/null 2>&1; echo \$WM_PROJECT_VERSION")"
    echo "Code-Stand: $(git rev-parse --short HEAD)"
    echo "Worker: $FAD_WORKERS"
    for f in gci.md dataset_f3.md ap6/auswertung_dp_tau010.md ap6_f5/transfer_f5.md \
             llm/auswertung_llm.md realfaelle/h4.md; do
        echo; echo "----- $f"; [ -f "$WORK/$f" ] && cat "$WORK/$f" || echo "(fehlt)"
    done
    echo; echo "----- Status der F3-Neurechnung"
    for st in data/raw_f3_lang/*/status.json; do
        python3 -c "import json,sys; s=json.load(open(sys.argv[1])); print(sys.argv[1].split('/')[-2], s['state'], round(sum(s.get('times',{}).values())))" "$st"
    done
} > "$OUT/fuer_claude.txt"
"$REPO_DIR/$PY" -c "
import shutil, sys
z = shutil.make_archive('/tmp/fuer_claude_alles', 'zip', sys.argv[1])
shutil.move(z, sys.argv[1] + '/fuer_claude_alles.zip')
" "$OUT"

echo
echo "FERTIG. Ergebnisse liegen in:"
if [ -n "$WIN_HOME" ]; then
    wslpath -w "$OUT"
    explorer.exe "$(wslpath -w "$OUT")" || true
else
    echo "$OUT"
fi
echo "Bitte die Dateien fuer_claude.txt und fuer_claude_alles.zip an Claude schicken."
