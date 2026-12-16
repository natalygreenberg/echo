"""Per-reviewer workspace: review decisions, edits and analysis runs survive a page refresh.

Each browser session gets a workspace ID in the URL (?ws=...). State is stored as JSON on the server,
so one reviewer's changes never leak into another reviewer's demo."""
import json
import os
import re
import uuid
from pathlib import Path

ROOT = Path(os.environ.get("ECHO_WORKSPACE_DIR", "/tmp/echo_workspaces"))


def new_id() -> str:
    return uuid.uuid4().hex[:10]


def _path(ws: str) -> Path:
    ws = re.sub(r"[^a-z0-9]", "", str(ws).lower())[:32] or "default"
    return ROOT / f"{ws}.json"


def load(ws: str) -> dict | None:
    p = _path(ws)
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def save(ws: str, state: dict) -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    p = _path(ws)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, default=str), encoding="utf-8")
    tmp.replace(p)
