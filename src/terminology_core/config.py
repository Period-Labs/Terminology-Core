"""Consumer configuration: which dictionary files, which default locale, which pins.

{"default_locale": "ja", "paths": ["concepts", "dictionaries"], "pins": {"pack": "1.0.0"}}
Paths are relative to the config file.
"""

from __future__ import annotations

import json
from pathlib import Path

from .registry import Registry

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = REPO_ROOT / "examples" / "terminology.config.json"


def load_registry(*, config=None, paths=None, pins=None, default_locale=None, strict=False) -> Registry:
    cfg = {}
    base = Path.cwd()
    if config is not None or not paths:
        cfg_path = Path(config) if config is not None else DEFAULT_CONFIG
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        base = cfg_path.parent
    use_paths = paths or [base / p for p in cfg.get("paths", [])]
    merged_pins = {**cfg.get("pins", {}), **(pins or {})}
    return Registry.load(use_paths, pins=merged_pins,
                         default_locale=default_locale or cfg.get("default_locale", "en"),
                         strict=strict)
