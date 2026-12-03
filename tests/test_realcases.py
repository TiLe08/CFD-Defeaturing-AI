import json

import pytest

from cfd import run_case as rc
from geometry.realcases import r1_bipolar, r2_endplate, r3_frame
from pipeline import realcases, sweep


@pytest.mark.parametrize("mod", [r1_bipolar, r2_endplate, r3_frame])
def test_real_part_is_closed_and_features_change_volume(mod):
    p = mod.Params()
    feats = mod.features(p)
    m0, reg0, _ = mod.build(p, [])
    m, reg, _ = mod.build(p, feats)
    assert m.is_watertight and m.body_count == 1
    dv = sum(f.volume() * (1 if f.category == "concave" else -1) for f in feats)
    assert abs((m.volume - m0.volume) - dv) < 0.02 * sum(f.volume() for f in feats)
    assert reg["inlet"].area == pytest.approx(reg0["inlet"].area)
    assert len({f.name for f in feats}) == len(feats)


@pytest.mark.parametrize("design", ["r1", "r2", "r3"])
def test_real_case_builds_with_one_box_per_feature(design, tmp_path):
    specs = sweep.DESIGNS[design]()
    orig = next(s for s in specs if s["role"] == "original")
    full = next(s for s in specs if s["role"] == "full_def")
    assert len(orig["mesh"]["boxes"]) == len(orig["features"]) and full["mesh"]["boxes"] == []
    (tmp_path / "spec.json").write_text(json.dumps(orig))
    rc.run_case(tmp_path, build_only=True)
    for f in tmp_path.rglob("*"):
        if f.is_file() and f.suffix != ".stl":
            assert "{{" not in f.read_text(), f
    snappy = (tmp_path / "system/snappyHexMeshDict").read_text()
    assert snappy.count("searchableBox") == len(orig["features"])
    # background faces never on walls (all walls on multiples of H/10)
    lay = rc.mesh_layout(orig)
    d = lay["THICKNESS"]
    for k in "XYZ":
        assert 0.05 < ((0.0 - lay[f"{k}0"]) / d) % 1 < 0.95


def test_stage_two_keeps_only_decided_features(tmp_path):
    specs = realcases.design_r1()
    names = [f["name"] for f in next(s for s in specs if s["role"] == "original")["features"]]
    keep = {n: i < 2 for i, n in enumerate(names)}
    (tmp_path / realcases.DECISIONS).write_text(json.dumps({"R1": {"M1_flow": keep,
                                                                    "B1": {n: True for n in names}}}))
    specs = realcases.design_r1(tmp_path)
    var = [s for s in specs if s["role"].startswith("def_")]
    assert [s["role"] for s in var] == ["def_M1_flow"]  # B1 keeps all: same as original
    assert [f["name"] for f in var[0]["features"]] == names[:2]
    assert len(var[0]["mesh"]["boxes"]) == 2


def _fake_run(raw, case_id, role, feats, q, cells, converged=True):
    d = raw / case_id
    d.mkdir(parents=True)
    (d / "spec.json").write_text(json.dumps({"case_id": case_id, "base_id": "r1", "role": role,
                                             "features": feats}))
    (d / "status.json").write_text(json.dumps({"state": "solved"}))
    (d / "result.json").write_text(json.dumps({"dp": q, "Q": q, "cells": cells, "checkmesh_ok": True,
                                               "converged": converged, "Q_rel_sigma": 1.5e-4}))


def test_h4_report_flags_not_converged_runs_instead_of_failing(tmp_path):
    from pipeline import h4_report
    feats = [{"name": "a", "kind": "boss"}, {"name": "b", "kind": "hole"}]
    _fake_run(tmp_path, "r1_original", "original", feats, 1.03, 1000)
    _fake_run(tmp_path, "r1_full_def", "full_def", [], 1.00, 900, converged=False)
    _fake_run(tmp_path, "r1_full_def_box", "full_def_box", [], 1.0005, 1000)
    _fake_run(tmp_path, "r1_single_f0", "single", feats[:1], 1.025, 950)
    _fake_run(tmp_path, "r1_single_f1", "single", feats[1:], 1.001, 950)
    _fake_run(tmp_path, "r1_def_M1_flow", "def_M1_flow", feats[:1], 1.028, 950)
    (tmp_path / "decisions.json").write_text(json.dumps(
        {"R1": {"M1_flow": {"a": True, "b": False}, "B1": {"a": True, "b": True}}}))
    text = h4_report.report(tmp_path, ["r1"])
    assert "nicht konvergiert: full_def (σ_iter 1.5e-04)" in text
    assert "| R1 | voll defeatured* | 0 | 900 |" in text
    assert "| R1 | M1_flow | 1 | 950 | 50% |" in text  # Q of M1 run and original converged
