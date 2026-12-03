import json

from .adb import app_data_dir

DEFAULTS = {
    "language": "en",
    "adb_path": "",
    "last_host": "",
    "last_port": 5555,
    "sender_name": "",
    "wake_on_message": True,
    "stay_connected": True,
    "quick_messages": None,  # None = built-in list in the current language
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
        _path().write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
