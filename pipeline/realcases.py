"""Runs of the real cases R1-R3 (H4).

Stage 1 (always):
- original:     all features, one refinement box per feature
- full_def:     all features removed, no boxes
- full_def_box: all features removed, all boxes (mesh control: the boxes
                alone change Q by this much, used as U for H4)
- base_coarse:  all features removed, coarse (descriptor source, as in training)

Also each feature alone (true single effect, reported per feature).

Stage 2 (once decisions.json exists next to the runs, written by
models/apply_real.py): one variant per decision rule that keeps only the
features the rule calls relevant, with boxes around those only. A rule
that keeps every feature gives the original run, so it is not run again.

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


TURBULENT = ("R2",)


def _spec(family, case_id, role, params, feats, flow, mesh, boxes):
    m = deepcopy(mesh)
    m["boxes"] = boxes
    turb = family in TURBULENT
    s = sw._spec(case_id, family.lower(), role, params, [f.to_dict() for f in feats], flow, m,
                 family=family, template="real_turbulent" if turb else "real_laminar",
                 thermal={"enabled": False})
    s["solver"] = dict(sw.F3_SOLVER if turb else R_SOLVER)
    return s


def variant_id(family: str, rule: str, kept: list[str], raw: Path | None) -> str:
    """Case id of the variant of one rule that keeps the features `kept`.

    "<r>_def_<rule>" as long as that run does not exist yet or keeps the same
    features. If the decision of a rule changed later (new training data),
    the old run stays as it is and the new variant gets the kept features
    as a 0/1 mask in its id, e.g. r1_def_M1_flow_00010001.
    """
    from cfd.run_case import planned_spec
    cid = f"{family.lower()}_def_{rule}"
    f = Path(raw) / cid / "spec.json" if raw else None
    if f is None or not f.exists():
        return cid
    old = [x["name"] for x in planned_spec(json.loads(f.read_text()))["features"]]
    if old == list(kept):
        return cid
    names = [x["name"] for x in json.loads((Path(raw) / f"{family.lower()}_original" / "spec.json")
                                           .read_text())["features"]]
    return cid + "_" + "".join("1" if n in kept else "0" for n in names)


def design(family: str, module, Re: float, raw: Path | None = None) -> list[dict]:
    p = module.Params()
    feats = module.features(p)
    nu = 1e-6
    flow = {"U": Re * nu / p.H, "nu": nu, "Re": Re}
    if family in TURBULENT:
        flow["turb_intensity"] = 0.05
    params = p.to_dict()
    cid = lambda r: f"{family.lower()}_{r}"  # noqa: E731
    specs = [_spec(family, cid("original"), "original", params, feats, flow, R_MESH_FINE, _boxes(feats)),
             _spec(family, cid("full_def"), "full_def", params, [], flow, R_MESH_FINE, []),
             _spec(family, cid("full_def_box"), "full_def_box", params, [], flow, R_MESH_FINE,
                   _boxes(feats)),
             _spec(family, cid("base_coarse"), "base_coarse", params, [], flow, R_MESH_COARSE, [])]
    # each feature alone (with its own box): true effect per feature, to
    # check the single decisions (reported, not part of H4)
    for i, f in enumerate(feats):
        specs.append(_spec(family, cid(f"single_f{i}"), "single", params, [f], flow,
                           R_MESH_FINE, _boxes([f])))
    dec_file = Path(raw) / DECISIONS if raw else None
    if dec_file and dec_file.exists():
        dec = json.loads(dec_file.read_text()).get(family, {})
        for rule, keep in sorted(dec.items()):
            kept = [f for f in feats if keep.get(f.name, True)]
            if len(kept) == len(feats):
                continue  # identical to the original run
            vid = variant_id(family, rule, [f.name for f in kept], raw)
            specs.append(_spec(family, vid, f"def_{rule}", params, kept, flow,
                               R_MESH_FINE, _boxes(kept)))
    return specs


def design_r1(raw: Path | None = None) -> list[dict]:
    from geometry.realcases import r1_bipolar
    return design("R1", r1_bipolar, Re=150.0, raw=raw)


def design_r2(raw: Path | None = None) -> list[dict]:
    from geometry.realcases import r2_endplate
    return design("R2", r2_endplate, Re=5e3, raw=raw)


def design_r3(raw: Path | None = None) -> list[dict]:
    from geometry.realcases import r3_frame
    return design("R3", r3_frame, Re=100.0, raw=raw)
