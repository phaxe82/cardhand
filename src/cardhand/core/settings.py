"""Persistent settings stored in `~/Library/Application Support/Cardhand/settings.json`.

Kept dead simple: a single dataclass loaded/saved as JSON. Corrupt files fall
back to defaults rather than crashing the app — better to lose a remembered
last destination than to refuse to launch.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, fields
from pathlib import Path

APP_NAME = "Cardhand"
SETTINGS_DIR = Path.home() / "Library" / "Application Support" / APP_NAME
SETTINGS_FILE = SETTINGS_DIR / "settings.json"


@dataclass
class Settings:
    last_destination: str | None = None
    proxy_codec: str = "prores_proxy_1080p"
    worker_count: int | None = None  # None = auto (os.cpu_count() // 2)

    def workers(self) -> int:
        if self.worker_count and self.worker_count > 0:
            return self.worker_count
        return max(1, (os.cpu_count() or 4) // 2)


def load() -> Settings:
    if not SETTINGS_FILE.is_file():
        return Settings()
    try:
        with SETTINGS_FILE.open() as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError):
        return Settings()
    known = {f.name for f in fields(Settings)}
    return Settings(**{k: v for k, v in data.items() if k in known})


def save(s: Settings) -> None:
    SETTINGS_DIR.mkdir(parents=True, exist_ok=True)
    tmp = SETTINGS_FILE.with_suffix(".json.tmp")
    with tmp.open("w") as f:
        json.dump(asdict(s), f, indent=2)
    tmp.replace(SETTINGS_FILE)
