"""Runs of the real cases R1-R3 (H4).

Stage 1 (always):
- original:     all features, one refinement box per feature
- full_def:     all features removed, no boxes
- full_def_box: all features removed, all boxes (mesh control: the boxes
                alone change Q by this much, used as U for H4)
- base_coarse:  all features removed, coarse (descriptor source, as in training)

Stage 2 (once decisions.json exists next to the runs, written by
models/apply_real.py): one variant per decision rule that keeps only the
features the rule calls relevant, with boxes around those only.

    python -m pipeline.sweep --design r1 --out data/raw_real --workers 7
"""
from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from pipeline import sweep as sw

R_MESH_FINE = {"n_per_H": 10, "level_surf": 1, "level_box": 1, "box": True,
               "box_shift": 0.0, "flip_normals": True}
R_MESH_COARSE = {"n_per_H": 10, "level_surf": 0, "level_box": 0, "box": False,
                 "box_shift": 0.0, "flip_normals": True}
R_SOLVER = dict(sw.F1_SOLVER, max_iter=3000)
BOX_MARGIN = 0.25  # x local channel height around each feature
DECISIONS = "decisions.json"


def _boxes(feats) -> list[list[float]]:
    return [f.bbox(BOX_MARGIN * f.L_loc) for f in feats]


def _spec(family, case_id, role, params, feats, flow, mesh, boxes):
    m = deepcopy(mesh)
    m["boxes"] = boxes
    s = sw._spec(case_id, family.lower(), role, params, [f.to_dict() for f in feats], flow, m,
                 family=family, template="real_laminar", thermal={"enabled": False})
    s["solver"] = dict(R_SOLVER)
    return s


def design(family: str, module, Re: float, raw: Path | None = None) -> list[dict]:
    p = module.R1Params() if family == "R1" else module.Params()
    feats = module.features(p)
    nu = 1e-6
    flow = {"U": Re * nu / p.H, "nu": nu, "Re": Re}
    params = p.to_dict()
    cid = lambda r: f"{family.lower()}_{r}"  # noqa: E731
    specs = [_spec(family, cid("original"), "original", params, feats, flow, R_MESH_FINE, _boxes(feats)),
             _spec(family, cid("full_def"), "full_def", params, [], flow, R_MESH_FINE, []),
             _spec(family, cid("full_def_box"), "full_def_box", params, [], flow, R_MESH_FINE,
                   _boxes(feats)),
             _spec(family, cid("base_coarse"), "base_coarse", params, [], flow, R_MESH_COARSE, [])]
    dec_file = Path(raw) / DECISIONS if raw else None
    if dec_file and dec_file.exists():
        dec = json.loads(dec_file.read_text()).get(family, {})
        for rule, keep in sorted(dec.items()):
            kept = [f for f in feats if keep.get(f.name, True)]
            specs.append(_spec(family, cid(f"def_{rule}"), f"def_{rule}", params, kept, flow,
                               R_MESH_FINE, _boxes(kept)))
    return specs


def design_r1(raw: Path | None = None) -> list[dict]:
    from geometry.realcases import r1_bipolar
    return design("R1", r1_bipolar, Re=150.0, raw=raw)
