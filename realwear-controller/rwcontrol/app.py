"""Desktop window: the web interface in ui/ rendered by Edge WebView2 via pywebview."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import webview

from . import __version__
from .api import Api


def ui_dir() -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / "ui"


def _selftest(window, out_path):
    """Used by CI: load the UI in the real window, flip to French, report, quit."""
    result = {}
    try:
        window.events.loaded.wait(30)
        js = "document.querySelector('[data-page=connect] h1').textContent"
        result["en"] = window.evaluate_js(js)
        window.evaluate_js("(RW.setLang('fr'), 1)")
        result["fr"] = window.evaluate_js(js)
        window.evaluate_js("(RW.setLang('en'), 1)")
        result["ok"] = bool(result["en"]) and result["en"] != result["fr"]
    except Exception as e:  # noqa: BLE001
        result["error"] = repr(e)
    Path(out_path).write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    window.destroy()


def main():
    api = Api()
    window = webview.create_window(
        f"RealWear Controller {__version__}",
        url=str(ui_dir() / "index.html"),
        js_api=api,
        width=1200,
        height=800,
        min_size=(980, 660),
        background_color="#0b1026",
        text_select=True,
    )
    api._window = window
    if "--selftest" in sys.argv:
        out = sys.argv[sys.argv.index("--selftest") + 1]
        webview.start(_selftest, (window, out))
    else:
        webview.start()
