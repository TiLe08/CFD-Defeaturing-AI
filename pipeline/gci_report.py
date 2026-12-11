"""Grid convergence index (GCI) of every family from the cases already run.

    python -m pipeline.gci_report --raw data/raw --out gci.md

Each data set plan has one or two GCI bases (lowest and highest Re; F5 only
the lowest). They were run on three meshes: coarse (n_per_H = 7, cases
gci_*_n7), medium (the normal cases without and with_f0, n_per_H = 10) and
fine (n_per_H = 14, gci_*_n14). Reported after Celik et al. (2008):
GCI_fine of Q without feature and the uncertainty of dQ_rel of the GCI
feature. Nothing is computed again.

Added after the audit of 11.12.2026: up to then only the F1 study (AP2) had
a GCI in the report.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.ap2_report import gci  # noqa: E402
from pipeline.build_dataset import _q, exclusion_reason, load_cases  # noqa: E402

TAU = 0.01


def _medium_with(cs: dict, gci_with_id: str) -> str | None:
    """The normal "with" case that carries the same feature as the GCI case."""
    from cfd.run_case import planned_spec
    g = cs.get(gci_with_id)
    if g is None:
        return None
    gf = planned_spec(g["spec"])["features"][0]
    for cid, c in sorted(cs.items()):
        if c["spec"]["role"] == "with" and planned_spec(c["spec"])["features"][0] == gf:
            return cid
    return None


def gci_table(raw: Path) -> pd.DataFrame:
    cases = load_cases(raw)
    by_base: dict[str, dict] = {}
    for c in cases.values():
        by_base.setdefault(c["spec"]["base_id"], {})[c["spec"]["case_id"]] = c
    rows = []
    for base, cs in sorted(by_base.items()):
        if f"{base}_gci_without_n14" not in cs:
            continue
        fam = next(iter(cs.values()))["spec"].get("family", "F1")
        row = {"family": fam, "base_id": base,
               "Re": next(iter(cs.values()))["spec"]["flow"]["Re"]}
        need = {"wo_f": f"{base}_gci_without_n14", "wo_m": f"{base}_without",
                "wo_c": f"{base}_gci_without_n7", "w_f": f"{base}_gci_with_n14",
                "w_m": _medium_with(cs, f"{base}_gci_with_n14") or f"{base}_with_f0",
                "w_c": f"{base}_gci_with_n7"}
        got = {k: cs.get(v) for k, v in need.items()}
        bad = {k: exclusion_reason(c) for k, c in got.items() if exclusion_reason(c)}
        # a run that only missed the iterative test is still usable for the GCI,
        # its scatter is reported next to it
        stop = {k: r for k, r in bad.items() if r != "not converged"}
        if stop:
            row["note"] = "; ".join(f"{need[k]}: {r}" for k, r in stop.items())
            rows.append(row)
            continue
        if bad:
            row["note"] = "nicht konvergiert: " + ", ".join(need[k] for k in bad)
        q = {k: _q(c["result"]) for k, c in got.items()}
        n = {k: c["result"]["cells"] for k, c in got.items()}
        dim = 3 if fam == "F5" else 2
        phi_q = (q["wo_f"], q["wo_m"], q["wo_c"])
        phi_dq = tuple((q[f"w_{s}"] - q[f"wo_{s}"]) / q[f"wo_{s}"] for s in "fmc")
        n_c = (n["wo_f"], n["wo_m"], n["wo_c"])
        gq, gd = gci(phi_q, n_c, dim), gci(phi_dq, n_c, dim)
        sig = max(abs(c["result"].get("Q_rel_sigma", c["result"].get("dp_rel_sigma")) or 0.0)
                  for c in got.values())
        shifted = bool(got["w_m"]["spec"].get("mesh_retry", {}).get("k", 0))
        row.update(cells=f"{n_c[0]}/{n_c[1]}/{n_c[2]}", r21=gq["r21"], r32=gq["r32"],
                   Q_fine=phi_q[0], Q_med=phi_q[1], Q_coarse=phi_q[2],
                   p_Q=gq["p"], gci_Q=gq.get("gci_fine", float("nan")), osc_Q=gq["oscillatory"],
                   u_Q_rel=gq["u_abs"] / abs(phi_q[0]),
                   dq_fine=phi_dq[0], dq_med=phi_dq[1], dq_coarse=phi_dq[2],
                   p_dq=gd["p"], osc_dq=gd["oscillatory"], u_dq=gd["u_abs"],
                   kind=got["w_m"]["spec"]["features"][0]["kind"],
                   sigma_iter_max=sig, feature_shifted=shifted)
        rows.append(row)
    return pd.DataFrame(rows)


def report(df: pd.DataFrame) -> str:
    L = ["# GCI je Familie (Celik et al. 2008)", "",
         "Fein/mittel/grob = 14/10/7 Zellen je Kanalhöhe. Q ohne Feature und ΔQ_rel des "
         "GCI-Features (erstes Feature der Basis). Oszillierende Konvergenz: Unsicherheit = "
         "halbe Spannweite der drei Werte.", "",
         "| Familie | Basis | Re | Zellen f/m/g | GCI Q (fein) | ΔQ_rel f/m/g | U(ΔQ_rel) | U/τ | Hinweis |",
         "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for _, r in df.iterrows():
        if pd.isna(r.get("u_dq")):
            L.append(f"| {r.family} | {r.base_id} | {r.Re:.4g} | – | – | – | – | – | {r.get('note', '')} |")
            continue
        g = (f"{r.u_Q_rel:.2%} (osz.)" if r.osc_Q else f"{r.gci_Q:.2%}")
        note = [str(r.note)] if isinstance(r.get("note"), str) else []
        if r.osc_dq:
            note.append("ΔQ oszillierend")
        if r.feature_shifted:
            note.append("Feature im mittleren Netz um H/400 verschoben")
        L.append(f"| {r.family} | {r.base_id} | {r.Re:.4g} | {r.cells} | {g} | "
                 f"{r.dq_fine:+.3%} / {r.dq_med:+.3%} / {r.dq_coarse:+.3%} | ±{r.u_dq:.3%} | "
                 f"{r.u_dq / TAU:.2f} | {'; '.join(note)} |")
    ok = df.dropna(subset=["u_dq"]) if "u_dq" in df else df.iloc[0:0]
    if len(ok):
        L += ["", "## Je Familie (größter Wert)", "", "| Familie | GCI Q max | U(ΔQ_rel) max |",
              "| --- | --- | --- |"]
        for fam, g in ok.groupby("family"):
            gq = g.apply(lambda r: r.u_Q_rel if r.osc_Q else r.gci_Q, axis=1).max()
            L.append(f"| {fam} | {gq:.2%} | ±{g.u_dq.max():.3%} |")
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--raw", type=Path, default=ROOT / "data" / "raw")
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args(argv)
    df = gci_table(a.raw)
    if df.empty:
        print("Keine GCI-Fälle gefunden.")
        return
    text = report(df)
    out = a.out or a.raw / "gci.md"
    out.write_text(text)
    df.to_csv(out.with_suffix(".csv"), index=False)
    print(text)


if __name__ == "__main__":
    main()
