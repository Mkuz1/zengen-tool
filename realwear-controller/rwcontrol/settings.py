import json

from .adb import app_data_dir

DEFAULTS = {
    "adb_path": "",
    "last_host": "",
    "last_port": 5555,
    "sender_name": "PC",
    "wake_on_message": True,
    "quick_messages": [
        "Please call me back",
        "Stand by",
        "Good job, task complete",
        "Return to base",
        "Check your work order",
        "Safety alert: stop work now",
    ],
}


def _path():
    return app_data_dir() / "settings.json"


def load() -> dict:
    data = dict(DEFAULTS)
    try:
        data.update(json.loads(_path().read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    return data


def save(data: dict) -> None:
    try:
        _path().write_text(json.dumps(data, indent=2), encoding="utf-8")
    except OSError:
        pass
