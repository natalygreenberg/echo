# Product Gap Intelligence: V1 Decisions & Assumptions

## 1. The problem, in one line
The same product gap shows up in a call, a support ticket and a feature request, from different customers and in different words. Nobody connects them, so Product can't see what recurs, what is proven, or how much revenue sits behind it, and prioritization depends on which CSM escalated loudest.

## 2. What we're building
**From scattered signals to a shared, priced priority list.** The CRM already holds product feedback records (one per customer need, with a vote per account, its use case and business impact, and ARR roll-ups). But it only knows what CSMs had time to log. This is an AI layer on top of that process, not a parallel system:
1. It reads every channel (call recordings, support tickets, feedback submissions, emails).
2. It attaches each need to the right existing record, or proposes a new one, which is what CSMs do by hand today.
3. It prices every gap (affected ARR, ARR at risk, and how much of it was never logged) and ranks it transparently.
4. It drafts the missing votes and risk records (use case, workaround, business impact, verbatim evidence) for a CSM to approve in one click.

Coverage goes from *what CSMs had time to log* to *what customers actually said*.

## 3. Users and where they meet the output
| User | Question they need answered | Where it reaches them |
|---|---|---|
| **Product Manager** (decides) | Which gaps should we fix first, and is the evidence real? | Ranked list + evidence, in the existing roadmap planning process |
| **CS Leadership / CS Ops** (co-decides) | How much revenue at risk is tied to product gaps? | Same list, in renewal and risk reviews |
| **CSM** (acts) | Which of my accounts are affected, and what do I tell them? | Their own workspace: account page, Slack digest, renewal / QBR prep (shown as the CSM view in the prototype) |

**Adoption principle:** no new tool to remember. Outputs go where each user already works. *Assumption:* a recurring forum where CS and Product discuss product feedback exists. If it doesn't, V1 proposes one, a short monthly gap review, as the adoption anchor. To validate in discovery.

## 4. V1 use cases (in priority order)
1. **Ranked gap list**: accounts, segments, affected ARR, revenue at risk (split into churn vs downsell / contraction), confidence, and a transparent score breakdown.
2. **Evidence drill-down**: every gap links to the exact customer sentences, channel and source record.
3. **Commercial impact**: affected vs at risk, full vs partial loss, segment view, behavioral (usage) signal.
4. **Smart routing**: enablement (the capability exists) → CS; bugs → Support; **on the roadmap** → CS shares the timeline; **by design** → CS explains the decision.
5. **Suggested CRM updates**: drafted votes and risk records for a CSM to approve; approvals update the numbers.
6. **CSM view**: affected accounts per CSM, with a talking point and logging status.
7. **Human review (certification)**: approve / reject / rename gaps, move a finding, reclassify an item. Overrides are kept and counted.
8. **Change an input and rerun**: weights, CRM data, feedback text.
9. **Quality**: evaluation against a hand-labeled answer key.
10. **Gap Brief agent**: a bounded agent drafts a Product brief and CSM talking points for one gap.

## 5. Assumptions we challenge
1. **Not every complaint is a product gap.** Some are enablement (the capability exists), some are bugs, some are already planned or deliberately not built. Mixing them inflates the roadmap and sends work to the wrong team.
2. **The loudest gap is not the most expensive one.** Mentions are shown, but money and priority are driven by unique accounts, severity, renewal timing, health and usage.
3. **Vote counts reflect who logs, not who matters.** A need logged diligently by a pooled SMB team can out-vote a need raised once, unlogged, by an enterprise account in a renewal. The layer shows votes next to accounts actually affected, and the ARR at risk that was never logged.
4. **Affected ARR is not revenue at risk.** A healthy customer renewing in 11 months is not the same risk as an unhealthy account renewing in 60 days that mentioned a competitor. Both numbers are reported, separately.
5. **Churn is not the same as downsell / contraction.** A customer threatening to drop a module puts part of the contract at stake; a customer evaluating a competitor puts all of it at stake.
6. **Count accounts, not mentions; never double count.** Within a gap each account counts once (strongest evidence). Portfolio revenue at risk counts each account once.
7. **Impact is an estimate, not a fact.** The formula is deterministic, visible and editable. AI never produces a dollar figure. In production, the official revenue-at-risk definition owned by the business would replace this placeholder.
8. **No evidence, no finding.** Every finding carries a verbatim quote, checked in code.

## 6. Where AI adds value (and where it doesn't)
| Step | AI, rules or people? | Why |
|---|---|---|
| Normalize sources into one schema | Rules | Deterministic mapping |
| Classify each item, extract the gap + evidence, match the catalog | **AI** (smaller, cheaper model) | Requires reading unstructured language |
| Map findings to the gap registry, open new gaps only when needed | **AI** (stronger model) | "Can't undo an import" = "need to revert a bulk upload" |
| Validate evidence and assignments | Rules | Guardrail against hallucination |
| Enrich with CRM and usage; quantify impact | Rules | Money must be transparent and auditable |
| Prioritize | Rules with business-owned weights | The business owns the trade-offs, not the model |
| Draft a brief for one gap | **Bounded agent** | Open-ended lookup; the only place an agent earns its keep in V1 |
| Certify gaps, fix merges, reclassify | People | Final say; accountability stays with people |

**Workflow vs agent.** The core is a fixed workflow: predictable, testable and cheap. The agent is used only where the task is open-ended (deciding what to look up for a brief). It has read-only tools, a hard step limit, validated output, and no customer-facing output.

**Model choice.** Claude via a provider-agnostic layer (OpenAI by config). Smaller model for per-item extraction, stronger model for consolidation and the agent: routing by task difficulty and cost.
**Embeddings.** Not used in V1: with ~40 items the model can see all findings at once and consolidate more accurately than similarity search. At scale (thousands of items per month), embeddings pre-group candidates before the model confirms.

## 7. Impact (V1, editable in `config/settings.yaml` and in the app)
Three numbers per gap, deliberately kept apart:
- **Affected ARR**: ARR of unique accounts with evidence.
- **ARR at risk**: affected accounts with an open risk in the CRM (churn risk on the whole account, downsell risk on a module, or a churn already requested) or an explicit churn / downsell statement in their own words. Follows the CRM convention.
- **Risk-weighted ARR** (drives the ranking): an estimate that also weighs severity, what is at stake (renewal, or go-live for accounts still implementing) and its timing, health and usage:
Per account and gap, the strongest evidence is kept (highest severity; strongest commercial signal).
```
risk_weight     = severity_base × renewal_factor × health_factor × signal_boost × adoption_factor × crm_risk_factor   (capped at 1.0)
severity_base   : blocker 0.50 | workaround 0.25 | nice_to_have 0.10
renewal_factor  : ≤ 90 days 1.0 | ≤ 180 days 0.7 | > 180 days 0.4
health_factor   : < 50 → 1.3 | 50–75 → 1.0 | > 75 → 0.7
signal_boost    : churn 1.5 | downsell / contraction 1.5 | none 1.0   (explicit words only)
adoption_factor : 1.2 if account usage is declining or the affected module has < 40% active users
crm_risk_factor : churn_risk 1.3 | downsell_risk 1.15 | churn_requested 1.5 | none 1.0   (open CRM risk; account-level,
                  so it raises the weight but never decides which gap the risk belongs to)
renewal_factor uses the go-live date instead of the renewal for accounts still implementing
arr_exposed     : full ARR, or ARR × 0.35 for a downsell / contraction signal
revenue_at_risk = arr_exposed × risk_weight
```
**Affected ARR (gap)** = Σ ARR of unique accounts with evidence. **Portfolio revenue at risk** = each account counted once, at its highest revenue at risk across gaps.

## 8. Priority score
Each component is normalized 0–1 across gaps, then weighted: revenue at risk 0.40, affected ARR 0.15, affected accounts 0.15, severity 0.10, strategic accounts 0.10, evidence strength 0.05, recency 0.05. The app shows each gap's component points, so anyone can see why it ranks where it does.

## 9. Gap registry (taxonomy stability)
The CRM's product feedback records seed the registry. Each run maps new findings to known records first and proposes a new one (NEW-xx) only when nothing fits. Gap IDs, and the human decisions attached to them, stay stable across reruns, and a gap can be tracked over time (first seen / last seen in V1; trends later).

## 10. Mock data assumptions
- 24 fictional accounts across SMB, Mid-Market and Enterprise (ARR, renewal date, health, usage trend, CSM, strategic flag); 5 have no feedback in the period.
- Module-level usage per account, following Bob's public module structure.
- A capabilities catalog with three statuses: **available** (taken from public sources, so enablement routing is realistic), **planned**, **by design**.
- 47 feedback items across 4 channels, with deliberate hard cases: the brief's own example (a reporting limitation raised in a call, a ticket that asks "is this a bug?" and a feature request, from three accounts, not in the CRM); the same gap in different words; one account repeating a request; a bug that sounds like a gap; requests for capabilities that already exist; a request that is deliberately not supported; noise.
- CRM product feedback records (4) with the votes CSMs already logged by hand (11): the loud bulk-import need is well logged; the expensive needs mostly are not.
- An open CRM risk per account where relevant (churn risk / downsell risk), because the brief notes commercial risk is available in the CRM; one account still implementing, with a go-live date.
- One ticket in German, since HiBob serves customers across many countries.
- A hand-labeled answer key (`data/labels.csv`) to measure quality.
- "Today" is fixed at 2026-12-14.
- **Gaps are illustrative, built for the exercise. They are not claims about Bob's actual capabilities or roadmap.**

## 11. Production assumptions (to validate in discovery)
- Inputs come from the existing data platform: Salesforce (accounts, product feedback records and votes, open risks), Zendesk (support tickets), call recordings, and product usage in the data warehouse. Validated with a CS practitioner and public HiBob sources.
- Approved votes and risk records are written back to the CRM through its API, with the CSM as the approver of record.
- Business definitions (active customer, segment, revenue at risk, downsell / contraction) are consumed from their owners, not redefined here.
- Outputs are published back as a dataset that any CS tool or agent can use; delivery to Slack / Salesforce follows.

## 12. V1 scope
**In:** everything in section 4.
**Deferred:** live integrations; automatic Jira / Productboard tickets (Product owns the roadmap; trust first); any customer-facing communication; a predictive churn model (use the official risk definition); trends beyond first / last seen; delivery to Slack / Salesforce; embeddings and multilingual support at scale.

## 13. Privacy, access and languages
- In production, personal data (names, emails, phone numbers) is redacted before any text reaches a model. The prototype uses fictional data only.
- Least privilege: read-only access to sources; the pipeline writes only to its own outputs; the agent's tools are read-only.
- Feedback is read in its original language; gap statements are in English and evidence stays verbatim in the original (one German ticket in the mock data).

## 14. Quality and reliability
- Structured outputs validated against a schema; invalid responses retried once with the errors, then quarantined.
- Evidence check: the quote must be a verbatim substring of the source; otherwise the finding is rejected.
- Consolidation check: every finding assigned to exactly one gap; registry IDs must exist; unknown IDs rejected. On failure: one gap per finding, flagged, nothing silently merged.
- Agent output check: cited sources and accounts must exist for the gap; one retry, then flagged for review.
- Caching by content hash; a per-session AI call budget protects the public demo.
- Quality tab: classification accuracy, gap precision / recall, false merges / splits vs the answer key, human override rate. Re-run as a regression check whenever prompts or the taxonomy change.
