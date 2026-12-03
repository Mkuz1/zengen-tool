import subprocess
import unittest

from rwcontrol.adb import Adb, AdbError, encode_input_text, shell_quote


class FakeRun:
    def __init__(self, stdout=b"", rc=0, stderr=b""):
        self.calls, self.stdout, self.rc, self.stderr = [], stdout, rc, stderr

    def __call__(self, cmd, **kw):
        self.calls.append(cmd)
        return subprocess.CompletedProcess(cmd, self.rc, self.stdout, self.stderr)


class AdbTests(unittest.TestCase):
    def test_devices_parsing(self):
        out = (b"List of devices attached\n"
               b"RWN520ABC   device usb:1-1 product:navigator model:T21G device:t21g transport_id:1\n"
               b"192.168.1.40:5555 device product:navigator model:T21G transport_id:2\n"
               b"XYZ unauthorized usb:1-2 transport_id:3\n\n")
        adb = Adb("adb", runner=FakeRun(out))
        devs = adb.devices()
        self.assertEqual([d.serial for d in devs], ["RWN520ABC", "192.168.1.40:5555", "XYZ"])
        self.assertEqual(devs[0].model, "T21G")
        self.assertTrue(devs[1].is_wifi)
        self.assertEqual(devs[2].state, "unauthorized")

    def test_serial_is_passed(self):
        run = FakeRun()
        adb = Adb("adb", runner=run)
        adb.serial = "S1"
        adb.key(3)
        self.assertEqual(run.calls[0], ["adb", "-s", "S1", "shell", "input", "keyevent", "3"])

    def test_notify_quotes_text(self):
        run = FakeRun()
        adb = Adb("adb", runner=run)
        adb.notify("Boss's PC", "Stop; rm -rf $HOME")
        remote = run.calls[0][-1]
        self.assertIn("'Boss'\\''s PC'", remote)
        self.assertIn("'Stop; rm -rf $HOME'", remote)
        self.assertTrue(remote.startswith("'cmd' 'notification' 'post'"))

    def test_input_text_encoding(self):
        self.assertEqual(encode_input_text("hi there"), "hi%sthere")
        self.assertEqual(shell_quote("a'b"), "'a'\\''b'")

    def test_error_raised(self):
        adb = Adb("adb", runner=FakeRun(rc=1, stderr=b"error: no devices/emulators found"))
        with self.assertRaisesRegex(AdbError, "no devices"):
            adb.devices()

    def test_connect_failure(self):
        adb = Adb("adb", runner=FakeRun(b"failed to connect to 10.0.0.5:5555"))
        with self.assertRaises(AdbError):
            adb.connect("10.0.0.5")

    def test_screen_size_override(self):
        adb = Adb("adb", runner=FakeRun(b"Physical size: 1280x720\nOverride size: 854x480"))
        self.assertEqual(adb.screen_size(), (854, 480))


if __name__ == "__main__":
    unittest.main()
