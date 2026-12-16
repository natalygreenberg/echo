from copy import deepcopy
from datetime import date
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
CONFIG_PATH = ROOT / "config" / "settings.yaml"


def load_settings(path: Path = CONFIG_PATH) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def today(settings: dict) -> date:
    return date.fromisoformat(str(settings["today"]))


def with_overrides(settings: dict, **changes) -> dict:
    s = deepcopy(settings)
    for key, value in changes.items():
        s[key] = value
    return s
