"""
Tiny settings store: remembers the user's answers so we never ask twice.

Plain JSON file next to the database. Holds the things the launcher would
otherwise have to ask every run: gender baseline, lifestyle mix, confirmed
location, whether their climate is cold. First run fills it in; after that the
menu just uses it.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

DEFAULTS = {
    "gender": None,          # "men" | "women"
    "lifestyle_mix": "balanced",
    "location": None,        # confirmed "City, Country"
    "country": None,
    "cold_climate": None,    # True/False
    "gmail_connected": False,
}


class Settings:
    def __init__(self, path: str | None = None):
        self.path = Path(path or os.environ.get("VESTIO_SETTINGS", "vestio_settings.json"))
        self.data = dict(DEFAULTS)
        if self.path.exists():
            try:
                self.data.update(json.loads(self.path.read_text()))
            except json.JSONDecodeError:
                pass  # corrupt file -> fall back to defaults

    def get(self, key, default=None):
        return self.data.get(key, default)

    def set(self, key, value):
        self.data[key] = value
        self.save()

    def save(self):
        self.path.write_text(json.dumps(self.data, indent=2))

    def is_first_run(self) -> bool:
        # We consider it set up once a gender baseline + location are known.
        return self.data.get("gender") is None or self.data.get("location") is None
