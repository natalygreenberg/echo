"""Echo. Hear beyond the noise. See the pattern. Shape what's next.

AI-powered product intelligence layer: turns scattered customer feedback into evidence-backed product gaps,
connects each gap to its commercial impact, helps Product prioritize, and returns decisions to Customer Success.

Run locally:  streamlit run app.py
Secrets:      ANTHROPIC_API_KEY in .streamlit/secrets.toml or the environment (optional: the app opens from a
              saved AI run in data/demo_snapshot.json)."""
import json
import os
import time
from dataclasses import replace
from datetime import date, datetime

import pandas as pd
import streamlit as st

from gapengine import workspace
from gapengine.agent import brief_key, run_gap_brief
from gapengine.config import DATA_DIR, load_settings
from gapengine.evaluate import evaluate
from gapengine.impact import RISK_TYPES
from gapengine.llm import LLMError, make_client
from gapengine.pipeline import (DECIDED, EFFORT_SPRINTS, STATUSES, count_pending, empty_overrides,
                                run_ai_stage, run_business_stage)
from gapengine.prioritize import COMPONENTS
from gapengine.prompts import CONTRIBUTIONS
from gapengine.sources import (data_quality_report, load_accounts, load_catalog, load_crm_records, load_crm_votes,
                               load_decisions, load_feature_requests, load_feedback, load_incoming, load_labels,
                               load_module_arr, load_risks, load_usage, normalize_accounts, registry_from_records,
                               validate_feedback)

def _echo_icon():
    from PIL import Image, ImageDraw
    n = 128; im = Image.new("RGBA", (n, n), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, n - 1, n - 1], radius=28, fill=(22, 20, 46))
    c, r = n / 2, 40
    for a0, a1, w, col in [(205, 295, 9, (155, 145, 255)), (325, 415, 11, (183, 175, 255)), (85, 175, 13, (255, 255, 255))]:
        d.arc([c - r, c - r, c + r, c + r], a0, a1, fill=col, width=w)
    d.ellipse([c - 14, c - 14, c + 14, c + 14], fill=(255, 122, 89))
    return im


_tab = (st.session_state.get("_goto") or {}).get("page") or st.session_state.get("page", "Overview")
st.set_page_config(page_title=f"{_tab} · Echo" if st.session_state.get("entered") else "Echo",
                   page_icon=_echo_icon(), layout="wide")
SNAPSHOT = DATA_DIR / "demo_snapshot.json"
ROOT = DATA_DIR.parent
PAGES = ["Overview", "Product gaps", "Accounts", "Updates"]
ROLES = ["Product", "Customer Success", "RevOps"]
CHANNEL = {"Call transcript": "Call", "Support ticket": "Ticket", "Product feedback": "Feature request", "Email": "Email"}
STATUS_KIND = {"Heard": "ai", "In review": "crm", "Prioritized": "warn", "Planned": "ok", "In progress": "ok",
               "Released": "ok", "Not planned": "neutral"}
CONTRIB_LABEL = {"primary_driver": "Primary driver", "material_contributor": "Material contributor",
                 "supporting_factor": "Supporting factor", "mention_only": "Mention only"}
S = st.session_state

st.markdown("""<style>
[data-testid="stMainBlockContainer"] {position:relative;}
@keyframes echoBar {0% {transform:translateX(-100%); opacity:1;} 100% {transform:translateX(290%); opacity:1;}}
@keyframes echoSh {0% {background-position:100% 0;} 100% {background-position:0 0;}}
@keyframes echoIn {to {opacity:1;}}
.stApp::after {content:""; position:fixed; top:0; left:0; height:3px; width:34%; background:#6D5EF5; border-radius:0 2px 2px 0;
  z-index:1000001; opacity:0; pointer-events:none;}
body:has([data-testid="stMain"] [data-stale="true"]) .stApp::after {animation:echoBar .9s ease-in-out .3s infinite;}
body.echo-nav [data-testid="stMain"] [data-stale="true"] {opacity:0 !important; transition:opacity .12s linear .3s !important;}
body.echo-nav:has([data-testid="stMain"] [data-stale="true"]) [data-testid="stMainBlockContainer"] > div {opacity:0 !important; transition:opacity 0s linear .3s !important;}
body.echo-nav:has([data-testid="stMain"] [data-stale="true"]) [data-testid="stMainBlockContainer"]::before {content:"";
  position:absolute; left:var(--echo-skx, 35px); right:var(--echo-skx, 35px); top:var(--echo-sky, 50px); height:560px; z-index:2;
  pointer-events:none; opacity:0; background:linear-gradient(90deg,#ECEAF2 0%,#F7F6FA 50%,#ECEAF2 100%); background-size:200% 100%;
  animation:echoSh 1.2s linear infinite, echoIn 0s linear .3s forwards;
  --m:linear-gradient(#000 0 0);
  -webkit-mask:var(--m) 0 0/220px 28px no-repeat, var(--m) 0 52px/100% 40px no-repeat, var(--m) 0 112px/23.5% 84px no-repeat,
    var(--m) 33.33% 112px/23.5% 84px no-repeat, var(--m) 66.67% 112px/23.5% 84px no-repeat, var(--m) 100% 112px/23.5% 84px no-repeat,
    var(--m) 0 216px/100% 90px no-repeat, var(--m) 0 330px/100% 36px no-repeat, var(--m) 0 378px/96% 36px no-repeat,
    var(--m) 0 426px/100% 36px no-repeat, var(--m) 0 474px/92% 36px no-repeat, var(--m) 0 522px/98% 36px no-repeat;
  mask:var(--m) 0 0/220px 28px no-repeat, var(--m) 0 52px/100% 40px no-repeat, var(--m) 0 112px/23.5% 84px no-repeat,
    var(--m) 33.33% 112px/23.5% 84px no-repeat, var(--m) 66.67% 112px/23.5% 84px no-repeat, var(--m) 100% 112px/23.5% 84px no-repeat,
    var(--m) 0 216px/100% 90px no-repeat, var(--m) 0 330px/100% 36px no-repeat, var(--m) 0 378px/96% 36px no-repeat,
    var(--m) 0 426px/100% 36px no-repeat, var(--m) 0 474px/92% 36px no-repeat, var(--m) 0 522px/98% 36px no-repeat;}
@media (prefers-reduced-motion: reduce) {body:has([data-testid="stMain"] [data-stale="true"]) .stApp::after {animation:echoIn 0s .3s forwards; transform:none;}
  body.echo-nav:has([data-testid="stMain"] [data-stale="true"]) [data-testid="stMainBlockContainer"]::before {animation:echoIn 0s .3s forwards;}}
[data-testid="stHorizontalBlock"]:has(.st-key-whatif_on) {margin-bottom:14px;}
@import url('https://fonts.googleapis.com/css2?family=Mona+Sans:wght@700&family=Geist:wght@400;500;600;700&family=Geist+Mono:wght@500&display=swap');
html, body, [class*="css"], .stMarkdown, .stText, button, input, textarea, select {font-family: 'Geist', sans-serif;
  font-variant-numeric: tabular-nums;}
h1, h2, h3, h4, h5, h6 {font-family: 'Geist', sans-serif !important; font-weight: 600 !important; letter-spacing: -0.01em;}
[data-testid="stMetricValue"] {font-family: 'Geist', sans-serif; font-weight: 600; letter-spacing: -0.01em;
  font-variant-numeric: tabular-nums;}
/* Impact cards in a gap: amounts stay close to the text around them */
.st-key-impact [data-testid="stMetricValue"] {font-size: 16px !important;}
code, .mono {font-family: 'Geist Mono', monospace !important; font-weight: 500;}
.stApp {background: #F6F6F9;}
.block-container {padding-top: 3.6rem; max-width: 1680px; padding-left: 2.5rem; padding-right: 2.5rem;}
.band {background: #16142E; border-radius: 20px; padding: 30px 42px; margin-bottom: 18px; display:flex;
       align-items: center; gap: 40px; flex-wrap: wrap;}
.band .wordmark {color: #FFFFFF;} .band .tagline {color: #D6D1FF; font-size: 1.62rem; font-weight: 600; letter-spacing: -0.01em; line-height: 1.25;}
.brand {display:flex; align-items:center; gap:18px;} .band img.wm {height: 52px; display:block;}
[data-testid="stMetric"] {background:#FFFFFF; border:1px solid #E7E6EF; border-radius:12px; padding:12px 16px;}
[data-testid="stVerticalBlockBorderWrapper"] {background:#FFFFFF;}
[data-testid="stExpander"] details {background:#FFFFFF; border-radius:12px;}
.stTabs [data-baseweb="tab-panel"] {background: transparent;}
.wordmark {font-family: 'Mona Sans', sans-serif; font-weight: 700; font-size: 2.2rem; letter-spacing: -0.035em;
           line-height: 1; color: #16142E;}
.tagline {font-family: 'Geist', sans-serif; font-weight: 500; color: #5F5E66; font-size: 0.98rem;}
.hero {font-family: 'Geist', sans-serif; font-weight: 600; font-size: 23px; letter-spacing: -0.01em; color: #16142E;}
.pill {display:inline-block; padding:1px 9px; border-radius:10px; font-size:12px; margin:0 4px 3px 0; white-space:nowrap;}
.ai {background:#EEEDFE; color:#3C3489;} .ok {background:#EAF3DE; color:#27500A;} .risk {background:#FCEBEB; color:#791F1F;}
.warn {background:#FAEEDA; color:#633806;} .crm {background:#E6F1FB; color:#0C447C;} .neutral {background:#F0F0F2; color:#45444B;}
.small {font-size:13px; color:#5F5E66;}
.quote {border-left:3px solid #AFA9EC; padding:2px 0 2px 12px; margin:4px 0 2px 0;}
.loop {display:flex; gap:0; margin: 6px 0 2px 0;}
.loop > div {flex:1; padding:12px 16px; background:#FFFFFF; border:1px solid #E7E6EF; border-right:none;}
.loop > div:last-child {border-right:1px solid #E7E6EF;}
.loop > div:first-child {border-radius:12px 0 0 12px;} .loop > div:last-child {border-radius:0 12px 12px 0;}
.loop .st {font-family:'Geist',sans-serif; font-weight:600; font-size:12.5px; letter-spacing:0.07em; color:#16142E;}
.loop > div:last-child .st {color:#E8603F;}
.loop .ob {font-size:13px; color:#5F5E66;} .loop .n {font-size:22px; font-weight:600; color:#1F1F24;}
/* view chips (saved views): filters, not navigation */
[data-testid="stButtonGroup"] [role="radiogroup"] {gap: 6px; flex-wrap: wrap;}
[data-testid="stButtonGroup"] button {border-radius: 999px !important; border: 1px solid #E2E0EC !important;
  background: #FFFFFF !important; color: #45444B !important; padding: 3px 14px !important;}
[data-testid="stButtonGroup"] button[data-selected="true"] {background: #EEEDFE !important; border-color: #6D5EF5 !important;
  color: #2E2870 !important;}
/* primary navigation: underline tabs */
.st-key-navwrap [role="radiogroup"] {border-bottom:1px solid #E2E0EC; gap:2px; flex-wrap: nowrap;}
.st-key-navwrap button p {font-size: 1.02rem;} .st-key-rolewrap button p {font-size: 0.95rem;}
.st-key-navwrap button {background:transparent !important; border:none !important; border-radius:0 !important;
  border-bottom:3px solid transparent !important; color:#5F5E66 !important;
  box-shadow:none !important; margin-bottom:-1px; padding:10px 16px 11px 16px !important;}
.st-key-navwrap button:hover {color:#16142E !important; border-bottom-color:#D9D5FF !important;}
.st-key-navwrap button[data-selected="true"] {color:#16142E !important; border-bottom-color:#6D5EF5 !important;
  background:transparent !important;}
.st-key-navwrap button[data-selected="true"] p {font-weight:600;}
/* role switch: "Viewing as" pills */
.st-key-rolewrap [role="radiogroup"] {justify-content:flex-end; align-items:center;}
.st-key-rolewrap [role="radiogroup"]::before {content:"VIEWING AS"; font-size:11px; letter-spacing:0.09em;
  color:#8A8894; font-weight:600; margin-right:8px;}
.st-key-rolewrap button {border-radius:999px !important; border:1px solid #E2E0EC !important; background:#FFFFFF !important;
  color:#45444B !important; margin-left:4px; padding:2px 12px !important;}
.st-key-rolewrap button[data-selected="true"] {background:#16142E !important; border-color:#16142E !important; color:#FFFFFF !important;}
.st-key-rolewrap button[data-selected="true"] p::before {content:""; display:inline-block; width:7px; height:7px; border-radius:50%;
  background:#FF7A59; margin-right:7px; vertical-align:middle;}
/* KPI accents: money at risk stands apart */
.st-key-kpis [data-testid="stColumn"]:first-child [data-testid="stMetric"] {border-left:4px solid #A32D2D;}
.st-key-kpis [data-testid="stColumn"]:first-child [data-testid="stMetricValue"] {color:#8B1E1E;}
/* Echo Loop stage colors */
.loop > div {border-top:3px solid #9B91FF;} .loop > div:nth-child(2) {border-top-color:#B7AFFF;}
.loop > div:nth-child(3) {border-top-color:#16142E;} .loop > div:nth-child(4) {border-top-color:#FF7A59;}
.loop > div {border-top-width:4px !important;}
.loop .n {font-family:'Geist',sans-serif; font-weight:600; font-size:22px !important; font-variant-numeric: tabular-nums;}
.changed {animation: glow 2.4s ease-out 1; border-radius:10px;}
/* insight cards */
.insight {background:#FFFFFF; border:1px solid #E7E6EF; border-left:4px solid #9B91FF; border-radius:12px; padding:14px 18px; margin:8px 0;}
.insight.money {border-left-color:#A32D2D;}
.insight .lbl {font-size:11px; letter-spacing:0.09em; font-weight:700; color:#6D5EF5; margin-bottom:4px;}
.insight.money .lbl {color:#8B1E1E;}
.insight .body {color:#2A2833; font-size:14px; line-height:1.5;}
/* What changed card */
.wc {background:#FFFFFF; border:1px solid #E7E6EF; border-left:4px solid #FF7A59; border-radius:12px; padding:14px 18px;
     animation: glow 2.4s ease-out 1;}
.wc .hd {font-size:11px; letter-spacing:0.09em; font-weight:700; color:#E8603F; margin-bottom:8px;}
.wc .move {display:flex; align-items:center; gap:10px; padding:8px 10px; background:#FFF3EF; border-radius:8px; margin-bottom:8px;}
.wc .move {font-size:14px;} .wc .move b {color:#16142E; font-weight:600;} .wc .move .sub {font-size:13px; color:#5F5E66;}
.chip {display:inline-block; padding:2px 9px; border-radius:999px; font-size:13px; font-weight:600; white-space:nowrap;}
.chip.up {background:#FF7A59; color:#16142E;} .chip.risk {background:#FCEBEB; color:#8B1E1E;} .chip.neu {background:#EEEDFE; color:#3C3489;}
.chip.good {background:#EAF3DE; color:#27500A;}
.wc .why {font-size:13px; color:#16142E; margin-top:3px; font-style:italic;}
.wc .q {display:inline-block; width:15px; height:15px; line-height:15px; text-align:center; border-radius:50%; border:1px solid #C9C7D6;
  font-size:10px; color:#7A7887; cursor:help; margin-left:3px;} .wc .k {cursor:help;}
.wc .row {display:flex; justify-content:space-between; align-items:center; padding:5px 0; border-top:1px solid #F0EFF5; font-size:14px;}
.wc .row .k {color:#45444B;} .wc .row .v {color:#16142E; font-variant-numeric: tabular-nums;}
/* Echo Loop stepper inside a gap */
.stepper {display:flex; gap:0; margin:6px 0 14px 0;}
.stepper .s {flex:1; padding:8px 12px; border-top:4px solid #E7E6EF; font-size:12px; letter-spacing:0.08em; font-weight:700; color:#A9A7B5;}
.stepper .s.done {color:#45444B;} .stepper .s.on {color:#16142E; background:#F7F6FD;}
.stepper .s.hear.done, .stepper .s.hear.on {border-top-color:#9B91FF;} .stepper .s.see.done, .stepper .s.see.on {border-top-color:#B7AFFF;}
.stepper .s.shape.done, .stepper .s.shape.on {border-top-color:#16142E;} .stepper .s.echo.done, .stepper .s.echo.on {border-top-color:#FF7A59; color:#E8603F;}
.stepper .s .d {display:block; font-weight:500; letter-spacing:0; font-size:13px; color:#7A7887; margin-top:2px;}
/* left sidebar (Ink) */
section[data-testid="stSidebar"] {background:#16142E; min-width:248px !important; max-width:248px !important;}
section[data-testid="stSidebar"] [data-testid="stSidebarHeader"] {padding:14px 14px 0 14px; min-height:0;}
section[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] button, section[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] svg {color:#8E89B8 !important;}
[data-testid="stSidebarContent"] {padding:0 !important;}
[data-testid="stSidebarUserContent"] {padding:0 14px 16px 14px !important;}
[data-testid="stSidebarUserContent"] > div > [data-testid="stVerticalBlock"] {min-height:calc(100vh - 104px); gap:2px;}
[data-testid="stSidebarUserContent"] > div > [data-testid="stVerticalBlock"] > :has(.st-key-sidefoot) {margin-top:auto;}
.sb-brand {display:flex; align-items:center; gap:10px; padding:0 10px 14px 10px; margin-top:-6px;}
[data-testid="stSidebarUserContent"] [data-testid="stElementContainer"]:has(.sb-brand) {margin-bottom:26px;} .sb-brand img {height:23px; display:block;}
[class*="st-key-nav_"] button {background:transparent !important; border:none !important; color:#CFCBEA !important;
  justify-content:flex-start !important; padding:8px 10px !important; border-radius:8px !important; min-height:38px;}
[class*="st-key-nav_"] button > div {justify-content:flex-start !important;}
[class*="st-key-nav_"] button p {font-size:14px;}
[class*="st-key-nav_"] button:hover {background:rgba(255,255,255,0.06) !important; color:#FFFFFF !important;}
[class*="st-key-nav_on"] button {background:rgba(155,145,255,0.20) !important; color:#FFFFFF !important; box-shadow:inset 3px 0 0 #9B91FF;}
[class*="st-key-nav_on"] button p {font-weight:600;}
body.echo-nav [class*="st-key-nav_on"]:not([data-echo-pick]) button {background:transparent !important; color:inherit !important; box-shadow:none;}
body.echo-nav [class*="st-key-nav_on"]:not([data-echo-pick]) button p {font-weight:inherit;}
body.echo-nav [data-echo-pick] button {background:rgba(155,145,255,0.20) !important; color:#FFFFFF !important; box-shadow:inset 3px 0 0 #9B91FF;}
body.echo-nav [data-echo-pick] button p {font-weight:600;}
.st-key-sidefoot {margin-top:auto; gap:2px;}
.sb-status {display:flex; align-items:center; gap:8px; font-size:12px; color:#8E89B8; padding:0 10px 8px 10px;}
.sb-status .dot {width:7px; height:7px; border-radius:50%; background:#3FB27F; flex:0 0 7px;}
[class*="st-key-me_"] {position:relative; margin-top:10px; padding-top:10px; border-top:1px solid rgba(207,203,234,0.18);}
.me {display:flex; align-items:center; gap:10px; padding:8px; border-radius:10px; background:rgba(255,255,255,0.06); color:#FFFFFF;}
.me .av {width:32px; height:32px; flex:0 0 32px; border-radius:50%; color:#16142E; font-weight:600; font-size:12px;
  display:flex; align-items:center; justify-content:center;}
.me .t {flex:1; min-width:0;} .me .n {display:block; font-size:13px; font-weight:600;}
.me .r {display:block; font-size:12px; color:#CFCBEA;} .me .chev {color:#8E89B8; font-size:13px;}
[class*="st-key-me_"] > :has([data-testid="stPopover"]) {position:absolute !important; left:0; right:0; bottom:0; top:10px; z-index:3; margin:0;}
[class*="st-key-me_"] [data-testid="stPopover"], [class*="st-key-me_"] [data-testid="stPopover"] > div, [class*="st-key-me_"] [data-testid="stPopoverButton"] {height:100% !important; width:100% !important;}
[class*="st-key-me_"] [data-testid="stPopoverButton"] {opacity:0; cursor:pointer;}
.sv {font-size:11px; letter-spacing:0.09em; font-weight:600; color:#8A8894; padding:0 2px;}
[class*="st-key-sw_"] button {border:none !important; background:transparent !important; justify-content:flex-start !important;}
[class*="st-key-sw_"] button > div {justify-content:flex-start !important;}
[class*="st-key-sw_"] button:hover {background:#F1F0F8 !important;}
[data-testid="stHeaderActionElements"] {display:none !important;}
/* Admin inner menu */
.st-key-adminnav {background:#FFFFFF; border:1px solid #E7E6EF; border-radius:12px; padding:8px; gap:2px;}
[class*="st-key-anav_"] button {background:transparent !important; border:none !important; justify-content:flex-start !important;
  padding:6px 10px !important; min-height:34px; border-radius:8px !important; color:#45444B !important;}
[class*="st-key-anav_"] button > div {justify-content:flex-start !important;}
[class*="st-key-anav_"] button:hover {background:#F6F6F9 !important;}
[class*="st-key-anav_on"] button {background:#EEEDFE !important; color:#2E2870 !important;}
[class*="st-key-anav_on"] button p {font-weight:600;}
.admin-help {font-size:14px; color:#45444B; line-height:1.5; margin:-6px 0 6px 0; max-width:760px;}
/* How Echo works */
.how-sub {font-size:15px; color:#6B6979; margin:-4px 0 18px 0;}
.how {display:grid; grid-template-columns:repeat(4, minmax(0, 1fr)); gap:14px;}
.how > div {background:#FFFFFF; border:1px solid #E7E6EF; border-top:4px solid; border-radius:12px; padding:16px 18px;}
.how .st {font-size:12.5px; font-weight:600; letter-spacing:0.07em;} .how .tx {font-size:14px; line-height:1.5; color:#45444B; margin-top:8px;}
.how .who {font-size:12.5px; color:#6B6979; margin-top:10px;}
.how-line {margin:14px 0; background:#FFFFFF; border:1px solid #E7E6EF; border-radius:12px; padding:14px 18px; display:flex;
  flex-wrap:wrap; gap:8px 28px; font-size:14px;} .how-line span {color:#6B6979;}
@media (max-width: 640px) {
  .block-container {padding-left:1rem !important; padding-right:1rem !important; padding-top:3.2rem !important;}
  .how {grid-template-columns:1fr;}
  .loop {flex-wrap:wrap;} .loop > div {flex:1 1 45%;}
  .st-key-loopbtns {display:none;}
  .st-key-filters [data-testid="stColumn"]:nth-child(2), .st-key-filters [data-testid="stColumn"]:nth-child(3),
  .st-key-filters [data-testid="stColumn"]:nth-child(4) {display:none;}
}
section[data-testid="stSidebar"] iframe {display:block; height:0 !important;}
section[data-testid="stSidebar"] [data-testid="stElementContainer"]:has(iframe) {display:none;}
@keyframes glow {0% {background:#EEEDFE;} 100% {background:transparent;}}
.converge {position:relative; height:70px; margin:6px 0;}
.converge span {position:absolute; width:9px; height:9px; border-radius:50%; background:#9B91FF; top:30px; left:50%;
                animation: conv 1.6s ease-in-out infinite;}
@keyframes conv {0% {transform: translate(var(--x), var(--y)); opacity:.25;} 70% {transform: translate(0,0); opacity:1;}
                 100% {transform: translate(0,0); opacity:.2;}}
/* ===== UI v2 · direction C (blend) with raised cards ===== */
[data-testid="stAppViewContainer"], [data-testid="stMain"] {background:#F7F6F3;}
.block-container {max-width:1260px !important;}
[data-testid="stMetric"], .loop, [data-testid="stExpander"] details, [data-testid="stDataFrame"],
[data-testid="stVerticalBlockBorderWrapper"]:has(> div > [data-testid="stVerticalBlock"]) {
  border-radius:10px !important; box-shadow:0 1px 3px rgba(23,21,43,.10), 0 12px 30px rgba(23,21,43,.12);}
[data-testid="stMetric"] {border:1px solid #ECEAF1 !important; transition:transform .15s ease, box-shadow .15s ease;}
[data-testid="stDataFrame"] {background:#FFFFFF; padding:2px; border:1px solid #ECEAF1;}
.st-key-kpis [data-testid="stColumn"]:first-child [data-testid="stMetric"] {border-left:1px solid #ECEAF1 !important;}
.st-key-kpis [data-testid="stColumn"]:first-child [data-testid="stMetricValue"] {color:#B42318;}
/* KPI and loop cards are the buttons: the old rows of 'View…' and 'Open…' buttons sit invisibly on top */
.st-key-kpis [data-testid="stColumn"] {position:relative;}
.st-key-kpis [class*="st-key-kv"] {position:absolute !important; inset:0; z-index:3; margin:0 !important;}
.st-key-kpis [class*="st-key-kv"] .stButton, .st-key-kpis [class*="st-key-kv"] button {width:100%; height:100%;}
.st-key-kpis [class*="st-key-kv"] button {opacity:0; cursor:pointer;}
.st-key-kpis [data-testid="stColumn"]:hover [data-testid="stMetric"] {transform:translateY(-2px);
  box-shadow:0 2px 6px rgba(23,21,43,.10), 0 16px 34px rgba(23,21,43,.13); border-color:#CFC9F7 !important;}
.st-key-kpis [data-testid="stColumn"]:has(button:focus-visible) [data-testid="stMetric"] {outline:2px solid #6D5EF5; outline-offset:2px;}
.st-key-kpis [data-testid="stMetricLabel"] p::after {content:"  →"; color:#9A96AD;}
.loop {margin:6px 0 0 0; border-radius:10px; overflow:hidden; background:#FFFFFF; border:1px solid #ECEAF1;}
.loop > div {height:96px; box-sizing:border-box; border:0 !important; border-right:1px solid #EFEDF3 !important; border-radius:0 !important;
  background:#FFFFFF; transition:background .15s ease;}
.loop > div:last-child {border-right:0 !important;}
.loop .st {color:#4B3FD0; font-size:11.5px; font-weight:700;} .loop > div:last-child .st {color:#B4441C;}
.st-key-loopbtns {margin-top:-98px; position:relative; z-index:3;}
.st-key-loopbtns [data-testid="stHorizontalBlock"] {gap:0 !important;}
.st-key-loopbtns button {height:98px; opacity:0; cursor:pointer;}
.stMainBlockContainer:has(.st-key-l0 button:hover) .loop > div:nth-child(1),
.stMainBlockContainer:has(.st-key-l1 button:hover) .loop > div:nth-child(2),
.stMainBlockContainer:has(.st-key-l2 button:hover) .loop > div:nth-child(3),
.stMainBlockContainer:has(.st-key-l3 button:hover) .loop > div:nth-child(4) {background:#F6F4FF;}
.stMainBlockContainer:has(.st-key-loopbtns button:focus-visible) .loop {outline:2px solid #6D5EF5; outline-offset:2px;}
/* insights: tinted panels with a light-bulb mark, no side stripes */
.insight {background:#F1EEFF; border:0 !important; border-radius:10px; padding:14px 18px 14px 46px; position:relative;}
.insight::before {content:""; position:absolute; left:16px; top:15px; width:18px; height:18px;
  background:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%236D5EF5' stroke-width='2' stroke-linecap='round'%3E%3Cpath d='M9 18h6M10 22h4M12 2a7 7 0 0 0-4 12.7V17h8v-2.3A7 7 0 0 0 12 2z'/%3E%3C/svg%3E") no-repeat;}
.insight.money {background:#FDECEA;}
.insight.money::before {filter:hue-rotate(110deg) saturate(1.4);}
.insight .lbl {letter-spacing:0.04em; color:#4B3FD0;} .insight.money .lbl {color:#B42318;}
/* evidence: highlighted customer quotes */
.quote {border-left:0; background:#F1EEFF; border-radius:8px; padding:10px 14px; margin:8px 0 4px 0; color:#17152B; font-size:14.5px;}
/* page header subtitle */
.st-key-crumb_gap button {border:0 !important; background:transparent !important; padding:0 !important; min-height:0 !important; color:#4B3FD0 !important;}
.st-key-crumb_gap button p {font-weight:500;}
.page-sub {color:#5F5C70; font-size:14px; margin:-10px 0 14px 0;}
@media (max-width: 640px) {.loop > div {height:auto;} .st-key-loopbtns {margin-top:0;}}
</style>""", unsafe_allow_html=True)


# ------------------------------------------------------------------ helpers
def usd(x) -> str:
    x = float(x or 0)
    if abs(x) >= 1e6:
        return f"${x / 1e6:.2f}M"
    if abs(x) >= 1e3:
        return f"${x / 1e3:.0f}K"
    return f"${x:,.0f}"


def money(df: pd.DataFrame, cols) -> pd.DataFrame:
    """Readable money in tables: $350K, $1.2M. Empty stays empty (e.g. ARR missing in the CRM)."""
    df = df.copy()
    for c in cols:
        if c in df.columns:
            df[c] = [usd(v) if v is not None and not pd.isna(v) else "—" for v in df[c]]
    return df


def pill(text, kind="neutral") -> str:
    return f'<span class="pill {kind}">{text}</span>'


def secret(name):
    try:
        if name in st.secrets:
            return st.secrets[name]
    except Exception:
        pass
    return os.environ.get(name)


def get_client():
    if os.environ.get("GAPENGINE_TEST_FAKE") == "1":   # automated tests only
        from tests.test_pipeline import make_fake
        return make_fake(S.labels, pd.concat([S.sources, load_incoming()], ignore_index=True)
                         .drop_duplicates("source_id"))
    key = secret("ANTHROPIC_API_KEY") or S.get("manual_key")
    return make_client(S.settings["ai"]["provider"], key)


def usage_cost(usage: dict) -> float:
    prices = S.settings["ai"].get("price_per_mtok", {})
    return sum(i * prices.get(m, [0, 0])[0] / 1e6 + o * prices.get(m, [0, 0])[1] / 1e6 for m, (i, o) in (usage or {}).items())


def converging(placeholder, text="Echo is connecting the signals…"):
    import random
    random.seed(4)
    dots = "".join(f'<span style="--x:{random.randint(-260, 260)}px; --y:{random.randint(-28, 28)}px; '
                   f'animation-delay:{i * 0.08:.2f}s"></span>' for i in range(16))
    placeholder.markdown(f'<div class="converge">{dots}</div><div class="small" style="text-align:center">{text}</div>',
                         unsafe_allow_html=True)


def records_df(rows, kind):
    df = pd.DataFrame(rows)
    return normalize_accounts(df) if kind == "accounts" else validate_feedback(df)


# ------------------------------------------------------------------ boot: shared data + per-reviewer workspace
if "boot" not in S:
    S.boot = True
    S.settings = load_settings()
    S.catalog, S.usage, S.module_arr = load_catalog(), load_usage(), load_module_arr()
    S.risks, S.crm_records, S.votes = load_risks(), load_crm_records(), load_crm_votes()
    S.frs, S.decisions_seed, S.labels = load_feature_requests(), load_decisions(), load_labels()
    S.snapshot_meta, S.cache = {}, {}
    S.registry = registry_from_records(S.crm_records)
    if SNAPSHOT.exists():
        snap = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
        S.cache.update(snap.get("cache", {}))
        S.registry = snap.get("registry") or S.registry
        S.snapshot_meta = snap.get("meta", {})
    ws = st.query_params.get("ws")
    saved = workspace.load(ws) if ws else None
    if not ws:
        ws = workspace.new_id()
        st.query_params["ws"] = ws
    S.ws = ws
    if saved:
        S.sources = records_df(saved["sources"], "feedback")
        S.processed = records_df(saved["processed"], "feedback")
        S.accounts_src = records_df(saved["accounts_src"], "accounts")
        S.accounts = records_df(saved["accounts"], "accounts")
        S.overrides = {**empty_overrides(), **saved.get("overrides", {})}
        S.audit, S.runs = saved.get("audit", []), saved.get("runs", [])
        S.cache.update(saved.get("cache_extra", {}))
        S.registry = saved.get("registry") or S.registry
        S.role = saved.get("role", "Product")
    else:
        base = load_feedback()
        S.sources = validate_feedback(pd.concat([base, load_incoming()], ignore_index=True))
        S.processed = base
        S.accounts_src = S.accounts = load_accounts()
        S.overrides, S.audit, S.runs, S.role = empty_overrides(), [], [], "Customer Success"
    S.cache_extra = {}
    S.ai, S.ai_calls_total, S.session_usage = None, 0, {}
    S.page, S.gap, S.account, S.list_ver = "Overview", None, None, 0
    S.filters = {"search": "", "segments": [], "areas": [], "since": None}


def save_ws():
    workspace.save(S.ws, {
        "sources": S.sources.astype(str).to_dict("records"), "processed": S.processed.astype(str).to_dict("records"),
        "accounts_src": S.accounts_src.astype(str).to_dict("records"), "accounts": S.accounts.astype(str).to_dict("records"),
        "overrides": S.overrides, "audit": S.audit, "runs": S.runs, "cache_extra": S.cache_extra,
        "registry": S.registry, "role": S.role})


def log(action, target, prev="", new="", reason=""):
    S.audit.append({"at": datetime.now().strftime("%Y-%m-%d %H:%M"), "user": S.role, "action": action,
                    "target": target, "previous": str(prev), "new": str(new), "reason": reason})


def pending_changes() -> dict:
    src = set(zip(S.sources["source_id"], S.sources["text"]))
    proc = set(zip(S.processed["source_id"], S.processed["text"]))
    acc_changed = not S.accounts_src.astype(str).equals(S.accounts.astype(str))
    return {"new": len(src - proc), "removed": len(proc - src), "accounts": acc_changed}


def business(ai, accounts):
    """Rules stage, memoized per session so switching pages does not recompute. Entries keep their inputs alive,
    so an id() can never be reused by a different object while its entry exists."""
    key = (id(ai), id(accounts), json.dumps(S.overrides, sort_keys=True, default=str))
    memo = S.setdefault("_biz_memo", {})
    if key not in memo:
        if len(memo) >= 8:
            memo.clear()
        memo[key] = (ai, accounts, run_business_stage(ai, accounts, S.usage, S.settings, S.overrides, S.catalog,
                                                      S.votes, S.risks, S.module_arr, S.decisions_seed))
    return memo[key][2]


def summarize(res, processed) -> dict:
    r = res.ranked
    return {"kpi": {"Revenue at risk": res.portfolio_revenue_at_risk, "Impacted ARR": res.portfolio_affected_arr,
                    "ARR at risk": res.portfolio_arr_at_risk, "Unheard ARR at risk": res.portfolio_unlogged_arr_at_risk},
            "signals": int(len(res.findings)), "records": int(len(processed)),
            "source_ids": sorted(processed["source_id"].tolist()),
            "gaps": {} if r.empty else {g.gap_id: {"rank": int(g.rank), "name": g.name, "rar": float(g.revenue_at_risk),
                                                   "impacted": float(g.affected_arr), "accounts": int(g.affected_accounts),
                                                   "signals": int(g.mentions)} for g in r.itertuples()}}


def run_analysis(first=False):
    """Load new and changed records, extract, match, enrich, score, save a snapshot, compare with the last run."""
    t0 = time.time()
    pending = count_pending(S.sources, S.catalog, S.settings, S.cache)
    budget = int(S.settings["ai"].get("session_ai_call_budget", 120))
    if pending and S.ai_calls_total + pending > budget:
        st.warning(f"This run needs {pending} AI calls, over this session's demo budget ({budget}).")
        return False
    client = get_client() if pending else None
    if pending and client is None:
        st.warning(f"{max(pending - 1, 1)} new or changed signal(s) need the AI step and no API key is configured "
                   "here. Add one under Admin → Sources.")
        return False
    ph = st.empty()
    if pending:
        converging(ph)
    before = len(S.cache)
    try:
        ai = run_ai_stage(client, S.sources, S.catalog, S.settings, S.cache, registry=S.registry)
    except LLMError as e:
        ph.empty()
        st.warning(str(e))
        return False
    ph.empty()
    bad = [r for r in ai.records if r.get("status") == "quarantined"]
    if bad:
        st.error(f"{len(bad)} signal(s) could not be processed and were isolated. First error: "
                 f"{'; '.join(bad[0].get('problems', []))[:200]}")
    for k in list(S.cache)[before:]:
        S.cache_extra[k] = S.cache[k]
    S.registry = ai.registry
    S.ai_calls_total += ai.ai_calls
    usage = getattr(client, "usage", None) or {}
    for m, (i, o) in usage.items():
        t = S.session_usage.setdefault(m, [0, 0])
        t[0] += i
        t[1] += o
    prev_ids = set(S.runs[-1]["summary"]["source_ids"]) if S.runs else set()
    S.processed, S.accounts, S.ai = S.sources.copy(), S.accounts_src.copy(), ai
    res = business(ai, S.accounts)
    summ = summarize(res, S.processed)
    prev_gaps = S.runs[-1]["summary"]["gaps"] if S.runs else {}
    S.runs.append({
        "run_id": f"RUN-{len(S.runs) + 1:03d}", "started_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "duration_s": round(time.time() - t0, 1), "label": "Baseline" if first else "",
        "records_processed": int(len(S.processed)), "new_records": len(set(summ["source_ids"]) - prev_ids) if S.runs else 0,
        "signals_found": summ["signals"], "patterns_created": len(set(summ["gaps"]) - set(prev_gaps)) if S.runs else len(summ["gaps"]),
        "patterns_updated": sum(1 for g, v in summ["gaps"].items() if g in prev_gaps and v["signals"] != prev_gaps[g]["signals"]),
        "failed_records": sum(1 for r in ai.records if r.get("status") in ("quarantined", "needs_review")),
        "ai_calls": ai.ai_calls, "model_cost": round(usage_cost(usage), 4),
        "status": "Complete · live AI" if ai.ai_calls else "Complete · rules only (no new text)", "summary": summ})
    return True


# ------------------------------------------------------------------ AI stage for the current processed data
if S.ai is None:
    try:
        S.ai = run_ai_stage(None, S.processed, S.catalog, S.settings, S.cache, registry=S.registry)
        S.registry = S.ai.registry
        if not S.runs:
            res0 = business(S.ai, S.accounts)
            S.runs.append({"run_id": "RUN-001", "started_at": S.snapshot_meta.get("generated_at", "") or "saved run",
                           "duration_s": 0, "label": "Baseline", "records_processed": int(len(S.processed)),
                           "new_records": 0, "signals_found": int(len(res0.findings)),
                           "patterns_created": int(len(res0.ranked)), "patterns_updated": 0,
                           "failed_records": sum(1 for r in S.ai.records if r.get("status") in ("quarantined", "needs_review")),
                           "ai_calls": 0, "model_cost": round(usage_cost(S.snapshot_meta.get("usage_base", {})), 4),
                           "status": "Complete", "summary": summarize(res0, S.processed)})
    except LLMError:
        S.ai = None


# ------------------------------------------------------------------ callbacks
def go(page, gap=None, account=None, view=None):
    """Navigate. Applied at the top of the next run, before any widget is drawn."""
    S._goto = {"page": page, "gap": gap, "account": account, "view": view}


def back(which):
    S[which] = None
    S.list_ver += 1


def set_decision(gid, **kv):
    cur = S.overrides["decisions"].get(gid, {})
    for k, v in kv.items():
        old = cur.get(k, "")
        if str(v) != str(old):
            log(f"Decision: {k}", gid, old, v)
    S.overrides["decisions"][gid] = {**cur, **kv}


def approve_votes(keys):
    for k in keys:
        S.overrides["approved_votes"][k] = True
        log("Vote approved", k)


def echo_back(key, message, note=""):
    S.overrides["updates"][key] = {"at": date.today().isoformat(), "message": message, "note": note, "by": S.role}
    log("Echoed back", key, "", "Echoed back", note)


# ------------------------------------------------------------------ header
if S.get("_goto"):
    t = S.pop("_goto")
    S.page = t["page"]
    S.nav_sel = t["page"] if t["page"] in PAGES else None
    if t.get("gap") is not None:
        S.gap = t["gap"]
    if t.get("account") is not None:
        S.account = t["account"]
    if t.get("view") is not None:
        S[f"view_{t['page']}"] = t["view"]
if "nav_sel" not in S:
    S.nav_sel = "Overview"
if "role_sel" not in S:
    S.role_sel = S.role
for _p, _v in [("Product gaps", "All"), ("Accounts", "All"), ("Updates", "Draft ready")]:
    S.setdefault(f"view_{_p}", _v)


def on_nav():
    if S.nav_sel:
        S.page = S.nav_sel
        S.gap = S.account = None


WORDMARK = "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"
# ------------------------------------------------------------------ welcome: choose a role (production: from sign-in)
PERSONAS = [
    {"role": "Customer Success", "name": "Emma Clark", "initials": "EC", "title": "Customer Success Manager",
     "bg": "#FF7A59", "sees": "Your accounts at risk and customers to update"},
    {"role": "Product", "name": "Ryan Carter", "initials": "RC", "title": "Product Manager", "bg": "#9B91FF",
     "sees": "Gaps to review and decisions waiting on you"},
    {"role": "RevOps", "name": "Sarah Kim", "initials": "SK", "title": "RevOps", "bg": "#B7AFFF",
     "sees": "Data quality, unmatched signals and failed records"},
]
LOGO_SVG = ('<svg width="40" height="40" viewBox="0 0 48 48" xmlns="http://www.w3.org/2000/svg">'
            '<path d="M7.7 16.4 A18 18 0 0 1 31.6 7.7" stroke="#9B91FF" stroke-width="3.4" fill="none" stroke-linecap="round"/>'
            '<path d="M38.7 13.7 A18 18 0 0 1 34.3 38.7" stroke="#B7AFFF" stroke-width="4.4" fill="none" stroke-linecap="round"/>'
            '<path d="M25.6 41.9 A18 18 0 0 1 6.1 25.6" stroke="#FFFFFF" stroke-width="5.4" fill="none" stroke-linecap="round"/>'
            '<circle cx="24" cy="24" r="6" fill="#FF7A59"/></svg>')


def pick_role(role):
    S.pick = role


def enter_app():
    role = S.get("pick", S.role)
    S.entered, S.role, S.role_sel = True, role, role
    S.page, S.nav_sel, S.gap, S.account = "Overview", "Overview", None, None
    if role == "Customer Success" and "Emma Clark" in set(S.accounts["csm"]):
        S.csm_me = "Emma Clark"


def welcome():
    S.setdefault("pick", S.role if S.role in ROLES else "Product")
    st.markdown("""<style>
.stApp {background:#FAF8F5;}
.block-container {padding:0 !important; max-width:none !important;}
[data-testid="stHeader"] {background:transparent;}
[data-testid="stElementContainer"]:has(style) {display:none;}
.st-key-welcome [data-testid="stHorizontalBlock"] {gap:0;}
.wl {background:#16142E; min-height:100vh; box-sizing:border-box; padding:52px 64px; display:flex; flex-direction:column;}
.wl-logo {display:flex; align-items:center; gap:12px;} .wl-logo img {height:34px; display:block;}
.wl-mid {flex:1; display:flex; flex-direction:column; justify-content:center; gap:22px; padding:40px 0;}
.wl-tag {font-family:'Mona Sans',sans-serif; font-weight:700; font-size:48px; line-height:1.12; letter-spacing:-0.02em;}
.wl .wl-sub, .stMarkdown .wl p.wl-sub {margin:0 !important; max-width:640px; font-family:'Geist',sans-serif !important; font-weight:400 !important;
  font-size:19px !important; line-height:1.5 !important; color:#DDD9F5 !important;}
.wl-foot {font-size:13px; color:#A9A4CF;}
.st-key-wr {max-width:488px; margin:0 auto; padding:40px 24px; gap:14px;}
.wr-title {font-family:'Geist',sans-serif; font-weight:600; font-size:24px; letter-spacing:-0.01em; color:#16142E; margin-bottom:6px;}
[class*="st-key-rc_"] {position:relative; background:#FFFFFF; border:1px solid #E6E1D9; border-radius:12px; padding:16px 18px;
  margin-bottom:6px; transition:border-color .15s;}
[class*="st-key-rc_off"]:hover {border-color:#CBC4B8;}
[class*="st-key-rc_on"] {background:#F4F2FF; border-color:#6D5EF5; box-shadow:0 0 0 1px #6D5EF5;}
[class*="st-key-pick_"] {position:absolute !important; inset:0; width:100% !important; height:100% !important; z-index:3;
  margin:0 !important;}
[class*="st-key-pick_"] > div, [class*="st-key-pick_"] [data-testid="stButton"] {width:100% !important; height:100% !important;}
[class*="st-key-pick_"] button {width:100% !important; height:100% !important; opacity:0; cursor:pointer;}
.rc {display:flex; gap:14px; align-items:flex-start;}
.rc .av {width:40px; height:40px; flex:0 0 40px; border-radius:50%; color:#16142E; font-weight:600; font-size:14px;
  display:flex; align-items:center; justify-content:center;}
.rc .t {flex:1; min-width:0;} .rc .n {font-size:15px; font-weight:600; color:#16142E;}
.rc .r {font-size:13px; color:#6B6979; margin-top:1px;} .rc .s {font-size:13.5px; color:#45444B; margin-top:6px;}
@media (max-width: 640px) {
  /* phone: brand in a compact header, all three roles and Continue on the first screen */
  .wl {min-height:auto; padding:18px 20px 20px 20px;}
  .wl-logo {gap:9px;} .wl-logo svg {width:24px; height:24px;} .wl-logo img {height:20px;}
  .wl-mid {padding:16px 0 0 0; gap:8px;}
  .wl-tag {font-size:24px; line-height:1.15;}
  .wl .wl-sub, .stMarkdown .wl p.wl-sub {font-size:14.5px !important; line-height:1.4 !important;}
  .wl-foot {margin-top:10px; font-size:11.5px;}
  .st-key-wr {padding:24px 16px 28px 16px; gap:9px;}
  .wr-title {font-size:19px; margin:10px 0 2px 0;}
  [class*="st-key-rc_"] {padding:13px 14px; margin-bottom:0;}
  .rc {align-items:center; gap:12px;}
  .rc .av {width:34px; height:34px; flex:0 0 34px; font-size:12.5px;}
  .rc .n {font-size:15px;} .rc .r {font-size:12.5px;} .rc .s {display:none;}
  .rc .ck {width:18px; height:18px; flex:0 0 18px;}
  .st-key-enter_btn button {height:44px; margin-top:4px;}
}
.rc .ck {width:20px; height:20px; flex:0 0 20px; border-radius:50%; background:#6D5EF5; display:flex; align-items:center; justify-content:center;}
.st-key-enter_btn button {background:#6D5EF5 !important; border-color:#6D5EF5 !important; color:#FFFFFF !important;
  height:44px; border-radius:10px; margin-top:8px;}
.st-key-enter_btn button:hover {background:#5B4DE8 !important; border-color:#5B4DE8 !important;}
.st-key-enter_btn button p {font-size:14.5px; font-weight:600;}
.wr-sso {color:#5F5C70; font-size:13.5px; line-height:1.5; margin:-4px 0 12px 0;}
</style>""", unsafe_allow_html=True)
    with st.container(key="welcome"):
        left, right = st.columns([1.05, 1], vertical_alignment="center")
        left.markdown(
            f'<div class="wl"><div class="wl-logo">{LOGO_SVG}<img alt="Echo" src="data:image/png;base64,{WORDMARK}"></div>'
            '<div class="wl-mid"><div class="wl-tag"><div style="color:#9B91FF">Hear beyond the noise.</div>'
            '<div style="color:#B7AFFF">See the pattern.</div><div style="color:#FFFFFF">Shape what\'s next.</div></div>'
            '<p class="wl-sub">Turn customer feedback into roadmap priorities backed by revenue data.</p></div>'
            '<div class="wl-foot">Demo workspace · Illustrative data</div></div>', unsafe_allow_html=True)
        with right.container(key="wr"):
            st.markdown('<div class="wr-title">Choose your role</div><p class="wr-sso">Each team gets its own view. '
                        'In production, Echo reads your role from single sign-on (SSO).</p>', unsafe_allow_html=True)
            for i, p in enumerate(PERSONAS):
                on = S.pick == p["role"]
                check = ('<span class="ck"><svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="#FFFFFF" '
                         'stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5"/>'
                         '</svg></span>') if on else ""
                with st.container(key=f"rc_{'on' if on else 'off'}_{i}"):
                    st.markdown(f'<div class="rc"><span class="av" style="background:{p["bg"]}">{p["initials"]}</span>'
                                f'<div class="t"><div class="n">{p["title"]}</div><div class="r">Demo user: {p["name"]}</div>'
                                f'<div class="s">{p["sees"]}</div></div>{check}</div>', unsafe_allow_html=True)
                    st.button(f"Choose {p['title']}", key=f"pick_{i}", on_click=pick_role, args=(p["role"],), width="stretch")
            first = next(p["title"] for p in PERSONAS if p["role"] == S.pick)
            st.button(f"Continue as {first} →", key="enter_btn", type="primary", width="stretch", on_click=enter_app)


if not S.get("entered"):
    welcome()
    st.stop()

NAV = [("Overview", ":material/dashboard:"), ("Product gaps", ":material/layers:"),
       ("Accounts", ":material/apartment:"), ("Updates", ":material/campaign:")]
NAV_FOOT = [("How Echo works", ":material/help:"), ("Admin", ":material/settings:")]


def nav_to(page):
    S.gap = S.account = None
    S._close_sb = S.get("_close_n", 0) + 1   # a new value each time, so the closing script runs on every navigation
    S._close_n = S._close_sb
    go(page)


def switch_role(role):
    S.role = role
    if role == "Customer Success" and "Emma Clark" in set(S.accounts["csm"]):
        S.csm_me = "Emma Clark"


def last_run_label() -> str:
    try:
        mins = int((datetime.now() - datetime.strptime(S.runs[-1]["started_at"], "%Y-%m-%d %H:%M:%S")).total_seconds() // 60)
    except (IndexError, KeyError, TypeError, ValueError):
        return "Baseline loaded"
    return "Updated just now" if mins < 1 else (f"Updated {mins} min ago" if mins < 60 else f"Updated {mins // 60} h ago")


def nav_item(name, icon):
    with st.container(key=f"nav_{'on' if S.page == name else 'off'}_{name.replace(' ', '_')}"):
        st.button(name, icon=icon, key=f"navbtn_{name.replace(' ', '_')}", on_click=nav_to, args=(name,), width="stretch")


if os.environ.get("ECHO_SIMULATE_LATENCY"):   # test hook: makes reruns slow enough to see the loading states
    time.sleep(float(os.environ["ECHO_SIMULATE_LATENCY"]))

ME = next((p for p in PERSONAS if p["role"] == S.role), PERSONAS[0])
with st.sidebar:
    st.markdown(f'<div class="sb-brand">{LOGO_SVG.replace("width=\"40\" height=\"40\"", "width=\"28\" height=\"28\"")}'
                f'<img alt="Echo" src="data:image/png;base64,{WORDMARK}"></div>', unsafe_allow_html=True)
    for _n, _i in NAV:
        nav_item(_n, _i)
    with st.container(key="sidefoot"):
        n_sources = S.sources["channel"].nunique() + 2   # signal channels + CRM + usage
        st.markdown(f'<div class="sb-status"><span class="dot"></span>{last_run_label()} · {n_sources} sources</div>',
                    unsafe_allow_html=True)
        for _n, _i in NAV_FOOT:
            nav_item(_n, _i)
        with st.container(key=f"me_{ME['initials']}"):   # new key per role, so the menu closes after a switch
            st.markdown(f'<div class="me"><span class="av" style="background:{ME["bg"]}">{ME["initials"]}</span>'
                        f'<span class="t"><span class="n">{ME["name"]}</span><span class="r">{ME["title"]}</span></span>'
                        '<span class="chev">⌃</span></div>', unsafe_allow_html=True)
            with st.popover("Switch view", width="stretch"):
                st.markdown('<div class="sv">SWITCH VIEW</div>', unsafe_allow_html=True)
                for _p in PERSONAS:
                    st.button(f"{_p['name']} · {_p['title']}" + ("  ✓" if _p["role"] == S.role else ""),
                              key=f"sw_{_p['initials']}", on_click=switch_role, args=(_p["role"],), width="stretch")

_NAV_JS = """<script>(function(){try{var w=window.parent,d=w.document;if(w.__echoNav)return;w.__echoNav=1;var saw=false,t=null;
var sel='[class*="st-key-nav"] button,[class*="st-key-kv"] button,[class*="st-key-l"] button,[class*="st-key-mw"] button,'+
'[class*="st-key-og_"] button,[class*="st-key-top_"] button,[class*="st-key-r_go_"] button,[data-testid="stDataFrame"]';
d.addEventListener('click',function(e){if(!e.target.closest||!e.target.closest(sel))return;saw=false;d.body.classList.add('echo-nav');
d.querySelectorAll('[data-echo-pick]').forEach(function(x){x.removeAttribute('data-echo-pick');});
var it=e.target.closest('[class*="st-key-nav_o"]');if(it)it.setAttribute('data-echo-pick','1');
clearTimeout(t);t=setTimeout(function(){d.body.classList.remove('echo-nav');},8000);},true);
var check=function(){if(!d.body.classList.contains('echo-nav'))return;
var busy=d.querySelector('[data-testid="stStatusWidgetRunningIcon"]')||d.querySelector('[data-testid="stMain"] [data-stale="true"]');
if(busy){saw=true;return;}if(saw){d.body.classList.remove('echo-nav');d.querySelectorAll('[data-echo-pick]').forEach(function(x){x.removeAttribute('data-echo-pick');});}};
new w.MutationObserver(function(){w.requestAnimationFrame(check);}).observe(d.body,{subtree:true,childList:true,attributes:true,attributeFilter:['data-stale']});
}catch(e){}})();</script>"""

import streamlit.components.v1 as components
with st.sidebar:
    components.html(_NAV_JS, height=0)

_close_n = S.pop("_close_sb", 0)
if _close_n:   # on a phone the sidebar is an overlay: close it after navigation
    import streamlit.components.v1 as components
    with st.sidebar:
        components.html("<!-- " + str(_close_n) + " --><script>try{const w=window.parent;if(w.innerWidth<=640){"
                        "const b=w.document.querySelector('[data-testid=stSidebarCollapseButton] button');"
                        "if(b)b.click();}}catch(e){}</script>", height=0)

if S.page in ("Overview", "Product gaps", "Accounts", "Updates") and not (S.page == "Product gaps" and S.gap) \
        and not (S.page == "Accounts" and S.account):
    st.markdown(f"### {S.page}")
    _SUB = {"Overview": "Where revenue is at risk, and why.",
            "Product gaps": "Every gap ranked by Resonance Score, revenue at risk first.",
            "Accounts": "Every account with its gaps, revenue at risk and renewal."}
    if S.page in _SUB:
        st.markdown(f'<div class="page-sub">{_SUB[S.page]}</div>', unsafe_allow_html=True)

if S.ai is None:
    st.info(f"No saved AI run found. Run the analysis to process {len(S.sources)} signals "
            "(needs an API key under Admin → Sources).")
    if st.button("Run analysis", type="primary", icon=":material/play_arrow:"):
        if run_analysis(first=True):
            save_ws()
            st.rerun()
    if S.page not in ("Admin", "How Echo works"):
        st.stop()

res_all = business(S.ai, S.accounts) if S.ai is not None else None

# global filters (Overview header), applied to every workspace
f = S.filters
_detail = (S.page == "Product gaps" and S.gap is not None and res_all is not None and S.gap in set(res_all.ranked["gap_id"])) \
    or (S.page == "Accounts" and S.account is not None)
if res_all is not None and S.page not in ("Admin", "How Echo works") and not _detail:
    pc = pending_changes()
    c1, c2, c3, c4, c5 = st.container(key="filters").columns([2.2, 1.6, 1.6, 1.3, 1.5])
    f["search"] = c1.text_input("Search", f["search"], placeholder="Search gaps or accounts", label_visibility="collapsed")
    f["segments"] = c2.multiselect("Segment", sorted(S.accounts["segment"].unique()), f["segments"],
                                   placeholder="All segments", label_visibility="collapsed")
    f["areas"] = c3.multiselect("Product area", sorted(res_all.ranked["product_area"].dropna().unique()),
                                f["areas"], placeholder="All product areas", label_visibility="collapsed")
    since = c4.selectbox("Date range", ["All time", "Last 90 days", "Last 30 days"], label_visibility="collapsed",
                         index=["All time", "Last 90 days", "Last 30 days"].index(f.get("range", "All time")))
    f["range"] = since
    n_new = pc["new"] + pc["removed"]
    label = f"Run analysis · {n_new} new" if n_new else ("Run analysis · CRM edited" if pc["accounts"] else "Run analysis")
    if c5.button(label, type="primary" if (n_new or pc["accounts"]) else "secondary", width="stretch", key="run_btn",
                 icon=":material/play_arrow:"):
        if run_analysis():
            save_ws()
            go("Overview")
            st.rerun()

    # apply filters
    acc_f = S.accounts if not f["segments"] else S.accounts[S.accounts["segment"].isin(f["segments"])]
    ai_f = S.ai
    if f["areas"] or since != "All time":
        today = date.fromisoformat(str(S.settings["today"]))
        days = {"Last 90 days": 90, "Last 30 days": 30}.get(since)
        fl = [x for x in S.ai.findings if (not f["areas"] or x.get("product_area") in f["areas"])
              and (not days or (x.get("date") and (today - pd.to_datetime(x["date"]).date()).days <= days))]
        ai_f = replace(S.ai, findings=fl)
    res = business(ai_f, acc_f) if (ai_f is not S.ai or acc_f is not S.accounts) else res_all
else:
    res = res_all

if res is not None:
    ranked = res.ranked
    records = {r["source_id"]: r for r in res.records}
    fb_by_id = S.processed.set_index("source_id")
    acc_by_id = S.accounts.set_index("account_id")
    cat = S.catalog.set_index("capability_id")
    gap_channels = ({} if res.findings.empty else res.findings.groupby("gap_id")["channel"].apply(
        lambda s: [CHANNEL.get(c, c) for c in sorted(set(s), key=list(CHANNEL).index)]).to_dict())
    if f.get("search") and not ranked.empty:
        q = f["search"].lower()
        ranked = ranked[ranked["name"].str.lower().str.contains(q) | ranked["description"].fillna("").str.lower().str.contains(q)]


def routed(cls) -> list:
    return [r for r in res.records if r.get("classification") == cls]


def drivers(g) -> str:
    parts = []
    if g["revenue_at_risk"] > 0:
        types = [f"{t.lower()} {usd(g[f'arr_{t.lower().replace(chr(45), chr(95))}'])}" for t in RISK_TYPES
                 if g.get(f"arr_{t.lower().replace('-', '_')}", 0) > 0]
        parts.append(f"{usd(g['arr_at_risk'])} ARR at risk ({', '.join(types)})")
    else:
        parts.append(f"{usd(g['affected_arr'])} impacted ARR, none at risk yet")
    if g["renewing_90d"]:
        parts.append(f"{int(g['renewing_90d'])} renewal or go-live within 90 days")
    if g.get("expansion_blocked", 0):
        parts.append("an expansion is on hold")
    if not g["in_crm"]:
        parts.append("Heard by Echo: no CRM record")
    elif g["unlogged_arr_at_risk"] > 0:
        parts.append(f"{usd(g['unlogged_arr_at_risk'])} at risk with no vote")
    chans = gap_channels.get(g["gap_id"], [])
    if len(chans) >= 3:
        parts.append("seen in " + ", ".join(c.lower() for c in chans))
    return " · ".join(parts)


def what_changed():
    if len(S.runs) < 2:
        return None
    a, b = S.runs[-2]["summary"], S.runs[-1]["summary"]
    lines = []
    new_sig = b["signals"] - a["signals"]
    new_rec = len(set(b["source_ids"]) - set(a["source_ids"]))
    if new_rec:
        lines.append(f"**{new_rec} new records**, {max(new_sig, 0)} new signals")
    for gid, g in b["gaps"].items():
        o = a["gaps"].get(gid)
        if o is None:
            lines.append(f"**A new pattern is taking shape:** {g['name']} enters at #{g['rank']}")
            continue
        bits = []
        if o["rank"] != g["rank"] and (abs(o["rank"] - g["rank"]) >= 2 or g["signals"] != o["signals"]):
            bits.append(f"moved #{o['rank']} → #{g['rank']}")
        if g["signals"] > o["signals"]:
            bits.append(f"{g['signals'] - o['signals']} new signals support this gap")
        if round(g["impacted"]) != round(o["impacted"]):
            bits.append(f"impacted ARR {usd(o['impacted'])} → {usd(g['impacted'])}")
        if round(g["rar"]) != round(o["rar"]):
            bits.append(f"revenue at risk {usd(o['rar'])} → {usd(g['rar'])}")
        if bits:
            lines.append(f"**{g['name']}**: " + " · ".join(bits))
    kp = []
    for k, v in b["kpi"].items():
        ov = a["kpi"].get(k, 0)
        if shown(v) != shown(ov):
            kp.append(f"{k}: {'+' if v > ov else '−'}{usd(abs(shown(v) - shown(ov)))} ({usd(ov)} → {usd(v)})")
    return lines[:1] + kp + lines[1:]


def loop_stepper(g, res) -> str:
    """Where this gap is in the Echo Loop: HEAR → SEE → SHAPE → ECHO BACK."""
    up = res.updates
    mine = up[up["Product gap"] == g["name"]] if not up.empty and "Product gap" in up else up
    echoed = int((mine["Status"] == "Echoed back").sum()) if not mine.empty else 0
    owed = int((mine["Status"] != "Pending").sum()) if not mine.empty else 0
    stage = "ECHO BACK" if echoed else g["stage"]
    order = ["HEAR", "SEE", "SHAPE", "ECHO BACK"]
    desc = {"HEAR": f"{int(g['mentions'])} signals · {int(g['affected_accounts'])} accounts",
            "SEE": "Pattern in review" if g["stage"] != "HEAR" else "Needs review",
            "SHAPE": g["status"] if g["stage"] == "SHAPE" else "Decision pending",
            "ECHO BACK": f"{echoed}/{owed} customers updated" if owed else "After a decision"}
    cls = {"HEAR": "hear", "SEE": "see", "SHAPE": "shape", "ECHO BACK": "echo"}
    cur = order.index(stage)
    cells = []
    for i, st_ in enumerate(order):
        state = "on" if i == cur else ("done" if i < cur else "")
        cells.append(f"<div class='s {cls[st_]} {state}'>{st_}<span class='d'>{desc[st_]}</span></div>")
    return "<div class='stepper'>" + "".join(cells) + "</div>"


def shown(x) -> float:
    """The value exactly as usd() prints it, so a difference always matches the numbers on screen."""
    x = float(x or 0)
    if abs(x) >= 1e6:
        return round(x / 1e4) * 1e4
    if abs(x) >= 1e3:
        return round(x / 1e3) * 1e3
    return round(x)


KPI_HELP = {"Revenue at risk": "Exposed ARR × risk probability × how much the gap drives the risk. Each account once.",
            "Impacted ARR": "ARR of unique accounts affected by any open gap. Each account once."}


def delta_chip(name, before, after) -> str:
    d = shown(after) - shown(before)
    if not d:
        return ""
    risky = name == "Revenue at risk"
    cls = ("risk" if d > 0 else "good") if risky else "neu"
    return f"<span class='chip {cls}'>{'▲' if d > 0 else '▼'} {usd(abs(d))}</span>"


def what_changed_card() -> str:
    """The same comparison as what_changed(), laid out to show impact at a glance."""
    a, b = S.runs[-2]["summary"], S.runs[-1]["summary"]
    new_rec = len(set(b["source_ids"]) - set(a["source_ids"]))
    html = [f"<div class='wc'><div class='hd'>BEFORE → AFTER · {new_rec} NEW RECORD{'S' if new_rec != 1 else ''}</div>"]
    moves = []
    for gid, g in b["gaps"].items():
        o = a["gaps"].get(gid)
        if o is None:
            moves.append((0, f"<div class='move'><span class='chip up'>NEW #{g['rank']}</span><div><b>{g['name']}</b>"
                             f"<div class='sub'>A new pattern is taking shape</div></div></div>"))
            continue
        if not (o["rank"] > g["rank"] or g["signals"] > o["signals"]):
            continue
        bits = []
        if g["signals"] > o["signals"]:
            bits.append(f"+{g['signals'] - o['signals']} signals")
        if g.get("accounts", 0) > o.get("accounts", 0):
            n = g["accounts"] - o["accounts"]
            bits.append(f"+{n} account{'s' if n != 1 else ''}")
        if shown(g["impacted"]) != shown(o["impacted"]):
            bits.append(f"impacted ARR {usd(o['impacted'])} → {usd(g['impacted'])}")
        if shown(g["rar"]) != shown(o["rar"]):
            bits.append(f"revenue at risk {usd(o['rar'])} → {usd(g['rar'])}")
        d_imp, d_rar = g["impacted"] - o["impacted"], g["rar"] - o["rar"]
        why = ""
        if o["rank"] > g["rank"]:
            if d_imp > 0 and d_rar < 0.25 * d_imp:
                why = "Moved up on reach: more accounts and more impacted ARR. Revenue at risk stays small."
            elif d_rar > 0:
                why = f"Moved up mainly on revenue at risk (▲ {usd(shown(g['rar']) - shown(o['rar']))})."
        chip = f"▲ #{o['rank']} → #{g['rank']}" if o["rank"] > g["rank"] else f"#{g['rank']}"
        moves.append((g["rank"], f"<div class='move'><span class='chip up'>{chip}</span><div><b>{g['name']}</b>"
                                 f"<div class='sub'>{' · '.join(bits)}</div>"
                                 + (f"<div class='why'>{why}</div>" if why else "") + "</div></div>"))
    html += [m for _, m in sorted(moves)[:3]]
    for k in ("Revenue at risk", "Impacted ARR"):
        v, ov = b["kpi"].get(k, 0), a["kpi"].get(k, 0)
        chip = delta_chip(k, ov, v)
        if not chip:
            continue
        html.append(f"<div class='row'><span class='k' title='{KPI_HELP[k]}'>{k} <span class='q'>?</span></span>"
                    f"<span class='v'>{usd(ov)} → {usd(v)} {chip}</span></div>")
    return "".join(html) + "</div>"


def add_signal():
    text = (S.get("in_text") or "").strip()
    if not text:
        S.in_err = "Paste the customer's words first."
        return
    S.in_err = ""
    n = sum(1 for x in S.sources["source_id"] if str(x).startswith("NEW-SIG-")) + 1
    row = {"source_id": f"NEW-SIG-{n:02d}", "channel": S.in_channel, "account_id": S.in_acc,
           "date": str(S.settings["today"]), "text": text}
    S.sources = validate_feedback(pd.concat([S.sources, pd.DataFrame([row])], ignore_index=True))
    log("Signal added", row["source_id"], "", f"{CHANNEL[S.in_channel]} from {S.in_acc}")
    S.in_text = ""


def edit_account():
    aid = S.ie_acc
    acc = S.accounts_src.copy()
    i = acc.index[acc["account_id"] == aid][0]
    old = (acc.loc[i, "arr_usd"], acc.loc[i, "renewal_date"], acc.loc[i, "health_score"])
    acc.loc[i, "arr_usd"] = int(S[f"ie_arr_{aid}"])
    acc.loc[i, "renewal_date"] = S[f"ie_ren_{aid}"]
    acc.loc[i, "health_score"] = int(S[f"ie_h_{aid}"])
    S.accounts_src = normalize_accounts(acc)
    log("CRM edited", aid, old, (S[f"ie_arr_{aid}"], S[f"ie_ren_{aid}"], S[f"ie_h_{aid}"]))


# ================================================================== OVERVIEW
if S.page == "Overview" and res is not None:
    with st.expander("Change an input and rerun", icon=":material/edit:"):
        st.caption("Add a customer signal or change CRM data, then press Run analysis. New signals are read by Claude live; "
                   "CRM changes recalculate the impact. More options in ⚙ Admin → Sources.")
        ci1, ci2 = st.columns(2)
        with ci1:
            st.markdown("**Add a signal**")
            ids = list(S.accounts_src["account_id"])
            nm = S.accounts_src.set_index("account_id")["account_name"]
            st.selectbox("Account", ids, key="in_acc", format_func=lambda a: nm.get(a, a))
            st.selectbox("Source", list(CHANNEL), key="in_channel", format_func=CHANNEL.get)
            st.text_area("Customer's words", key="in_text", height=90,
                         placeholder="We still build our rotas in a spreadsheet. If scheduling isn't in Bob by Q2, we'll look elsewhere.")
            st.button("Add signal", key="in_add", on_click=add_signal)
            if S.get("in_err"):
                st.error(S.in_err)
        with ci2:
            st.markdown("**Edit an account**")
            aid = st.selectbox("Account", ids, key="ie_acc", format_func=lambda a: nm.get(a, a))
            a0 = S.accounts_src.set_index("account_id").loc[aid]
            st.number_input("ARR (USD)", 0, 5_000_000, int(a0["arr_usd"]), 1000, key=f"ie_arr_{aid}")
            st.date_input("Renewal date", a0["renewal_date"], key=f"ie_ren_{aid}")
            st.slider("Health score", 0, 100, int(a0["health_score"]), key=f"ie_h_{aid}")
            st.button("Save account", key="ie_save", on_click=edit_account)
    pc = pending_changes()
    last = S.runs[-1] if S.runs else {}
    if pc["new"] or pc["accounts"]:
        st.markdown(pill(f"{pc['new']} new signals waiting" if pc["new"] else "CRM data edited", "ai") +
                    "<span class='small'>Press Run analysis to bring them in.</span>", unsafe_allow_html=True)
    elif len(S.runs) > 1:
        st.markdown(pill(f"Analysis complete · {last.get('new_records', 0)} new records · "
                         f"{(lambda n: f'{n} pattern' + ('' if n == 1 else 's'))(last.get('patterns_updated', 0) + last.get('patterns_created', 0))} updated", "ok"),
                    unsafe_allow_html=True)

    k = st.container(key="kpis").columns(4)
    k[0].metric("Revenue at risk", usd(res.portfolio_revenue_at_risk),
                help="Estimate: exposed ARR × risk probability × how much the gap drives the risk. Each account once.")
    k[1].metric("Impacted ARR", usd(res.portfolio_affected_arr), help="ARR of unique accounts affected by any gap.")
    n_acc = res.account_gap["account_id"].nunique() if not res.account_gap.empty else 0
    k[2].metric("Accounts", f"{n_acc} of {len(acc_f)}", help="Accounts affected by at least one product gap.")
    k[3].metric("Open gaps", int((~ranked["status"].isin(["Released", "Not planned"])).sum()) if not ranked.empty else 0)
    b = k
    b[0].button("View gaps by revenue at risk", key="kv0", icon=":material/arrow_forward:", on_click=go, args=("Product gaps", None, None, "High impact"), width="stretch")
    b[1].button("View gaps by impacted ARR", key="kv1", icon=":material/arrow_forward:", on_click=go, args=("Product gaps", None, None, "All"), width="stretch")
    b[2].button("View affected accounts", key="kv2", icon=":material/arrow_forward:", on_click=go, args=("Accounts", None, None, "Affected"), width="stretch")
    b[3].button("View open gaps", key="kv3", icon=":material/arrow_forward:", on_click=go, args=("Product gaps", None, None, "All"), width="stretch")

    # Echo Loop
    n_sig = len(res.findings)
    n_see = int((ranked["stage"] == "SEE").sum()) if not ranked.empty else 0
    n_shape = int((ranked["stage"] == "SHAPE").sum()) if not ranked.empty else 0
    up = res.updates
    need = up[up["Status"] != "Pending"] if not up.empty else up
    done = int((need["Status"] == "Echoed back").sum()) if not need.empty else 0
    ready = int((need["Status"] == "Draft ready").sum()) if not need.empty else 0
    eb_n, eb_ob = (f"{ready} ready", "Updates to send") if ready else (f"{done}/{len(need)}", "Updates sent")
    st.markdown(f"""<div class="loop">
      <div><div class="st">HEAR</div><div class="ob">Signals</div><div class="n">{n_sig}</div></div>
      <div><div class="st">SEE</div><div class="ob">Patterns in review</div><div class="n">{n_see}</div></div>
      <div><div class="st">SHAPE</div><div class="ob">Priorities</div><div class="n">{n_shape}</div></div>
      <div><div class="st">ECHO BACK</div><div class="ob">{eb_ob}</div><div class="n">{eb_n}</div></div></div>""",
                unsafe_allow_html=True)
    lb = st.container(key="loopbtns").columns(4)
    lb[0].button("Open signals", key="l0", icon=":material/arrow_forward:", on_click=go, args=("Product gaps", None, None, "Signals"), width="stretch")
    lb[1].button("Open gaps in review", key="l1", icon=":material/arrow_forward:", on_click=go, args=("Product gaps", None, None, "Review"), width="stretch")
    lb[2].button("Open priorities", key="l2", icon=":material/arrow_forward:", on_click=go, args=("Product gaps", None, None, "Planned"), width="stretch")
    lb[3].button("Open updates", key="l3", icon=":material/arrow_forward:", on_click=go, args=("Updates", None, None, "Draft ready"), width="stretch")

    # Insights
    if not ranked.empty:
        loud = ranked.sort_values(["mentions", "affected_accounts"], ascending=False).iloc[0]
        top = ranked.iloc[0]
        if loud["gap_id"] != top["gap_id"]:
            st.markdown(f"<div class='insight'><div class='lbl'>INSIGHT · VOLUME ISN'T VALUE</div><div class='body'>"
                        f"<b>The loudest gap isn't the costliest.</b> <i>{loud['name']}</i>: {int(loud['mentions'])} signals, "
                        f"{int(loud['votes_in_crm'])} votes, {usd(loud['revenue_at_risk'])} at risk. <i>{top['name']}</i>: "
                        f"{int(top['mentions'])} signals, {int(top['votes_in_crm'])} vote{'s' if int(top['votes_in_crm']) != 1 else ''}, "
                        f"<b>{usd(top['revenue_at_risk'])} at risk</b>.</div></div>", unsafe_allow_html=True)
        if res.portfolio_arr_at_risk:
            st.markdown(f"<div class='insight money'><div class='lbl'>INSIGHT · UNHEARD ARR</div><div class='body'>"
                        f"<b>{usd(res.portfolio_unlogged_arr_at_risk)}</b> of {usd(res.portfolio_arr_at_risk)} ARR at risk comes from "
                        "accounts with no vote on the product feedback record. Votes show who logs, not who's at risk.</div></div>",
                        unsafe_allow_html=True)

    left, right = st.columns([3, 2])
    with left:
        st.markdown("#### Top gaps")
        top5 = ranked.head(6)
        tbl = pd.DataFrame({"Product gap": top5["name"], "Resonance Score": top5["resonance"],
                            "Accounts": top5["affected_accounts"], "Revenue at risk": top5["revenue_at_risk"],
                            "Stage": top5["stage"], "Trend": top5["trend"]})
        ev = st.dataframe(money(tbl, ["Revenue at risk"]), hide_index=True, width="stretch", on_select="rerun",
                          selection_mode="single-row", key=f"top_{S.list_ver}", column_config={
                              "Resonance Score": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%d",
                                                                                 help="Priority based on customer and commercial impact")})
        st.caption("Resonance Score: priority based on customer and commercial impact. Select a row to open it.")
        if ev.selection.rows:
            go("Product gaps", gap=top5.iloc[ev.selection.rows[0]]["gap_id"])
            S.list_ver += 1
            st.rerun()
    with right:
        changes = what_changed()
        st.markdown("#### What changed")
        if changes:
            st.markdown(what_changed_card(), unsafe_allow_html=True)
        else:
            st.caption("Run the analysis after new signals arrive to compare with the last run.")

    st.markdown(f"#### My work · {S.role}")
    sv = res.suggested_votes
    if S.role == "Product":
        cols = st.columns(4)
        review = ranked[ranked["status"].isin(["Heard", "In review"])]
        cols[0].metric("Gaps to review", len(review))
        cols[1].metric("Evidence requested", int(ranked["evidence_requested"].sum()))
        cols[2].metric("Decisions pending", int((~ranked["status"].isin(DECIDED)).sum()))
        cols[3].metric("Low-confidence findings", int((ranked["confidence"] == "Low").sum()))
        for g in review.head(4).itertuples():
            st.button(f"Review: {g.name} · {usd(g.revenue_at_risk)} at risk", key=f"mw_{g.gap_id}",
                      on_click=go, args=("Product gaps", g.gap_id))
    elif S.role == "Customer Success":
        csm = st.selectbox("Viewing as", sorted(S.accounts["csm"].unique()), key="csm_me")
        mine = res.account_gap[res.account_gap["csm"] == csm] if not res.account_gap.empty else res.account_gap
        my_up = up[(up["CSM"] == csm) & (up["Status"] == "Draft ready")] if not up.empty else up
        cols = st.columns(4)
        cols[0].metric("Votes to validate", int((sv["CSM"] == csm).sum()) if not sv.empty else 0)
        cols[1].metric("Accounts at risk", int(mine[mine["at_risk"]]["account_id"].nunique()) if not mine.empty else 0)
        cols[2].metric("Context requested", int(ranked[ranked["evidence_requested"]]["gap_id"].isin(set(mine["gap_id"])).sum()) if not mine.empty else 0)
        cols[3].metric("Customers to update", len(my_up))
        for u in my_up.head(4).to_dict("records"):
            st.button(f"Update {u['Account']}: {u['Product gap']} ({u['Product decision']})", key=f"mwu_{u['key']}",
                      on_click=go, args=("Updates", None, None, "Draft ready"))
    else:
        dq = data_quality_report(S.processed, S.accounts)
        cols = st.columns(4)
        cols[0].metric("Missing account data", int(S.accounts["arr_missing"].sum()))
        cols[1].metric("Unmatched signals", sum(1 for i in dq if "Unknown account" in i["issue"]))
        cols[2].metric("Failed records", sum(1 for r in res.records if r.get("status") in ("quarantined", "needs_review")))
        cols[3].metric("Low-confidence findings", int((ranked["confidence"] == "Low").sum()))
        st.button("Open data quality in Admin", key="mw_admin", on_click=go, args=("Admin",))

# ================================================================== PRODUCT GAPS
elif S.page == "Product gaps" and res is not None:
    if S.gap is None or S.gap not in set(res.ranked["gap_id"]):
        S.gap = None
        views = ["All", "Review", "High impact", "Rising", "Planned", "Released", "Signals", "Not a product gap"]
        c1, c2 = st.columns([6, 1])
        view = c1.segmented_control("Saved views", views, key="view_Product gaps", label_visibility="collapsed") or "All"
        whatif = c2.toggle("What-if", key="whatif_on")
        main, panel = (st.columns([3, 2]) if whatif else (st.container(), None))
        rk = ranked.copy()
        if view == "Review":
            rk = rk[rk["status"].isin(["Heard", "In review"]) | (rk["confidence"] == "Low")]
        elif view == "High impact":
            rk = rk.sort_values("revenue_at_risk", ascending=False).head(5)
        elif view == "Rising":
            rk = rk[rk["trend"] == "Rising"]
        elif view == "Planned":
            rk = rk[rk["status"].isin(["Prioritized", "Planned", "In progress"])]
        elif view == "Released":
            rk = rk[rk["status"] == "Released"]
        with main:
            if view == "Signals":
                fd = res.findings.sort_values("date", ascending=False)
                names = res.ranked.set_index("gap_id")["name"]
                st.dataframe(pd.DataFrame({
                    "Date": fd["date"], "Account": fd["account_id"].map(acc_by_id["account_name"]),
                    "Source": fd["channel"].map(CHANNEL), "Signal": fd["source_id"], "Product gap": fd["gap_id"].map(names),
                    "Customer wording": fd["evidence_quote"], "Confidence": fd.get("confidence", "medium")}),
                    hide_index=True, width="stretch")
                st.caption("HEAR: every atomic signal Echo extracted, with the customer's exact words.")
            elif view == "Not a product gap":
                def table_for(cls):
                    out = []
                    for r in routed(cls):
                        sid, cap = r["source_id"], r.get("matched_capability_id")
                        out.append({"Signal": sid, "Account": acc_by_id["account_name"].get(fb_by_id.loc[sid, "account_id"], fb_by_id.loc[sid, "account_id"]) if sid in fb_by_id.index else "",
                                    "Source": CHANNEL.get(fb_by_id.loc[sid, "channel"], "") if sid in fb_by_id.index else "",
                                    "Why": r.get("rationale", ""),
                                    "Existing capability": f"{cap}: {cat.loc[cap, 'capability']}" if cap in cat.index else ""})
                    return pd.DataFrame(out)
                st.markdown("**Enablement → CS** · the capability already exists")
                st.dataframe(table_for("enablement"), hide_index=True, width="stretch")
                st.markdown("**Bugs → Support**")
                st.dataframe(table_for("bug"), hide_index=True, width="stretch")
                st.markdown("**Not actionable**")
                st.dataframe(table_for("not_actionable"), hide_index=True, width="stretch")
            else:
                ids = rk["gap_id"].tolist()
                tbl = pd.DataFrame({
                    "Product gap": rk["name"], "Product area": rk["product_area"], "Resonance Score": rk["resonance"],
                    "Accounts": rk["affected_accounts"], "Segments": rk["segments"], "Signals": rk["mentions"],
                    "Impacted ARR": rk["affected_arr"],
                    "Revenue at risk": rk["revenue_at_risk"], "Stage": rk["stage"], "Status": rk["status"],
                    "Confidence": rk["confidence"], "Trend": rk["trend"], "Owner": rk["owner"].replace("", "—")})
                ev = st.dataframe(money(tbl, ["Impacted ARR", "Revenue at risk"]), hide_index=True, width="stretch",
                                  on_select="rerun", selection_mode="single-row", key=f"gaps_{S.list_ver}", column_config={
                                      "Resonance Score": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%d")})
                st.caption("Resonance Score: priority based on customer and commercial impact. Select a row to open the gap.")
                if ev.selection.rows:
                    S.gap = ids[ev.selection.rows[0]]
                    st.rerun()
        if panel is not None:
            with panel:
                st.markdown("**What-if** · preview only, source data never changes")
                w = {}
                for kk, lab in COMPONENTS.items():
                    w[kk] = st.slider(lab, 0.0, 1.0, float(S.settings["priority_weights"][kk]), 0.05, key=f"wi_{kk}")
                segs = st.multiselect("Included segments", sorted(S.accounts["segment"].unique()),
                                      sorted(S.accounts["segment"].unique()), key="wi_seg")
                effort = {}
                with st.expander("Estimated engineering effort"):
                    for g in res.ranked.head(8).itertuples():
                        effort[g.gap_id] = st.selectbox(g.name, ["—"] + list(EFFORT_SPRINTS), key=f"wi_ef_{g.gap_id}",
                                                        index=(list(EFFORT_SPRINTS).index(g.effort) + 1) if g.effort in EFFORT_SPRINTS else 0)
                s2 = json.loads(json.dumps(S.settings))
                s2["priority_weights"] = w
                acc2 = S.accounts[S.accounts["segment"].isin(segs)]
                r2 = run_business_stage(S.ai, acc2, S.usage, s2, S.overrides, S.catalog, S.votes, S.risks,
                                        S.module_arr, S.decisions_seed).ranked
                base_rank = res_all.ranked.set_index("gap_id")["rank"]
                out = pd.DataFrame({"Product gap": r2["name"], "Rank": r2["rank"],
                                    "Change": [int(base_rank.get(g, r) - r) for g, r in zip(r2["gap_id"], r2["rank"])],
                                    "Revenue at risk": r2["revenue_at_risk"], "Impacted ARR": r2["affected_arr"],
                                    "Accounts": r2["affected_accounts"], "Strategic": r2["strategic_accounts"],
                                    "Per sprint": [round(a / EFFORT_SPRINTS[effort.get(g)]) if effort.get(g) in EFFORT_SPRINTS else None
                                                   for g, a in zip(r2["gap_id"], r2["revenue_at_risk"])]})
                st.dataframe(money(out, ["Revenue at risk", "Impacted ARR", "Per sprint"]), hide_index=True, width="stretch", column_config={})
                st.caption("Change: positions moved vs the current ranking. Per sprint: revenue at risk per sprint of effort.")
    else:
        # ---------------------------------------------------------- Product Gap Detail
        gid = S.gap
        g = res.ranked.set_index("gap_id").loc[gid].to_dict()
        g["gap_id"] = gid
        st.button("Product gaps", key="crumb_gap", icon=":material/chevron_left:", on_click=back, args=("gap",))
        fr = S.frs[S.frs["record_id"] == gid]
        tags = [pill(f"{g['stage']} · {g['status']}", STATUS_KIND.get(g["status"], "neutral")),
                pill(f"{g['confidence']} confidence", "ai"), pill(g["trend"], "warn" if g["trend"] == "Rising" else "neutral"),
                pill(f"Product feedback {gid}" if g["in_crm"] else "Heard by Echo · no CRM record yet", "crm" if g["in_crm"] else "ai")]
        if not fr.empty:
            tags.append(pill(f"Feature request {fr.iloc[0]['fr_id']} · {fr.iloc[0]['status']}", "crm"))
        if g.get("missing_arr_accounts", 0):
            tags.append(pill("Incomplete impact: an account has no ARR", "warn"))
        st.markdown(f"### {g['name']}")
        st.markdown(" ".join(tags), unsafe_allow_html=True)
        st.markdown(loop_stepper(g, res), unsafe_allow_html=True)
        t_ov, t_ev, t_acc, t_dec = st.tabs(["Overview", "Evidence", "Accounts", "Decision"])
        fg = res.findings[res.findings["gap_id"] == gid].sort_values("date", ascending=False)
        ta = res.account_gap[res.account_gap["gap_id"] == gid].sort_values("arr_usd", ascending=False)

        with t_ov:
            def top_text(col):
                vals = [v for v in fg.get(col, pd.Series(dtype=str)).tolist() if str(v).strip()]
                return vals[0] if vals else "—"
            c1, c2 = st.columns([3, 2])
            with c1:
                st.markdown(f"**Problem statement:** {g['description']}")
                st.markdown(f"**Product area:** {g['product_area']} · **Owner:** {g['owner'] or '—'}")
                st.markdown(f"**Customer goal:** {top_text('use_case')}")
                st.markdown(f"**Current workaround:** {top_text('current_workaround')}")
                st.markdown(f"**Business impact:** {top_text('business_impact_note')}")
                st.markdown(f"<span class='small'><b>Drivers:</b> {drivers(g)}</span>", unsafe_allow_html=True)
                st.success(f"**Next best action:** {g['next_action']}")
            with c2:
                st.metric("Resonance Score", int(g["resonance"]), help="Priority based on customer and commercial impact")
                bd = pd.DataFrame({"Component": list(COMPONENTS.values()),
                                   "Weight": [S.settings["priority_weights"][k] for k in COMPONENTS],
                                   "Points": [g[f"c_{k}"] for k in COMPONENTS]})
                st.dataframe(bd, hide_index=True, width="stretch")
            st.markdown("#### Impact")
            with st.container(key="impact"):
                m = st.columns(5)
                m[0].metric("Accounts affected", int(g["affected_accounts"]))
                m[1].metric("Signals", int(g["mentions"]))
                m[2].metric("Votes", f"{int(g['votes_in_crm'])} logged", f"+{int(g['pending_votes'])} suggested by Echo",
                            delta_color="off", delta_arrow="off")
                m[3].metric("Strategic accounts", int(g["strategic_accounts"]))
                m[4].metric("Upcoming renewals", int(g["renewing_90d"]), help="Renewal or go-live within 90 days")
                m2 = st.columns(5)
                m2[0].metric("Total impacted ARR", usd(g["affected_arr"]))
                m2[1].metric("Impacted ARR at risk", usd(g["arr_at_risk"]),
                             help=" · ".join(f"{t}: {usd(g.get('arr_' + t.lower().replace('-', '_'), 0))}" for t in RISK_TYPES) +
                             ". Module risks count only the module's ARR.")
                m2[2].metric("Impacted ARR not at risk", usd(g["arr_not_at_risk"]))
                m2[3].metric("Estimated revenue at risk", usd(g["revenue_at_risk"]),
                             help="Exposed ARR × risk probability × gap contribution")
                m2[4].metric("Adoption impact", f"{int(g['adoption_accounts'])} accounts",
                             help="Declining usage, or the affected module is under 40% active users")
            with st.expander("AI brief for Product and CS"):
                st.caption("A bounded agent with read-only tools looks up the evidence, accounts and roadmap, then drafts a "
                           "brief. Every source and account it cites is checked. A person reviews before anything is shared.")
                agent_model = S.settings["ai"].get("agent_model", "claude-sonnet-5-5")
                bkey = brief_key(gid, res_all, agent_model)
                if st.button("Generate brief", key=f"brief_{gid}") or bkey in S.cache:
                    try:
                        client = get_client() if bkey not in S.cache else None
                        with st.spinner("Echo is looking things up…"):
                            out = run_gap_brief(client, agent_model, gid, res_all, S.catalog, S.cache)
                        if bkey in S.cache:
                            S.cache_extra[bkey] = S.cache[bkey]
                        S.ai_calls_total += out.get("ai_calls", 0)
                        bb, pb = out["brief"], out["brief"].get("product_brief", {})
                        st.markdown(pill("AI draft · needs review", "ai"), unsafe_allow_html=True)
                        for lab, kk in [("Problem", "problem"), ("Who is affected", "who_is_affected"),
                                        ("Evidence", "evidence_strength"), ("Commercial impact", "commercial_impact"),
                                        ("Already covered", "already_covered"), ("Recommendation", "recommendation")]:
                            if pb.get(kk):
                                st.markdown(f"**{lab}:** {pb[kk]}")
                        if bb.get("cs_talking_points"):
                            st.dataframe(pd.DataFrame(bb["cs_talking_points"]), hide_index=True, width="stretch")
                        st.caption(f"Sources: {', '.join(bb.get('sources_used', []))} · Steps: {' → '.join(out.get('steps', []))}")
                        if out.get("problems"):
                            st.warning("Needs review: " + " ".join(out["problems"]))
                    except LLMError as e:
                        st.warning(str(e))

        with t_ev:
            st.caption("Every signal links to the customer's exact words in the source record. No evidence, no signal.")
            for x in fg.itertuples():
                sig = {"churn": pill("churn signal", "risk"), "contraction": pill("contraction signal", "warn")}.get(x.commercial_signal, "")
                st.markdown(f"{pill('Heard by Echo', 'ai')}{pill(CHANNEL.get(x.channel, x.channel), 'neutral')}"
                            f"{pill(str(getattr(x, 'confidence', 'medium')).title() + ' confidence', 'neutral')}{sig} "
                            f"**{acc_by_id['account_name'].get(x.account_id, x.account_id)}** · {x.date} · "
                            f"<span class='mono'>{x.source_id}</span>"
                            f"<div class='quote'>“{x.evidence_quote}”</div>", unsafe_allow_html=True)
                ctx = [v for v in [f"Use case: {x.use_case}" if x.use_case else "",
                                   f"Workaround: {x.current_workaround}" if x.current_workaround else "",
                                   f"Business impact: {x.business_impact_note}" if x.business_impact_note else ""] if v]
                if ctx:
                    st.caption(" · ".join(ctx))
                with st.expander(f"Source {x.source_id}"):
                    st.text(fb_by_id.loc[x.source_id, "text"] if x.source_id in fb_by_id.index else "")

        with t_acc:
            sv = res.suggested_votes
            st.dataframe(money(pd.DataFrame({
                "Account": ta["account_name"], "Segment": ta["segment"], "ARR": ta["arr_usd"],
                "Renewal": ta["renewal_date"], "Risk": [f"{t} ({s})" if t else "—" for t, s in zip(ta["risk_type"], ta["risk_scope"])],
                "Adoption": ta["module_usage_pct"].map(lambda v: f"{int(v)}%" if pd.notna(v) else "—"),
                "Signals": ta["mentions"], "Gap contribution": ta["gap_contribution"].map(CONTRIB_LABEL),
                "Vote": ta["logged_in_crm"].map({True: "Logged", False: "Suggested"}),
                "Update status": [res.updates.set_index("key")["Status"].get(f"{gid}|{a}", "—") if not res.updates.empty else "—"
                                  for a in ta["account_id"]]}), ["ARR"]),
                hide_index=True, width="stretch")
            sv_g = sv[sv["key"].str.startswith(f"{gid}|")] if not sv.empty else sv
            if not sv_g.empty:
                st.markdown(f"**Suggested votes ({len(sv_g)})** · drafted from the customer's words, a CSM validates each one")
                show = sv_g.assign(Validate=False)
                cols = ["Validate", "Account", "CSM", "Use case", "Workaround today", "Business impact", "Evidence", "Source"]
                ed = st.data_editor(show[cols], hide_index=True, width="stretch", key=f"sv_{gid}", disabled=cols[1:])
                b1, b2, _ = st.columns([1, 1, 3])
                if b1.button("Validate selected", type="primary", key=f"vs_{gid}"):
                    approve_votes(list(show.loc[ed["Validate"].values, "key"]))
                    save_ws()
                    st.rerun()
                if b2.button("Validate all", key=f"va_{gid}"):
                    approve_votes(list(show["key"]))
                    save_ws()
                    st.rerun()
            with st.expander("Change risk attribution"):
                st.caption("How much this gap drives each account's risk. Echo proposes it; you can change it.")
                a_ids = ta["account_id"].tolist()
                ca, cb, cc = st.columns([2, 2, 2])
                aid = ca.selectbox("Account", a_ids, format_func=lambda a: acc_by_id.loc[a, "account_name"], key=f"ra_a_{gid}")
                cur = ta.set_index("account_id").loc[aid, "gap_contribution"]
                newc = cb.selectbox("Gap contribution", CONTRIBUTIONS, index=CONTRIBUTIONS.index(cur),
                                    format_func=CONTRIB_LABEL.get, key=f"ra_c_{gid}")
                why = cc.text_input("Reason", key=f"ra_r_{gid}")
                if st.button("Save attribution", key=f"ra_s_{gid}"):
                    S.overrides["contribution"][f"{gid}|{aid}"] = newc
                    log("Risk attribution", f"{gid}|{aid}", cur, newc, why)
                    save_ws()
                    st.rerun()

        with t_dec:
            dcur = {"status": g["status"], "note": g["decision_note"], "owner": g["owner"], "effort": g["effort"],
                    "target_date": g["target_date"]}
            c1, c2 = st.columns(2)
            with c1:
                st.markdown("**Product decision**")
                stt = st.selectbox("Status", STATUSES, index=STATUSES.index(dcur["status"]), key=f"d_s_{gid}",
                                   help="HEAR: Heard · SEE: In review · SHAPE: Prioritized, Planned, In progress, Released, Not planned")
                note = st.text_area("Decision note (shared with CS)", dcur["note"], key=f"d_n_{gid}", height=80)
                owner = st.text_input("Owner", dcur["owner"], key=f"d_o_{gid}")
                eff = st.selectbox("Engineering effort", ["—"] + list(EFFORT_SPRINTS), key=f"d_e_{gid}",
                                   index=(list(EFFORT_SPRINTS).index(dcur["effort"]) + 1) if dcur["effort"] in EFFORT_SPRINTS else 0)
                tgt = st.text_input("Target date", dcur["target_date"], key=f"d_t_{gid}", placeholder="2027-06-30")
                if st.button("Record decision", type="primary", key=f"d_save_{gid}"):
                    set_decision(gid, status=stt, note=note, owner=owner, effort="" if eff == "—" else eff, target_date=tgt)
                    save_ws()
                    st.rerun()
                if g["rar_per_sprint"] is not None and not pd.isna(g["rar_per_sprint"]):
                    st.metric("Revenue at risk per sprint", usd(g["rar_per_sprint"]))
                if stt in DECIDED or g["status"] in DECIDED:
                    n = int(g["affected_accounts"])
                    st.caption(f"Ready to share: {n} affected accounts get an update task in Updates.")
            with c2:
                st.markdown("**Review**")
                action = st.selectbox("Action", ["Confirm gap", "Relabel", "Merge into another gap", "Split (move signals to a new gap)",
                                                 "Reassign a signal", "Remove evidence", "Request evidence", "Reject finding"],
                                      key=f"r_a_{gid}")
                others = [x for x in res_all.ranked["gap_id"] if x != gid]
                gnames = res_all.ranked.set_index("gap_id")["name"]
                fids = fg["finding_id"].tolist()
                reason = ""
                if action == "Relabel":
                    newname = st.text_input("New name", g["name"], key=f"r_n_{gid}")
                elif action in ("Merge into another gap",):
                    target = st.selectbox("Into", others, format_func=lambda x: gnames.get(x, x), key=f"r_m_{gid}")
                elif action in ("Split (move signals to a new gap)", "Reassign a signal", "Remove evidence"):
                    sel = st.multiselect("Signals", fids, key=f"r_f_{gid}",
                                         format_func=lambda x: f"{x} · {fg.set_index('finding_id').loc[x, 'evidence_quote'][:50]}…")
                    if action == "Split (move signals to a new gap)":
                        newname = st.text_input("New gap name", key=f"r_sn_{gid}")
                    if action == "Reassign a signal":
                        target = st.selectbox("To gap", others, format_func=lambda x: gnames.get(x, x), key=f"r_t_{gid}")
                reason = st.text_input("Reason", key=f"r_r_{gid}")
                if st.button("Apply", key=f"r_go_{gid}"):
                    o = S.overrides
                    if action == "Confirm gap":
                        o["gap_status"][gid] = "approved"
                        log("Confirm", gid, g["review_status"], "approved", reason)
                    elif action == "Relabel":
                        o["gap_name"][gid] = newname
                        log("Relabel", gid, g["name"], newname, reason)
                    elif action == "Merge into another gap":
                        o["merge"][gid] = target
                        log("Merge", gid, gid, target, reason)
                        S.gap = target
                    elif action == "Split (move signals to a new gap)":
                        for fid in sel:
                            o["finding_gap"][fid] = f"NEW:{newname or 'New gap'}"
                        log("Split", gid, ", ".join(sel), newname, reason)
                    elif action == "Reassign a signal":
                        for fid in sel:
                            o["finding_gap"][fid] = target
                        log("Reassign", gid, ", ".join(sel), target, reason)
                    elif action == "Remove evidence":
                        for fid in sel:
                            o["removed"][fid] = True
                        log("Remove evidence", gid, ", ".join(sel), "removed", reason)
                    elif action == "Request evidence":
                        o["evidence_requests"][gid] = reason or "More evidence needed"
                        log("Request evidence", gid, "", "requested", reason)
                    elif action == "Reject finding":
                        o["gap_status"][gid] = "rejected"
                        log("Reject", gid, g["review_status"], "rejected", reason)
                        S.gap = None
                    save_ws()
                    st.rerun()
                hist = [a for a in S.audit if a["target"].startswith(gid)]
                if hist:
                    st.markdown("**History**")
                    st.dataframe(pd.DataFrame(hist)[["at", "user", "action", "previous", "new", "reason"]],
                                 hide_index=True, width="stretch")

# ================================================================== ACCOUNTS
elif S.page == "Accounts" and res is not None:
    ag, up = res.account_gap, res.updates
    today = date.fromisoformat(str(S.settings["today"]))
    if S.account is None:
        views = ["All", "Affected", "At risk", "Strategic", "Renewing soon", "Needs update"]
        view = st.segmented_control("Saved views", views, key="view_Accounts", label_visibility="collapsed") or "All"
        acc = S.accounts if not f["segments"] else S.accounts[S.accounts["segment"].isin(f["segments"])]
        rows = []
        for a in acc.itertuples():
            mine = ag[ag["account_id"] == a.account_id] if not ag.empty else ag
            ar = S.risks[(S.risks["account_id"] == a.account_id) & (S.risks["status"] == "open")]
            risk = ("Churn" if (ar["scope"] == "account").any() else "Downsell" if not ar.empty else
                    next((t for t in RISK_TYPES if not mine.empty and t in set(mine["risk_type"])), "—"))
            opn = int((up[(up["account_id"] == a.account_id) & (up["Status"] == "Draft ready")]).shape[0]) if not up.empty else 0
            usage = S.usage[S.usage["account_id"] == a.account_id]["active_user_pct_30d"]
            rows.append({"id": a.account_id, "Account": a.account_name, "Segment": a.segment,
                         "ARR": None if a.arr_missing else a.arr_usd, "Renewal": a.renewal_date,
                         "Risk": risk, "Adoption": f"{int(usage[usage > 0].mean())}%" if (usage > 0).any() else "—",
                         "Product gaps": len(mine), "Open updates": opn, "Owner": a.csm,
                         "_strategic": a.strategic, "_days": (a.renewal_date - today).days})
        tbl = pd.DataFrame(rows)
        if view == "Affected":
            tbl = tbl[tbl["Product gaps"] > 0]
        elif view == "At risk":
            tbl = tbl[tbl["Risk"] != "—"]
        elif view == "Strategic":
            tbl = tbl[tbl["_strategic"]]
        elif view == "Renewing soon":
            tbl = tbl[tbl["_days"] <= 90]
        elif view == "Needs update":
            tbl = tbl[tbl["Open updates"] > 0]
        if f.get("search"):
            tbl = tbl[tbl["Account"].str.lower().str.contains(f["search"].lower())]
        ids = tbl["id"].tolist()
        ev = st.dataframe(money(tbl.drop(columns=["id", "_strategic", "_days"]), ["ARR"]), hide_index=True, width="stretch",
                          on_select="rerun", selection_mode="single-row", key=f"acc_{S.list_ver}",
                          column_config={})
        st.caption("Select a row to open the account.")
        if ev.selection.rows:
            S.account = ids[ev.selection.rows[0]]
            st.rerun()
    else:
        aid = S.account
        a = acc_by_id.loc[aid]
        st.button("← Accounts", on_click=back, args=("account",))
        st.markdown(f"### {a['account_name']}")
        tags = [pill(a["segment"]), pill(a["region"]), pill(f"Owner: {a['csm']}")]
        if a["strategic"]:
            tags.append(pill("Strategic", "crm"))
        if a.get("lifecycle_stage") == "implementation":
            tags.append(pill(f"Implementing · go-live {a['go_live_date']}", "warn"))
        if a["arr_missing"]:
            tags.append(pill("ARR missing in the CRM: impact incomplete", "warn"))
        st.markdown(" ".join(tags), unsafe_allow_html=True)
        mine = ag[ag["account_id"] == aid] if not ag.empty else ag
        t1, t2, t3 = st.tabs(["Overview", "Gaps", "Activity"])
        with t1:
            m = st.columns(5)
            m[0].metric("ARR", "—" if a["arr_missing"] else usd(a["arr_usd"]))
            m[1].metric("Renewal", str(a["renewal_date"]), f"in {(a['renewal_date'] - today).days} days", delta_color="off",
                        delta_arrow="off")
            m[2].metric("Health", int(a["health_score"]))
            u = S.usage[S.usage["account_id"] == aid]
            m[3].metric("Adoption", f"{int(u[u['active_user_pct_30d'] > 0]['active_user_pct_30d'].mean())}%" if not u.empty else "—",
                        a["usage_trend"], delta_color="off",
                        delta_arrow={"declining": "down", "growing": "up"}.get(str(a["usage_trend"]), "off"))
            m[4].metric("Product gaps", len(mine))
            st.markdown("#### Active risks")
            ar = S.risks[(S.risks["account_id"] == aid) & (S.risks["status"] == "open")]
            rows = []
            for r in ar.itertuples():
                linked = mine[(mine["risk_type"].isin(["Churn"]) if r.scope == "account" else mine["risk_module"] == r.module)] if not mine.empty else mine
                rows.append({"Risk scope": "Account" if r.scope == "account" else f"Module: {r.module}",
                             "Risk outcome": r.outcome.replace("_", "-").title(), "Severity": r.severity.title(),
                             "Status": "Open (CRM)", "Linked gap": ", ".join(res.ranked.set_index("gap_id")["name"].get(x, x) for x in linked["gap_id"]) or "—",
                             "Evidence": r.note})
            sr = res.suggested_risks
            if not sr.empty:
                for r in sr[sr["account_id"] == aid].to_dict("records"):
                    rows.append({"Risk scope": r["Scope"], "Risk outcome": r["Outcome"], "Severity": r["Severity"],
                                 "Status": "Suggested by Echo", "Linked gap": r["Linked gap"],
                                 "Evidence": f"“{r['Evidence']}” ({r['Source']})"})
            if rows:
                st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
            else:
                st.caption("No active risks on this account.")
            st.markdown("#### Module adoption (30 days)")
            uu = u[["module", "active_user_pct_30d"]].rename(columns={"module": "Module", "active_user_pct_30d": "Active users %"})
            st.dataframe(uu, hide_index=True, width="stretch", column_config={
                "Active users %": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%d%%")})
        with t2:
            if mine.empty:
                st.caption("No product gaps raised by this account.")
            fa = res.findings[res.findings["account_id"] == aid]
            for mm in mine.itertuples():
                gi = res.ranked.set_index("gap_id").loc[mm.gap_id]
                key = f"{mm.gap_id}|{aid}"
                urow = res.updates.set_index("key").loc[key] if not res.updates.empty and key in set(res.updates["key"]) else None
                ustat = urow["Status"] if urow is not None else "—"
                fx = fa[fa["gap_id"] == mm.gap_id]
                first = lambda c: next((v for v in fx.get(c, []) if str(v).strip()), "—")
                with st.container(border=True):
                    c1, c2 = st.columns([5, 1.5])
                    c1.markdown(f"**{gi['name']}** {pill(gi['stage'] + ' · ' + gi['status'], STATUS_KIND.get(gi['status'], 'neutral'))}"
                                f"{pill('Vote logged', 'ok') if mm.logged_in_crm else pill('Vote suggested', 'ai')}"
                                f"{pill(mm.risk_type, 'risk') if mm.risk_type else ''}{pill('Update: ' + ustat, 'ok' if ustat == 'Echoed back' else 'neutral')}<br>"
                                f"<span class='small'><b>Use case:</b> {first('use_case')} · <b>Workaround:</b> {first('current_workaround')} · "
                                f"<b>Business impact:</b> {first('business_impact_note')}</span><br>"
                                f"<span class='small'><b>Product decision:</b> {gi['status']}{(': ' + gi['decision_note']) if gi['decision_note'] else ''}</span>",
                                unsafe_allow_html=True)
                    if not mm.logged_in_crm:
                        c2.button("Validate vote", key=f"av_{key}", on_click=approve_votes, args=([key],), width="stretch")
                    if ustat == "Draft ready":
                        c2.button("Mark as updated", key=f"eb_{key}", on_click=echo_back, args=(key, urow["Suggested update"]),
                                  type="primary", width="stretch")
                    c2.button("Open gap", key=f"og_{key}", on_click=go, args=("Product gaps", mm.gap_id), width="stretch")
        with t3:
            sig = S.processed[S.processed["account_id"] == aid].sort_values("date", ascending=False)
            st.dataframe(pd.DataFrame({"Date": sig["date"], "Source": sig["channel"].map(CHANNEL), "Record": sig["source_id"],
                                       "Classified as": [records.get(s_, {}).get("classification") or "—" for s_ in sig["source_id"]],
                                       "Content": sig["text"].str.slice(0, 140)}), hide_index=True, width="stretch")
            hist = [x for x in S.audit if x["target"].endswith(f"|{aid}")]
            if hist:
                st.markdown("**Activity log**")
                st.dataframe(pd.DataFrame(hist)[["at", "user", "action", "new", "reason"]], hide_index=True, width="stretch")

# ================================================================== UPDATES (ECHO BACK)
elif S.page == "Updates" and res is not None:
    st.markdown("<span class='small'><b>Echo back:</b> tell every affected customer what Product decided, and why.</span>",
                unsafe_allow_html=True)
    up = res.updates
    need = up[up["Status"] != "Pending"] if not up.empty else up
    rate = (need["Status"] == "Echoed back").mean() if not need.empty else 0
    m = st.columns(3)
    m[0].metric("Echo-back rate", f"{rate:.0%}" if rate else "Not started", help="Updated affected accounts ÷ affected accounts requiring an update")
    m[1].metric("Draft ready", int((up["Status"] == "Draft ready").sum()) if not up.empty else 0)
    m[2].metric("Pending a Product decision", int((up["Status"] == "Pending").sum()) if not up.empty else 0,
                help="The customer is waiting. A decision of Not planned also creates an update.")
    view = st.segmented_control("Views", ["Pending", "Draft ready", "Echoed back"], key="view_Updates",
                                label_visibility="collapsed") or "Draft ready"
    rows = up[up["Status"] == view] if not up.empty else up
    if S.role == "Customer Success" and S.get("csm_me") and not rows.empty:
        rows = rows[rows["CSM"] == S.csm_me]
    if rows.empty:
        st.caption("Nothing here. Record a Product decision on a gap to create update tasks." if view != "Echoed back"
                   else "No customers updated yet.")
    else:
        keys = rows["key"].tolist()
        ev = st.dataframe(rows[["Account", "CSM", "Product gap", "Product decision", "Suggested update", "Last contact", "Status"]],
                          hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row", key=f"up_{view}_{S.list_ver}")
        if ev.selection.rows:
            r = rows.iloc[ev.selection.rows[0]]
            with st.container(border=True):
                st.markdown(f"**{r['Account']}** · {r['Product gap']} · {pill(r['Product decision'], STATUS_KIND.get(r['Product decision'], 'neutral'))}",
                            unsafe_allow_html=True)
                msg = st.text_area("Suggested update (edit before sending)", r["Suggested update"], key=f"msg_{r['key']}", height=110)
                with st.expander("Copy as plain text"):
                    st.code(msg, language=None)
                note = st.text_input("Note", key=f"note_{r['key']}")
                if view != "Echoed back" and st.button("Mark as updated", type="primary", key=f"mark_{r['key']}"):
                    echo_back(r["key"], msg, note)
                    save_ws()
                    st.rerun()
        else:
            st.caption("Select a row to review, edit or copy the update.")

# ================================================================== HOW ECHO WORKS
elif S.page == "How Echo works":
    st.markdown("### How Echo works")
    st.markdown('<div class="how-sub">Hear beyond the noise. See the pattern. Shape what\'s next.</div>', unsafe_allow_html=True)
    steps = [("HEAR", "#9B91FF", "#16142E", "Reads calls, tickets, product feedback and email. AI pulls out each request with a "
              "verified customer quote.", "AI"),
             ("SEE", "#B7AFFF", "#16142E", "Groups requests into product gaps and matches them to existing feedback records. "
              "A person confirms each merge.", "AI + people"),
             ("SHAPE", "#16142E", "#16142E", "Ranks gaps by revenue at risk, impacted ARR and account breadth. Business rules "
              "do the math, not AI.", "Rules"),
             ("ECHO BACK", "#FF7A59", "#C2462A", "When Product decides, the CSM tells every affected customer what happened "
              "and why.", "People")]
    st.markdown('<div class="how">' + "".join(
        f'<div style="border-top-color:{c}"><div class="st" style="color:{lc}">{n}</div><div class="tx">{t}</div>'
        f'<div class="who">{w}</div></div>' for n, c, lc, t, w in steps) + '</div>'
        '<div class="how-line"><b>AI reads. Rules count. People decide.</b>'
        '<span>Scoring weights, architecture and assumptions are in Admin.</span></div>', unsafe_allow_html=True)
    st.button("Open Admin", icon=":material/settings:", on_click=nav_to, args=("Admin",))

# ================================================================== ADMIN
elif S.page == "Admin":
    st.markdown("### Admin")
    ADMIN_HELP = {
        "Sources": "Where the data comes from: calls, tickets, product feedback, email, CRM and usage. In V1, mock "
                   "files stand in for the connectors. Edit or upload records here, then press Run analysis.",
        "Runs": "Every analysis run: how many records it read, what it found, how long it took and what it cost.",
        "Mapping": "Records that could not be matched to an account, and accounts with missing ARR. Nothing is dropped "
                   "silently.",
        "Scoring": "The weights behind the Resonance Score. Business-owned and easy to change. Preview a change "
                   "safely in Product gaps → What-if.",
        "Users": "Who sees what by default: Product, Customer Success, RevOps and Support.",
        "Errors": "Records the AI could not process. They are isolated, so the rest of the run still completes.",
        "Audit": "A log of every change people make in Echo: confirmations, merges, decisions and customer updates. "
                 "Who did what, when and why. Real data: it fills as you act in the app.",
        "Evals": "How accurate the AI is, measured on this run against 60 records labelled by hand. Run it again "
                 "whenever the prompt or model changes.",
        "Architecture": "How the system fits together, from sources to decisions.",
        "Assumptions": "Every assumption behind the numbers, with its source and how it would be validated.",
    }
    ADMIN_SECS = list(ADMIN_HELP)
    S.setdefault("admin_sec", "Sources")

    def set_admin(sec):
        S.admin_sec = sec

    a_nav, a_body = st.columns([1, 4.6], gap="medium")
    with a_nav.container(key="adminnav"):
        for _sec in ADMIN_SECS:
            with st.container(key=f"anav_{'on' if S.admin_sec == _sec else 'off'}_{_sec}"):
                st.button(_sec, key=f"anavbtn_{_sec}", on_click=set_admin, args=(_sec,), width="stretch")
    _on = ADMIN_SECS.index(S.admin_sec)
    st.markdown(f"<style>[data-testid='stLayoutWrapper']:has(> [class*='st-key-asec_']:not(.st-key-asec_{_on})), "
                f"[class*='st-key-asec_']:not(.st-key-asec_{_on}) {{display:none;}}</style>", unsafe_allow_html=True)
    tabs = []
    for _i, _sec in enumerate(ADMIN_SECS):
        _c = a_body.container(key=f"asec_{_i}")
        _c.markdown(f"#### {_sec}")
        _c.markdown(f'<div class="admin-help">{ADMIN_HELP[_sec]}</div>', unsafe_allow_html=True)
        tabs.append(_c)
    with tabs[0]:
        cnt = S.sources["channel"].value_counts()
        st.dataframe(pd.DataFrame([
            ["Customer calls", "Call platform (e.g. Gong)", int(cnt.get("Call transcript", 0))],
            ["Support", "Ticketing (e.g. Zendesk)", int(cnt.get("Support ticket", 0))],
            ["Product feedback", "Feedback submissions", int(cnt.get("Product feedback", 0))],
            ["Email", "CSM mailboxes (opt-in)", int(cnt.get("Email", 0))],
            ["CRM", "Accounts, risks, feedback records, votes (e.g. Salesforce)", len(S.accounts_src)],
            ["Usage data", "Data warehouse (e.g. Snowflake)", int(S.usage["account_id"].nunique())],
        ], columns=["Source", "Production connector", "Records"]), hide_index=True, width="stretch")
        st.markdown("**Signals (calls, tickets, feedback, email)**")
        ed = st.data_editor(S.sources, num_rows="dynamic", hide_index=True, width="stretch", key="src_editor")
        up_file = st.file_uploader("Replace or add signals (CSV: source_id, channel, account_id, date, text)", type="csv")
        c1, c2, c3 = st.columns(3)
        if c1.button("Save signal edits"):
            new = validate_feedback(ed)
            if up_file is not None:
                new = validate_feedback(pd.concat([new, pd.read_csv(up_file, dtype=str)], ignore_index=True))
            S.sources = new.drop_duplicates("source_id", keep="last")
            log("Sources edited", "signals", "", f"{len(S.sources)} records")
            save_ws()
            st.success("Saved. Press Run analysis to process the changes.")
        st.markdown("**CRM accounts**")
        ea = st.data_editor(S.accounts_src.drop(columns=["arr_missing"], errors="ignore"), hide_index=True, width="stretch",
                            key="acc_editor", disabled=["account_id"])
        if c2.button("Save CRM edits"):
            S.accounts_src = normalize_accounts(ea)
            log("CRM edited", "accounts")
            save_ws()
            st.success("Saved. Press Run analysis to apply.")
        if c3.button("Reset demo data"):
            base = load_feedback()
            S.sources = validate_feedback(pd.concat([base, load_incoming()], ignore_index=True))
            S.processed, S.accounts_src, S.accounts = base, load_accounts(), load_accounts()
            S.overrides, S.audit, S.runs, S.ai = empty_overrides(), [], [], None
            save_ws()
            st.rerun()
        with st.expander("AI connection"):
            if secret("ANTHROPIC_API_KEY") or os.environ.get("GAPENGINE_TEST_FAKE") == "1":
                st.success("AI connected")
            else:
                S.manual_key = st.text_input("ANTHROPIC_API_KEY (this session only)", type="password")
            st.caption(f"Models: {S.settings['ai']['extraction_model']} (signals) · {S.settings['ai']['consolidation_model']} "
                       f"(patterns, brief) · prompt {S.settings['ai']['prompt_version']} · AI calls this session: {S.ai_calls_total}")
            if st.button("Build demo snapshot (full AI run)"):
                ph = st.empty()
                converging(ph, "Echo is reading every signal…")
                client = get_client()
                if client is None:
                    ph.empty()
                    st.warning("Add an API key first.")
                else:
                    cache = S.setdefault("snap_cache", {})   # successes are kept; a retry only re-sends failures
                    reg = registry_from_records(S.crm_records)
                    t0 = time.time()
                    base = load_feedback()
                    # Only the baseline is saved: new signals (the incoming batch, anything a reviewer adds) are
                    # processed by Claude live when someone presses Run analysis.
                    a1 = run_ai_stage(client, base, S.catalog, S.settings, cache, registry=reg)
                    u1 = {m: list(v) for m, v in (client.usage or {}).items()}
                    ph.empty()
                    failed = [r for r in a1.records if r.get("status") == "quarantined"]
                    co_fail = [p for p in a1.problems if "Consolidation" in p or "API error" in p]
                    if co_fail and not failed:
                        st.error("Signals were extracted, but grouping them into product gaps failed, so no snapshot "
                                 f"was created. Error: {'; '.join(co_fail)[:400]}. Press the button again to retry "
                                 "(extraction results are kept).")
                        st.stop()
                    if failed:
                        st.error(f"{len(failed)} of {len(a1.records)} signals failed, so no snapshot was created. "
                                 f"First error: {'; '.join(failed[0].get('problems', []))[:300]}. "
                                 "Press the button again to retry only the failed ones.")
                        st.stop()
                    snap = {"cache": cache, "registry": a1.registry, "overrides": {},
                            "meta": {"generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
                                     "extraction_model": S.settings["ai"]["extraction_model"],
                                     "consolidation_model": S.settings["ai"]["consolidation_model"],
                                     "prompt_version": S.settings["ai"]["prompt_version"], "usage_base": u1,
                                     "usage": client.usage, "items": len(base), "seconds": round(time.time() - t0)}}
                    st.success(f"Done in {round(time.time() - t0)}s · cost ${usage_cost(client.usage):.3f}. Download and add it "
                               "to the repository as data/demo_snapshot.json.")
                    st.download_button("Download demo_snapshot.json", json.dumps(snap, default=str), "demo_snapshot.json")
    with tabs[1]:
        if S.runs:
            rr = pd.DataFrame([{k: v for k, v in r.items() if k != "summary"} for r in S.runs])
            st.dataframe(rr.rename(columns={"run_id": "Run ID", "started_at": "Start time", "duration_s": "Duration (s)",
                                            "records_processed": "Records processed", "new_records": "New records",
                                            "signals_found": "Signals found", "patterns_created": "Patterns created",
                                            "patterns_updated": "Patterns updated", "failed_records": "Failed records",
                                            "ai_calls": "AI calls", "model_cost": "Model cost ($)", "status": "Status",
                                            "label": "Note"}), hide_index=True, width="stretch")
        meta = S.snapshot_meta
        if meta.get("usage"):
            cost = usage_cost(meta["usage"])
            st.caption(f"Full AI run of {meta.get('items')} records: ${cost:.3f} (${cost / max(meta.get('items', 1), 1) * 1000:.2f} "
                       f"per 1,000 records), {meta.get('seconds', '?')}s. Unchanged records are never processed twice.")
    with tabs[2]:
        dq = data_quality_report(S.sources, S.accounts_src)
        st.markdown("**Account mapping and data quality**")
        if dq:
            st.dataframe(pd.DataFrame(dq), hide_index=True, width="stretch")
        else:
            st.caption("Every record is mapped to an account.")
        miss = S.accounts_src[S.accounts_src["arr_missing"]]
        if not miss.empty:
            st.warning("Missing ARR: " + ", ".join(miss["account_name"]) + ". Impact shows as incomplete, never as $0.")
    with tabs[3]:
        st.dataframe(pd.DataFrame({"Component": list(COMPONENTS.values()),
                                   "Weight": [S.settings["priority_weights"][k] for k in COMPONENTS]}), hide_index=True)
        st.dataframe(pd.DataFrame({"Gap contribution": [CONTRIB_LABEL[k] for k in CONTRIBUTIONS],
                                   "Factor": [S.settings["risk"]["contribution_factor"][k] for k in CONTRIBUTIONS]}), hide_index=True)
    with tabs[4]:
        st.dataframe(pd.DataFrame([
            ["Product", "Product gaps, impact, evidence, priority, decisions"],
            ["Customer Success", "Assigned accounts, active risks, Product decisions, updates"],
            ["RevOps", "Runs, data quality, scoring, adoption, errors"],
            ["Support", "Read-only: gap linked to a ticket, other customers, current decision"]],
            columns=["Role", "Default view"]), hide_index=True, width="stretch")
        st.caption("Prototype: choose a role on the entry screen or switch it from the profile card. "
                   "Production: single sign-on and role-based access.")
    with tabs[5]:
        flagged = [r for r in (res.records if res else []) if r.get("status") in ("quarantined", "needs_review")]
        if flagged:
            st.dataframe(pd.DataFrame([{"Record": r["source_id"], "Status": r["status"],
                                        "Problem": "; ".join(r.get("problems", []))} for r in flagged]),
                         hide_index=True, width="stretch")
        else:
            st.caption("No failed records in this run.")
    with tabs[6]:
        if S.audit:
            st.dataframe(pd.DataFrame(S.audit), hide_index=True, width="stretch")
        else:
            st.caption("No actions yet. Confirm a gap, record a decision or send a customer update, and it appears here.")
    with tabs[7]:
        if res is not None:
            evr = evaluate(res.records, res.findings, S.labels)
            q = st.columns(4)
            q[0].metric("Classification accuracy", f"{evr['classification_accuracy']:.0%}")
            q[1].metric("Gap-match precision", f"{evr['gap_precision']:.0%}")
            q[2].metric("Gap recall", f"{evr['gap_recall']:.0%}")
            q[3].metric("Gaps found / expected", f"{evr['predicted_gaps']} / {evr['true_gaps']}")
            q2 = st.columns(4)
            q2[0].metric("False merges", len(evr["false_merges"]))
            q2[1].metric("False splits", len(evr["false_splits"]))
            q2[2].metric("Grounded-evidence rate", "100%", help="Every displayed quote was verified verbatim against its source")
            approved = len(S.overrides["approved_votes"])
            q2[3].metric("Vote validation rate", f"{approved / (approved + len(res.suggested_votes)):.0%}" if approved + len(res.suggested_votes) else "—")
            if evr["misclassified"]:
                st.dataframe(pd.DataFrame(evr["misclassified"]), hide_index=True, width="stretch")
    with tabs[8]:
        st.graphviz_chart("""
digraph G { rankdir=LR; node [shape=box, style="rounded,filled", fillcolor="#F5F5F7", fontname="Helvetica", fontsize=11];
  subgraph cluster_src { label="Sources (mock files in V1)"; style=dashed; fontname="Helvetica";
    calls [label="Customer calls"]; tickets [label="Support"]; fb [label="Product feedback"]; email [label="Email"]; }
  subgraph cluster_crm { label="CRM + usage"; style=dashed; fontname="Helvetica";
    acc [label="Accounts, ARR,\\nrenewals, risks", fillcolor="#E6F1FB"]; rec [label="Feedback records,\\nvotes, feature requests", fillcolor="#E6F1FB"];
    use [label="Usage, module ARR", fillcolor="#E6F1FB"]; }
  norm [label="Normalize +\\nvalidate"]; ext [label="Extract signals\\n(Claude Haiku)", fillcolor="#EEEDFE"];
  ground [label="Ground: quote must\\nexist verbatim", fillcolor="#FAEEDA"]; match [label="Match existing gaps,\\nconnect patterns\\n(Claude Sonnet)", fillcolor="#EEEDFE"];
  rules [label="Rules: impacted ARR,\\nrevenue at risk,\\nResonance Score"]; human [label="Human review +\\nProduct decision", fillcolor="#EAF3DE"];
  back [label="Echo Back:\\nCS updates customers", fillcolor="#EAF3DE"]; runs [label="Snapshots +\\nWhat changed"];
  calls -> norm; tickets -> norm; fb -> norm; email -> norm; norm -> ext -> ground -> match -> rules -> human -> back;
  rec -> match; acc -> rules; use -> rules; rules -> runs; }
""")
        st.markdown("""
**Data sources and integrations.** Calls, support tickets, product feedback and email, plus CRM accounts, risk records, feedback records and votes, feature requests, usage and module ARR. V1 reads representative files; production adapters read the existing systems.

**Workflow.** Normalize and validate → extract atomic signals (several per long record) → ground every quote → match existing feedback records before proposing a new gap → enrich with CRM and usage → calculate impact and the Resonance Score → human review and Product decision → Echo Back to CS. Each run is saved as a snapshot and compared with the previous one.

**AI, rules and review.** A smaller model (Claude Haiku) extracts signals; a stronger one (Claude Sonnet) matches patterns and drafts briefs. A fixed workflow, not a free agent, runs the core. Money and priority are deterministic rules. People confirm, merge, split, relabel, reassign, remove evidence, change risk attribution and record decisions; every action is audited.

**Quality, errors and scale.** Schema-validated output, retried once then isolated; no evidence, no signal; failed records never stop a run; missing ARR shows as incomplete, never $0. Content hashing means unchanged records are never reprocessed. At scale: scheduled background runs, embeddings to pre-select candidate matches before the model confirms, PII redaction before any text reaches a model, role-based access.
""")
    with tabs[9]:
        p = ROOT / "docs" / "ASSUMPTIONS.md"
        st.markdown(p.read_text(encoding="utf-8") if p.exists() else "See docs/ASSUMPTIONS.md")

save_ws()
