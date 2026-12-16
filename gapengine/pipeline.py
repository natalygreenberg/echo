"""Orchestration: AI stage (extract + consolidate) and business stage (enrich, quantify, prioritize).

The two stages are separate on purpose: changing CRM data or weights re-runs only the
business stage instantly, with no AI cost. Changing feedback text re-runs AI only for
the changed items (content-hash cache)."""
from dataclasses import dataclass, field

import pandas as pd

from .config import today as get_today
from .consolidate import build_findings_table, run_consolidation
from .extract import run_extraction
from .impact import (account_gap_table, gap_metrics, portfolio_affected_arr, portfolio_arr_at_risk,
                     portfolio_revenue_at_risk, portfolio_risk_breakdown)
from .prioritize import score_gaps


@dataclass
class AIResult:
    records: list
    findings: list
    gaps: list
    problems: list = field(default_factory=list)
    ai_calls: int = 0
    registry: list = field(default_factory=list)


def count_pending(feedback: pd.DataFrame, catalog: pd.DataFrame, settings: dict, cache: dict) -> int:
    """How many AI calls a run would make (for the cost guard)."""
    from .extract import cache_key, catalog_text
    ai = settings["ai"]
    model = ai["extraction_model"] if ai.get("provider", "anthropic") == "anthropic" else ai["openai_extraction_model"]
    cat = catalog_text(catalog)
    fb = feedback.drop_duplicates("source_id", keep="first")
    n = sum(1 for t in fb["text"] if t and cache_key(t, model, ai["prompt_version"], cat) not in cache)
    return n + (1 if n else 0)


def run_ai_stage(client, feedback: pd.DataFrame, catalog: pd.DataFrame, settings: dict,
                 cache: dict, progress=None, registry: list | None = None) -> AIResult:
    ai = settings["ai"]
    provider = ai.get("provider", "anthropic")
    ex_model = ai["extraction_model"] if provider == "anthropic" else ai["openai_extraction_model"]
    co_model = ai["consolidation_model"] if provider == "anthropic" else ai["openai_consolidation_model"]

    feedback = feedback.drop_duplicates("source_id", keep="first")
    feedback = feedback[(feedback["text"] == "") | ~feedback.duplicated("text", keep="first")]   # same content counts once
    records, n1 = run_extraction(client, feedback, catalog, ex_model, ai["prompt_version"], cache,
                                 max_workers=int(ai.get("max_workers", 4)), progress=progress)
    by_id = feedback.set_index("source_id").to_dict("index")
    findings = build_findings_table(records, by_id)
    gaps, problems, n2, registry = run_consolidation(client, findings, co_model, ai["prompt_version"],
                                                     cache, registry or [])
    problems = problems + [f"{r['source_id']}: {p}" for r in records for p in r.get("problems", [])]
    return AIResult(records=records, findings=findings, gaps=gaps, problems=problems, ai_calls=n1 + n2,
                    registry=registry)


def empty_overrides() -> dict:
    # corrections to the AI: item_class, finding_gap, gap_name, gap_status (confirm / reject), merge, removed, contribution
    # business decisions: approved_votes (CSM), decisions (Product), updates (Echo Back), evidence_requests
    return {"item_class": {}, "finding_gap": {}, "gap_name": {}, "gap_status": {}, "approved_votes": {},
            "merge": {}, "removed": {}, "contribution": {}, "decisions": {}, "updates": {}, "evidence_requests": {}}


CORRECTION_KEYS = ("item_class", "finding_gap", "gap_name", "gap_status", "merge", "removed", "contribution")
STATUSES = ["Heard", "In review", "Prioritized", "Planned", "In progress", "Released", "Not planned"]
STAGE = {"Heard": "HEAR", "In review": "SEE", "Prioritized": "SHAPE", "Planned": "SHAPE", "In progress": "SHAPE",
         "Released": "SHAPE", "Not planned": "SHAPE"}
DECIDED = {"Planned", "In progress", "Released", "Not planned"}
EFFORT_SPRINTS = {"≤1 sprint": 1, "2-3 sprints": 2.5, "1 quarter": 6, "2+ quarters": 12}


def default_decision(gap_id: str, roadmap: str, roadmap_note: str, seeded: dict) -> dict:
    """Where a status comes from before anyone touches it: recorded decisions, then the roadmap, then the CRM."""
    if gap_id in seeded:
        return dict(seeded[gap_id])
    if roadmap == "Planned":
        return {"status": "Planned", "note": roadmap_note, "owner": "", "effort": "", "target_date": ""}
    if roadmap == "By design":
        return {"status": "Not planned", "note": roadmap_note, "owner": "", "effort": "", "target_date": ""}
    in_crm = not str(gap_id).startswith(("NEW-", "GAP-R"))
    return {"status": "In review" if in_crm else "Heard", "note": "", "owner": "", "effort": "", "target_date": ""}


def apply_overrides(ai: AIResult, overrides: dict):
    """Human review layer. Returns (records, findings_df, gaps_df) with overrides applied."""
    records = []
    for r in ai.records:
        r = dict(r)
        new_cls = overrides["item_class"].get(r["source_id"])
        if new_cls:
            r["classification_ai"] = r.get("classification")
            r["classification"] = new_cls
        records.append(r)
    keep_sources = {r["source_id"] for r in records if r.get("classification") == "product_gap"}

    gaps = pd.DataFrame(ai.gaps) if ai.gaps else pd.DataFrame(
        columns=["gap_id", "name", "description", "product_area", "finding_ids"])
    f2g = {fid: g["gap_id"] for g in ai.gaps for fid in g["finding_ids"]}
    merge = overrides.get("merge", {})

    # new gaps created by reviewers ("NEW:<name>")
    new_gaps = {}
    for fid, target in overrides["finding_gap"].items():
        if str(target).startswith("NEW:"):
            name = target[4:].strip() or "New gap"
            gid = new_gaps.setdefault(name, f"GAP-R{len(new_gaps) + 1:02d}")
            f2g[fid] = gid
        else:
            f2g[fid] = target
    for name, gid in new_gaps.items():
        area = None
        for fid, t in overrides["finding_gap"].items():
            if t == f"NEW:{name}":
                area = next((f["product_area"] for f in ai.findings if f["finding_id"] == fid), "Other")
        gaps = pd.concat([gaps, pd.DataFrame([{"gap_id": gid, "name": name, "description": "Created in review",
                                               "product_area": area or "Other", "finding_ids": []}])],
                         ignore_index=True)

    findings = pd.DataFrame(ai.findings)
    if not findings.empty:
        findings = findings[findings["source_id"].isin(keep_sources)].copy()
        findings = findings[~findings["finding_id"].isin(set(overrides.get("removed", {})))]
        findings["gap_id"] = findings["finding_id"].map(f2g)
        for _ in range(3):   # merges can chain
            findings["gap_id"] = findings["gap_id"].map(lambda g: merge.get(g, g))
        findings = findings.dropna(subset=["gap_id"])

    if not gaps.empty:
        gaps["name"] = [overrides["gap_name"].get(g, n) for g, n in zip(gaps["gap_id"], gaps["name"])]
        gaps["review_status"] = [overrides["gap_status"].get(g, "pending") for g in gaps["gap_id"]]
        rejected = set(gaps.loc[gaps["review_status"] == "rejected", "gap_id"])
        if not findings.empty:
            findings = findings[~findings["gap_id"].isin(rejected)]
        live = set(findings["gap_id"]) if not findings.empty else set()
        gaps = gaps[gaps["gap_id"].isin(live) | (gaps["review_status"] == "rejected")]
    return records, findings, gaps


@dataclass
class BusinessResult:
    ranked: pd.DataFrame
    account_gap: pd.DataFrame
    findings: pd.DataFrame
    gaps: pd.DataFrame
    records: list
    portfolio_at_risk: float
    portfolio_affected_arr: float
    override_count: int
    portfolio_arr_at_risk: float = 0.0
    portfolio_unlogged_arr_at_risk: float = 0.0
    suggested_votes: pd.DataFrame = field(default_factory=pd.DataFrame)
    suggested_risks: pd.DataFrame = field(default_factory=pd.DataFrame)
    risk_breakdown: dict = field(default_factory=dict)
    updates: pd.DataFrame = field(default_factory=pd.DataFrame)
    portfolio_revenue_at_risk: float = 0.0


def roadmap_status(findings: pd.DataFrame, catalog: pd.DataFrame | None) -> pd.DataFrame:
    """Per gap: is it a new gap, already planned, or deliberately not built (by design)?
    Majority vote over the findings' roadmap matches; no match -> new gap."""
    cols = ["gap_id", "roadmap_status", "roadmap_note", "roadmap_capability"]
    if findings.empty or "roadmap_capability_id" not in findings.columns or catalog is None or catalog.empty:
        return pd.DataFrame(columns=cols)
    cat = catalog.set_index("capability_id")
    rows = []
    for gid, grp in findings.groupby("gap_id"):
        ids = grp["roadmap_capability_id"].dropna()
        ids = ids[ids.isin(cat.index)]
        if len(ids) and len(ids) * 2 >= len(grp):
            cid = ids.value_counts().index[0]
            st = cat.loc[cid, "status"]
            rows.append({"gap_id": gid, "roadmap_status": {"planned": "Planned", "by_design": "By design"}.get(st, "New gap"),
                         "roadmap_note": cat.loc[cid, "note"], "roadmap_capability": f"{cid}: {cat.loc[cid, 'capability']}"})
        else:
            rows.append({"gap_id": gid, "roadmap_status": "New gap", "roadmap_note": "", "roadmap_capability": ""})
    return pd.DataFrame(rows, columns=cols)


IMPACT_LABEL = {"blocker": "Must have", "workaround": "Should have", "nice_to_have": "Nice to have"}
RISK_FROM_TYPE = {"Churn": ("account", "Churn"), "Contraction": ("module", "Downsell"), "Go-live": ("account", "Go-live delay")}


def crm_suggestions(table: pd.DataFrame, findings: pd.DataFrame, gaps: pd.DataFrame) -> tuple:
    """What the AI layer would propose to write back to the CRM, for a CSM to approve:
    votes for accounts that raised a need but were never logged, and risk records for explicit signals
    on accounts with no open risk. Nothing is written without a person approving it."""
    if table.empty:
        return pd.DataFrame(), pd.DataFrame()
    names = gaps.set_index("gap_id")["name"]
    sev_rank = {"nice_to_have": 1, "workaround": 2, "blocker": 3}
    f = findings.assign(_r=findings["severity"].map(sev_rank)).sort_values("_r", ascending=False)
    best = f.drop_duplicates(["gap_id", "account_id"]).set_index(["gap_id", "account_id"])
    votes, risks = [], []
    for r in table.itertuples():
        b = best.loc[(r.gap_id, r.account_id)]
        target = r.gap_id if not str(r.gap_id).startswith("NEW-") else f"New record: {names.get(r.gap_id, r.gap_id)}"
        if not r.logged_in_crm:
            votes.append({"key": f"{r.gap_id}|{r.account_id}", "Account": r.account_name, "CSM": r.csm,
                          "Feedback record": target, "Need": names.get(r.gap_id, r.gap_id),
                          "Use case": b["use_case"], "Workaround today": b["current_workaround"],
                          "Business impact": IMPACT_LABEL.get(r.severity, ""), "Impact note": b["business_impact_note"],
                          "Evidence": b["evidence_quote"], "Source": b["source_id"], "ARR": r.arr_usd})
        if r.risk_type in RISK_FROM_TYPE and r.crm_risk == "none":
            scope, kind = RISK_FROM_TYPE[r.risk_type]
            risks.append({"Account": r.account_name, "account_id": r.account_id, "CSM": r.csm, "Risk": kind,
                          "Scope": f"Module: {r.risk_module}" if scope == "module" else "Account",
                          "Outcome": "Go-live" if r.risk_type == "Go-live" else "Renewal",
                          "Severity": "High" if r.severity == "blocker" else "Medium",
                          "Linked gap": names.get(r.gap_id, r.gap_id), "Evidence": b["evidence_quote"],
                          "Source": b["source_id"], "Exposed ARR": r.arr_exposed})
    return pd.DataFrame(votes), pd.DataFrame(risks).drop_duplicates(["Account", "Risk"]) if risks else pd.DataFrame()


def run_business_stage(ai: AIResult, accounts: pd.DataFrame, usage: pd.DataFrame,
                       settings: dict, overrides: dict, catalog: pd.DataFrame | None = None,
                       votes: pd.DataFrame | None = None, risks: pd.DataFrame | None = None,
                       module_arr: pd.DataFrame | None = None, decisions: pd.DataFrame | None = None) -> BusinessResult:
    t = get_today(settings)
    records, findings, gaps = apply_overrides(ai, overrides)
    if findings.empty:
        empty = pd.DataFrame()
        return BusinessResult(empty, empty, findings, gaps, records, 0.0, 0.0, count_overrides(overrides))

    from .sources import crm_risk_flag
    if risks is not None and not risks.empty:
        accounts = crm_risk_flag(accounts, risks)
    table = account_gap_table(findings, accounts, usage, gaps, settings, t, risks, module_arr,
                              overrides.get("contribution", {}))
    if table.empty:
        empty = pd.DataFrame()
        return BusinessResult(empty, empty, findings, gaps, records, 0.0, 0.0, count_overrides(overrides))
    logged = set()
    if votes is not None and not votes.empty:
        logged |= set(zip(votes["record_id"], votes["account_id"]))
    logged |= {tuple(k.split("|", 1)) for k in overrides.get("approved_votes", {})}
    table["logged_in_crm"] = [(g, a) in logged for g, a in zip(table["gap_id"], table["account_id"])]
    metrics = gap_metrics(table, findings, settings, t)
    metrics = metrics.merge(gaps[["gap_id", "name", "description", "product_area", "review_status"]],
                            on="gap_id", how="left")
    metrics = metrics.merge(roadmap_status(findings, catalog), on="gap_id", how="left")
    metrics["roadmap_status"] = metrics["roadmap_status"].fillna("New gap")
    metrics[["roadmap_note", "roadmap_capability"]] = metrics[["roadmap_note", "roadmap_capability"]].fillna("")
    ranked = score_gaps(metrics, settings["priority_weights"])
    seeded = {} if decisions is None or decisions.empty else {
        r.gap_id: {"status": r.status, "note": r.note, "owner": r.owner, "effort": r.effort, "target_date": r.target_date}
        for r in decisions.itertuples()}
    dec = {g: {**default_decision(g, rs, rn, seeded), **overrides.get("decisions", {}).get(g, {})}
           for g, rs, rn in zip(ranked["gap_id"], ranked["roadmap_status"], ranked["roadmap_note"])}
    ranked["status"] = [dec[g]["status"] for g in ranked["gap_id"]]
    ranked["stage"] = ranked["status"].map(STAGE)
    ranked["owner"] = [dec[g].get("owner", "") for g in ranked["gap_id"]]
    ranked["decision_note"] = [dec[g].get("note", "") for g in ranked["gap_id"]]
    ranked["target_date"] = [dec[g].get("target_date", "") for g in ranked["gap_id"]]
    ranked["effort"] = [dec[g].get("effort", "") for g in ranked["gap_id"]]
    ranked["rar_per_sprint"] = [round(a / EFFORT_SPRINTS[e]) if e in EFFORT_SPRINTS else None
                                for a, e in zip(ranked["revenue_at_risk"], ranked["effort"])]
    ranked["evidence_requested"] = ranked["gap_id"].isin(set(overrides.get("evidence_requests", {})))
    ranked["in_crm"] = ~ranked["gap_id"].astype(str).str.startswith(("NEW-", "GAP-R"))
    ranked["days_open"] = [(t - d).days if d is not None and not pd.isna(d) else None for d in ranked["first_seen"]]
    ranked["pending_votes"] = ranked["affected_accounts"] - ranked["votes_in_crm"]
    sv, sr = crm_suggestions(table, findings, gaps)
    return BusinessResult(ranked=ranked, account_gap=table, findings=findings, gaps=gaps, records=records,
                          portfolio_at_risk=portfolio_revenue_at_risk(table),
                          portfolio_affected_arr=portfolio_affected_arr(table),
                          override_count=count_overrides(overrides),
                          portfolio_arr_at_risk=portfolio_arr_at_risk(table),
                          portfolio_unlogged_arr_at_risk=portfolio_arr_at_risk(table, unlogged_only=True),
                          suggested_votes=sv, suggested_risks=sr,
                          risk_breakdown=portfolio_risk_breakdown(table),
                          updates=customer_updates(table, ranked, overrides),
                          portfolio_revenue_at_risk=portfolio_revenue_at_risk(table))


def count_overrides(o: dict) -> int:
    """Corrections people made to the AI (not business decisions like approvals or statuses)."""
    return sum(len(o.get(k, {})) for k in CORRECTION_KEYS)


UPDATE_TEMPLATES = {
    "Planned": "Quick update on {need}: it's now planned{when}. {note}I'll keep you posted as it gets closer, and I'd love "
               "to confirm your use case so it fits how you work.",
    "In progress": "Good news on {need}: our product team has started building it{when}. {note}I'll share details as soon as "
                   "we have them.",
    "Released": "{need} is now live. {note}Happy to walk your team through it this week.",
    "Not planned": "I wanted to give you a clear answer on {need}: it isn't on our roadmap for now. {note}Let's look together "
                   "at the best way to handle it today, and I'll flag it again if anything changes.",
}


def draft_update(status: str, need: str, note: str, target: str) -> str:
    when = f" for {target}" if target else ""
    note = (note.strip().rstrip(".") + ". ") if note else ""
    return UPDATE_TEMPLATES.get(status, "").format(need=need, when=when, note=note)


def customer_updates(table: pd.DataFrame, ranked: pd.DataFrame, overrides: dict) -> pd.DataFrame:
    """Echo Back: one row per Product gap x affected account.
    Pending = no Product decision yet (the customer is waiting) · Draft ready = decision recorded, update drafted ·
    Echoed back = the CSM told the customer."""
    if table.empty or ranked.empty:
        return pd.DataFrame()
    g = ranked.set_index("gap_id")
    rows = []
    for r in table.itertuples():
        if r.gap_id not in g.index:
            continue
        gi = g.loc[r.gap_id]
        key = f"{r.gap_id}|{r.account_id}"
        done = overrides.get("updates", {}).get(key)
        decided = gi["status"] in DECIDED
        status = "Echoed back" if done else ("Draft ready" if decided else "Pending")
        rows.append({"key": key, "gap_id": r.gap_id, "account_id": r.account_id, "Account": r.account_name,
                     "CSM": r.csm, "Product gap": gi["name"], "Product decision": gi["status"],
                     "Suggested update": (done or {}).get("message") or (draft_update(gi["status"], gi["name"],
                                          gi.get("decision_note", ""), gi.get("target_date", "")) if decided else ""),
                     "Last contact": (done or {}).get("at", str(r.last_mention) if r.last_mention is not None else ""),
                     "Status": status, "Note": (done or {}).get("note", ""), "ARR": r.arr_usd,
                     "Risk": r.risk_type})
    return pd.DataFrame(rows)
