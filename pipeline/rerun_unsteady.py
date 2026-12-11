"""Rerun the bases whose dQ labels had a large iterative scatter (audit 11.12.2026).

Background: a case counts as converged when the residuals reach their limit
OR Q is stable (sigma_iter < 1e-4). In F3, base f3_b013 (Re ~ 19 500) and
the feature f3_b001_with_f8 stopped on the residuals while Q still varied by
0.2-0.6 % over the averaging window. Here every case of these bases
(without and with features) is run again in its own folder, with the
residual stop switched off, more iterations and a long averaging window.
The mesh (including a shifted feature from the mesh retry) and everything
else stay as before. The original folders are not touched.

    python -m pipeline.rerun_unsteady plan  --raw data/raw --out data/raw_f3_lang
    python -m pipeline.sweep ... (or run(): see scripts/run_korrekturen.sh)
    python -m pipeline.rerun_unsteady merge --raw data/raw --rerun data/raw_f3_lang \
        --merged data/raw_f3_merged --prefix f3_

merge links every case of the family into one folder, the rerun replacing
the old case of the same id, so pipeline.dataset_report builds the new data
set exactly as before.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

BASES = ("f3_b013", "f3_b001")
SOLVER = {"max_iter": 8000, "res_p": 1e-12, "res_u": 1e-12, "n_avg": 2000}
ROLES = ("without", "with")


def plan(raw: Path, out: Path, bases=BASES, solver=None) -> list[str]:
    solver = dict(SOLVER, **(solver or {}))
    out.mkdir(parents=True, exist_ok=True)
    ids = []
    for f in sorted(raw.glob("*/spec.json")):
        spec = json.loads(f.read_text())
        if spec["base_id"] not in bases or spec["role"] not in ROLES:
            continue
        new = dict(spec, solver=dict(spec["solver"], **solver),
                   rerun={"reason": "audit 2026-12-11: large iterative scatter", "old": str(f.parent)})
        d = out / spec["case_id"]
        d.mkdir(exist_ok=True)
        g = d / "spec.json"
        if g.exists():
            old = json.loads(g.read_text())
            old_cmp = {k: v for k, v in old.items() if k not in ("mesh_retry", "features")}
            new_cmp = {k: v for k, v in new.items() if k not in ("mesh_retry", "features")}
            if old_cmp != new_cmp:
                raise RuntimeError(f"{g} exists with a different spec")
        else:
            g.write_text(json.dumps(new, indent=2))
        ids.append(spec["case_id"])
    if not ids:
        raise SystemExit(f"Keine Fälle der Basen {', '.join(bases)} in {raw} gefunden.")
    return ids


def merge(raw: Path, rerun: Path, merged: Path, prefix: str) -> dict:
    """One folder with links: rerun case where solved, old case otherwise."""
    if merged.exists():
        shutil.rmtree(merged)
    merged.mkdir(parents=True)
    n_new = n_old = 0
    for d in sorted(raw.iterdir()):
        if not (d / "spec.json").exists() or not d.name.startswith(prefix):
            continue
        r = rerun / d.name
        use_new = (r / "result.json").exists()
        os.symlink((r if use_new else d).resolve(), merged / d.name)
        n_new += use_new
        n_old += not use_new
    return {"neu": n_new, "alt": n_old}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=("plan", "merge"))
    ap.add_argument("--raw", type=Path, default=ROOT / "data" / "raw")
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "raw_f3_lang")
    ap.add_argument("--rerun", type=Path, default=ROOT / "data" / "raw_f3_lang")
    ap.add_argument("--merged", type=Path, default=ROOT / "data" / "raw_f3_merged")
    ap.add_argument("--prefix", default="f3_")
    ap.add_argument("--bases", nargs="+", default=list(BASES))
    a = ap.parse_args(argv)
    if a.action == "plan":
        print("\n".join(plan(a.raw, a.out, a.bases)))
    else:
        print(json.dumps(merge(a.raw, a.rerun, a.merged, a.prefix)))


if __name__ == "__main__":
    main()
