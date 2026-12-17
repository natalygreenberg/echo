# Echo
[![Live app check](https://github.com/natalygreenberg/echo/actions/workflows/e2e.yml/badge.svg)](https://github.com/natalygreenberg/echo/actions/workflows/e2e.yml)

**Hear beyond the noise. See the pattern. Shape what's next.**

Echo is an AI-powered product intelligence layer. It turns customer feedback from every channel into evidence-backed product gaps, connects each gap to its commercial impact, helps Product prioritize what matters, and returns decisions to Customer Success.

**Live prototype:** [echo-loop.streamlit.app](https://echo-loop.streamlit.app) · no login or API key needed · works on desktop and mobile
> If you see "this app has gone to sleep", click the button to wake it (about 30 seconds).

---

## The Echo Loop
| Stage | Object | What happens |
|---|---|---|
| **HEAR** | Signals | Calls, tickets, product feedback and email become atomic signals, each grounded in the customer's exact words |
| **SEE** | Patterns | Signals are matched to existing product feedback records first, then grouped into recurring gaps across accounts and channels |
| **SHAPE** | Priorities | Gaps are priced in impacted ARR and revenue at risk, ranked by the Resonance Score, and decided by Product |
| **ECHO BACK** | Updates | Every affected account gets an update task with a drafted message once Product decides, including "Not planned" |

## A 3-minute demo
1. **Choose a role** on the entry screen: Customer Success Manager (demo user Emma Clark), Product Manager (Ryan Carter) or RevOps (Sarah Kim). In production, the role comes from single sign-on. **Overview** then opens on the last saved run. Note the insight: *the loudest signal doesn't always have the highest impact*, and **Unheard ARR**: revenue at risk with no vote in the CRM.
2. Three new signals are waiting (the brief's example: a reporting limitation in a call, a ticket that asks "is this a bug?", and an email). Press **Run analysis**: Claude processes the three signals live (a few seconds, about $0.03). **What changed** shows Cross-module reports moving up (#10 → #5 in the reference run) and explains why: new signals, new accounts, more impacted ARR. One account reports the gap in both a call and an email, and its ARR is counted once.
3. Open the gap. **Overview** shows the problem, customer goal, workaround, impact (impacted ARR, at risk, not at risk, estimated revenue at risk) and the Resonance Score breakdown. **Evidence** shows every quote with its source. **Accounts** lets a CSM validate the votes Echo drafted.
4. **Decision**: set *Planned*, a note, an owner, effort in sprints and a target date. Then open **Updates**: each affected account has a drafted message. Mark one as updated and watch the Echo-back rate move.
5. Switch **role** from the profile card at the bottom of the sidebar to see *My work* change. Try **What-if** on Product gaps: change weights, segments or effort and preview the new ranking without touching source data.
6. **Admin**: sources (edit, upload, reset), runs, mapping, scoring, errors, audit, evals, architecture and assumptions.

Your changes are saved to your own workspace (the `?ws=` in the URL) and survive a refresh.

## How it answers the brief
| Business question | Where in Echo |
|---|---|
| What product gaps are customers experiencing? | Product gaps: one record per need, short backlog-style names |
| Which recur across customers and segments? | Accounts, signals, segments and channels per gap; segment filter |
| What evidence supports each gap? | Evidence tab: verbatim quote, source, date, confidence; checked in code |
| Affected ARR and revenue at risk? | Impacted ARR, at risk, not at risk, estimated revenue at risk; each account once |
| What should Product prioritize to reduce CDD and contraction? | Resonance Score with a visible breakdown, trend, and revenue at risk per sprint |

## Architecture
```
Calls · Support · Feedback · Email ─► Normalize + validate ─► Extract signals (Claude Haiku) ─► Ground: quote must exist
                                                                                                   │
CRM: accounts, risks (account / module), feedback records, votes, feature requests ──► Match existing gaps, connect
Usage + module ARR ─────────────────────────────────────────────────────────────────┐   patterns (Claude Sonnet)
                                                                                    ▼          │
                                       Rules: impacted ARR, revenue at risk, Resonance Score ◄─┘
                                                                                    │
                          Human review (confirm, merge, split, relabel, reassign, remove, attribution) + Product decision
                                                                                    │
                                     Echo Back (updates per gap × account) · Snapshots + What changed · Audit
```
- **AI where language must be understood; rules where money is decided.** The AI never produces a dollar figure.
- **No evidence, no signal.** Quotes must exist verbatim in the source; failures are retried once, then isolated without stopping the run.
- **Builds on the CRM.** Signals attach to existing product feedback records before a new gap is proposed; several signals from one account become one vote.
- **Workflow first, one bounded agent** (AI brief): read-only tools, step limit, every cited source and account validated.
- **Measured quality.** 58 of 60 labeled records classified correctly (97%). An eval run surfaced one error pattern (a missing undo read as a bug); a one-line prompt fix moved accuracy from 92% to 97%. See Admin → Evals.
- **Cost control.** Content hashing: unchanged records are never processed twice; per-session AI budget on the public demo; cost measured from real token counts.

**Technology:** Python, Streamlit, pandas and the Claude API (Haiku for extraction, Sonnet for matching and the agent) through a provider-agnostic layer. Chosen to ship a working, hosted V1 fast. The production architecture (typed API service, relational store, embeddings for candidate retrieval, async workers) is described in the deck.

Decisions: [`docs/DECISIONS_AND_ASSUMPTIONS.md`](docs/DECISIONS_AND_ASSUMPTIONS.md) · Assumptions log: [`docs/ASSUMPTIONS.md`](docs/ASSUMPTIONS.md)

## Commercial definitions
```
Impacted ARR            = ARR of unique affected accounts (each account once per gap)
Impacted ARR at risk    = exposed ARR tied to an active risk; module risks expose only that module's ARR
Impacted ARR not at risk = Impacted ARR − Impacted ARR at risk
Revenue at risk         = Σ exposed ARR × risk probability × gap contribution
Resonance Score (0-100) = revenue at risk 35% · impacted ARR 15% · account breadth 15% · renewal urgency 10% ·
                          adoption impact 10% · strategic reach 10% · evidence strength 5%   (log-scaled money)
```

## Run locally
```bash
pip install -r requirements.txt
# optional, to run the AI live: create .streamlit/secrets.toml with  ANTHROPIC_API_KEY = "sk-..."
streamlit run app.py                                           # opens on the saved AI run, no key needed
pytest -q                                                      # runs without an API key
```
- **Change an input:** Admin → Sources (edit or upload signals, edit CRM accounts), then **Run analysis**.
- **Reset:** Admin → Sources → Reset demo data.
- **Rebuild the saved AI run:** Admin → Sources → AI connection → Build demo snapshot.

## Repository
```
app.py                Echo web app: entry screen · Overview · Product gaps · Accounts · Updates · How Echo works · Admin
gapengine/            sources, llm, prompts, extract, consolidate, impact, prioritize, pipeline, agent, evaluate, workspace
config/settings.yaml  Business rules, Resonance weights, models, prices, demo budget
data/                 Mock CRM (accounts, risks, module ARR, feedback records, votes, feature requests, decisions),
                      usage, catalog, 4 channels, incoming batch, evaluation labels, saved AI run
docs/                 Decisions and assumptions
tests/                Pipeline tests with a fake AI provider (no API calls); e2e_walkthrough.py: browser walkthrough (Playwright)
.github/workflows/    e2e.yml: runs the browser walkthrough against the live demo every 6 hours
```

## Quality: automated browser tests (Playwright)

`tests/e2e_walkthrough.py` opens Echo in a real browser, enters as each role, visits every page and opens a gap's evidence. It fails if any page shows an error, and it reports how long each page switch takes (locally: 21 switches, about 0.4 s each).

- **On every change:** `python tests/e2e_walkthrough.py` against a local run.
- **On the live demo:** GitHub Actions runs the same walkthrough every 6 hours (`.github/workflows/e2e.yml`) and saves a video of each role's walkthrough with the run (Actions → Live app check → a run → Artifacts). The visit also keeps the free hosting from putting the app to sleep.
- **Demo video:** recorded by a Playwright walkthrough of the same screens, so it can be re-recorded after any change.

```bash
pip install playwright && python -m playwright install chromium
python tests/e2e_walkthrough.py --url http://localhost:8501
```

## Known limitations and deferred work
Live integrations, automatic CRM write-back, automatic customer messages, real-time processing, SSO and role-based access, embeddings, production monitoring. All companies, people and conversations are fictional; **the gaps are illustrative and are not claims about Bob's capabilities or roadmap.**
