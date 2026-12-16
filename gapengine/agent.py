"""Gap Brief agent: the one place in V1 where an agent earns its keep.

The core pipeline is a fixed workflow (predictable, testable, cheap). Writing a brief for a
specific gap is open-ended: the agent decides what to look up (evidence, accounts, usage,
catalog) before writing. It is deliberately bounded:
  - read-only tools over data the pipeline already produced (least privilege)
  - a hard step limit
  - output validated in code (cited sources and accounts must exist)
  - no customer-facing output: a human reads, edits and decides."""
import hashlib
import json

import pandas as pd

from .llm import LLMError

MAX_STEPS = 8

SYSTEM = """You prepare a short decision brief about one product gap for a HiBob Product Manager and the CSMs
of the affected accounts. Use the tools to look up what you need before writing: the gap overview, the customer
evidence, the affected accounts, and the capabilities catalog (to check whether part of the need already exists
or is planned).

Rules:
- Use only facts returned by the tools. Never invent numbers, quotes, accounts or dates.
- Money figures must be copied from tool results.
- If part of the need is already covered by an available capability, say so (that part is enablement, not a gap).
- Be concise and specific. Neutral, professional English.
- Finish by calling submit_brief exactly once."""

TOOLS = [
    {"name": "get_gap_overview", "description": "Metrics for the gap: accounts, mentions, affected ARR, revenue at risk "
     "(total, churn, downsell/contraction), renewals within 90 days, segments, confidence, roadmap status.",
     "input_schema": {"type": "object", "properties": {}, "required": []}},
    {"name": "get_evidence", "description": "Verbatim customer quotes for the gap, with account, channel, date, "
     "source ID, severity, commercial signal, use case, current workaround and business impact.",
     "input_schema": {"type": "object", "properties": {}, "required": []}},
    {"name": "get_accounts", "description": "CRM and usage context for each affected account: ARR, days to renewal, "
     "health, usage trend, usage of the affected module, CSM, revenue at risk.",
     "input_schema": {"type": "object", "properties": {}, "required": []}},
    {"name": "search_catalog", "description": "Search the capabilities catalog (available, planned, by design).",
     "input_schema": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}},
    {"name": "submit_brief", "description": "Submit the final brief.",
     "input_schema": {"type": "object", "properties": {
         "product_brief": {"type": "object", "properties": {
             "problem": {"type": "string", "description": "The underlying customer need, 1-2 sentences."},
             "who_is_affected": {"type": "string"},
             "evidence_strength": {"type": "string", "description": "How strong and independent the evidence is."},
             "commercial_impact": {"type": "string", "description": "Copied figures only."},
             "already_covered": {"type": "string", "description": "What part, if any, existing or planned capabilities cover."},
             "recommendation": {"type": "string"},
             "open_questions": {"type": "array", "items": {"type": "string"}}},
             "required": ["problem", "who_is_affected", "evidence_strength", "commercial_impact",
                          "already_covered", "recommendation", "open_questions"]},
         "cs_talking_points": {"type": "array", "items": {"type": "object", "properties": {
             "account": {"type": "string"}, "csm": {"type": "string"}, "talking_point": {"type": "string"}},
             "required": ["account", "csm", "talking_point"]}},
         "sources_used": {"type": "array", "items": {"type": "string"}}},
         "required": ["product_brief", "cs_talking_points", "sources_used"]}},
]


def _records(df: pd.DataFrame) -> list:
    return json.loads(df.to_json(orient="records", date_format="iso"))


def build_tool_handlers(gap_id: str, res, catalog: pd.DataFrame) -> dict:
    g = res.ranked.set_index("gap_id").loc[gap_id]
    ev = res.findings[res.findings["gap_id"] == gap_id]
    acc = res.account_gap[res.account_gap["gap_id"] == gap_id]

    def overview(_):
        keys = ["gap_id", "name", "description", "product_area", "affected_accounts", "votes_in_crm", "mentions",
                "affected_arr", "arr_at_risk", "arr_not_at_risk", "unlogged_arr_at_risk", "revenue_at_risk", "arr_churn",
                "arr_downsell", "arr_contraction", "renewing_90d", "segments", "confidence", "trend", "resonance", "status",
                "roadmap_status", "roadmap_note", "roadmap_capability", "rank"]
        return {k: (g[k].item() if hasattr(g[k], "item") else g[k]) for k in keys if k in g.index}

    def evidence(_):
        cols = ["source_id", "account_id", "channel", "date", "severity", "commercial_signal", "evidence_quote",
                "use_case", "current_workaround", "business_impact_note", "risk_outcome", "gap_contribution", "confidence"]
        return _records(ev[[c for c in cols if c in ev.columns]])

    def accounts(_):
        return _records(acc[["account_name", "segment", "arr_usd", "at_stake", "days_at_stake", "health_score",
                             "usage_trend", "module_usage_pct", "crm_risk", "risk_type", "arr_exposed", "logged_in_crm", "severity",
                             "commercial_signal", "gap_contribution", "revenue_at_risk", "csm"]])

    def search(inp):
        words = [w.lower() for w in str(inp.get("query", "")).split() if len(w) > 2]
        text = (catalog["module"] + " " + catalog["capability"] + " " + catalog["description"]).str.lower()
        hit = catalog[text.apply(lambda t: any(w in t for w in words))] if words else catalog.head(0)
        return _records(hit[["capability_id", "module", "capability", "description", "status", "note"]])

    return {"get_gap_overview": overview, "get_evidence": evidence, "get_accounts": accounts,
            "search_catalog": search}


def validate_brief(brief: dict, res, gap_id: str) -> list[str]:
    errs = []
    valid_sources = set(res.findings.loc[res.findings["gap_id"] == gap_id, "source_id"])
    bad = sorted(set(brief.get("sources_used", [])) - valid_sources)
    if bad:
        errs.append(f"sources_used contains IDs that are not evidence for this gap: {bad}")
    valid_acc = set(res.account_gap.loc[res.account_gap["gap_id"] == gap_id, "account_name"])
    bad_acc = sorted({tp.get("account") for tp in brief.get("cs_talking_points", [])} - valid_acc)
    if bad_acc:
        errs.append(f"cs_talking_points mention accounts that are not affected by this gap: {bad_acc}")
    if not brief.get("sources_used"):
        errs.append("sources_used must cite at least one evidence source ID.")
    return errs


def brief_key(gap_id: str, res, model: str) -> str:
    ev = res.findings.loc[res.findings["gap_id"] == gap_id, ["finding_id", "evidence_quote"]].values.tolist()
    acc = res.account_gap.loc[res.account_gap["gap_id"] == gap_id, ["account_id", "revenue_at_risk"]].values.tolist()
    raw = json.dumps([gap_id, ev, acc, model], default=str)
    return "brief:" + hashlib.sha256(raw.encode()).hexdigest()[:24]


def run_gap_brief(client, model: str, gap_id: str, res, catalog: pd.DataFrame, cache: dict) -> dict:
    """Returns {"brief": ..., "steps": [...tool names...], "problems": [...], "ai_calls": n}."""
    key = brief_key(gap_id, res, model)
    if key in cache:
        return {**cache[key], "ai_calls": 0}
    if client is None or not hasattr(client, "chat"):
        raise LLMError("The Gap Brief agent needs an API key (Claude).")
    handlers = build_tool_handlers(gap_id, res, catalog)
    messages = [{"role": "user", "content": f"Prepare the brief for gap {gap_id}."}]
    steps, calls, retried = [], 0, False
    for _ in range(MAX_STEPS):
        blocks = client.chat(model=model, system=SYSTEM, messages=messages, tools=TOOLS, max_tokens=2500)
        calls += 1
        messages.append({"role": "assistant", "content": blocks})
        uses = [b for b in blocks if b["type"] == "tool_use"]
        if not uses:
            messages.append({"role": "user", "content": "Use the tools, then call submit_brief."})
            continue
        results = []
        for u in uses:
            steps.append(u["name"])
            if u["name"] == "submit_brief":
                errs = validate_brief(u["input"], res, gap_id)
                if not errs:
                    out = {"brief": u["input"], "steps": steps, "problems": []}
                    cache[key] = out
                    return {**out, "ai_calls": calls}
                if retried:
                    return {"brief": u["input"], "steps": steps, "problems": errs, "ai_calls": calls}
                retried = True
                results.append({"type": "tool_result", "tool_use_id": u["id"], "is_error": True,
                                "content": "Validation failed: " + " ".join(errs) + " Fix and submit again."})
            elif u["name"] in handlers:
                results.append({"type": "tool_result", "tool_use_id": u["id"],
                                "content": json.dumps(handlers[u["name"]](u.get("input") or {}), default=str)})
            else:
                results.append({"type": "tool_result", "tool_use_id": u["id"], "is_error": True,
                                "content": f"Unknown tool {u['name']}"})
        messages.append({"role": "user", "content": results})
    raise LLMError(f"The agent did not finish within {MAX_STEPS} steps.")
