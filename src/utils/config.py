"""
SignalWatch — YAML configuration loader.

Loads config files from the `config/` directory relative to the project root.
Provides typed access to settings without hardcoded paths in business logic.
"""

import os
from functools import lru_cache
from typing import Any, Dict

import yaml


def _project_root() -> str:
    """Return the project root directory (two levels up from this file)."""
    return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


@lru_cache(maxsize=1)
def load_settings() -> Dict[str, Any]:
    """Load and cache config/settings.yaml."""
    path = os.path.join(_project_root(), "config", "settings.yaml")
    with open(path, "r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


@lru_cache(maxsize=1)
def load_scoring_config() -> Dict[str, Any]:
    """Load and cache config/scoring.yaml."""
    path = os.path.join(_project_root(), "config", "scoring.yaml")
    with open(path, "r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def get_setting(*keys: str, default: Any = None) -> Any:
    """
    Drill into the settings dict by key path.

    Example:
        get_setting("mock_api", "base_url")  →  "http://localhost:9000"
    """
    cfg = load_settings()
    for key in keys:
        if isinstance(cfg, dict):
            cfg = cfg.get(key)
        else:
            return default
    return cfg if cfg is not None else default


def project_root() -> str:
    """Public accessor for the project root path."""
    return _project_root()
