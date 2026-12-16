"""Step 4 (rules): transparent priority score with editable weights."""
import pandas as pd

COMPONENTS = {
    "revenue_at_risk": "Revenue at risk",
    "affected_arr": "Impacted ARR",
    "account_breadth": "Account breadth",
    "renewal_urgency": "Renewal urgency",
    "adoption_impact": "Adoption impact",
    "strategic_reach": "Strategic reach",
    "evidence_strength": "Evidence strength",
}


def _norm(s: pd.Series) -> pd.Series:
    mx = s.max()
    return s / mx if mx and mx > 0 else s * 0


def score_gaps(metrics: pd.DataFrame, weights: dict) -> pd.DataFrame:
    """Resonance Score (0-100): priority based on customer and commercial impact. Every point is explainable."""
    from .impact import log_norm
    if metrics.empty:
        return metrics
    m = metrics.copy()
    conf = m["confidence"].map({"High": 1.0, "Medium": 0.6, "Low": 0.2}).fillna(0.5)
    comp = pd.DataFrame({
        "revenue_at_risk": log_norm(m["revenue_at_risk"]),
        "affected_arr": log_norm(m["affected_arr"]),
        "account_breadth": _norm(m["affected_accounts"]),
        "renewal_urgency": m["renewal_share"].fillna(0),
        "adoption_impact": m["adoption_share"].fillna(0),
        "strategic_reach": m["strategic_share"].fillna(0),
        "evidence_strength": ((m["distinct_sources"] / 4).clip(upper=1) * 0.5 + conf * 0.5),
    })
    total_w = sum(weights.get(k, 0) for k in COMPONENTS) or 1
    for k in COMPONENTS:
        m[f"c_{k}"] = (comp[k] * weights.get(k, 0) / total_w * 100).round(1)
    m["priority_score"] = m[[f"c_{k}" for k in COMPONENTS]].sum(axis=1).round(0)
    m["resonance"] = m["priority_score"].astype(int)
    m = m.sort_values(["priority_score", "revenue_at_risk"], ascending=False).reset_index(drop=True)
    m["rank"] = range(1, len(m) + 1)
    m["next_action"] = m.apply(next_action, axis=1)
    return m


def next_action(r) -> str:
    """Rule-based recommendation. Deliberately simple and explainable."""
    status = r.get("roadmap_status", "New gap")
    if r.get("expansion_blocked", 0) and status not in ("Planned", "By design"):
        return ("Product: an expansion is on hold behind this gap. Size it and share a timeline. "
                "CS: keep the expansion opportunity warm with the account's sponsor.")
    if status == "Planned":
        return (f"CS: share the timeline ({r.get('roadmap_note', '')}) with the {int(r['affected_accounts'])} affected "
                f"account(s) and log their use cases. Product: check that the release lands before the "
                f"{int(r['renewing_90d'])} renewal(s) due within 90 days; the evidence can shape scope.")
    if status == "By design":
        return ("CS: explain the design rationale and offer the supported workflow. Product: this decision carries "
                "revenue at risk; revisit only if the evidence keeps growing.")
    signals = r["churn_signals"] + r.get("contraction_signals", 0)
    if r["renewing_90d"] > 0 and (signals > 0 or r["avg_severity"] >= 2.5):
        return (f"Product: scope a fix or interim solution now. CS: proactive outreach to the "
                f"{int(r['renewing_90d'])} account(s) renewing within 90 days, with a workaround and timeline.")
    if r.get("contraction_signals", 0) > 0:
        return ("CS: contraction risk. Protect the module with a workaround plan and an exec sponsor call. "
                "Product: confirm timeline for the affected module.")
    if r["affected_accounts"] >= 3:
        return "Product: add to roadmap discovery and validate the need with the affected accounts."
    if r["affected_accounts"] == 1:
        return "Monitor: single account so far. CS to collect more evidence before escalating."
    return "Product: review in the next joint CS and Product prioritization."
