"""Rules: enrich findings with CRM, risk and usage data, and quantify commercial impact.

No AI here on purpose: money must be transparent, deterministic and auditable.

Definitions (used the same way in the UI, the docs and the deck):
- Impacted ARR: gross ARR of unique accounts affected by the gap (each account once per gap).
- Impacted ARR at risk: exposed ARR tied to an active risk. Account risk exposes the account's ARR;
  module risk (downsell) or a contraction signal exposes only the relevant module's ARR.
- Impacted ARR not at risk: Impacted ARR minus Impacted ARR at risk.
- Revenue at risk (estimate): exposed ARR x risk probability x gap contribution, for at-risk accounts."""
from datetime import date, timedelta

import numpy as np
import pandas as pd

SEV_RANK = {"nice_to_have": 1, "workaround": 2, "blocker": 3}
SIGNAL_RANK = {"none": 0, "contraction": 1, "churn": 2}
CONTRIB_RANK = {"mention_only": 0, "supporting_factor": 1, "material_contributor": 2, "primary_driver": 3}
CONF_RANK = {"low": 0, "medium": 1, "high": 2}
OUTCOME_RANK = {"none": 0, "adoption": 1, "expansion": 2, "renewal": 3, "go_live": 4}
RISK_TYPES = ["Churn", "Downsell", "Contraction", "Go-live"]


def renewal_factor(days: int, settings: dict) -> float:
    for band in settings["risk"]["renewal_factor"]:
        if days <= band["max_days"]:
            return float(band["factor"])
    return float(settings["risk"]["renewal_factor"][-1]["factor"])


def health_factor(health: float, settings: dict) -> float:
    h = settings["risk"]["health_factor"]
    if health < h["low_below"]:
        return float(h["low"])
    if health > h["high_above"]:
        return float(h["high"])
    return float(h["mid"])


def adoption_factor(usage_trend: str, module_usage_pct, settings: dict) -> float:
    """Behavioral signal: declining usage, or low adoption of the module the gap sits in."""
    r = settings["risk"]
    low_module = module_usage_pct is not None and not pd.isna(module_usage_pct) \
        and float(module_usage_pct) < float(r["low_module_usage_pct"])
    return float(r["adoption_factor"]) if (str(usage_trend) == "declining" or low_module) else 1.0


def risk_weight(severity: str, signal: str, days_to_renewal: int, health: float, settings: dict,
                usage_trend: str = "stable", module_usage_pct=None, crm_risk: str = "none") -> float:
    """Risk probability (0..1): severity x timing x health x explicit signal x adoption x open CRM risk."""
    r = settings["risk"]
    w = (r["severity_base"][severity] * renewal_factor(days_to_renewal, settings)
         * health_factor(health, settings) * float(r["signal_boost"][signal])
         * adoption_factor(usage_trend, module_usage_pct, settings)
         * float(r.get("crm_risk_factor", {}).get(crm_risk, 1.0)))
    return round(min(w, r["max_weight"]), 4)


def exposure(arr: float, signal: str, settings: dict) -> float:
    """Kept for compatibility: a contraction threatens part of the contract, churn all of it."""
    return arr * float(settings["risk"]["contraction_share"]) if signal == "contraction" else arr


def classify_risk(acc_risks: pd.DataFrame, module: str, signal: str, implementing: bool, severity: str):
    """Returns (risk_type, scope, risk_module) for one account and gap. Most severe wins:
    Churn (account risk or said so) > Downsell (module risk on this module) > Contraction (said they'd drop
    a module or seats, not yet in the CRM) > Go-live (the gap blocks an account that is still implementing)."""
    if signal == "churn" or (not acc_risks.empty and (acc_risks["scope"] == "account").any()):
        return "Churn", "account", ""
    mod = acc_risks[(acc_risks["scope"] == "module") & (acc_risks["module"] == module)] if not acc_risks.empty else acc_risks
    if not mod.empty:
        return "Downsell", "module", module
    if signal == "contraction":
        return "Contraction", "module", module
    if implementing and severity == "blocker":
        return "Go-live", "account", ""
    return "", "", ""


def account_gap_table(findings: pd.DataFrame, accounts: pd.DataFrame, usage: pd.DataFrame,
                      gaps: pd.DataFrame, settings: dict, today: date, risks: pd.DataFrame | None = None,
                      module_arr: pd.DataFrame | None = None, contribution_overrides: dict | None = None) -> pd.DataFrame:
    """One row per (gap, account): several signals from one account support one vote, never counted twice."""
    if findings.empty:
        return pd.DataFrame()
    f = findings[findings["account_id"].isin(accounts["account_id"])].copy()
    if f.empty:
        return pd.DataFrame()
    for col, default in [("gap_contribution", "material_contributor"), ("risk_outcome", "none"), ("confidence", "medium")]:
        if col not in f.columns:
            f[col] = default
        f[col] = f[col].fillna(default)
    f["sev_rank"] = f["severity"].map(SEV_RANK)
    f["sig_rank"] = f["commercial_signal"].map(SIGNAL_RANK).fillna(0)
    f["con_rank"] = f["gap_contribution"].map(CONTRIB_RANK).fillna(2)
    f["out_rank"] = f["risk_outcome"].map(OUTCOME_RANK).fillna(0)
    grouped = f.groupby(["gap_id", "account_id"]).agg(
        severity_rank=("sev_rank", "max"),
        signal_rank=("sig_rank", "max"),
        contribution_rank=("con_rank", "max"),
        outcome_rank=("out_rank", "max"),
        mentions=("finding_id", "count"),
        channels=("channel", lambda s: ", ".join(sorted(set(s)))),
        last_mention=("date", "max"),
    ).reset_index()
    inv = lambda d: {v: k for k, v in d.items()}
    grouped["severity"] = grouped["severity_rank"].map(inv(SEV_RANK))
    grouped["commercial_signal"] = grouped["signal_rank"].map(inv(SIGNAL_RANK))
    grouped["gap_contribution"] = grouped["contribution_rank"].map(inv(CONTRIB_RANK))
    grouped["risk_outcome"] = grouped["outcome_rank"].map(inv(OUTCOME_RANK))
    for k, v in (contribution_overrides or {}).items():
        g, a = k.split("|", 1)
        grouped.loc[(grouped["gap_id"] == g) & (grouped["account_id"] == a), "gap_contribution"] = v

    grouped = grouped.join(accounts.set_index("account_id"), on="account_id")
    if "arr_missing" not in grouped.columns:
        grouped["arr_missing"] = False
    area = gaps.set_index("gap_id")["product_area"] if not gaps.empty else pd.Series(dtype=str)
    grouped["module"] = grouped["gap_id"].map(area)
    u = usage.set_index(["account_id", "module"])["active_user_pct_30d"]
    grouped["module_usage_pct"] = [u.get((a, m)) for a, m in zip(grouped["account_id"], grouped["module"])]

    grouped["days_to_renewal"] = grouped["renewal_date"].apply(lambda d: (d - today).days)
    impl = grouped.get("lifecycle_stage", pd.Series("live", index=grouped.index)).eq("implementation") \
        & grouped.get("go_live_date", pd.Series(None, index=grouped.index)).notna()
    grouped["implementing"] = impl
    grouped["at_stake"] = impl.map({True: "Go-live", False: "Renewal"})
    grouped["days_at_stake"] = [((g - today).days if i else d) for i, g, d in
                                zip(impl, grouped.get("go_live_date", [None] * len(grouped)), grouped["days_to_renewal"])]

    risks = risks if risks is not None and not risks.empty else pd.DataFrame(columns=["account_id", "scope", "module", "status"])
    open_r = risks[risks["status"].astype(str).str.lower().eq("open")] if not risks.empty else risks
    marr = (module_arr.set_index(["account_id", "module"])["arr_usd"]
            if module_arr is not None and not module_arr.empty else pd.Series(dtype=float))
    rows = []
    for r in grouped.itertuples():
        acc_r = open_r[open_r["account_id"] == r.account_id] if not open_r.empty else open_r
        rt, scope, rmod = classify_risk(acc_r, r.module, r.commercial_signal, bool(r.implementing), r.severity)
        if rt in ("Downsell", "Contraction"):
            m_arr = marr.get((r.account_id, rmod))
            exposed = float(m_arr) if m_arr is not None and not pd.isna(m_arr) and m_arr > 0 \
                else r.arr_usd * float(settings["risk"]["contraction_share"])
        elif rt:
            exposed = float(r.arr_usd)
        else:
            exposed = 0.0
        rows.append((rt, scope, rmod, exposed))
    grouped["risk_type"], grouped["risk_scope"], grouped["risk_module"], grouped["arr_exposed"] = map(list, zip(*rows))
    grouped["at_risk"] = grouped["risk_type"].ne("")
    grouped["risk_probability"] = grouped.apply(
        lambda r: risk_weight(r["severity"], r["commercial_signal"], r["days_at_stake"], r["health_score"],
                              settings, r["usage_trend"], r["module_usage_pct"], r.get("crm_risk", "none")), axis=1)
    grouped["risk_weight"] = grouped["risk_probability"]
    cf = settings["risk"].get("contribution_factor", {"primary_driver": 1.0, "material_contributor": 0.6,
                                                     "supporting_factor": 0.3, "mention_only": 0.1})
    grouped["contribution_factor"] = grouped["gap_contribution"].map(cf).fillna(0.6)
    grouped["revenue_at_risk"] = (grouped["arr_exposed"] * grouped["risk_probability"]
                                  * grouped["contribution_factor"]).round(0)
    low = float(settings["risk"]["low_module_usage_pct"])
    grouped["adoption_impact"] = grouped["usage_trend"].eq("declining") | \
        pd.to_numeric(grouped["module_usage_pct"], errors="coerce").fillna(100).lt(low)
    return grouped


def trend(dates: pd.Series, today: date, recent_days: int = 60, prior_days: int = 120) -> str:
    d = pd.to_datetime(pd.Series(dates), errors="coerce").dt.date.dropna()
    recent = sum(1 for x in d if 0 <= (today - x).days <= recent_days)
    prior = sum(1 for x in d if recent_days < (today - x).days <= recent_days + prior_days)
    r_rate, p_rate = recent / recent_days, prior / prior_days
    if recent >= 2 and (prior == 0 or r_rate > 1.25 * p_rate):
        return "Rising"
    if prior and r_rate < 0.75 * p_rate:
        return "Falling"
    return "Stable"


def gap_metrics(table: pd.DataFrame, findings: pd.DataFrame, settings: dict, today: date) -> pd.DataFrame:
    """Aggregate per gap."""
    if table.empty:
        return pd.DataFrame()
    recent_cut = today - timedelta(days=int(settings["recency_days"]))
    f = findings.copy()
    if "confidence" not in f.columns:
        f["confidence"] = "medium"
    f["recent"] = f["date"].apply(lambda d: bool(d) and not pd.isna(d) and d >= recent_cut)
    f["conf_rank"] = f["confidence"].map(CONF_RANK).fillna(1)
    per_gap_f = f.groupby("gap_id").agg(
        mentions=("finding_id", "count"),
        distinct_sources=("channel", "nunique"),
        recency_share=("recent", "mean"),
        first_seen=("date", "min"),
        last_seen=("date", "max"),
        max_signal_confidence=("conf_rank", "max"),
    )
    per_gap_f["trend"] = f.groupby("gap_id")["date"].apply(lambda s: trend(s, today))
    t = table.copy()
    t["arr_at_risk"] = t["arr_exposed"].where(t["at_risk"], 0)
    logged = t["logged_in_crm"] if "logged_in_crm" in t.columns else pd.Series(False, index=t.index)
    t["unlogged_arr_at_risk"] = t["arr_at_risk"].where(~logged, 0)
    t["is_logged"] = logged.astype(int)
    for rt in RISK_TYPES:
        t[f"arr_{rt.lower().replace('-', '_')}"] = t["arr_exposed"].where(t["risk_type"] == rt, 0)
    t["rar_churn"] = t["revenue_at_risk"].where(t["risk_type"] == "Churn", 0)
    t["rar_contraction"] = t["revenue_at_risk"].where(t["risk_type"].isin(["Downsell", "Contraction"]), 0)
    t["renewal_soon"] = t["days_at_stake"].le(90)
    t["expansion_blocked"] = t["risk_outcome"].eq("expansion")
    per_gap = t.groupby("gap_id").agg(
        affected_accounts=("account_id", "nunique"),
        affected_arr=("arr_usd", "sum"),
        arr_at_risk=("arr_at_risk", "sum"),
        unlogged_arr_at_risk=("unlogged_arr_at_risk", "sum"),
        votes_in_crm=("is_logged", "sum"),
        revenue_at_risk=("revenue_at_risk", "sum"),
        arr_churn=("arr_churn", "sum"),
        arr_downsell=("arr_downsell", "sum"),
        arr_contraction=("arr_contraction", "sum"),
        arr_go_live=("arr_go_live", "sum"),
        rar_churn=("rar_churn", "sum"),
        rar_contraction=("rar_contraction", "sum"),
        avg_severity=("severity_rank", "mean"),
        strategic_accounts=("strategic", "sum"),
        churn_signals=("commercial_signal", lambda s: int((s == "churn").sum())),
        contraction_signals=("commercial_signal", lambda s: int((s == "contraction").sum())),
        renewing_90d=("renewal_soon", "sum"),
        adoption_accounts=("adoption_impact", "sum"),
        expansion_blocked=("expansion_blocked", "sum"),
        missing_arr_accounts=("arr_missing", "sum"),
        segments=("segment", lambda s: ", ".join(sorted(set(s)))),
    )
    out = per_gap.join(per_gap_f).reset_index()
    out["arr_not_at_risk"] = out["affected_arr"] - out["arr_at_risk"]
    out["strategic_share"] = out["strategic_accounts"] / out["affected_accounts"]
    out["renewal_share"] = out["renewing_90d"] / out["affected_accounts"]
    out["adoption_share"] = out["adoption_accounts"] / out["affected_accounts"]
    out["confidence"] = out.apply(confidence, axis=1)
    return out


def confidence(r) -> str:
    """Corroboration: independent accounts and channels behind the gap, capped by the clearest evidence."""
    if r.get("max_signal_confidence", 2) == 0:
        return "Low"
    if r["affected_accounts"] >= 3 and r["distinct_sources"] >= 2:
        return "High"
    if r["affected_accounts"] >= 2 or r["distinct_sources"] >= 2:
        return "Medium"
    return "Low"


def segment_view(table: pd.DataFrame) -> pd.DataFrame:
    if table.empty:
        return pd.DataFrame()
    return table.pivot_table(index="gap_id", columns="segment", values="arr_usd", aggfunc="sum", fill_value=0)


def portfolio_revenue_at_risk(table: pd.DataFrame) -> float:
    """Each account counted once, at its highest revenue at risk across all gaps (no double counting)."""
    if table.empty:
        return 0.0
    return float(table.groupby("account_id")["revenue_at_risk"].max().sum())


def portfolio_arr_at_risk(table: pd.DataFrame, unlogged_only: bool = False) -> float:
    """Unique at-risk accounts tied to product gaps, at their largest exposure. unlogged_only: no vote logged."""
    if table.empty:
        return 0.0
    t = table[table["at_risk"]]
    if unlogged_only:
        t = t[~t["logged_in_crm"]]
    return float(t.groupby("account_id")["arr_exposed"].max().sum())


def portfolio_affected_arr(table: pd.DataFrame) -> float:
    if table.empty:
        return 0.0
    return float(table.groupby("account_id")["arr_usd"].first().sum())


def portfolio_risk_breakdown(table: pd.DataFrame) -> dict:
    """Exposed ARR by risk type, each account counted once at its most severe type."""
    out = {rt: 0.0 for rt in RISK_TYPES}
    if table.empty:
        return out
    t = table[table["risk_type"] != ""].copy()
    t["_o"] = t["risk_type"].map({rt: i for i, rt in enumerate(RISK_TYPES)})
    t = t.sort_values(["_o", "arr_exposed"], ascending=[True, False]).drop_duplicates("account_id")
    for rt, v in t.groupby("risk_type")["arr_exposed"].sum().items():
        out[rt] = float(v)
    return out


def log_norm(s: pd.Series) -> pd.Series:
    """Log normalization so one very large account cannot dominate the ranking."""
    v = np.log1p(s.clip(lower=0).astype(float))
    mx = v.max()
    return v / mx if mx and mx > 0 else v * 0
