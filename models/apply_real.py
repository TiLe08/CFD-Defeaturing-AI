"""Apply the trained decision rules to the real cases (H4, protocol part 4).

1. Descriptors of every named feature from the coarse base run of the fully
   defeatured part (same definitions as in training, in the local flow
   direction of the base run).
2. B1 and M1_flow trained on all families F1-F5, threshold for recall >= 0.95
   from the inner LOFO (exactly as models/evaluate.py).
3. decisions.json in the run folder: keep (true) or remove (false) per
   feature and rule. pipeline.sweep then adds the defeatured variants.

    python -m models.apply_real --data <datensaetze> --raw data/raw_real --cases r1
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

from cfd import foamio
from cfd.postprocess import latest_time
from descriptors.flow import flow_descriptors
from geometry.families.f5_duct import ROUND
from geometry.realcases.common import parse_features
from models import evaluate as ev

TRAIN_FILES = ev.DEFAULT_FILES + ("dataset_f5",)
TAU = 0.010
RULES = ("B1", "M1_flow")


def _walls(case: Path):
    walls = {n: pd.read_csv(case / f"wall_{n}.csv") for n in ("bottomWall", "topWall")}
    for w in walls.values():
        w["tau"] = np.sqrt(w.tau_x ** 2 + w.tau_y ** 2 + w.tau_z ** 2)
    return walls


def _direction(floor: pd.DataFrame, f, d: float) -> np.ndarray:
    """Local flow direction on the floor (x, z) from the wall shear stress."""
    near = floor[((floor.x - f.x).abs() < f.wx / 2 + 2 * d) & ((floor.z - f.z).abs() < f.wz / 2 + 2 * d)]
    e = -np.array([np.sum(near.tau_x * near.area), np.sum(near.tau_z * near.area)])
    # OpenFOAM's wallShearStress points against the flow; the laminar
    # estimate (postprocess) uses the same sign convention
    return e / np.linalg.norm(e)


def _profile(case: Path, f, e, d: float) -> pd.DataFrame:
    mesh = foamio.Mesh(case)
    U, _ = foamio.read_field(latest_time(case) / "U")
    cc = mesh.cell_centres
    sel = np.flatnonzero((np.abs(cc[:, 0] - f.x) < d) & (np.abs(cc[:, 2] - f.z) < d) & (cc[:, 1] > 0))
    df = pd.DataFrame({"y": cc[sel, 1], "Ux": U[sel, 0] * e[0] + U[sel, 2] * e[1],
                       "r": np.hypot(cc[sel, 0] - f.x, cc[sel, 2] - f.z)})
    df["yk"] = df.y.round(12)
    return df.sort_values("r").drop_duplicates("yk").sort_values("y")[["y", "Ux"]]


def descriptors(case: Path, spec: dict, wetted_area: float) -> pd.DataFrame:
    """One row per feature of the original part, from the base run in `case`."""
    walls = _walls(case)
    floor = walls["bottomWall"]
    d = spec["params"]["H"] / spec["mesh"]["n_per_H"]
    nu = spec["flow"]["nu"]
    rows = []
    for f in parse_features(spec["features_original"]):
        e = _direction(floor, f, d)
        t = np.array([-e[1], e[0]])
        w = f.wx if f.kind in ROUND else abs(f.wx * e[0]) + abs(f.wz * e[1])
        span = f.wx if f.kind in ROUND else abs(f.wx * t[0]) + abs(f.wz * t[1])
        rel = np.c_[floor.x - f.x, floor.z - f.z]
        s, n = rel @ e, rel @ t
        strip = floor[np.abs(n) < max(0.5 * d, 0.25 * span)].copy()
        strip["x"] = s[strip.index]
        tau_vec = np.c_[strip.tau_x, strip.tau_z]
        strip["tau_x"], strip["tau_y"] = -(tau_vec @ e), -(tau_vec @ t)
        prof = _profile(case, f, e, d)
        prof_in = prof[prof.y <= f.L_loc]
        # magnitude: in a recirculation zone the mean along the wall-shear
        # direction is negative, and a negative Re lies outside every
        # training family (fix after the audit of 11.12.2026)
        U_loc = abs(float(np.trapezoid(prof_in.Ux, prof_in.y) / f.L_loc)) if len(prof_in) > 2 else spec["flow"]["U"]
        ff = SimpleNamespace(s=0.0, w=w, h=f.h)
        fl = flow_descriptors(ff, strip, [pd.DataFrame({"tau_x": strip.tau_x, "tau_y": strip.tau_y,
                                                        "area": strip.area})],
                              prof, nu, U_loc, f.L_loc, 0.5 * f.L_loc)
        # force share over the footprint against all walls (as F5)
        foot = floor[(np.abs(s) <= w / 2) & (np.abs(n) <= span / 2)]
        f_all = sum(float(np.sum(wd.tau * wd.area)) for wd in walls.values())
        fl["force_frac"] = float(np.sum(foot.tau * foot.area)) / f_all
        Re = U_loc * f.L_loc / nu
        fl["Re_h"] = U_loc * f.h / nu
        rows.append({"feature": f.name, "kind": f.kind,
                     "category": f.category, "is_convex": int(f.category == "convex"),
                     "h_over_L": f.h / f.L_loc, "w_over_L": w / f.L_loc, "h_over_w": f.h / w,
                     "area_frac": f.footprint_area() / wetted_area,
                     "fill_factor": f.volume() / (w * f.h * span), "n_elem": 1,
                     "orient_deg": 90.0 if (f.kind in ROUND or span >= w) else 0.0,
                     "Re": Re, "U_loc": U_loc, "flow_dir_x": e[0], "flow_dir_z": e[1], **fl})
    df = pd.DataFrame(rows)
    df["has_sep"] = df.has_sep.astype(int)
    return df


def train_rules(data: Path, tau: float = TAU) -> dict:
    """B1 threshold and M1_flow model with threshold, trained on F1-F5."""
    df = ev.load(data, TRAIN_FILES)
    y = ev.label(df, "dp", tau).to_numpy()
    fam = df.family.to_numpy()
    t_b1 = ev.threshold_for_recall(df.h_plus, y)
    model, t_m1, params = ev.fit_m1(df[ev.FLOW].to_numpy(float), y, fam)
    return {"B1": t_b1, "M1_flow": (model, t_m1, params), "n_train": len(df)}


def decide(desc: pd.DataFrame, rules: dict) -> pd.DataFrame:
    out = desc[["feature", "kind", "h_plus"]].copy()
    out["keep_B1"] = desc.h_plus >= rules["B1"]
    model, t, _ = rules["M1_flow"]
    out["p_M1_flow"] = model.predict_proba(desc[ev.FLOW].to_numpy(float))[:, 1]
    out["keep_M1_flow"] = out.p_M1_flow >= t
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path, required=True, help="folder with dataset_*.parquet")
    ap.add_argument("--raw", type=Path, required=True, help="run folder of the real cases")
    ap.add_argument("--cases", nargs="+", default=["r1"])
    a = ap.parse_args(argv)
    rules = train_rules(a.data)
    dec_file = a.raw / "decisions.json"
    dec = json.loads(dec_file.read_text()) if dec_file.exists() else {}
    for c in a.cases:
        base = a.raw / f"{c}_base_coarse"
        spec = json.loads((base / "spec.json").read_text())
        orig = json.loads((a.raw / f"{c}_original" / "spec.json").read_text())
        spec["features_original"] = orig["features"]
        geo = json.loads((a.raw / f"{c}_full_def" / "geometry.json").read_text()) \
            if (a.raw / f"{c}_full_def" / "geometry.json").exists() else json.loads((base / "geometry.json").read_text())
        desc = descriptors(base, spec, geo["wetted_area"])
        res = decide(desc, rules)
        desc.to_csv(a.raw / f"{c}_deskriptoren.csv", index=False)
        res.to_csv(a.raw / f"{c}_entscheidungen.csv", index=False)
        dec[c.upper()] = {r: dict(zip(res.feature, map(bool, res[f"keep_{r}"]))) for r in RULES}
        print(res.to_string(index=False))
    meta = {"B1_threshold": rules["B1"], "M1_flow_threshold": rules["M1_flow"][1],
            "M1_flow_params": rules["M1_flow"][2], "n_train": rules["n_train"], "tau": TAU}
    dec_file.write_text(json.dumps(dec, indent=2))
    (a.raw / "regeln.json").write_text(json.dumps(meta, indent=2))
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
