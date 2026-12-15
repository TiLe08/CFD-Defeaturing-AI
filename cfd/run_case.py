"""Build, mesh, solve and post-process one case (F1, F2 and A1).

Usage:
    python -m cfd.run_case data/raw/<case_id>            # case dir with spec.json
    python -m cfd.run_case data/raw/<case_id> --build-only

The case directory must contain spec.json (written by pipeline/sweep.py).
Each step is recorded in status.json; a rerun skips finished steps, so the
script can be interrupted at any time. Results go to result.json.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from cfd import case_a1, postprocess  # noqa: E402
from geometry.features import Feature  # noqa: E402
from geometry.families import f1_channel, f2_manifold, f3_port, f4_pins, f5_duct  # noqa: E402
from geometry.realcases import r1_bipolar, r2_endplate, r3_frame  # noqa: E402

# 2D families meshed with blockMesh + snappyHexMesh + extrudeMesh (template
# f1_channel): geometry module and parameter class.
SNAPPY_FAMILIES = {"F1": (f1_channel, f1_channel.F1Params),
                   "F2": (f2_manifold, f2_manifold.F2Params),
                   "F3": (f3_port, f3_port.F3Params),
                   "F4": (f4_pins, f4_pins.F4Params),
                   "F5": (f5_duct, f5_duct.F5Params),
                   "R1": (r1_bipolar, r1_bipolar.R1Params),
                   "R2": (r2_endplate, r2_endplate.R2Params),
                   "R3": (r3_frame, r3_frame.R3Params)}
REAL = ("R1", "R2", "R3")  # real cases: own background box, one refinement box per kept feature
THREE_D = ("F5",) + REAL  # real 3D meshes: no extrusion, no 2D fix, no temperature

TEMPLATES = ROOT / "cfd" / "templates"
STEPS = ("blockMesh", "surfaceFeatureExtract", "snappyHexMesh", "extrudeMesh",
         "fix2D", "checkMesh", "simpleFoam", "scalarTransport", "postprocess")
# Heat transfer as a passive scalar on the frozen flow field (single phase,
# constant properties, no conjugate heat transfer). Pr of water at about
# 60 to 80 degC, the operating range of PEM/AEM electrolyzers.
# scalarTransportFoam (v1912) ignores residualControl and always runs
# max_iter. Checked on the slowest F2 cases: after 60 iterations Nu changes
# by < 1e-7 relative even where the residual stalls near 1e-4 (limiter).
THERMAL_DEFAULTS = {"Pr": 3.0, "max_iter": 150, "res_T": 1e-5}
# Refinement history from snappyHexMesh, invalid after extrudeMesh.
STALE_MESH_FILES = ("cellLevel", "pointLevel", "level0Edge", "surfaceIndex")


# --------------------------------------------------------------------------
# Case construction
# --------------------------------------------------------------------------

def mesh_layout(spec: dict) -> dict:
    """All placeholder values that define the mesh, derived from the spec.

    The background mesh and the refinement box depend only on the base
    configuration (slot size), never on the active feature. Runs with and
    without feature therefore share the same mesh outside the feature.
    """
    if spec.get("family") in REAL:
        return mesh_layout_real(spec)
    p = family_params(spec)
    m = spec["mesh"]
    H = p.H
    d = H / m["n_per_H"]  # background cell size
    off = m.get("bg_offset", 0.37)  # keeps background faces away from walls and locationInMesh
    x0 = -(2 + off) * d
    nx = math.ceil((p.L - x0 + 2 * d) / d)
    y_low = p.slot_h_max * H
    y0 = -(math.ceil(y_low / d) + 2 + off) * d
    ny = math.ceil((p.y_top - y0 + 2 * d) / d)
    z0, z1 = 0.0, d
    nz = 1
    if spec.get("family") in THREE_D:
        zw = p.z_width
        z0 = -(2 + off) * d
        nz = math.ceil((zw - z0 + 2 * d) / d)
        z1 = z0 + nz * d
    bw = (0.5 * p.slot_w_max + 0.5) * H
    bh = (p.slot_h_max + 0.25) * H
    shift = m.get("box_shift", 0.0) * d
    box = m.get("box", True)
    return {
        "X0": x0, "X1": x0 + nx * d, "NX": nx,
        "Y0": y0, "Y1": y0 + ny * d, "NY": ny,
        "Z0": z0, "Z1": z1, "NZ": nz,
        "LEVEL_SURF": m["level_surf"],
        "LEVEL_BOX": m["level_box"] if box else 0,
        "BOX_X0": p.s_slot - bw + shift, "BOX_X1": p.s_slot + bw + shift,
        "BOX_Y0": -bh, "BOX_Y1": bh, "BOX_Z0": z0 - d, "BOX_Z1": z1 + d,  # 3D: full width
        "LOC_X": getattr(p, "loc", (0.5 * p.L_up * H, 0.5 * H))[0] + 0.0123 * d,
        "LOC_Y": getattr(p, "loc", (0.5 * p.L_up * H, 0.5 * H))[1] + 0.0317 * d,
        "LOC_Z": (0.5 * p.z_width + 0.0213 * d) if spec.get("family") in THREE_D else 0.4321 * d,
        "THICKNESS": d,
        "FLIP_NORMALS": "true" if m.get("flip_normals", True) else "false",
        "_d": d, "_stl_z": (z0 - d, z1 + d), "_slot_x": p.s_slot,
        "_slot_z": 0.5 * p.z_width if spec.get("family") in THREE_D else None,
    }


def mesh_layout_real(spec: dict) -> dict:
    """Real cases: background box around the whole part, one refinement box
    per feature listed in mesh.boxes (the original keeps all, a defeatured
    variant only the kept ones; the rest of the mesh is identical)."""
    p = family_params(spec)
    m = spec["mesh"]
    d = p.H / m["n_per_H"]
    off = 0.37
    lo, hi = p.bounds
    ax = {}
    for k, (a, b) in zip("XYZ", zip(lo, hi)):
        if k == "Y":
            a = -0.5 * p.H  # deepest concave feature
        n0 = math.ceil(-a / d) + 2 if a < 0 else 2
        a0 = -(n0 + off) * d if a <= 0 else a - (2 + off) * d
        n = math.ceil((b - a0 + 2 * d) / d)
        ax.update({f"{k}0": a0, f"{k}1": a0 + n * d, f"N{k}": n})
    geo, reg = [], []
    for i, b in enumerate(m.get("boxes", [])):
        geo.append(f"    box{i} {{ type searchableBox; min ({b[0]:.10g} {b[2]:.10g} {b[4]:.10g}); "
                   f"max ({b[1]:.10g} {b[3]:.10g} {b[5]:.10g}); }}")
        reg.append(f"        box{i} {{ mode inside; levels ((1e15 {m['level_box']})); }}")
    u_dir = np.zeros(3)
    u_dir[p.inlet[0]] = -p.inlet[2]  # into the domain
    loc = p.loc
    return {**ax, "LEVEL_SURF": m["level_surf"], "LEVEL_BOX": m["level_box"],
            "REFINE_GEOMETRY": "\n".join(geo), "REFINE_REGIONS": "\n".join(reg),
            "UX": u_dir[0] * spec["flow"]["U"], "UY": u_dir[1] * spec["flow"]["U"],
            "UZ": u_dir[2] * spec["flow"]["U"],
            "LOC_X": loc[0] + 0.0123 * d, "LOC_Y": loc[1] + 0.0317 * d, "LOC_Z": loc[2] + 0.0213 * d,
            "THICKNESS": d, "FLIP_NORMALS": "true" if m.get("flip_normals", True) else "false",
            "_d": d, "_stl_z": (0.0, 0.0), "_slot_x": loc[0], "_slot_z": loc[2]}


def family_params(spec: dict):
    """Parameter object of a snappy family (F1, F2)."""
    return SNAPPY_FAMILIES[spec.get("family", "F1")][1](**spec["params"])


def is_a1(spec: dict) -> bool:
    return spec.get("family") == "A1"


def steps_for(spec: dict) -> tuple[str, ...]:
    if is_a1(spec):
        return case_a1.STEPS
    if spec.get("family") in THREE_D:
        return tuple(s for s in STEPS if s not in ("extrudeMesh", "fix2D", "scalarTransport"))
    if not thermal_settings(spec).get("enabled", True):
        return tuple(s for s in STEPS if s != "scalarTransport")
    return STEPS


def placeholders(spec: dict) -> dict:
    if is_a1(spec):
        return case_a1.placeholders(spec)
    vals = {k: v for k, v in mesh_layout(spec).items() if not k.startswith("_")}
    s = spec["solver"]
    vals.update(U=spec["flow"]["U"], NU=spec["flow"]["nu"],
                MAX_ITER=s["max_iter"], RES_P=s["res_p"], RES_U=s["res_u"])
    th = thermal_settings(spec)
    vals.update(DT=spec["flow"]["nu"] / th["Pr"], T_ITER=th["max_iter"], RES_T=th["res_T"])
    fl = spec["flow"]
    if "turb_intensity" in fl:  # k-omega SST inlet values (F3)
        k_in = 1.5 * (fl["turb_intensity"] * fl["U"]) ** 2
        l_mix = fl.get("mixing_length", 0.07) * family_params(spec).H
        vals.update(K_IN=k_in, OMEGA_IN=k_in ** 0.5 / (0.09 ** 0.25 * l_mix))
    return vals


def thermal_settings(spec: dict) -> dict:
    return {**THERMAL_DEFAULTS, **spec.get("thermal", {})}


def _fmt(v) -> str:
    if isinstance(v, float):
        return f"{v:.10g}"
    return str(v)


def render(text: str, values: dict) -> str:
    def sub(mo):
        key = mo.group(1)
        if key not in values:
            raise KeyError(f"no value for placeholder {{{{{key}}}}}")
        return _fmt(values[key])
    return re.sub(r"\{\{(\w+)\}\}", sub, text)


def build_case(case: Path, spec: dict) -> None:
    """Copy the template, fill placeholders, write the STL and metadata."""
    tmpl = TEMPLATES / spec["template"]
    values = placeholders(spec)
    for src in tmpl.rglob("*"):
        if src.is_file() and src.relative_to(tmpl).parts[0] != "thermal":
            dst = case / src.relative_to(tmpl)
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(render(src.read_text(), values))
    (case / "case.foam").touch()  # marker file so ParaView can open the case
    if is_a1(spec):
        case_a1.build_geometry(case, spec)
        return
    module = SNAPPY_FAMILIES[spec.get("family", "F1")][0]
    p = family_params(spec)
    parse = getattr(module, "parse_features", lambda fs: [Feature.from_dict(f) for f in fs])
    feats = parse(spec["features"])
    z0, z1 = mesh_layout(spec)["_stl_z"]
    _, regions, meta = module.build(p, feats, z0, z1)
    tri = case / "constant" / "triSurface"
    tri.mkdir(parents=True, exist_ok=True)
    (tri / "channel.stl").write_text(f1_channel.to_multisolid_stl(regions))
    (case / "geometry.json").write_text(json.dumps(meta, indent=2))


# --------------------------------------------------------------------------
# Status handling
# --------------------------------------------------------------------------

def needs_run(case: Path) -> bool:
    """Not failed and some step missing (also for cases solved before a new step)."""
    st = load_status(case)
    if st["state"] == "failed":
        return False
    spec = json.loads((case / "spec.json").read_text())
    return st["state"] != "solved" or any(s not in st["done"] for s in steps_for(spec))


def load_status(case: Path) -> dict:
    f = case / "status.json"
    if f.exists():
        return json.loads(f.read_text())
    return {"state": "planned", "done": [], "error": None, "times": {}}


def save_status(case: Path, st: dict) -> None:
    tmp = case / "status.json.tmp"
    tmp.write_text(json.dumps(st, indent=2))
    tmp.replace(case / "status.json")


# --------------------------------------------------------------------------
# Running OpenFOAM
# --------------------------------------------------------------------------

def foam(case: Path, app: str, args: list[str], bashrc: str | None) -> None:
    cmd = " ".join([app, *args])
    if bashrc:
        cmd = f"source {bashrc} >/dev/null 2>&1 && {cmd}"
    with open(case / f"log.{app}", "w") as log:
        r = subprocess.run(["bash", "-c", cmd], cwd=case, stdout=log,
                           stderr=subprocess.STDOUT)
    if r.returncode != 0:
        raise RuntimeError(f"{app} exited with {r.returncode} (see log.{app})")


def fix_2d(case: Path, patches=("front", "back"), walls=()) -> None:
    """Make the extruded mesh a valid 2D mesh.

    Sets the side patches to empty in polyMesh/boundary and removes the
    refinement history of snappyHexMesh, which no longer matches the mesh.
    Patches in walls get type wall (gmshToFoam writes every patch as patch).
    """
    poly = case / "constant" / "polyMesh"
    for name in STALE_MESH_FILES:
        (poly / name).unlink(missing_ok=True)
    f = poly / "boundary"
    txt = f.read_text()
    for name in patches:
        pat = re.compile(rf"(\n\s*{name}\s*\n\s*\{{[^}}]*?type\s+)\w+;", re.S)
        txt, n = pat.subn(r"\g<1>empty;", txt)
        if n != 1:
            raise RuntimeError(f"patch {name} not found in boundary file")
        # inGroups of the original patch type would contradict "empty"
        pat_g = re.compile(rf"(\n\s*{name}\s*\n\s*\{{[^}}]*?)inGroups[^;]*;", re.S)
        txt = pat_g.sub(r"\g<1>inGroups 1(empty);", txt)
    for name in walls:
        pat = re.compile(rf"(\n\s*{name}\s*\n\s*\{{[^}}]*?type\s+)\w+;", re.S)
        txt, n = pat.subn(r"\g<1>wall;", txt)
        if n != 1:
            raise RuntimeError(f"patch {name} not found in boundary file")
    f.write_text(txt)


def scalar_transport(case: Path, bashrc: str | None) -> None:
    """Solve T in case/thermal on the final U and phi of simpleFoam."""
    th = case / "thermal"
    t = postprocess.latest_time(case)
    spec = json.loads((case / "spec.json").read_text())
    tmpl = TEMPLATES / spec["template"] / "thermal"
    values = placeholders(spec)
    for src in tmpl.rglob("*"):  # also for cases built before this step existed
        if src.is_file():
            dst = th / src.relative_to(tmpl)
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(render(src.read_text(), values))
    link = th / "constant" / "polyMesh"
    if not link.exists():
        link.symlink_to(Path("..") / ".." / "constant" / "polyMesh")
    for d in th.iterdir():  # results of an earlier attempt
        try:
            if float(d.name) > 0:
                shutil.rmtree(d)
        except ValueError:
            pass
    for name in ("U", "phi"):
        shutil.copy(t / name, th / "0" / name)
    foam(th, "scalarTransportFoam", [], bashrc)


def run_step(case: Path, step: str, spec: dict, bashrc: str | None,
             no_fo: bool = False) -> None:
    if step == "blockMesh":
        foam(case, "blockMesh", [], bashrc)
    elif step == "surfaceFeatureExtract":
        foam(case, "surfaceFeatureExtract", [], bashrc)
    elif step == "snappyHexMesh":
        foam(case, "snappyHexMesh", ["-overwrite"], bashrc)
    elif step == "extrudeMesh":
        foam(case, "extrudeMesh", [], bashrc)
    elif step == "gmsh":
        case_a1.mesh(case, spec)
    elif step == "gmshToFoam":
        foam(case, "gmshToFoam", [case_a1.MSH], bashrc)
    elif step == "fix2D":
        fix_2d(case, walls=("profile",) if is_a1(spec) else ())
    elif step == "checkMesh":
        foam(case, "checkMesh", [], bashrc)
    elif step == "simpleFoam":
        foam(case, "simpleFoam", ["-noFunctionObjects"] if no_fo else [], bashrc)
    elif step == "scalarTransport":
        scalar_transport(case, bashrc)
    elif step == "postprocess" and is_a1(spec):
        res = case_a1.collect(case, spec)
        (case / "result.json").write_text(json.dumps(res, indent=2))
    elif step == "postprocess":
        lay = mesh_layout(spec)
        p = family_params(spec)
        ts = thermal_settings(spec)
        thermal = {"H": p.H, "L_heat": p.L, "Pr": ts["Pr"], "res_T": ts["res_T"]}
        res = postprocess.collect(case, spec, d_bg=lay["_d"], slot_x=lay["_slot_x"],
                                  thermal=thermal, slot_z=lay["_slot_z"])
        if spec.get("family") == "F3":
            # target: total pressure loss with bulk velocities (the static
            # dp of an expansion is a pressure rise and can be close to zero)
            U = spec["flow"]["U"]
            ratio = p.H / p.y_top  # inlet / outlet height = outlet / inlet bulk velocity
            res["Q_name"] = "dp0"
            res["Q"] = res["dp"] + 0.5 * U * U * (1.0 - ratio ** 2)
            res["Q_rel_sigma"] = res["dp_sigma"] / abs(res["Q"])
        elif hasattr(p, "area_ratio"):  # real case with expansion (R2): same target as F3
            U = spec["flow"]["U"]
            res["Q_name"] = "dp0"
            res["Q"] = res["dp"] + 0.5 * U * U * (1.0 - p.area_ratio ** 2)
            res["Q_rel_sigma"] = res["dp_sigma"] / abs(res["Q"])
        (case / "result.json").write_text(json.dumps(res, indent=2))
    else:
        raise ValueError(step)


def run_case(case: Path, bashrc: str | None = None, build_only: bool = False,
             retry_failed: bool = False, no_fo: bool = False) -> dict:
    case = Path(case)
    spec = json.loads((case / "spec.json").read_text())
    st = load_status(case)
    if st["state"] == "failed" and not retry_failed:
        return st
    if st["state"] == "planned":
        build_case(case, spec)
        st["state"] = "built"
        save_status(case, st)
    if build_only:
        return st
    st["error"] = None
    for step in steps_for(spec):
        if step in st["done"]:
            continue
        t0 = time.time()
        try:
            run_step(case, step, spec, bashrc, no_fo)
        except Exception as exc:  # noqa: BLE001 - recorded, not swallowed
            st.update(state="failed", error=f"{step}: {exc}")
            save_status(case, st)
            return st
        st["done"].append(step)
        st["times"][step] = round(time.time() - t0, 2)
        # a step that ran (again) invalidates the ones after it
        later = steps_for(spec)[steps_for(spec).index(step) + 1:]
        st["done"] = [d for d in st["done"] if d not in later]
        st["state"] = "meshed" if step == "checkMesh" else st["state"]
        save_status(case, st)
        if step == "checkMesh" and not _mesh_ok(case) and _may_shift(spec):
            return _retry_shifted(case, spec, bashrc, no_fo)
    st["state"] = "solved"
    save_status(case, st)
    return st


# Retry for a failed checkMesh: snappy now and then leaves one or two skew
# wall faces at the foot of a feature (F3: about 20 % of the cases, F1/F2/F4
# about 2 %). The face depends chaotically on the exact feature position, so
# the feature is moved by a tiny fraction of a cell and meshed again. The
# shifted position is written to spec.json and geometry.json, so labels and
# descriptors belong to the geometry that was actually computed.
MESH_SHIFTS = (1.0, -1.0, 2.0)  # in units of H / 400 (1 % of a fine cell)


def _mesh_ok(case: Path) -> bool:
    log = case / "log.checkMesh"
    return log.exists() and "Mesh OK." in log.read_text(errors="replace")


def _may_shift(spec: dict) -> bool:
    return (spec.get("role") in ("with", "combo") and bool(spec["features"]) and not is_a1(spec)
            and spec.get("mesh_retry", {}).get("k", 0) < len(MESH_SHIFTS))


def planned_spec(spec: dict) -> dict:
    """The spec as planned, before any mesh retry shifted the features."""
    if "mesh_retry" not in spec:
        return spec
    s0 = spec["mesh_retry"]["s_orig"]
    out = {k: v for k, v in spec.items() if k != "mesh_retry"}
    out["features"] = [dict(f, s=s) for f, s in zip(spec["features"], s0)]
    return out


def _retry_shifted(case: Path, spec: dict, bashrc, no_fo) -> dict:
    retry = dict(spec.get("mesh_retry", {"k": 0}))
    if "s_orig" not in retry:
        retry["s_orig"] = [f["s"] for f in spec["features"]]
    retry["k"] += 1
    ds = MESH_SHIFTS[retry["k"] - 1] * family_params(spec).H / 400
    retry["ds"] = ds
    spec = dict(spec, mesh_retry=retry,
                features=[dict(f, s=s0 + ds) for f, s0 in zip(spec["features"], retry["s_orig"])])
    for item in case.iterdir():
        if item.name != "spec.json":
            shutil.rmtree(item) if item.is_dir() else item.unlink()
    (case / "spec.json").write_text(json.dumps(spec, indent=2))
    return run_case(case, bashrc, no_fo=no_fo)


def summary_line(case: Path) -> str:
    st = load_status(case)
    name = case.name
    if st["state"] != "solved":
        return f"{name:<40} {st['state']:<8} {st.get('error') or ''}"
    r = json.loads((case / "result.json").read_text())
    q_name, q = (r["Q_name"], r["Q"]) if "Q" in r else ("dp", r["dp"])
    rel = r.get("Q_rel_sigma", r.get("dp_rel_sigma"))
    return (f"{name:<40} solved   {q_name}={q:.6g} (rel. sigma {rel:.1e}) "
            f"cells={r['cells']} conv={r['converged']} it={r['iterations']} "
            f"t={r['runtime_clock_s']}s mesh_ok={r['checkmesh_ok']}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("case", type=Path)
    ap.add_argument("--foam-bashrc", default=os.environ.get("FOAM_BASHRC"),
                    help="OpenFOAM bashrc to source (default: $FOAM_BASHRC)")
    ap.add_argument("--build-only", action="store_true")
    ap.add_argument("--retry-failed", action="store_true")
    ap.add_argument("--no-function-objects", action="store_true",
                    help="debug only: run the solver without function objects "
                         "(dp then comes from the final field, no sigma)")
    ap.add_argument("--clean", action="store_true",
                    help="delete everything except spec.json first")
    a = ap.parse_args(argv)
    if a.clean:
        for item in a.case.iterdir():
            if item.name != "spec.json":
                shutil.rmtree(item) if item.is_dir() else item.unlink()
    run_case(a.case, a.foam_bashrc, a.build_only, a.retry_failed,
             a.no_function_objects)
    print(summary_line(a.case))


if __name__ == "__main__":
    main()
