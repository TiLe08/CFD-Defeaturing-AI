"""Abweichung 6 (explorativ): L0/L1 with a strong cloud LLM (Gemini) on a sample.

Question: was H3 refuted because of the approach or only because qwen2.5:7b
is a small model? The same prompts as in `models/llm.py` (Teil 2) are sent to
Gemini for a stratified sample of features, and on exactly that sample
B1, M1_flow, qwen L0/L1 and Gemini L0/L1 are compared. H3 stays refuted; this
run is explorative and decided after the qwen result.

- Sample: per family `--per-family` features (default 30), stratified by the
  label (dp, tau = 1 %), fixed seed. 4 queries per feature (L0 + 3 x L1).
- Prompts identical to a full run (same k = 5 examples, same order).
- Gemini's default temperature is kept (Google advises against lowering it
  for thinking models); the three L1 repetitions show how stable it is.
- The API key is read from the environment variable GEMINI_API_KEY and is
  never written to any file of this repository or to the logs.
- Token use and cost are logged; the run stops asking when `--max-usd` is
  reached (a new start with a higher limit continues from the cache).

Usage:
    GEMINI_API_KEY=... python -m models.llm_gemini --data <Ordner> \
        --out results/ap6_llm_gemini --qwen-cache results/ap6_llm/antworten_qwen2.5_7b.jsonl
"""
from __future__ import annotations

import argparse
import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

from models import evaluate as ev
from models import llm

DEFAULT_MODEL = "gemini-4-neon"
API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
# USD per 1M tokens (input, output incl. thinking), Google price list as of 17.12.2026
PRICES = {
    "gemini-4-carbon": (4.00, 20.00),
    "gemini-4-argon": (4.00, 20.00),
    "gemini-4-neon": (3.00, 15.00),
    "gemini-4-hydrogen": (1.50, 7.50),
    "gemini-3.8-flash": (0.75, 3.75),
    "gemini-3.1-pro-preview": (2.00, 12.00),
}
PER_FAMILY = 30
TAU = llm.TAU


class BudgetReached(RuntimeError):
    pass


class GeminiError(RuntimeError):
    pass


# --------------------------------------------------------------------------
# Sample
# --------------------------------------------------------------------------

def sample_features(df: pd.DataFrame, per_family: int = PER_FAMILY, tau: float = TAU,
                    seed: int = ev.SEED) -> list[str]:
    """Stratified sample: per family `per_family` features, label shares as in the family."""
    rng = np.random.default_rng(seed)
    y = ev.label(df, "dp", tau)
    out = []
    for f in sorted(df.family.unique()):
        fam = df[df.family == f]
        n = min(per_family, len(fam))
        n_rel = int(round(n * y[fam.index].mean()))
        for lab, k in ((1, n_rel), (0, n - n_rel)):
            ids = sorted(fam.feature_id[y[fam.index] == lab])
            k = min(k, len(ids))
            out += list(rng.choice(ids, k, replace=False)) if k else []
    return sorted(str(i) for i in out)


# --------------------------------------------------------------------------
# Gemini
# --------------------------------------------------------------------------

class Usage:
    """Token log (JSONL) and running cost."""

    def __init__(self, path: Path, model: str, price=None):
        self.path, self.model = path, model
        self.price = price or PRICES.get(model, PRICES[DEFAULT_MODEL])  # unknown model: neon prices
        self.tokens_in = self.tokens_out = self.tokens_thoughts = self.calls = 0
        if path.exists():
            for line in path.read_text().splitlines():
                if line.strip():
                    self._add(json.loads(line))

    def _add(self, r):
        self.calls += 1
        self.tokens_in += r.get("in", 0)
        self.tokens_out += r.get("out", 0)
        self.tokens_thoughts += r.get("thoughts", 0)

    @property
    def usd(self) -> float:
        return (self.tokens_in * self.price[0] + self.tokens_out * self.price[1]) / 1e6

    def put(self, meta: dict):
        r = {"in": int(meta.get("promptTokenCount", 0)),
             "out": int(meta.get("candidatesTokenCount", 0)) + int(meta.get("thoughtsTokenCount", 0)),
             "thoughts": int(meta.get("thoughtsTokenCount", 0))}
        self._add(r)
        with open(self.path, "a") as f:
            f.write(json.dumps(r) + "\n")


def _http_post(url: str, body: dict, key: str, timeout: float) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json",
                                          "x-goog-api-key": key})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def _error_text(exc: urllib.error.HTTPError) -> str:
    try:
        msg = json.loads(exc.read()).get("error", {}).get("message", "")
    except Exception:  # noqa: BLE001
        msg = ""
    return f"HTTP {exc.code}: {msg[:300]}"


class Gemini:
    """ask(prompt) -> answer text, with retries on rate limits and a cost limit."""

    def __init__(self, model: str, key: str, usage: Usage, max_usd: float,
                 thinking: str = "low", post=None, sleep=time.sleep, timeout: float = 120):
        self.model, self.key, self.usage, self.max_usd = model, key, usage, max_usd
        self.thinking = thinking
        self.post, self.sleep, self.timeout = post or _http_post, sleep, timeout

    def body(self, prompt: str) -> dict:
        cfg = {"responseMimeType": "application/json", "maxOutputTokens": 4096}
        if self.thinking:
            cfg["thinkingConfig"] = {"thinkingLevel": self.thinking}
        return {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": cfg}

    def __call__(self, prompt: str) -> str:
        if self.usage.usd >= self.max_usd:
            raise BudgetReached(f"Kostengrenze {self.max_usd:.2f} USD erreicht")
        url = API.format(model=self.model)
        for attempt in range(6):
            try:
                r = self.post(url, self.body(prompt), self.key, self.timeout)
            except urllib.error.HTTPError as exc:
                text = _error_text(exc)
                if exc.code == 400 and self.thinking and "think" in text.lower():
                    self.thinking = None  # model without thinking levels: ask again without
                    continue
                if exc.code in (429, 500, 503, 504) and attempt < 5:
                    m = re.search(r"retry in ([\d.]+)s", text)
                    self.sleep(float(m.group(1)) + 1 if m else min(60, 5 * 2 ** attempt))
                    continue
                raise GeminiError(text) from None
            except (urllib.error.URLError, TimeoutError) as exc:
                if attempt < 5:
                    self.sleep(min(60, 5 * 2 ** attempt))
                    continue
                raise GeminiError(f"Netzwerk: {exc}") from None
            self.usage.put(r.get("usageMetadata", {}))
            parts = (r.get("candidates") or [{}])[0].get("content", {}).get("parts", [])
            return "".join(p.get("text", "") for p in parts if not p.get("thought"))
        raise GeminiError("keine Antwort nach 6 Versuchen")


# --------------------------------------------------------------------------
# Evaluation on the sample
# --------------------------------------------------------------------------

class ReadOnlyCache(llm.Cache):
    """qwen answers of the full run; missing records are not written."""

    def put(self, rec):
        self.data[rec["key"]] = rec


def reference_decisions(df: pd.DataFrame, tau: float = TAU) -> pd.DataFrame:
    """B1 and M1_flow LOFO decisions per feature, exactly as in Teil 1."""
    y = ev.label(df, "dp", tau).to_numpy()
    fam = df.family.to_numpy()
    out = []
    for f in sorted(np.unique(fam)):
        train, test = fam != f, fam == f
        _, info = ev.evaluate_split(df, y, train, test, fam[train], np.random.default_rng(ev.SEED))
        part = pd.DataFrame({"feature_id": df.feature_id[test].to_numpy()})
        for m in ("B1", "M1_flow"):
            part[m] = info["keep"][m]
        out.append(part)
    return pd.concat(out).set_index("feature_id")


def decisions(ans: pd.DataFrame) -> pd.DataFrame:
    """keep per feature for L0 and L1 (majority of the repetitions)."""
    l0 = ans[ans.variant == "L0"].set_index("feature_id").keep
    l1 = ans[ans.variant == "L1"].groupby("feature_id").keep.mean() >= 0.5
    return pd.DataFrame({"L0": l0, "L1": l1})


def consistency(ans: pd.DataFrame, tau: float = TAU) -> dict:
    """How often the decision contradicts the model's own estimate, and how
    varied the L0 estimates are."""
    v = ans[ans.valid & ans.dq_estimate.notna()]
    contra = (v.dq_estimate.abs() > tau) != v.keep
    l0 = v[v.variant == "L0"].dq_estimate
    top = l0.round(6).value_counts(normalize=True)
    l1 = ans[ans.variant == "L1"]
    return {"invalid": int((~ans.valid).sum()),
            "contradiction": float(contra.mean()) if len(v) else np.nan,
            "l0_distinct": int(l0.round(6).nunique()),
            "l0_top_share": float(top.iloc[0]) if len(top) else np.nan,
            "l1_agree": float(l1.groupby("feature_id").keep.nunique().eq(1).mean())}


def compare(df: pd.DataFrame, ids: list[str], cols: dict[str, pd.Series],
            tau: float = TAU) -> pd.DataFrame:
    """Specificity and recall per family and model on the sample."""
    s = df.set_index("feature_id").loc[ids]
    y = (s.dQ_rel.abs() > tau).astype(int)
    rows = []
    for f in sorted(s.family.unique()):
        fid = s.index[s.family == f]
        for name, keep in cols.items():
            rows.append({"fold": f, "model": name, **ev.metrics(y[fid], keep.loc[fid].astype(bool))})
    return pd.DataFrame(rows)


def mae_estimate(df: pd.DataFrame, ans: pd.DataFrame) -> float:
    v = ans[(ans.variant == "L0") & ans.dq_estimate.notna()]
    true = df.set_index("feature_id").dQ_rel.loc[v.feature_id].to_numpy()
    return float(np.mean(np.abs(v.dq_estimate.to_numpy() - true))) if len(v) else np.nan


def report(res: pd.DataFrame, cons: dict, maes: dict, model: str, usage: Usage,
           n_feat: int, out: Path, open_queries: int, n_all: int | None = None) -> str:
    spec = res.pivot(index="fold", columns="model", values="specificity")
    rec = res.pivot(index="fold", columns="model", values="recall")
    nrel = res[res.model == res.model.iloc[0]].set_index("fold")
    order = [c for c in ("B1", "M1_flow", "qwen L0", "qwen L1", "Gemini L0", "Gemini L1")
             if c in spec.columns]
    L = [f"# Abweichung 6 (explorativ): LLM-Vergleich mit {model}", "",
         f"Stichprobe: {n_feat} Features (je Familie geschichtet nach Label), Druck, τ = 1 %.",
         "Alle Modelle auf genau dieser Stichprobe, LOFO. Spezifität (Recall).", ""]
    if open_queries:
        L += [f"**Achtung: {open_queries} Abfragen fehlen noch (Kostengrenze oder Fehler).** "
              "Die Zahlen sind vorläufig.", ""]
    L += ["| Testfamilie | n (relevant) | " + " | ".join(order) + " |",
          "| --- | --- | " + " | ".join("---" for _ in order) + " |"]
    for f in spec.index:
        L.append(f"| {f} | {int(nrel.loc[f, 'n'])} ({int(nrel.loc[f, 'n_rel'])}) | " + " | ".join(
            f"{spec.loc[f, c]:.0%} ({rec.loc[f, c]:.0%})" for c in order) + " |")
    L.append("| Mittel | | " + " | ".join(
        f"{spec[c].mean():.0%} ({rec[c].mean():.0%})" for c in order) + " |")
    L += ["", "## Wie H3, nur auf der Stichprobe (explorativ, H3 bleibt widerlegt)", ""]
    b1, m1 = spec["B1"].mean(), spec["M1_flow"].mean()
    for who in ("qwen", "Gemini"):
        if f"{who} L0" not in spec.columns:
            continue
        l0, l1 = spec[f"{who} L0"].mean(), spec[f"{who} L1"].mean()
        gap = m1 - l0
        share = f"{100 * (l1 - l0) / gap:.0f} %" if gap > 0 else "nicht anwendbar (L0 ≥ M1_flow)"
        L.append(f"- {who}: L0 − B1 = {100 * (l0 - b1):+.0f} pp, L1 schließt {share} "
                 f"des Abstands L0 → M1_flow, L1 − M1_flow = {100 * (l1 - m1):+.0f} pp")
    L += ["", "## Verhalten der Antworten", "",
          "| | ungültig | Widerspruch Entscheidung/eigene Schätzung | verschiedene L0-Schätzungen "
          "| häufigste L0-Schätzung | L1: 3 gleiche Antworten | MAE ΔQ-Schätzung L0 |",
          "| --- | --- | --- | --- | --- | --- | --- |"]
    for who, c in cons.items():
        L.append(f"| {who} | {c['invalid']} | {c['contradiction']:.0%} | {c['l0_distinct']} | "
                 f"{c['l0_top_share']:.0%} | {c['l1_agree']:.0%} | {maes[who]:.4f} |")
    n = max(usage.calls, 1)
    pin, pout = usage.price
    answer = usage.tokens_out - usage.tokens_thoughts
    c_in, c_ans, c_th = (usage.tokens_in * pin / 1e6, answer * pout / 1e6,
                         usage.tokens_thoughts * pout / 1e6)
    L += ["", "## Kosten (tatsächlich gemessen)", "",
          f"{usage.calls} Gemini-Abfragen, Preise {pin:g} USD (Eingabe) und {pout:g} USD "
          "(Ausgabe inkl. Denken) je 1 Mio. Token.", "",
          "| | Token gesamt | Token je Abfrage | Kosten gesamt | Kosten je Abfrage |",
          "| --- | --- | --- | --- | --- |"]
    for name, tok, usd in (("Eingabe", usage.tokens_in, c_in), ("Antwort", answer, c_ans),
                           ("Denken", usage.tokens_thoughts, c_th),
                           ("Summe", usage.tokens_in + usage.tokens_out, usage.usd)):
        L.append(f"| {name} | {tok:,} | {tok / n:,.0f} | {usd:.2f} USD | {100 * usd / n:.3f} US-Cent |")
    if usage.calls and n_all:
        q_all = n_all * (1 + llm.N_REP)
        L += ["", f"Hochgerechnet auf alle {q_all} Abfragen (voller Lauf wie qwen): "
              f"etwa {usage.usd / usage.calls * q_all:.0f} USD."]
    L.append("")
    text = "\n".join(L) + "\n"
    (out / "auswertung_llm_gemini.md").write_text(text)
    return text


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=Path("results") / "ap6_llm_gemini")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--qwen-cache", type=Path,
                    default=Path("results") / "ap6_llm" / "antworten_qwen2.5_7b.jsonl")
    ap.add_argument("--per-family", type=int, default=PER_FAMILY)
    ap.add_argument("--max-usd", type=float, default=15.0)
    ap.add_argument("--thinking", default="low", help="thinkingLevel, leer = Modellstandard")
    ap.add_argument("--check", action="store_true", help="nur eine Testabfrage")
    a = ap.parse_args(argv)
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        raise SystemExit("FEHLER: kein API-Schlüssel (Umgebungsvariable GEMINI_API_KEY)")
    a.out.mkdir(parents=True, exist_ok=True)
    tag = a.model.replace(":", "_").replace("/", "_")
    usage = Usage(a.out / f"nutzung_{tag}.jsonl", a.model)
    ask = Gemini(a.model, key, usage, a.max_usd, a.thinking or None)
    if a.check:
        try:
            ans = ask('Answer only with JSON: {"ok": true}')
        except GeminiError as exc:
            raise SystemExit(f"FEHLER bei der Testabfrage an {a.model}: {exc}") from None
        print(f"Testabfrage an {a.model} ok: {ans.strip()[:80]}")
        return

    df = ev.load(a.data)
    ids = sample_features(df, a.per_family)
    (a.out / "stichprobe.txt").write_text("\n".join(ids) + "\n")
    print(f"Stichprobe: {len(ids)} Features, {len(ids) * (1 + llm.N_REP)} Abfragen")
    cache = llm.Cache(a.out / f"antworten_{tag}.jsonl")
    gem = llm.run_queries(df, ask, a.model, cache, subset=ids)
    if not gem.valid.all() and usage.usd < a.max_usd:
        gem = llm.run_queries(df, ask, a.model, cache, subset=ids)  # one more pass for errors
    open_q = sum(str(r.get("answer", "")).startswith("ERROR") for r in cache.data.values())
    gem.to_csv(a.out / "antworten.csv", index=False)

    cols, cons, maes = {}, {}, {}
    ref = reference_decisions(df)
    cols["B1"], cols["M1_flow"] = ref.B1, ref.M1_flow
    if a.qwen_cache.exists():
        qwen = llm.run_queries(df, lambda p: "ERROR not in cache", "qwen2.5:7b",
                               ReadOnlyCache(a.qwen_cache), subset=ids, log=lambda *x: None)
        d = decisions(qwen)
        cols["qwen L0"], cols["qwen L1"] = d.L0, d.L1
        cons["qwen2.5:7b"], maes["qwen2.5:7b"] = consistency(qwen), mae_estimate(df, qwen)
    else:
        print(f"Hinweis: qwen-Antworten nicht gefunden ({a.qwen_cache}), Vergleich ohne qwen")
    d = decisions(gem)
    cols["Gemini L0"], cols["Gemini L1"] = d.L0, d.L1
    cons[a.model], maes[a.model] = consistency(gem), mae_estimate(df, gem)
    res = compare(df, ids, cols)
    res.to_csv(a.out / "metriken_llm_gemini.csv", index=False)
    print(report(res, cons, maes, a.model, usage, len(ids), a.out, open_q, len(df)))
    if open_q:
        print(f"Es fehlen noch {open_q} Antworten. Ein neuer Start fragt nur diese ab.")


if __name__ == "__main__":
    main()
