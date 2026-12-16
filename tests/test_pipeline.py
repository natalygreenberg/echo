"""End-to-end tests with a fake AI provider driven by the answer key.
They verify plumbing, guardrails, impact math and rerun behavior without API calls."""
import re
import sys
from datetime import date
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gapengine.config import load_settings
from gapengine.evaluate import evaluate
from gapengine.extract import quote_in_text
from gapengine.impact import risk_weight
from gapengine.llm import FakeClient
from gapengine.pipeline import empty_overrides, run_ai_stage, run_business_stage
from gapengine.sources import (load_accounts, load_catalog, load_feedback, load_labels,
                               load_usage)

AREA = {"G1": "Core HR", "G2": "Payroll", "G3": "Time & Attendance", "G4": "Bob AI",
        "G5": "Integrations", "G6": "Hiring", "G7": "Analytics", "G8": "Time Off", "G9": "Compensation",
        "G10": "Core HR"}
ROADMAP = {"G4": "CAP20", "G5": "CAP21", "G6": "CAP30"}
NAMES = dict(pd.read_csv(Path(__file__).resolve().parent.parent / "data" / "labels_gap_names.csv").values)


def make_fake(labels, feedback, bad_quote_for=None):
    lab = labels.set_index("source_id")
    text = feedback.set_index("source_id")["text"]

    def handler(*, model, system, user, tool_name, schema, max_tokens):
        if tool_name == "record_feedback_analysis":
            sid = re.search(r"Source ID: (\S+)", user).group(1)
            row = lab.loc[sid]
            first_sentence = re.split(r"(?<=[.?!])\s", text[sid].split("\n")[-1])[0]
            quote = "this was never said" if sid == bad_quote_for else first_sentence
            findings = [{"gap_statement": NAMES[g], "product_area": AREA[g],
                         "severity": row["expected_severity"] or "workaround",
                         "commercial_signal": row["expected_commercial_signal"] or "none",
                         "evidence_quote": quote, "roadmap_capability_id": ROADMAP.get(g),
                         "use_case": f"Use case for {g}", "current_workaround": "", "business_impact_note": ""}
                        for g in filter(None, row["expected_gaps"].split("|"))]
            return {"classification": row["expected_class"], "rationale": "fake", "findings": findings}
        groups, known = {}, {}
        for line in user.splitlines():
            m = re.match(r"(\S+#\d+) \| ([^|]+) \| (.+)", line)
            k = re.match(r"((?:PFR|NEW)-\d+) \| ([^|]+) \| ", line)
            if m:
                groups.setdefault((m.group(3), m.group(2).strip()), []).append(m.group(1))
            elif k:
                known[k.group(2).strip()] = k.group(1)
        return {"gaps": [{"existing_gap_id": known.get(n), "name": n, "description": n, "product_area": a,
                          "finding_ids": ids} for (n, a), ids in groups.items()]}
    return FakeClient(handler)


def setup():
    s = load_settings()
    return s, load_feedback(), load_accounts(), load_usage(), load_catalog(), load_labels()


def test_end_to_end_and_eval():
    s, fb, acc, use, cat, lab = setup()
    client = make_fake(lab, fb)
    ai = run_ai_stage(client, fb, cat, s, cache={})
    res = run_business_stage(ai, acc, use, s, empty_overrides(), cat)
    ev = evaluate(res.records, res.findings, lab)
    assert ev["classification_accuracy"] == 1.0
    assert ev["gap_precision"] == 1.0 and ev["gap_recall"] == 1.0
    assert len(res.ranked) == 10
    # top gap: shift scheduling (enterprise renewal + churn signal), not the loudest one
    assert res.ranked.iloc[0]["name"] == NAMES["G3"]
    # the loudest gap (undo bulk import: most mentions AND most accounts) is not in the top 2
    loud = res.ranked[res.ranked["name"] == NAMES["G1"]].iloc[0]
    assert loud["mentions"] == res.ranked["mentions"].max()
    assert loud["affected_accounts"] == res.ranked["affected_accounts"].max()
    assert loud["rank"] > 2
    assert loud["revenue_at_risk"] < res.ranked.iloc[0]["revenue_at_risk"] / 3
    # roadmap-aware: planned and by-design gaps are recognised
    status = res.ranked.set_index("name")["roadmap_status"]
    assert status[NAMES["G4"]] == "Planned" and status[NAMES["G5"]] == "Planned"
    assert status[NAMES["G6"]] == "By design" and status[NAMES["G3"]] == "New gap"
    # unaffected accounts exist (not every account has a gap)
    assert res.account_gap["account_id"].nunique() < len(acc)
    # contraction is separated from churn (payroll: one churn, two contraction signals)
    g2 = res.ranked[res.ranked["name"] == NAMES["G2"]].iloc[0]
    assert g2["contraction_signals"] >= 1 and g2["rar_contraction"] > 0
    # no double counting: portfolio at risk <= sum of gap-level at risk
    assert res.portfolio_at_risk <= res.ranked["revenue_at_risk"].sum()
    # account counted once per gap even with several mentions (A07 has 4 bulk-import mentions)
    t = res.account_gap
    assert len(t[(t["account_id"] == "A07")]) == len(t[t["account_id"] == "A07"]["gap_id"].unique())


def test_cache_means_no_ai_calls_on_rerun():
    s, fb, acc, use, cat, lab = setup()
    client = make_fake(lab, fb)
    cache = {}
    run_ai_stage(client, fb, cat, s, cache)
    first = client.calls
    ai2 = run_ai_stage(client, fb, cat, s, cache)
    assert client.calls == first and ai2.ai_calls == 0


def test_changing_renewal_changes_ranking_without_ai():
    s, fb, acc, use, cat, lab = setup()
    client = make_fake(lab, fb)
    ai = run_ai_stage(client, fb, cat, s, cache={})
    base = run_business_stage(ai, acc, use, s, empty_overrides())
    acc2 = acc.copy()
    # push the payroll-gap accounts' renewals far out and make them healthy
    for a in ["A06", "A12", "A05", "A13"]:
        acc2.loc[acc2.account_id == a, "renewal_date"] = date(2027, 12, 1)
        acc2.loc[acc2.account_id == a, "health_score"] = 90
    after = run_business_stage(ai, acc2, use, s, empty_overrides())
    g2b = base.ranked.set_index("name").loc[NAMES["G2"], "revenue_at_risk"]
    g2a = after.ranked.set_index("name").loc[NAMES["G2"], "revenue_at_risk"]
    assert g2a < g2b


def test_evidence_guardrail_rejects_invented_quote():
    s, fb, acc, use, cat, lab = setup()
    client = make_fake(lab, fb, bad_quote_for="CALL-103")
    ai = run_ai_stage(client, fb, cat, s, cache={})
    rec = next(r for r in ai.records if r["source_id"] == "CALL-103")
    assert rec["status"] == "quarantined" and not rec["findings"]


def test_review_override_reclassify_and_move():
    s, fb, acc, use, cat, lab = setup()
    ai = run_ai_stage(make_fake(lab, fb), fb, cat, s, cache={})
    o = empty_overrides()
    o["item_class"]["FB-302"] = "not_actionable"
    o["finding_gap"]["FB-307#1"] = "NEW:Teams approvals"
    res = run_business_stage(ai, acc, use, s, o)
    assert "FB-302" not in set(res.findings["source_id"])
    assert "Teams approvals" in set(res.gaps["name"])
    assert res.override_count == 2


def test_risk_weight_formula():
    s = load_settings()
    # blocker, churn, renewing in 30 days, unhealthy -> capped at 1.0
    assert risk_weight("blocker", "churn", 30, 40, s) == 0.975
    # declining usage adds the adoption factor and hits the cap
    assert risk_weight("blocker", "churn", 30, 40, s, usage_trend="declining") == 1.0
    # nice to have, no signal, renewing in a year, healthy
    assert risk_weight("nice_to_have", "none", 365, 90, s) == round(0.10 * 0.4 * 0.7, 4)
    # a CRM risk flag set by the CSM raises the weight
    assert risk_weight("workaround", "none", 365, 60, s, crm_risk="churn_risk") == round(0.25 * 0.4 * 1.0 * 1.3, 4)
    # contraction exposes only part of the ARR
    from gapengine.impact import exposure
    assert exposure(100000, "contraction", s) == 35000 and exposure(100000, "churn", s) == 100000


def test_gap_ids_stay_stable_when_feedback_changes():
    s, fb, acc, use, cat, lab = setup()
    client = make_fake(lab, fb)
    cache = {}
    ai1 = run_ai_stage(client, fb, cat, s, cache)
    ids1 = {g["name"]: g["gap_id"] for g in ai1.gaps}
    fb2 = fb[fb["source_id"] != "CALL-101"].reset_index(drop=True)   # change the input
    ai2 = run_ai_stage(client, fb2, cat, s, cache, registry=ai1.registry)
    ids2 = {g["name"]: g["gap_id"] for g in ai2.gaps}
    assert all(ids1[n] == ids2[n] for n in ids2)


def test_no_api_key_uses_cached_results_only():
    s, fb, acc, use, cat, lab = setup()
    cache = {}
    ai1 = run_ai_stage(make_fake(lab, fb), fb, cat, s, cache)
    ai2 = run_ai_stage(None, fb, cat, s, cache, registry=ai1.registry)   # snapshot mode
    assert ai2.ai_calls == 0 and len(ai2.gaps) == len(ai1.gaps)


def test_quote_matching_is_robust():
    assert quote_in_text("I can't break the reports down", "Well, I can’t  break the reports down by team.")
    assert not quote_in_text("totally invented", "real text here")


def test_gap_brief_agent_uses_tools_and_validates_output():
    from gapengine.agent import run_gap_brief
    s, fb, acc, use, cat, lab = setup()
    ai = run_ai_stage(make_fake(lab, fb), fb, cat, s, cache={})
    res = run_business_stage(ai, acc, use, s, empty_overrides(), cat)
    gid = res.ranked.iloc[0]["gap_id"]
    sources = sorted(set(res.findings.loc[res.findings["gap_id"] == gid, "source_id"]))
    script = iter([
        [{"type": "tool_use", "id": "t1", "name": "get_evidence", "input": {}}],
        [{"type": "tool_use", "id": "t2", "name": "submit_brief", "input": {   # invalid: invented source
            "product_brief": {}, "cs_talking_points": [], "sources_used": ["FAKE-1"]}}],
        [{"type": "tool_use", "id": "t3", "name": "submit_brief", "input": {
            "product_brief": {"problem": "p"}, "cs_talking_points": [], "sources_used": sources[:2]}}],
    ])
    client = FakeClient(lambda **kw: next(script))
    cache = {}
    out = run_gap_brief(client, "m", gid, res, cat, cache)
    assert out["problems"] == [] and out["steps"] == ["get_evidence", "submit_brief", "submit_brief"]
    assert run_gap_brief(client, "m", gid, res, cat, cache)["ai_calls"] == 0   # cached


def test_crm_records_votes_and_suggestions():
    from gapengine.sources import load_crm_records, load_crm_votes, registry_from_records
    s, fb, acc, use, cat, lab = setup()
    reg = registry_from_records(load_crm_records())
    votes = load_crm_votes()
    ai = run_ai_stage(make_fake(lab, fb), fb, cat, s, cache={}, registry=reg)
    res = run_business_stage(ai, acc, use, s, empty_overrides(), cat, votes)
    ids = set(res.ranked["gap_id"])
    # findings attach to the existing CRM records; needs with no record get NEW-xx
    assert {"PFR-1042", "PFR-0988", "PFR-1107", "PFR-1120"} <= ids
    assert any(i.startswith("NEW-") for i in ids)
    # the loud gap is well logged; the expensive one is mostly not
    r = res.ranked.set_index("gap_id")
    assert r.loc["PFR-1042", "votes_in_crm"] >= 7 and r.loc["PFR-1107", "votes_in_crm"] == 1
    assert r.loc["PFR-1107", "unlogged_arr_at_risk"] > r.loc["PFR-1042", "unlogged_arr_at_risk"]
    assert res.portfolio_unlogged_arr_at_risk > 0
    assert not res.suggested_votes.empty and not res.suggested_risks.empty
    # a CSM approves every suggested vote -> nothing left unlogged
    o = empty_overrides()
    o["approved_votes"] = {k: True for k in res.suggested_votes["key"]}
    res2 = run_business_stage(ai, acc, use, s, o, cat, votes)
    assert res2.portfolio_unlogged_arr_at_risk == 0 and res2.suggested_votes.empty
