"""Mesh the GCI cases again whose checkMesh failed (Abweichung 5, 15.12.2026).

Background: in the GCI study (coarse n7 / medium n10 / fine n14) 5 of 14
bases could not be evaluated because snappyHexMesh left one or two highly
skewed faces on the coarse or fine mesh. As in the mesh retry of the feature
cases (cfd/run_case.py, since AP3) the mesh is changed by a tiny amount:

  * the background mesh is moved by 1-2 % of a cell (mesh.bg_offset, default
    0.37 cells), and/or
  * the GCI feature is moved by H/400 (stored as mesh_retry like a normal
    retry, so planned_spec() and gci_report still match the medium case).

On each failing mesh level both cases (without and with feature) are meshed
again with the same variant, so dQ_rel on that level still compares two runs
on the same background mesh. The first variant in VARIANTS where both meshes
pass checkMesh is solved; the others are discarded before the solver runs.
The original folders are not touched.

    python -m pipeline.gci_repair plan  --raw data/raw --out data/raw_gci_neu
    python -m pipeline.gci_repair run   --out data/raw_gci_neu --workers 7
    python -m pipeline.gci_repair merge --raw data/raw --rerun data/raw_gci_neu \
        --merged data/raw_gci_merged
    python -m pipeline.gci_report --raw data/raw_gci_merged --out gci.md
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from cfd import run_case as rc  # noqa: E402

# (background offset in cells, feature shift in H/400); first = smallest change
VARIANTS = ((0.38, 0), (0.36, 0), (0.37, 1), (0.37, -1), (0.39, 0), (0.35, 0),
            (0.38, 1), (0.36, -1), (0.37, 2), (0.37, -2))
LEVELS = ("n7", "n14")


def _mesh_failed(case: Path) -> bool:
    st = rc.load_status(case)
    if st["state"] != "solved":
        return "checkMesh" in str(st.get("error") or "") or not rc._mesh_ok(case)
    r = json.loads((case / "result.json").read_text())
    return not r.get("checkmesh_ok", True)


def plan(raw: Path, out: Path) -> list[dict]:
    """One job per (base, level) where a GCI case failed checkMesh."""
    out.mkdir(parents=True, exist_ok=True)
    jobs = []
    for wo in sorted(raw.glob("*_gci_without_n14")):
        base = wo.name[: -len("_gci_without_n14")]
        for lev in LEVELS:
            pair = [raw / f"{base}_gci_without_{lev}", raw / f"{base}_gci_with_{lev}"]
            if not all((p / "spec.json").exists() for p in pair):
                continue
            if any(_mesh_failed(p) for p in pair):
                jobs.append({"base": base, "level": lev,
                             "specs": [rc.planned_spec(json.loads((p / "spec.json").read_text()))
                                       for p in pair]})
    (out / "jobs.json").write_text(json.dumps(jobs, indent=2))
    return jobs


def variant_spec(spec: dict, bg: float, fs: int) -> dict:
    s = json.loads(json.dumps(spec))
    s["mesh"]["bg_offset"] = bg
    s["gci_repair"] = {"bg_offset": bg, "feature_shift_H400": fs,
                       "reason": "Abweichung 5: checkMesh failed on the original mesh"}
    if fs and s["features"]:
        ds = fs * rc.family_params(s).H / 400
        s["mesh_retry"] = {"k": 0, "s_orig": [f["s"] for f in s["features"]], "ds": ds}
        s["features"] = [dict(f, s=f["s"] + ds) for f in s["features"]]
    return s


def _write(case: Path, spec: dict) -> None:
    if case.exists():
        shutil.rmtree(case)
    case.mkdir(parents=True)
    (case / "spec.json").write_text(json.dumps(spec, indent=2))


def _mesh_only(case: Path, spec: dict, bashrc) -> bool:
    rc.build_case(case, spec)
    for step in rc.steps_for(spec):
        rc.run_step(case, step, spec, bashrc)
        if step == "checkMesh":
            break
    return rc._mesh_ok(case)


def run_job(job: dict, out: Path, bashrc, no_fo: bool = False) -> str:
    cases = [out / s["case_id"] for s in job["specs"]]
    done = [c for c in cases if (c / "result.json").exists() and not _mesh_failed(c)]
    if len(done) == len(cases):
        return f"{job['base']} {job['level']}: schon fertig"
    for bg, fs in VARIANTS:
        specs = [variant_spec(s, bg, fs) for s in job["specs"]]
        ok = True
        for c, s in zip(cases, specs):
            _write(c, s)
            try:
                ok = ok and _mesh_only(c, s, bashrc)
            except Exception:  # noqa: BLE001 - next variant
                ok = False
            if not ok:
                break
        if not ok:
            continue
        for c, s in zip(cases, specs):  # clean start, then the normal pipeline
            _write(c, s)
            rc.run_case(c, bashrc, no_fo=no_fo)
        if all((c / "result.json").exists() and not _mesh_failed(c) for c in cases):
            return f"{job['base']} {job['level']}: ok (Hintergrund {bg}, Feature {fs:+d}·H/400)"
    for c in cases:
        if c.exists():
            shutil.rmtree(c)
    return f"{job['base']} {job['level']}: keine Variante ohne checkMesh-Fehler"


def run(out: Path, workers: int, bashrc, no_fo: bool = False) -> list[str]:
    jobs = json.loads((out / "jobs.json").read_text())
    msgs = []
    with ProcessPoolExecutor(max_workers=max(1, min(workers, len(jobs) or 1))) as ex:
        futs = [ex.submit(run_job, j, out, bashrc, no_fo) for j in jobs]
        for fut in as_completed(futs):
            msgs.append(fut.result())
            print(" ", msgs[-1], flush=True)
    return msgs


def merge(raw: Path, rerun: Path, merged: Path) -> dict:
    """All cases of raw as links; a repaired GCI case replaces the old one."""
    if merged.exists():
        shutil.rmtree(merged)
    merged.mkdir(parents=True)
    n_new = 0
    for d in sorted(raw.iterdir()):
        if not (d / "spec.json").exists():
            continue
        r = rerun / d.name
        use_new = (r / "result.json").exists()
        os.symlink((r if use_new else d).resolve(), merged / d.name)
        n_new += use_new
    return {"ersetzt": n_new}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=("plan", "run", "merge"))
    ap.add_argument("--raw", type=Path, default=ROOT / "data" / "raw")
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "raw_gci_neu")
    ap.add_argument("--rerun", type=Path, default=ROOT / "data" / "raw_gci_neu")
    ap.add_argument("--merged", type=Path, default=ROOT / "data" / "raw_gci_merged")
    ap.add_argument("--workers", type=int, default=int(os.environ.get("FAD_WORKERS", "4")))
    ap.add_argument("--foam-bashrc", default=os.environ.get("FOAM_BASHRC"))
    ap.add_argument("--no-function-objects", action="store_true")
    a = ap.parse_args(argv)
    if a.action == "plan":
        for j in plan(a.raw, a.out):
            print(j["base"], j["level"])
    elif a.action == "run":
        run(a.out, a.workers, a.foam_bashrc, a.no_function_objects)
    else:
        print(json.dumps(merge(a.raw, a.rerun, a.merged)))


if __name__ == "__main__":
    main()
