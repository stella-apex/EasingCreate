from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from .curve_model import EasingCurve


def get_config_dir() -> Path:
    d = Path.home() / ".easing_create"
    d.mkdir(parents=True, exist_ok=True)
    return d


def load_user_settings() -> Dict[str, Any]:
    path = get_config_dir() / "settings.json"
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_user_settings(settings: Dict[str, Any]) -> None:
    try:
        path = get_config_dir() / "settings.json"
        path.write_text(json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def load_favorite_presets() -> List[EasingCurve]:
    path = get_config_dir() / "favorites.json"
    if not path.exists():
        return []
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, list):
            return []
        return [EasingCurve.from_dict(item) for item in raw if isinstance(item, dict)]
    except Exception:
        return []


def save_favorite_presets(curves: List[EasingCurve]) -> None:
    try:
        path = get_config_dir() / "favorites.json"
        payload = [c.to_dict() for c in curves]
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass
