"""H4 on the real cases (protocol part 4).

    python -m pipeline.h4_report --raw data/raw_real --cases r1 r2 r3
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from pipeline.build_dataset import _q, exclusion_reason, load_cases
from pipeline.realcases import variant_id

TAU = 0.010
RULES = ("M1_flow", "B1")


def _missing(c) -> str | None:
    """Only a missing or unsolved run stops the evaluation. A run that ran to
    max_iter without meeting the convergence test is still evaluated and
    flagged (deviation 3), with its iterative uncertainty of Q."""
    reason = exclusion_reason(c)
    return None if reason == "not converged" else reason


def _flag(*cs) -> str:
    """Note for runs that did not meet the convergence test."""
    out = []
    for c in cs:
        r = c["result"]
        if not r["converged"]:
            sig = r.get("Q_rel_sigma", r.get("dp_rel_sigma"))
            sig = "?" if sig is None or sig != sig else f"{sig:.1e}"
            out.append(f"{c['spec']['role']} (σ_iter {sig})")
    return ", ".join(out)


def evaluate(raw: Path, case: str) -> tuple[list[dict], pd.DataFrame]:
    cases = load_cases(raw)
    get = lambda r: cases.get(f"{case}_{r}")  # noqa: E731
    orig, full, ctrl = get("original"), get("full_def"), get("full_def_box")
    for c in (orig, full, ctrl):
        if _missing(c):
            raise ValueError(f"{case}: {_missing(c)}")
    q0, n0 = _q(orig["result"]), orig["result"]["cells"]
    q_full, n_full = _q(full["result"]), full["result"]["cells"]
    U = abs(_q(ctrl["result"]) / q_full - 1)
    rows = [{"case": case, "variant": "voll defeatured", "kept": 0,
             "cells": n_full, "cell_red": 1.0, "dQ": q_full / q0 - 1, "U": U,
             "flag": _flag(orig, full, ctrl)}]
    dec = json.loads((raw / "decisions.json").read_text()).get(case.upper(), {})
    feats = orig["spec"]["features"]
    for rule in RULES:
        keep = dec.get(rule)
        if keep is None:
            continue
        kept = sum(keep.get(f["name"], True) for f in feats)
        names = [f["name"] for f in feats if keep.get(f["name"], True)]
        c = orig if kept == len(feats) else cases.get(variant_id(case.upper(), rule, names, raw))
        if _missing(c):
            rows.append({"case": case, "variant": rule, "kept": kept, "excluded": _missing(c)})
            continue
        n = c["result"]["cells"]
        rows.append({"case": case, "variant": rule, "kept": kept, "cells": n,
                     "cell_red": (n0 - n) / (n0 - n_full) if n0 != n_full else float("nan"),
                     "dQ": _q(c["result"]) / q0 - 1, "U": U, "flag": _flag(orig, c)})
    for r in rows:
        if "dQ" in r:
            err = abs(r["dQ"]) if abs(r["dQ"]) > r["U"] else 0.0
            r["h4"] = bool(r["cell_red"] >= 0.8 and err < TAU)
    # single features: true effect against the fully defeatured run
    single = []
    for i, f in enumerate(feats):
        c = get(f"single_f{i}")
        row = {"case": case, "feature": f["name"], "kind": f["kind"]}
        if c and not _missing(c):
            row["dQ_single"] = _q(c["result"]) / q_full - 1
            row["relevant"] = abs(row["dQ_single"]) > TAU
            row["flag"] = _flag(c, full)
        for rule in RULES:
            if rule in dec:
                row[f"keep_{rule}"] = dec[rule].get(f["name"], True)
        single.append(row)
    sd = pd.DataFrame(single)
    sd.attrs.update(n0=n0, q0=q0)
    return rows, sd


def report(raw: Path, case_ids: list[str]) -> str:
    lines = ["# H4: Realfälle", "",
             "Zellreduktion relativ zum vollen Defeaturing; ΔQ gegen das Original. "
             "Abweichungen unter U zählen nicht.", "",
             "Mit * markierte Zeilen enthalten Rechnungen, die den Konvergenztest nicht "
             "bestanden haben (Abweichung 3); σ_iter ist die relative Schwankung von Q "
             "über die letzten Iterationen.", "",
             "| Fall | Variante | behalten | Zellen | Zellreduktion | ΔQ | U | H4 |",
             "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    notes = []
    singles = []
    for c in case_ids:
        rows, sd = evaluate(raw, c)
        lines.append(f"| {c.upper()} | Original | {len(sd)} | {sd.attrs['n0']} | – | – | – | – |")
        for r in rows:
            if "excluded" in r:
                lines.append(f"| {c.upper()} | {r['variant']} | {r['kept']} | – | – | – | – | {r['excluded']} |")
                continue
            h4 = "–" if r["variant"] == "voll defeatured" else ("ja" if r["h4"] else "nein")
            star = "*" if r.get("flag") else ""
            if star:
                notes.append(f"- {c.upper()} {r['variant']}: nicht konvergiert: {r['flag']}")
            lines.append(f"| {c.upper()} | {r['variant']}{star} | {r['kept']} | {r['cells']} | "
                         f"{r['cell_red']:.0%} | {r['dQ']:+.2%} | {r['U']:.2%} | {h4}{star} |")
        singles.append(sd)
    if notes:
        lines += [""] + notes
    sd = pd.concat(singles)
    lines += ["", "## Einzelne Features (wahrer Effekt allein, gegen voll defeatured)", "",
              "| Fall | Feature | Typ | ΔQ allein | relevant | M1_flow behält | B1 behält |",
              "| --- | --- | --- | --- | --- | --- | --- |"]
    yn = lambda v: "–" if pd.isna(v) else ("ja" if v else "nein")  # noqa: E731
    for _, r in sd.iterrows():
        dq = f"{r.dQ_single:+.2%}" if pd.notna(r.get("dQ_single")) else "–"
        if isinstance(r.get("flag"), str) and r.get("flag"):
            dq += "*"
        lines.append(f"| {r.case.upper()} | {r.feature} | {r.kind} | {dq} | {yn(r.get('relevant'))} | "
                     f"{yn(r.get('keep_M1_flow'))} | {yn(r.get('keep_B1'))} |")
    if "relevant" in sd:
        ok = sd.dropna(subset=["relevant"])
        for rule in RULES:
            k = f"keep_{rule}"
            if k in ok:
                rel = ok.relevant.astype(bool)
                kp = ok[k].astype(bool)
                lines.append(f"\n- {rule}: Recall {(kp & rel).sum()}/{rel.sum()}, "
                             f"richtig entfernt {(~kp & ~rel).sum()}/{(~rel).sum()}")
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--raw", type=Path, required=True)
    ap.add_argument("--cases", nargs="+", default=["r1"])
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args(argv)
    text = report(a.raw, a.cases)
    (a.out or a.raw / "h4.md").write_text(text)
    print(text)


if __name__ == "__main__":
    main()
