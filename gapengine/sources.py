"""Load mock sources and normalize them into one feedback schema.

In production each loader would be replaced by data from the existing platform (call recordings, ticketing,
the product feedback portal, email) feeding the same schema."""
from pathlib import Path

import pandas as pd

from .config import DATA_DIR

FEEDBACK_COLUMNS = ["source_id", "channel", "account_id", "date", "text"]


def load_accounts(data_dir: Path = DATA_DIR) -> pd.DataFrame:
    return normalize_accounts(pd.read_csv(data_dir / "accounts.csv", dtype={"account_id": str}))


CRM_RISKS = ["none", "churn_risk", "downsell_risk", "churn_requested"]


def normalize_accounts(df: pd.DataFrame) -> pd.DataFrame:
    """Coerce types so edited CRM data (from the app) behaves like source data."""
    df = df.copy()
    df["renewal_date"] = pd.to_datetime(df["renewal_date"], errors="coerce").dt.date
    arr = pd.to_numeric(df["arr_usd"], errors="coerce")
    df["arr_missing"] = arr.isna() | (arr <= 0)
    df["arr_usd"] = arr.fillna(0)
    df["health_score"] = pd.to_numeric(df["health_score"], errors="coerce").fillna(50)
    df["strategic"] = df["strategic"].astype(str).str.lower().isin(["true", "1", "yes"])
    if "crm_risk" not in df.columns:
        df["crm_risk"] = "none"
    df["crm_risk"] = df["crm_risk"].fillna("none").astype(str).str.strip().replace("", "none")
    df.loc[~df["crm_risk"].isin(CRM_RISKS), "crm_risk"] = "none"
    if "lifecycle_stage" not in df.columns:
        df["lifecycle_stage"] = "live"
    df["lifecycle_stage"] = df["lifecycle_stage"].fillna("live").astype(str).str.strip().replace("", "live")
    if "go_live_date" not in df.columns:
        df["go_live_date"] = None
    df["go_live_date"] = pd.to_datetime(df["go_live_date"], errors="coerce").dt.date
    return df.dropna(subset=["renewal_date"])


def load_crm_records(data_dir: Path = DATA_DIR) -> pd.DataFrame:
    """Product feedback records that already exist in the CRM (one per customer need)."""
    f = data_dir / "crm_feedback_records.csv"
    return pd.read_csv(f).fillna("") if f.exists() else pd.DataFrame(
        columns=["record_id", "title", "product_area", "description"])


def load_crm_votes(data_dir: Path = DATA_DIR) -> pd.DataFrame:
    """Votes CSMs already logged by hand: one per account per record."""
    f = data_dir / "crm_feedback_votes.csv"
    return pd.read_csv(f, dtype={"account_id": str}).fillna("") if f.exists() else pd.DataFrame(
        columns=["record_id", "account_id", "date", "use_case", "business_impact"])


def registry_from_records(records: pd.DataFrame) -> list[dict]:
    """The CRM records seed the gap registry, so findings attach to existing records first."""
    return [{"gap_id": r.record_id, "name": r.title, "description": r.description, "product_area": r.product_area}
            for r in records.itertuples()]


def load_usage(data_dir: Path = DATA_DIR) -> pd.DataFrame:
    return pd.read_csv(data_dir / "usage.csv", dtype={"account_id": str})


def load_catalog(data_dir: Path = DATA_DIR) -> pd.DataFrame:
    df = pd.read_csv(data_dir / "product_catalog.csv").fillna("")
    if "status" not in df.columns:
        df["status"] = "available"
    return df


def load_labels(data_dir: Path = DATA_DIR) -> pd.DataFrame:
    df = pd.read_csv(data_dir / "labels.csv", dtype=str).fillna("")
    return df


def load_feedback(data_dir: Path = DATA_DIR) -> pd.DataFrame:
    """Normalize the four channels into: source_id, channel, account_id, date, text."""
    calls = pd.read_csv(data_dir / "calls.csv", dtype=str)
    tickets = pd.read_csv(data_dir / "tickets.csv", dtype=str)
    feedback = pd.read_csv(data_dir / "product_feedback.csv", dtype=str)
    emails = pd.read_csv(data_dir / "emails.csv", dtype=str)

    frames = [
        pd.DataFrame({
            "source_id": calls["call_id"], "channel": "Call transcript",
            "account_id": calls["account_id"], "date": calls["date"],
            "text": calls["transcript"],
        }),
        pd.DataFrame({
            "source_id": tickets["ticket_id"], "channel": "Support ticket",
            "account_id": tickets["account_id"], "date": tickets["date"],
            "text": tickets["subject"] + ". " + tickets["description"],
        }),
        pd.DataFrame({
            "source_id": feedback["feedback_id"], "channel": "Product feedback",
            "account_id": feedback["account_id"], "date": feedback["date"],
            "text": feedback["title"] + ". " + feedback["details"],
        }),
        pd.DataFrame({
            "source_id": emails["email_id"], "channel": "Email",
            "account_id": emails["account_id"], "date": emails["date"],
            "text": emails["subject"] + ". " + emails["body"],
        }),
    ]
    df = pd.concat(frames, ignore_index=True)
    return validate_feedback(df)


def validate_feedback(df: pd.DataFrame) -> pd.DataFrame:
    """Basic data-quality checks. Bad rows are dropped and reported, not silently used."""
    df = df.copy()
    for col in FEEDBACK_COLUMNS:
        if col not in df.columns:
            df[col] = ""
    df = df[FEEDBACK_COLUMNS]
    df["text"] = df["text"].fillna("").astype(str).str.strip()
    df["account_id"] = df["account_id"].fillna("").astype(str).str.strip()
    df["source_id"] = df["source_id"].fillna("").astype(str).str.strip()
    df["date"] = pd.to_datetime(df["date"], errors="coerce").dt.date
    return df.reset_index(drop=True)


def data_quality_report(feedback: pd.DataFrame, accounts: pd.DataFrame) -> list[dict]:
    issues = []
    known = set(accounts["account_id"])
    for _, r in feedback.iterrows():
        if not r["text"]:
            issues.append({"source_id": r["source_id"], "issue": "Empty text: skipped"})
        if r["account_id"] not in known:
            issues.append({"source_id": r["source_id"], "issue": f"Unknown account '{r['account_id']}': excluded from impact"})
        if pd.isna(r["date"]):
            issues.append({"source_id": r["source_id"], "issue": "Invalid date: excluded from recency"})
    txt = feedback[feedback["text"] != ""]
    for sid in txt.loc[txt.duplicated("text", keep="first"), "source_id"]:
        issues.append({"source_id": sid, "issue": "Duplicate content (same text as another record): counted once"})
    dupes = feedback[feedback.duplicated("source_id", keep=False)]
    for sid in sorted(set(dupes["source_id"])):
        issues.append({"source_id": sid, "issue": "Duplicate source ID: first occurrence kept"})
    return issues


def _csv(name, data_dir, cols, **kw):
    f = data_dir / name
    return pd.read_csv(f, **kw).fillna("") if f.exists() else pd.DataFrame(columns=cols)


def load_module_arr(data_dir: Path = DATA_DIR) -> pd.DataFrame:
    df = _csv("module_arr.csv", data_dir, ["account_id", "module", "arr_usd"], dtype={"account_id": str})
    df["arr_usd"] = pd.to_numeric(df["arr_usd"], errors="coerce").fillna(0)
    return df


RISK_COLS = ["risk_id", "account_id", "scope", "module", "outcome", "severity", "status", "created", "note"]


def load_risks(data_dir: Path = DATA_DIR) -> pd.DataFrame:
    """Open risk records in the CRM. Several per account are possible.
    scope: account (churn) | module (downsell). outcome: renewal | go_live | adoption | expansion."""
    return _csv("crm_risks.csv", data_dir, RISK_COLS, dtype=str)


def load_feature_requests(data_dir: Path = DATA_DIR) -> pd.DataFrame:
    return _csv("crm_feature_requests.csv", data_dir, ["fr_id", "record_id", "title", "status"], dtype=str)


def load_decisions(data_dir: Path = DATA_DIR) -> pd.DataFrame:
    return _csv("product_decisions.csv", data_dir, ["gap_id", "status", "note", "owner", "effort", "target_date"], dtype=str)


def load_incoming(data_dir: Path = DATA_DIR) -> pd.DataFrame:
    """Signals that arrived after the last run: processed when someone presses Run analysis."""
    f = data_dir / "incoming_batch.csv"
    return validate_feedback(pd.read_csv(f, dtype=str)) if f.exists() else validate_feedback(pd.DataFrame())


def crm_risk_flag(accounts: pd.DataFrame, risks: pd.DataFrame) -> pd.DataFrame:
    """Account-level summary of open risk records (most severe type wins), kept for the scoring rules."""
    acc = accounts.copy()
    if risks.empty:
        return acc
    open_r = risks[risks["status"].str.lower().eq("open")]
    acct = set(open_r.loc[open_r["scope"] == "account", "account_id"])
    mod = set(open_r.loc[open_r["scope"] == "module", "account_id"])
    acc["crm_risk"] = ["churn_risk" if a in acct else ("downsell_risk" if a in mod else c)
                       for a, c in zip(acc["account_id"], acc["crm_risk"])]
    return acc
