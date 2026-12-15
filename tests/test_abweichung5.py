"""Abweichung 5: GCI repair planning and the explorative recall sweep."""
import json

import pandas as pd

from cfd import run_case as rc
from models import evaluate as ev
from models.explore_recall import report
from pipeline import gci_repair, sweep


def _gci_specs(base="f2x_b001"):
    return {s["case_id"]: s for s in sweep.DESIGNS["f2_alle"]()
            if s["base_id"] == base and s["role"].startswith("gci")}


def _write(raw, specs, bad):
    for cid, s in specs.items():
        d = raw / cid
        d.mkdir(parents=True)
        (d / "spec.json").write_text(json.dumps(s))
        (d / "status.json").write_text(json.dumps({"state": "solved", "done": [], "error": None, "times": {}}))
        (d / "result.json").write_text(json.dumps({"checkmesh_ok": cid not in bad}))


def test_plan_finds_failed_levels_only(tmp_path):
    specs = _gci_specs()
    _write(tmp_path / "raw", specs, {"f2x_b001_gci_with_n14"})
    jobs = gci_repair.plan(tmp_path / "raw", tmp_path / "neu")
    assert [(j["base"], j["level"]) for j in jobs] == [("f2x_b001", "n14")]
    assert [s["role"] for s in jobs[0]["specs"]] == ["gci_without", "gci_with"]


def test_variant_keeps_planned_feature(tmp_path):
    s = _gci_specs()["f2x_b001_gci_with_n14"]
    v = gci_repair.variant_spec(s, 0.37, 1)
    assert v["mesh"]["bg_offset"] == 0.37
    assert v["features"][0]["s"] != s["features"][0]["s"]
    assert rc.planned_spec(v)["features"] == s["features"]
    assert rc.mesh_layout(v)["X0"] == rc.mesh_layout(s)["X0"]
    w = gci_repair.variant_spec(s, 0.38, 0)
    assert rc.mesh_layout(w)["X0"] != rc.mesh_layout(s)["X0"]
    assert w["features"] == s["features"]


def test_default_offset_unchanged():
    s = _gci_specs()["f2x_b001_gci_with_n14"]
    d = s["mesh"]["n_per_H"]
    assert abs(rc.mesh_layout(s)["X0"] + 2.37 * rc.family_params(s).H / d) < 1e-12


def test_threshold_reads_target_at_call_time():
    score, y = list(range(100)), [1] * 100
    old = ev.RECALL_TARGET
    try:
        ev.RECALL_TARGET = 0.90
        assert ev.threshold_for_recall(score, y) == 10
        ev.RECALL_TARGET = 0.95
        assert ev.threshold_for_recall(score, y) == 5
    finally:
        ev.RECALL_TARGET = old


def test_report_formats():
    rows = []
    for m in ("B0", "B1", "M1_geo", "M1_flow"):
        rows.append({"tau": 0.01, "target": 0.95, "model": m, "spec": 0.5, "recall": 0.95,
                     "recall_min": 0.9, "wrongly_removed": 1, "n_removed": 10})
    rows[-1].update(h1_diff_pp=12.34, h1_folds_better=4.0, h1_recall_ok=True, ci_lo_min=3.0)
    md = report(pd.DataFrame(rows))
    assert "| 0,95 |" in md and "+12,3 pp | 4/4 | ja" in md
