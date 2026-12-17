"""Abweichung 6: Gemini comparison on a sample (no network)."""
import io
import json
import urllib.error

import numpy as np
import pytest

from models import llm
from models import llm_gemini as g
from tests.test_llm import _df


def _reply(text, tin=100, tout=20, thoughts=50):
    return {"candidates": [{"content": {"parts": [{"text": "hmm", "thought": True},
                                                  {"text": text}]}}],
            "usageMetadata": {"promptTokenCount": tin, "candidatesTokenCount": tout,
                              "thoughtsTokenCount": thoughts}}


def _http_error(code, msg):
    body = io.BytesIO(json.dumps({"error": {"message": msg}}).encode())
    return urllib.error.HTTPError("u", code, "x", {}, body)


def test_sample_is_stratified_and_fixed():
    df = _df(20)
    ids = g.sample_features(df, 6)
    assert len(ids) == 18 and ids == g.sample_features(df, 6)
    s = df.set_index("feature_id").loc[ids]
    for _, part in s.groupby("family"):
        assert (part.dQ_rel.abs() > g.TAU).sum() == 3  # half of the family is relevant


def test_subset_gets_the_same_prompts_as_a_full_run(tmp_path):
    df = _df()
    full, sub = {}, {}

    def rec(store):
        def ask(p):
            store[p] = 1
            return '{"decision": "keep", "dq_estimate": 0.0}'
        return ask

    llm.run_queries(df, rec(full), "a", llm.Cache(tmp_path / "a.jsonl"), log=lambda *x: None)
    ids = list(df.feature_id[::5])
    ans = llm.run_queries(df, rec(sub), "b", llm.Cache(tmp_path / "b.jsonl"), log=lambda *x: None,
                          subset=ids)
    assert set(ans.feature_id) == set(ids) and len(sub) <= len(ids) * (1 + llm.N_REP)
    assert set(sub) <= set(full)


def test_gemini_retries_falls_back_and_logs_cost(tmp_path):
    calls, sleeps = [], []

    def post(url, body, key, timeout):
        calls.append(body)
        assert key == "K" and "K" not in json.dumps(body)
        if len(calls) == 1:
            raise _http_error(429, "Quota exceeded. Please retry in 2.5s.")
        if len(calls) == 2:
            raise _http_error(400, "thinking_level is not supported for this model")
        return _reply('{"decision": "remove", "dq_estimate": 0.001}')

    u = g.Usage(tmp_path / "n.jsonl", "gemini-4-carbon")
    ask = g.Gemini("gemini-4-carbon", "K", u, 1.0, post=post, sleep=sleeps.append)
    assert llm.parse(ask("x"))["decision"] == "remove"
    assert sleeps == [3.5]
    assert "thinkingConfig" in calls[0]["generationConfig"]
    assert "thinkingConfig" not in calls[2]["generationConfig"]
    assert u.tokens_in == 100 and u.tokens_out == 70 and u.tokens_thoughts == 50
    assert u.usd == pytest.approx((100 * 4 + 70 * 20) / 1e6)
    assert g.Usage(tmp_path / "n.jsonl", "gemini-4-carbon").calls == 1  # survives a restart


def test_budget_stops_without_request_and_errors_are_raised(tmp_path):
    u = g.Usage(tmp_path / "n.jsonl", "gemini-4-carbon")
    u.put({"promptTokenCount": 10**6})  # 4 USD
    ask = g.Gemini("gemini-4-carbon", "K", u, 3.0, post=lambda *a: pytest.fail("asked"))
    with pytest.raises(g.BudgetReached):
        ask("x")

    def denied(*a):
        raise _http_error(403, "API key not valid")
    ask = g.Gemini("gemini-4-carbon", "K", u, 100.0, post=denied)
    with pytest.raises(g.GeminiError, match="403"):
        ask("x")


def test_consistency_and_compare():
    df = _df()
    ids = list(df.feature_id)
    ans = llm.run_queries(df, lambda p: '{"decision": "keep", "dq_estimate": 0.0}', "m",
                          g.ReadOnlyCache(__import__("pathlib").Path("/nonexistent")),
                          log=lambda *x: None)
    c = g.consistency(ans)
    assert c["contradiction"] == 1.0 and c["l0_distinct"] == 1 and c["l0_top_share"] == 1.0
    d = g.decisions(ans)
    res = g.compare(df, ids, {"L0": d.L0, "L1": d.L1})
    assert (res.recall == 1).all() and (res.specificity == 0).all()
    assert np.isfinite(g.mae_estimate(df, ans))
