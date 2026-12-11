"""Corrections after the audit of 11.12.2026 (deviation 4)."""
import json

import numpy as np
import pandas as pd
import pytest

from models import evaluate as ev
from models import llm
from pipeline import gci_report, realcases, rerun_unsteady


# --------------------------------------------------------------------------
# LLM cache
# --------------------------------------------------------------------------

def _df(n=9):
    rng = np.random.default_rng(2)
    rows = []
    for fam in ("F1", "F2", "F3"):
        for i in range(n):
            r = {c: rng.random() for c in ev.FLOW}
            base = f"{fam.lower()}_b{i // 3:03d}"
            r.update(is_convex=i % 2, n_elem=1, has_sep=0, family=fam,
                     feature_id=f"{base}_with_f{i % 3}", base_id=base,
                     dQ_rel=0.05 if i % 2 else 0.001)
            rows.append(r)
    return pd.DataFrame(rows)


def _ask_counter():
    calls = []

    def ask(prompt):
        calls.append(prompt)
        return json.dumps({"decision": "keep", "dq_estimate": 0.0, "reason": "x"})
    return ask, calls


def test_timeouts_are_asked_again(tmp_path):
    df = _df()
    calls = []

    def flaky(prompt):
        calls.append(prompt)
        if len(calls) == 3:
            raise TimeoutError("timed out")
        return json.dumps({"decision": "remove", "dq_estimate": 0.0})

    f = tmp_path / "c.jsonl"
    ans = llm.run_queries(df, flaky, "m", llm.Cache(f), log=lambda *a: None)
    assert (~ans.valid).sum() == 1
    ask, calls2 = _ask_counter()
    ans2 = llm.run_queries(df, ask, "m", llm.Cache(f), log=lambda *a: None)
    assert len(calls2) == 1 and ans2.valid.all()


def test_changed_example_labels_are_asked_again(tmp_path):
    df = _df()
    f = tmp_path / "c.jsonl"
    ask, calls = _ask_counter()
    llm.run_queries(df, ask, "m", llm.Cache(f), log=lambda *a: None)
    n_all = len(calls)
    df2 = df.copy()
    df2.loc[df2.base_id == "f3_b001", "dQ_rel"] += 0.003
    ask2, calls2 = _ask_counter()
    llm.run_queries(df2, ask2, "m", llm.Cache(f), log=lambda *a: None)
    assert 0 < len(calls2) < n_all
    # only L1 prompts whose examples contain the changed base
    assert all("Solved examples" in p for p in calls2)


def test_old_records_without_examples_use_stale_bases(tmp_path):
    df = _df()
    f = tmp_path / "c.jsonl"
    ask, _ = _ask_counter()
    llm.run_queries(df, ask, "m", llm.Cache(f), log=lambda *a: None)
    # strip the stored examples, as in the records of the first laptop run
    recs = [json.loads(x) for x in f.read_text().splitlines()]
    f.write_text("\n".join(json.dumps({"key": r["key"], "answer": r["answer"]}) for r in recs) + "\n")
    ask2, calls2 = _ask_counter()
    llm.run_queries(df, ask2, "m", llm.Cache(f), log=lambda *a: None)
    assert calls2 == []  # nothing stale named: all answers reused
    llm.run_queries(df, ask2, "m", llm.Cache(f), log=lambda *a: None, stale_bases=["f3_b001"])
    assert len(calls2) > 0 and all("Solved examples" in p for p in calls2)


# --------------------------------------------------------------------------
# Rerun of unsteady bases
# --------------------------------------------------------------------------

def _case(raw, cid, base, role, feats=(), Q=None, cells=1000, conv=True, n_per_H=10, extra=None):
    d = raw / cid
    d.mkdir(parents=True)
    spec = {"case_id": cid, "base_id": base, "role": role, "family": "F3",
            "features": list(feats), "flow": {"Re": 1e4, "U": 1.0, "nu": 1e-6},
            "solver": {"max_iter": 4000, "res_p": 1e-5, "res_u": 1e-6, "n_avg": 200,
                       "q_rel_tol": 1e-4},
            "mesh": {"n_per_H": n_per_H}, **(extra or {})}
    (d / "spec.json").write_text(json.dumps(spec))
    if Q is not None:
        (d / "status.json").write_text(json.dumps({"state": "solved", "done": []}))
        (d / "result.json").write_text(json.dumps({"Q": Q, "dp": Q, "cells": cells,
                                                   "checkmesh_ok": True, "converged": conv,
                                                   "Q_rel_sigma": 1e-5}))
    return d


def test_rerun_plans_only_the_named_bases_and_keeps_the_mesh(tmp_path):
    raw = tmp_path / "raw"
    feat = {"kind": "rib", "s": 0.1, "w": 0.01, "h": 0.002}
    _case(raw, "f3_b013_without", "f3_b013", "without", Q=1.0)
    _case(raw, "f3_b013_with_f0", "f3_b013", "with", [feat], Q=1.02,
          extra={"mesh_retry": {"k": 1, "s_orig": [0.0999], "ds": 1e-4}})
    _case(raw, "f3_b013_base_coarse", "f3_b013", "base_coarse", Q=1.0)
    _case(raw, "f3_b002_without", "f3_b002", "without", Q=1.0)
    ids = rerun_unsteady.plan(raw, tmp_path / "neu", bases=["f3_b013"])
    assert sorted(ids) == ["f3_b013_with_f0", "f3_b013_without"]
    s = json.loads((tmp_path / "neu" / "f3_b013_with_f0" / "spec.json").read_text())
    assert s["solver"]["max_iter"] == 8000 and s["solver"]["n_avg"] == 2000
    assert s["solver"]["res_p"] < 1e-10 and s["mesh_retry"]["k"] == 1
    assert s["features"] == [feat]
    # planning again is harmless
    assert sorted(rerun_unsteady.plan(raw, tmp_path / "neu", bases=["f3_b013"])) == sorted(ids)


def test_merge_prefers_solved_reruns(tmp_path):
    raw, neu = tmp_path / "raw", tmp_path / "neu"
    _case(raw, "f3_b013_without", "f3_b013", "without", Q=1.0)
    _case(raw, "f3_b013_with_f0", "f3_b013", "with", Q=1.02)
    _case(raw, "f1_b000_without", "f1_b000", "without", Q=1.0)
    _case(neu, "f3_b013_without", "f3_b013", "without", Q=1.001)
    _case(neu, "f3_b013_with_f0", "f3_b013", "with")  # not solved yet
    n = rerun_unsteady.merge(raw, neu, tmp_path / "m", "f3_")
    assert n == {"neu": 1, "alt": 1}
    m = tmp_path / "m"
    assert json.loads((m / "f3_b013_without" / "result.json").read_text())["Q"] == 1.001
    assert json.loads((m / "f3_b013_with_f0" / "result.json").read_text())["Q"] == 1.02
    assert not (m / "f1_b000_without").exists()


# --------------------------------------------------------------------------
# GCI of every family
# --------------------------------------------------------------------------

def test_gci_report_from_existing_cases(tmp_path):
    raw = tmp_path / "raw"
    f = {"kind": "groove", "s": 0.1, "w": 0.01, "h": 0.004}
    b = "f3_b000"
    # Q converges monotonically with refinement, dQ too
    for cid, role, feats, Q, n, nph in [
            (f"{b}_gci_without_n7", "gci_without", [], 1.030, 4900, 7),
            (f"{b}_without", "without", [], 1.010, 10000, 10),
            (f"{b}_gci_without_n14", "gci_without", [], 1.003, 19600, 14),
            (f"{b}_gci_with_n7", "gci_with", [f], 1.030 * 1.020, 4900, 7),
            (f"{b}_with_f0", "with", [f], 1.010 * 1.015, 10000, 10),
            (f"{b}_gci_with_n14", "gci_with", [f], 1.003 * 1.013, 19600, 14)]:
        _case(raw, cid, b, role, feats, Q=Q, cells=n, n_per_H=nph)
    df = gci_report.gci_table(raw)
    assert len(df) == 1
    r = df.iloc[0]
    assert r.cells == "19600/10000/4900"
    assert r.dq_fine == pytest.approx(0.013) and r.dq_coarse == pytest.approx(0.020)
    assert not r.osc_Q and 0 < r.gci_Q < 0.05
    assert 0 < r.u_dq < 0.01
    text = gci_report.report(df)
    assert "| F3 | f3_b000 |" in text and "## Je Familie" in text


# --------------------------------------------------------------------------
# Real cases: a changed decision gets its own run
# --------------------------------------------------------------------------

def test_changed_decision_gets_new_variant_id(tmp_path):
    specs = realcases.design_r1()
    orig = next(s for s in specs if s["role"] == "original")
    names = [f["name"] for f in orig["features"]]
    (tmp_path / "r1_original").mkdir()
    (tmp_path / "r1_original" / "spec.json").write_text(json.dumps(orig))
    assert realcases.variant_id("R1", "M1_flow", names[:2], tmp_path) == "r1_def_M1_flow"
    old = dict(orig, case_id="r1_def_M1_flow", role="def_M1_flow",
               features=[f for f in orig["features"] if f["name"] in names[:2]])
    (tmp_path / "r1_def_M1_flow").mkdir()
    (tmp_path / "r1_def_M1_flow" / "spec.json").write_text(json.dumps(old))
    assert realcases.variant_id("R1", "M1_flow", names[:2], tmp_path) == "r1_def_M1_flow"
    vid = realcases.variant_id("R1", "M1_flow", names[:3], tmp_path)
    assert vid == "r1_def_M1_flow_" + "111" + "0" * (len(names) - 3)
    # the design plans that new id next to the old run
    keep = {n: n in names[:3] for n in names}
    (tmp_path / realcases.DECISIONS).write_text(json.dumps({"R1": {"M1_flow": keep}}))
    ids = [s["case_id"] for s in realcases.design_r1(tmp_path)]
    assert vid in ids and "r1_def_M1_flow" not in ids
