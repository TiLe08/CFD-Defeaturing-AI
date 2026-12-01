"""Transfer 2D -> 3D (protocol part 3): train on F1-F4, test on F5.

Same models, hyperparameter grid, inner LOFO and threshold rule as
models/evaluate.py. F5 is never used for training or for choosing
thresholds. M1_geo_noRe and M1_flow_norm are exploratory (deviation 1).

Usage:
    python -m models.transfer_f5 --data /path/to/datensaetze --out results/ap6_f5
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from models import evaluate as ev
from models import explore_h2 as h2

TEST_FILE = "dataset_f5"
CONFIRMATORY = ("B0", "B1", "M1_geo", "M1_flow")


def run(data: Path, out: Path, taus=ev.TAUS) -> pd.DataFrame:
    out.mkdir(parents=True, exist_ok=True)
    ev.MODEL_SETS = {k: h2.VARIANTS[k] for k in ("M1_geo", "M1_flow", "M1_geo_noRe", "M1_flow_norm")}
    df = h2.add_ratios(ev.load(data, ev.DEFAULT_FILES + (TEST_FILE,)))
    fam = df.family.to_numpy()
    train, test = fam != "F5", fam == "F5"
    rows = []
    for tau in taus:
        rng = np.random.default_rng(ev.SEED)
        y = ev.label(df, "dp", tau).to_numpy()
        r, info = ev.evaluate_split(df, y, train, test, fam[train], rng)
        lo, hi = ev.cluster_bootstrap(y[test], info["keep"]["M1_flow"], info["keep"]["B1"],
                                      df.base_id[test], rng)
        for row in r:
            row.update(tau=tau, ci_lo_M1flow_B1=lo, ci_hi_M1flow_B1=hi,
                       confirmatory=row["model"] in CONFIRMATORY)
            if row["model"].startswith("M1"):
                row["mae_dq"] = ev.regression_mae(df, train, test, ev.MODEL_SETS[row["model"]], "dQ_rel")
        rows += r
        if tau == 0.010:
            dec = df.loc[test, ["feature_id", "base_id", "kind", "dQ_rel"]].copy()
            for k, v in info["keep"].items():
                dec[f"keep_{k}"] = v
            dec.to_csv(out / "entscheidungen_f5_tau010.csv", index=False)
            pd.Series(info["importance"]).to_csv(out / "importance_f5_tau010.csv")
    res = pd.DataFrame(rows)
    res.to_csv(out / "metriken_f5.csv", index=False)
    (out / "transfer_f5.md").write_text(report(res, int(test.sum()), int(df.base_id[test].nunique())))
    return res


def report(res: pd.DataFrame, n: int, n_base: int) -> str:
    lines = ["# Übertragung 2D → 3D: Training F1–F4, Test F5", "",
             f"F5: {n} Features aus {n_base} Basen. Explorative Modelle kursiv.", "",
             "| τ | Modell | Spezifität | Recall | AP | MAE ΔQ_rel |", "| --- | --- | --- | --- | --- | --- |"]
    for _, r in res.iterrows():
        name = r.model if r.confirmatory else f"*{r.model}*"
        ap = f"{r.ap_test:.2f}" if pd.notna(r.get("ap_test")) else "–"
        mae = f"{100 * r.mae_dq:.2f} %" if pd.notna(r.get("mae_dq")) else "–"
        lines.append(f"| {r.tau:.1%} | {name} | {r.specificity:.0%} | {r.recall:.0%} | {ap} | {mae} |")
    m = res[(res.tau == 0.010)].set_index("model")
    ok = m.loc["M1_flow", "recall"] >= 0.90 and m.loc["M1_flow", "specificity"] > m.loc["B1", "specificity"]
    lines += ["", "## Kriterium Ü (τ = 1 %)", "",
              f"- M1_flow: Recall {m.loc['M1_flow', 'recall']:.0%} (Kriterium ≥ 90 %), "
              f"Spezifität {m.loc['M1_flow', 'specificity']:.0%} gegen B1 {m.loc['B1', 'specificity']:.0%}",
              f"- 95 %-Intervall Spezifität M1_flow − B1: "
              f"[{100 * m.loc['M1_flow', 'ci_lo_M1flow_B1']:+.0f}; {100 * m.loc['M1_flow', 'ci_hi_M1flow_B1']:+.0f}] pp",
              f"- Kriterium Ü erfüllt: {'ja' if ok else 'nein'}"]
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=Path("results") / "ap6_f5")
    a = ap.parse_args(argv)
    run(a.data, a.out)
    print((a.out / "transfer_f5.md").read_text())


if __name__ == "__main__":
    main()
