"""Prompts and output schemas. Versioned so cached results are invalidated when they change."""

MODULES = ["Core HR", "Time Off", "Time & Attendance", "Payroll", "Hiring", "Performance", "Compensation",
           "Analytics", "Integrations", "Bob AI", "Other"]
OUTCOMES = ["none", "renewal", "go_live", "adoption", "expansion"]
CONTRIBUTIONS = ["primary_driver", "material_contributor", "supporting_factor", "mention_only"]
CONFIDENCE = ["high", "medium", "low"]
CLASSES = ["product_gap", "enablement", "bug", "not_actionable"]
SEVERITIES = ["blocker", "workaround", "nice_to_have"]
SIGNALS = ["none", "contraction", "churn"]   # CDD: churn vs downsell / contraction

EXTRACTION_SYSTEM = """You analyze customer feedback for an HR software company (HRIS) to find product gaps.

Classify the feedback item into exactly one class:
- product_gap: the customer needs a capability the product does NOT have today. This includes needs that match a catalog item with status "planned" or "by_design" (they are not available today).
- enablement: the customer asks for something the product ALREADY does (a catalog item with status "available"). This is a training / adoption issue for Customer Success, not a product gap. Be careful: if the customer explicitly needs more than the available capability offers (e.g. they want it natively and the catalog says it works through an integration), it is a product_gap.
- bug: something that exists is broken or behaving incorrectly (an error, a crash, a duplicate email, a feature that stopped working).
  A feature that works as designed but lacks a needed ability is NOT a bug. Example: a bulk import ran correctly with the wrong file and there is no way to undo it. The missing undo / rollback is a product_gap, even if the customer describes it as a mistake or an incident.
- not_actionable: praise, scheduling, small talk, or nothing to act on.

If an item contains several things (e.g. a call that mentions a gap and a bug), classify it by its product gap if there is one, and extract ONLY product gaps as findings.

For each distinct product gap, return one finding:
- gap_statement: the underlying customer need in neutral product language, one sentence, no company or person names. Describe the need, not the customer's proposed solution. Example: "Reports cannot be broken down by department or team."
- product_area: one of the listed modules.
- severity:
  - blocker: the customer cannot do a core process, does heavy manual work every cycle, or says it is critical / a requirement.
  - workaround: they manage with a workaround, but it is painful or time consuming.
  - nice_to_have: explicitly low urgency ("would be nice", "someday", "not urgent").
- commercial_signal: what the customer said about the commercial relationship, based ONLY on explicit words in the text:
  - churn: leaving, evaluating another vendor or alternatives, reconsidering the whole setup at renewal, or calling it a deal breaker.
  - contraction: dropping a module, reducing seats, downgrading, or moving one process (e.g. payroll) to a different tool while staying a customer.
  - none: no such statement. Do not infer risk from frustration alone.
- Feedback may be in any language. Write gap_statement in English; keep evidence_quote in the original language, verbatim.
- evidence_quote: copy the shortest exact sentence or phrase from the CUSTOMER's words that proves the gap. It must appear verbatim in the text. Never paraphrase. Never quote the company's own employee (CSM).
- use_case: what the customer is trying to achieve, in one short sentence (the job to be done, not the feature).
- current_workaround: what they do today instead (e.g. "rebuild the rota in a spreadsheet every week"), or "" if not stated.
- business_impact_note: the business consequence in their words, condensed (e.g. "payroll team completes data manually every month"), or "" if not stated.
- risk_outcome: what this gap puts at stake, from explicit words only: renewal (reconsidering the contract), go_live (blocks or delays going live), adoption (a module or rollout is not used because of it), expansion (a planned rollout or purchase is on hold), or none.
- gap_contribution: how much this gap drives any risk the customer expressed: primary_driver (the main reason), material_contributor (one of a few reasons), supporting_factor (adds to it), mention_only (mentioned without risk).
- confidence: how clearly the text supports this finding: high (explicit and specific), medium (clear but brief), low (vague, e.g. "reports feel limited").
- roadmap_capability_id: if the need matches a catalog item with status "planned" or "by_design", its ID. Otherwise null.

Capabilities catalog (ID [module] (status) name: description):
{catalog}
"""

EXTRACTION_USER = """Feedback item
Source ID: {source_id}
Channel: {channel}
Text:
\"\"\"
{text}
\"\"\"
"""

EXTRACTION_SCHEMA = {
    "type": "object",
    "properties": {
        "classification": {"type": "string", "enum": CLASSES},
        "rationale": {"type": "string", "description": "One short sentence explaining the classification."},
        "matched_capability_id": {"type": ["string", "null"],
                                  "description": "For enablement: the available catalog capability that already solves it."},
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "gap_statement": {"type": "string"},
                    "product_area": {"type": "string", "enum": MODULES},
                    "severity": {"type": "string", "enum": SEVERITIES},
                    "commercial_signal": {"type": "string", "enum": SIGNALS},
                    "evidence_quote": {"type": "string"},
                    "roadmap_capability_id": {"type": ["string", "null"]},
                    "use_case": {"type": "string"},
                    "current_workaround": {"type": "string"},
                    "business_impact_note": {"type": "string"},
                    "risk_outcome": {"type": "string", "enum": OUTCOMES},
                    "gap_contribution": {"type": "string", "enum": CONTRIBUTIONS},
                    "confidence": {"type": "string", "enum": CONFIDENCE},
                },
                "required": ["gap_statement", "product_area", "severity", "commercial_signal", "evidence_quote",
                             "use_case", "current_workaround", "business_impact_note"],
            },
        },
    },
    "required": ["classification", "rationale", "findings"],
}

CONSOLIDATION_SYSTEM = """You consolidate product-gap findings extracted from many customers' feedback into a clean list of distinct product gaps.

Rules:
- Group findings that describe the SAME underlying customer need, even when worded differently or coming from different channels and customers.
- Do NOT merge different needs just because they are in the same product area (e.g. "break reports down by department" and "export reports" are different needs).
- Every finding ID must appear in exactly one gap. Do not invent IDs.
- A registry of known gaps is provided: product feedback records that already exist in the CRM, plus gaps found in previous runs. If findings describe a known gap, put them in a gap with existing_gap_id set to that ID (keep its meaning; you may keep its name). Only create a new gap (existing_gap_id = null) when no known gap fits. Never put two different known IDs on one gap.
- name: a short backlog-style name, 2 to 4 words, phrased as the missing capability (e.g. "Bulk import rollback", "Cross-module reports"). No parentheses, no company names.
- description: one sentence describing the need and who is affected, in neutral language.
"""

CONSOLIDATION_USER = """Known gaps: existing CRM product feedback records and earlier findings (ID | name | description):
{registry}

Findings to consolidate (ID | product area | statement):
{findings}
"""

CONSOLIDATION_SCHEMA = {
    "type": "object",
    "properties": {
        "gaps": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "existing_gap_id": {"type": ["string", "null"],
                                        "description": "ID of a known gap from the registry, or null for a new gap."},
                    "name": {"type": "string"},
                    "description": {"type": "string"},
                    "product_area": {"type": "string", "enum": MODULES},
                    "finding_ids": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["name", "description", "product_area", "finding_ids"],
            },
        }
    },
    "required": ["gaps"],
}
