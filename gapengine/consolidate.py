"""Step 2 (AI): consolidate findings from all customers into distinct product gaps.

Gaps live in a persistent registry. Each run maps findings to known gaps first and only
then opens new ones, so gap IDs (and the human decisions attached to them) stay stable
across reruns, and a gap can be tracked over time."""
import hashlib
import json
import re

from .llm import LLMClient, LLMError, call_with_validation
from .prompts import CONSOLIDATION_SCHEMA, CONSOLIDATION_SYSTEM, CONSOLIDATION_USER


def build_findings_table(records: list[dict], feedback_by_id: dict) -> list[dict]:
    """Flatten extraction records into findings with stable IDs (SOURCE-ID#n)."""
    findings = []
    for rec in records:
        if rec.get("classification") != "product_gap":
            continue
        meta = feedback_by_id.get(rec["source_id"], {})
        for n, f in enumerate(rec.get("findings", []), 1):
            findings.append({
                "finding_id": f"{rec['source_id']}#{n}",   # stable across reruns
                "source_id": rec["source_id"],
                "account_id": meta.get("account_id"),
                "channel": meta.get("channel"),
                "date": meta.get("date"),
                **f,
            })
    return findings


def consolidation_key(findings: list[dict], model: str, prompt_version: str) -> str:
    """Same findings -> same gaps. The registry is not part of the key: a result already
    produced for these exact findings is reused, and its gap IDs are already in the registry."""
    payload = [(f["finding_id"], f["product_area"], f["gap_statement"]) for f in findings]
    raw = json.dumps([payload, model, prompt_version], ensure_ascii=False)
    return hashlib.sha256(raw.encode()).hexdigest()[:24]


def _next_id(used: set) -> str:
    """New needs (no CRM record yet) get NEW-xx until a person creates the record."""
    n = max([int(m.group(1)) for g in used if (m := re.match(r"NEW-(\d+)$", g))] + [0]) + 1
    return f"NEW-{n:02d}"


def assign_ids(raw_gaps: list[dict], registry: list[dict]) -> tuple[list[dict], list[dict]]:
    """Keep registry IDs (and names) for known gaps, give new gaps the next free ID.
    Returns (gaps, updated_registry)."""
    reg = {g["gap_id"]: g for g in registry}
    used = set(reg)
    gaps = []
    for g in raw_gaps:
        if not g.get("finding_ids"):
            continue
        g = dict(g)
        known = g.pop("existing_gap_id", None)
        if known in reg:
            g["gap_id"] = known
            g["name"], g["description"] = reg[known]["name"], reg[known]["description"]
        else:
            g["gap_id"] = _next_id(used)
            used.add(g["gap_id"])
            reg[g["gap_id"]] = {k: g[k] for k in ["gap_id", "name", "description", "product_area"]}
        gaps.append(g)
    return gaps, list(reg.values())


def run_consolidation(client: LLMClient, findings: list[dict], model: str, prompt_version: str,
                      cache: dict, registry: list[dict] | None = None
                      ) -> tuple[list[dict], list[str], int, list[dict]]:
    """Returns (gaps, problems, n_ai_calls, updated_registry)."""
    registry = registry or []
    if not findings:
        return [], [], 0, registry
    key = "consolidation:" + consolidation_key(findings, model, prompt_version)
    if key in cache:
        c = cache[key]
        merged = {g["gap_id"]: g for g in c.get("registry", [])}
        merged.update({g["gap_id"]: g for g in registry})
        return c["gaps"], c["problems"], 0, list(merged.values())
    if client is None:
        raise LLMError("New feedback needs the AI step: add an API key to run it.")

    ids = {f["finding_id"] for f in findings}
    known = {g["gap_id"] for g in registry}

    def validate(out):
        errs, seen, reused = [], [], []
        for g in out.get("gaps", []):
            seen.extend(g.get("finding_ids", []))
            if g.get("existing_gap_id"):
                reused.append(g["existing_gap_id"])
        unknown = sorted(set(seen) - ids)
        missing = sorted(ids - set(seen))
        dupes = sorted({x for x in seen if seen.count(x) > 1})
        bad_known = sorted(set(reused) - known)
        twice = sorted({x for x in reused if reused.count(x) > 1})
        if unknown:
            errs.append(f"Unknown finding IDs: {unknown}")
        if missing:
            errs.append(f"Every finding must be assigned. Missing: {missing}")
        if dupes:
            errs.append(f"Each finding must be in exactly one gap. Duplicated: {dupes}")
        if bad_known:
            errs.append(f"existing_gap_id not in the registry: {bad_known}. Use null for new gaps.")
        if twice:
            errs.append(f"A known gap ID can be used by one gap only: {twice}")
        return errs

    lines = "\n".join(f"{f['finding_id']} | {f['product_area']} | {f['gap_statement']}" for f in findings)
    reg_lines = "\n".join(f"{g['gap_id']} | {g['name']} | {g['description']}" for g in registry) or "(none yet)"
    out, problems = call_with_validation(
        client, validate, retries=1, model=model, system=CONSOLIDATION_SYSTEM,
        user=CONSOLIDATION_USER.format(findings=lines, registry=reg_lines), tool_name="record_product_gaps",
        schema=CONSOLIDATION_SCHEMA, max_tokens=6000)

    if out is None:
        # Safe fallback: one gap per finding, flagged for human review. Nothing is silently merged.
        raw = [{"name": f["gap_statement"][:60], "description": f["gap_statement"],
                "product_area": f["product_area"], "finding_ids": [f["finding_id"]]} for f in findings]
        problems = ["Consolidation failed validation; fell back to one gap per finding."] + problems
        gaps, new_registry = assign_ids(raw, registry)
        return gaps, problems, 1, registry   # do not pollute the registry with fallback gaps

    gaps, new_registry = assign_ids(out["gaps"], registry)
    cache[key] = {"gaps": gaps, "problems": [], "registry": new_registry}
    return gaps, [], 1, new_registry
