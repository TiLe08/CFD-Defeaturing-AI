"""Explorative (Abweichung 5): comparison of the decision rules at equal safety.

The frozen protocol sets the decision threshold on the training families so
that recall there is at least 0.95. H1 then failed on its recall sub-criterion
(M1_flow 93 % vs B1 96 % on the test families, after Abweichung 4). This script
varies only that recall target (0.95 ... 0.99) for ALL models alike and reports
the LOFO means. It does not change the confirmatory result; it shows whether
the specificity gain of M1_flow over B1 survives when both are made safer.

    python -m models.explore_recall --data <folder with dataset_*.parquet> --out results/ap6_recall
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from models import evaluate as ev  # noqa: E402

TARGETS = (0.95, 0.96, 0.97, 0.98, 0.99)
MODELS = ("B0", "B1", "M1_geo", "M1_flow")


def sweep(df: pd.DataFrame, tau: float, targets=TARGETS) -> pd.DataFrame:
    rows = []
    old = ev.RECALL_TARGET
    try:
        for t in targets:
            ev.RECALL_TARGET = t
            lofo, extra = ev.run_lofo(df, "dp", tau)
            for m in MODELS:
                d = lofo[lofo.model == m]
                rows.append({"tau": tau, "target": t, "model": m,
                             "spec": d.specificity.mean(), "recall": d.recall.mean(),
                             "recall_min": d.recall.min(),
                             "wrongly_removed": int(d.wrongly_removed.sum()),
                             "n_removed": int(d.n_removed.sum())})
            f, b = lofo[lofo.model == "M1_flow"], lofo[lofo.model == "B1"]
            diff = f.specificity.to_numpy() - b.specificity.to_numpy()
            rows[-1].update(h1_diff_pp=100 * diff.mean(), h1_folds_better=int((diff > 0).sum()),
                            h1_recall_ok=bool(f.recall.mean() >= b.recall.mean()),
                            ci_lo_min=100 * extra.spec_diff_M1flow_B1_ci_lo.min())
    finally:
        ev.RECALL_TARGET = old
    return pd.DataFrame(rows)


def _p(v):
    return f"{100 * v:.1f} %".replace(".", ",")


def report(res: pd.DataFrame) -> str:
    out = ["# Explorativ (Abweichung 5): Vergleich bei gleicher Sicherheit", "",
           "Nur die Recall-Vorgabe auf den Trainingsfamilien wird variiert, für alle Modelle gleich. "
           "LOFO-Mittel über F1–F4. Bestätigend gilt weiter nur 0,95 (Protokoll).", ""]
    for tau, g in res.groupby("tau"):
        out += [f"## τ = {tau * 100:g} %".replace(".", ","), "",
                "| Vorgabe | " + " | ".join(f"{m} Spez. (Recall)" for m in MODELS)
                + " | M1_flow − B1 | Folds besser | Recall ≥ B1 | min. KI-Untergrenze |",
                "| --- " * (len(MODELS) + 5) + "|"]
        for t, h in g.groupby("target"):
            t_s = f"{t:.2f}".replace(".", ",")
            h = h.set_index("model")
            cells = [f"{_p(h.loc[m, 'spec'])} ({_p(h.loc[m, 'recall'])})" for m in MODELS]
            fl = h.loc["M1_flow"]
            out.append(f"| {t_s} | " + " | ".join(cells)
                       + f" | {fl.h1_diff_pp:+.1f} pp | {int(fl.h1_folds_better)}/4 | ".replace(".", ",")
                       + ("ja" if fl.h1_recall_ok else "nein") + f" | {fl.ci_lo_min:+.0f} pp |")
        out.append("")
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=ROOT / "results" / "ap6_recall")
    ap.add_argument("--taus", type=float, nargs="+", default=list(ev.TAUS))
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    df = ev.load(a.data)
    res = pd.concat([sweep(df, t) for t in a.taus], ignore_index=True)
    res.to_csv(a.out / "recall_vorgabe.csv", index=False)
    md = report(res)
    (a.out / "recall_vorgabe.md").write_text(md)
    print(md)


if __name__ == "__main__":
    main()
