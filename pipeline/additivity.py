"""Additivity of feature effects (prerequisite of H4).

Per base: dQ of each single feature, of the pair (f0, f1) and of the triple,
all against the same run without features. Measure: deviation
d = dQ_combo - sum(dQ_single). Criterion (handoff): median |d| < tau.

    python -m pipeline.additivity --raw data/raw --out data/raw/additivitaet.md
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from pipeline.build_dataset import _q, exclusion_reason, load_cases

TAU = 0.010
COMBOS = {"combo_f01": ("with_f0", "with_f1"), "combo_f012": ("with_f0", "with_f1", "with_f2")}


def table(raw: Path, prefix: str = "add_b") -> pd.DataFrame:
    cases = load_cases(raw)
    bases = sorted({c["spec"]["base_id"] for c in cases.values() if c["spec"]["base_id"].startswith(prefix)})
    rows = []
    for b in bases:
        get = lambda cid: cases.get(f"{b}_{cid}")  # noqa: E731
        ref = get("without")
        for combo, singles in COMBOS.items():
            parts = [get(s) for s in singles]
            bad = [exclusion_reason(c) for c in [ref, get(combo), *parts]]
            row = {"base_id": b, "combo": combo, "n_feat": len(singles),
                   "kinds": "+".join(f["kind"] for f in get(combo)["spec"]["features"]) if get(combo) else "",
                   "Re": ref["spec"]["flow"]["Re"] if ref else np.nan,
                   "excluded": next((x for x in bad if x), None)}
            if row["excluded"] is None:
                q0 = _q(ref["result"])
                dq = [_q(c["result"]) / q0 - 1 for c in parts]
                row.update(sum_single=sum(dq), dQ_combo=_q(get(combo)["result"]) / q0 - 1,
                           max_single=max(abs(x) for x in dq))
                row["dev"] = row["dQ_combo"] - row["sum_single"]
                # same decision? (relevant if |dQ| > tau)
                row["same_label"] = (abs(row["dQ_combo"]) > TAU) == (abs(row["sum_single"]) > TAU)
            rows.append(row)
    return pd.DataFrame(rows)


def report(df: pd.DataFrame) -> str:
    ok = df[df.excluded.isna()]
    med = ok.dev.abs().median()
    lines = ["# Additivität der Feature-Effekte", "",
             f"{len(ok)} von {len(df)} Kombinationen auswertbar "
             f"({df.base_id.nunique()} Basen, F1 mit Slot 6 H).", "",
             "| Basis | Kombination | Typen | Re | Σ ΔQ einzeln | ΔQ gemeinsam | Abweichung |",
             "| --- | --- | --- | --- | --- | --- | --- |"]
    for _, r in ok.iterrows():
        lines.append(f"| {r.base_id} | {r.combo} | {r.kinds} | {r.Re:.0f} | {r.sum_single:+.2%} | "
                     f"{r.dQ_combo:+.2%} | {r.dev:+.3%} |")
    lines += ["", f"- Median |Abweichung|: {med:.3%} (Kriterium < {TAU:.0%}): "
              f"{'erfüllt' if med < TAU else 'nicht erfüllt'}",
              f"- Maximum |Abweichung|: {ok.dev.abs().max():.3%}",
              f"- Relativ zur Summe (Median): {(ok.dev.abs() / ok.sum_single.abs().clip(lower=1e-4)).median():.1%}",
              f"- Gleiche Entscheidung bei τ = 1 % (Summe gegen gemeinsam): {ok.same_label.mean():.0%}"]
    if len(df) > len(ok):
        lines += ["", "Ausgeschlossen:"] + [f"- {r.base_id} {r.combo}: {r.excluded}"
                                            for _, r in df[df.excluded.notna()].iterrows()]
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--raw", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args(argv)
    df = table(a.raw)
    text = report(df)
    out = a.out or a.raw / "additivitaet.md"
    out.write_text(text)
    df.to_csv(out.with_suffix(".csv"), index=False)
    print(text)


if __name__ == "__main__":
    main()
