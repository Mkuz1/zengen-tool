import os
import tempfile
import unittest

os.environ["LOCALAPPDATA"] = tempfile.mkdtemp()  # keep settings out of the real profile

from rwcontrol import i18n  # noqa: E402
from rwcontrol.adb import Adb  # noqa: E402
from rwcontrol.api import Api, AppError  # noqa: E402
from tests.test_adb import FakeRun  # noqa: E402


def make_api(stdout=b"", rc=0):
    api = Api()
    api.set_language("en")
    run = FakeRun(stdout, rc)
    api._adb = Adb("adb", runner=run)
    return api, run


class ApiTests(unittest.TestCase):
    def tearDown(self):
        i18n.set_lang("en")

    def test_message_needs_device(self):
        api, _ = make_api()
        with self.assertRaisesRegex(AppError, "No headset"):
            api.send_message("PC", "hello")

    def test_message_sent_with_default_title_in_french(self):
        api, run = make_api()
        api.set_language("fr")
        api.select("192.168.1.57:5555")
        res = api.send_message("", "Bonjour l'équipe", wake=False)
        self.assertEqual(res["title"], "Message du PC")
        self.assertIn("'Bonjour l'\\''équipe'", run.calls[-1][-1])

    def test_french_errors(self):
        api, _ = make_api()
        api.set_language("fr")
        with self.assertRaisesRegex(AppError, "adresse IP"):
            api.connect("", 5555)
        with self.assertRaisesRegex(AppError, "port"):
            api.connect("10.0.0.2", "abc")

    def test_connect_failure_is_reported(self):
        api, _ = make_api(b"failed to connect to 10.0.0.9:5555")
        with self.assertRaisesRegex(AppError, "Could not connect"):
            api.connect("10.0.0.9", 5555)

    def test_discover_reads_mdns(self):
        out = (b"List of discovered mdns services\n"
               b"adb-RWN520-abc\t_adb-tls-connect._tcp\t192.168.1.57:41234\n"
               b"adb-RWN520-abc\t_adb-tls-pairing._tcp\t192.168.1.57:37099\n")
        api, _ = make_api(out)
        api._scan_subnet = lambda port: []
        found = api.discover()["found"]
        self.assertEqual({(f["port"], f["kind"]) for f in found}, {(41234, "debug"), (37099, "pairing")})

    def test_default_quick_messages_follow_language(self):
        api, _ = make_api()
        self.assertIn("Stand by", api.default_quick())
        api.set_language("fr")
        self.assertIn("Restez en attente", api.default_quick())

    def test_ui_strings_complete(self):
        import json, re
        from pathlib import Path
        src = (Path(__file__).parent.parent / "ui" / "i18n.js").read_text(encoding="utf-8")
        key = re.compile(r"(?:^|,)\s*(\w+):\s*\"", re.M)
        en = set(key.findall(src.split("fr: {")[0]))
        fr = set(key.findall(src.split("fr: {")[1]))
        self.assertEqual(en - fr, set(), "keys missing in French")
        html = (Path(__file__).parent.parent / "ui" / "index.html").read_text(encoding="utf-8")
        used = set(re.findall(r'data-i18n(?:-html|-ph|-title)?="(\w+)"', html))
        self.assertEqual(used - en, set(), "keys used in HTML but not defined")


if __name__ == "__main__":
    unittest.main()
