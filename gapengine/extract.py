"""Step 1 (AI): classify each feedback item and extract product-gap findings with evidence.

Guardrail: an evidence quote must exist verbatim in the source text ("no evidence, no finding")."""
import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from .llm import LLMClient, LLMError, call_with_validation
from .prompts import (CLASSES, CONFIDENCE, CONTRIBUTIONS, EXTRACTION_SCHEMA, EXTRACTION_SYSTEM, EXTRACTION_USER,
                      MODULES, OUTCOMES, SEVERITIES, SIGNALS)

DEFAULT_CONTRIBUTION = {"blocker": "primary_driver", "workaround": "material_contributor",
                        "nice_to_have": "supporting_factor"}


def _norm(s: str) -> str:
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", s).strip().lower().strip(" .,\"'")


def quote_in_text(quote: str, text: str) -> bool:
    q = _norm(quote)
    return bool(q) and len(q) >= 8 and q in _norm(text)


def catalog_text(catalog: pd.DataFrame) -> str:
    return "\n".join(f"- {r.capability_id} [{r.module}] ({r.status}) {r.capability}: {r.description}"
                     for r in catalog.itertuples())


def cache_key(text: str, model: str, prompt_version: str, catalog_str: str) -> str:
    raw = json.dumps([text, model, prompt_version, catalog_str], ensure_ascii=False)
    return hashlib.sha256(raw.encode()).hexdigest()[:24]


def _validate_shape(out: dict) -> list[str]:
    errs = []
    if out.get("classification") not in CLASSES:
        errs.append(f"classification must be one of {CLASSES}")
    for i, f in enumerate(out.get("findings") or []):
        if f.get("severity") not in SEVERITIES:
            errs.append(f"finding {i}: severity must be one of {SEVERITIES}")
        if f.get("product_area") not in MODULES:
            errs.append(f"finding {i}: product_area must be one of {MODULES}")
        if f.get("commercial_signal") not in SIGNALS:
            errs.append(f"finding {i}: commercial_signal must be one of {SIGNALS}")
        if not str(f.get("gap_statement", "")).strip():
            errs.append(f"finding {i}: empty gap_statement")
    return errs


def extract_item(client: LLMClient, row: dict, model: str, system: str, roadmap_ids: set = frozenset()) -> dict:
    """Returns a normalized extraction record for one feedback item."""
    def validate(out):
        errs = _validate_shape(out)
        bad_rm = [f.get("roadmap_capability_id") for f in out.get("findings") or []
                  if f.get("roadmap_capability_id") and f.get("roadmap_capability_id") not in roadmap_ids]
        if bad_rm:
            errs.append(f"roadmap_capability_id must be a planned/by_design catalog ID or null. Got: {bad_rm}")
        bad_quotes = [f.get("evidence_quote", "") for f in out.get("findings") or []
                      if not quote_in_text(f.get("evidence_quote", ""), row["text"])]
        if bad_quotes:
            errs.append("evidence_quote must be copied verbatim from the text. Not found: "
                        + " | ".join(bad_quotes))
        return errs

    out, problems = call_with_validation(
        client, validate, retries=1, model=model, system=system,
        user=EXTRACTION_USER.format(**row), tool_name="record_feedback_analysis",
        schema=EXTRACTION_SCHEMA, max_tokens=1500)

    record = {"source_id": row["source_id"], "status": "ok", "problems": [],
              "classification": None, "rationale": "", "matched_capability_id": None, "findings": []}
    if out is None:
        # Second chance: keep the shape-valid parts, drop findings whose evidence is not verifiable.
        record["status"] = "quarantined"
        record["problems"] = problems
        return record

    record["classification"] = out["classification"]
    record["rationale"] = out.get("rationale", "")
    record["matched_capability_id"] = out.get("matched_capability_id")
    if out["classification"] == "product_gap":
        record["findings"] = [
            {**{k: f[k] for k in ["gap_statement", "product_area", "severity", "commercial_signal", "evidence_quote"]},
             "roadmap_capability_id": f.get("roadmap_capability_id") or None,
             "use_case": str(f.get("use_case", "")).strip(),
             "current_workaround": str(f.get("current_workaround", "")).strip(),
             "business_impact_note": str(f.get("business_impact_note", "")).strip(),
             "risk_outcome": f.get("risk_outcome") if f.get("risk_outcome") in OUTCOMES else "none",
             "gap_contribution": f.get("gap_contribution") if f.get("gap_contribution") in CONTRIBUTIONS
             else DEFAULT_CONTRIBUTION.get(f["severity"], "material_contributor"),
             "confidence": f.get("confidence") if f.get("confidence") in CONFIDENCE else "medium"}
            for f in out.get("findings") or []
        ]
        if not record["findings"]:
            record["status"] = "needs_review"
            record["problems"] = ["Classified as product_gap but no verifiable evidence"]
    return record


def run_extraction(client: LLMClient, feedback: pd.DataFrame, catalog: pd.DataFrame,
                   model: str, prompt_version: str, cache: dict, max_workers: int = 4,
                   progress=None) -> tuple[list[dict], int]:
    """Extract all items, reusing cached results for unchanged text. Returns (records, n_ai_calls)."""
    cat = catalog_text(catalog)
    system = EXTRACTION_SYSTEM.format(catalog=cat)
    roadmap_ids = set(catalog.loc[catalog["status"].isin(["planned", "by_design"]), "capability_id"])
    rows = feedback.to_dict("records")
    keys = [cache_key(r["text"], model, prompt_version, cat) for r in rows]
    todo = [(r, k) for r, k in zip(rows, keys) if k not in cache and r["text"]]

    def work(pair):
        r, k = pair
        return k, extract_item(client, r, model, system, roadmap_ids)

    if todo and client is None:
        raise LLMError(f"{len(todo)} new or changed feedback item(s) need the AI step: add an API key to run it.")
    done = 0
    if todo:
        with ThreadPoolExecutor(max_workers=max_workers) as ex:
            for k, rec in ex.map(work, todo):
                if rec["status"] != "quarantined":   # never cache failures
                    cache[k] = rec
                else:
                    cache[f"failed:{k}"] = rec
                done += 1
                if progress:
                    progress(done, len(todo))

    records = []
    for r, k in zip(rows, keys):
        rec = cache.get(k) or cache.get(f"failed:{k}") or {
            "source_id": r["source_id"], "status": "skipped", "problems": ["Empty text"],
            "classification": None, "rationale": "", "matched_capability_id": None, "findings": []}
        rec = dict(rec)
        rec["source_id"] = r["source_id"]   # same text under a new ID still maps correctly
        records.append(rec)
    return records, len(todo)
