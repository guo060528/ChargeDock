"""ChargeDock domain logic; no UI and no network access."""
from __future__ import annotations

import json
import os
import time
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass
class Reading:
    key: str
    title: str
    model: str
    level: int | None = None
    charging: bool = False
    approximate: bool = False
    error: str = ""
    updated: float = 0


MODELS = {
    "mouse": ("雷柏 VT3S", "RAPOO VT3S"),
    "keyboard": ("VXE V87", "VXE V87"),
}


def atomic_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def defaults() -> dict:
    return {"interval": 60, "dismiss_seconds": 12, "sound": False, "language": "system",
            "alerts": {"mouse": {"enabled": True, "threshold": 20},
                       "keyboard": {"enabled": True, "threshold": 20}}}


def validate_config(value) -> dict:
    result = defaults()
    if not isinstance(value, dict):
        return result
    from i18n import LANGUAGES
    if isinstance(value.get("language"), str) and value["language"] in LANGUAGES:
        result["language"] = value["language"]
    if value.get("interval") in (30, 60, 120, 300):
        result["interval"] = value["interval"]
    if value.get("dismiss_seconds") in (8, 12, 20, 30):
        result["dismiss_seconds"] = value["dismiss_seconds"]
    result["sound"] = value.get("sound") is True
    alerts = value.get("alerts", {})
    for key in ("mouse", "keyboard"):
        item = alerts.get(key, {}) if isinstance(alerts, dict) else {}
        if not isinstance(item, dict):
            continue
        result["alerts"][key]["enabled"] = item.get("enabled", True) is True
        threshold = item.get("threshold", 20)
        if type(threshold) is int:
            result["alerts"][key]["threshold"] = max(1, min(99, threshold))
    return result


def load_config(path: Path) -> dict:
    try:
        return validate_config(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):
        return defaults()


class AlertPolicy:
    """One reminder per low-battery episode, with 5% recovery hysteresis."""
    def __init__(self):
        self.notified: set[str] = set()
        self.snoozed_until = 0.0

    def evaluate(self, readings: list[Reading], config: dict, now: float | None = None) -> list[Reading]:
        now = time.time() if now is None else now
        notifications = []
        for reading in readings:
            if reading.key not in ("mouse", "keyboard"):
                continue
            item = config["alerts"][reading.key]
            if not item["enabled"]:
                self.notified.discard(reading.key)
                continue
            if reading.level is None or reading.error:
                continue
            threshold = item["threshold"]
            if reading.charging or reading.level > min(99, threshold + 5):
                self.notified.discard(reading.key)
                continue
            if now < self.snoozed_until:
                continue
            if reading.level <= threshold and reading.key not in self.notified:
                notifications.append(reading)
                self.notified.add(reading.key)
        return notifications


def merge_reading(previous: Reading | None, current: Reading) -> Reading:
    """Keep showing the last known level when a new read returned no value."""
    if current.level is not None or previous is None or previous.level is None:
        return current
    return Reading(current.key, current.title, current.model, previous.level, previous.charging,
                   previous.approximate, current.error, previous.updated)


def load_last(path: Path) -> dict:
    """One stored value per device, so a sleeping mouse still has something to show."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {}
    result = {}
    for key in MODELS:
        item = raw.get(key) if isinstance(raw, dict) else None
        if not isinstance(item, dict):
            continue
        level = item.get("level")
        if type(level) is not int or not 0 <= level <= 100:
            continue
        updated = item.get("updated")
        result[key] = Reading(key, *MODELS[key], level, item.get("charging") is True,
                              item.get("approximate") is True, "", updated if type(updated) in (int, float) else 0)
    return result


def save_last(path: Path, readings) -> None:
    data = {key: {"level": value.level, "charging": value.charging,
                  "approximate": value.approximate, "updated": value.updated}
            for key, value in readings.items() if value.level is not None}
    if data:
        atomic_json(path, data)


def read_all(keys=None) -> list[Reading]:
    import rapoo_proto
    import vgn_proto
    import hid_win as hw
    keys = list(MODELS) if keys is None else list(keys)
    if any(key not in MODELS for key in keys) or len(set(keys)) != len(keys):
        raise ValueError("Unknown or duplicate device keys")
    if not keys:
        return []
    try:
        interfaces = hw.enumerate_hid()
    except Exception as exc:
        return [Reading(key, *MODELS[key], error=f"暂时无法读取：{exc}") for key in keys]
    result = []
    for key in keys:
        try:
            reader = rapoo_proto if key == "mouse" else vgn_proto
            value = reader.read_device(interfaces)
            reading = Reading(key, *MODELS[key], value.level, value.charging,
                              error=value.error, updated=time.time())
        except Exception as exc:
            reading = Reading(key, *MODELS[key], error=f"暂时无法读取：{exc}")
        result.append(reading)
    return result


def poll_to_file(path: Path, key=None) -> int:
    keys = [key] if isinstance(key, str) else key
    atomic_json(path, [asdict(r) for r in read_all(keys)])
    return 0


def read_poll_file(path: Path, expected_keys=None) -> list[Reading]:
    expected_keys = list(MODELS) if expected_keys is None else expected_keys
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list) or len(raw) != len(expected_keys):
        raise ValueError("Incomplete device results")
    readings = [Reading(**item) for item in raw]
    if [r.key for r in readings] != expected_keys:
        raise ValueError("Unexpected devices")
    for reading in readings:
        if reading.level is not None and (type(reading.level) is not int or not 0 <= reading.level <= 100):
            raise ValueError("Invalid battery level")
    return readings


def user_data_dir() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData/Local"))) / "ChargeDock"
