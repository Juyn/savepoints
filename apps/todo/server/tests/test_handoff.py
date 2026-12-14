import base64
import importlib.util
import io
import os
import stat
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[2] / "deploy" / "handoff.py"


def load(key_path):
    with mock.patch.dict(os.environ, {"SAVEPOINTS_HANDOFF_KEY": str(key_path)}):
        spec = importlib.util.spec_from_file_location("handoff", SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    return mod


class Handoff(unittest.TestCase):
    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            h = load(tmp / "handoff.key")
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(h.main(["key"]), 0)
            (tmp / "key.pub").write_text(out.getvalue())
            self.assertEqual(stat.S_IMODE((tmp / "handoff.key").stat().st_mode), 0o600)

            sealed = io.StringIO()
            with mock.patch.dict(os.environ, {"SOME_TOKEN": "s3cr3t-value"}), redirect_stdout(sealed):
                self.assertEqual(h.main(["seal", str(tmp / "key.pub"), "SOME_TOKEN", "token = {}"]), 0)
            self.assertNotIn(b"s3cr3t", base64.b64decode(sealed.getvalue()))

            said = io.StringIO()
            with mock.patch("sys.stdin", io.StringIO(sealed.getvalue())), redirect_stdout(said):
                self.assertEqual(h.main(["open", str(tmp / "out.ini")]), 0)
            self.assertEqual((tmp / "out.ini").read_text(), "token = s3cr3t-value\n")
            self.assertEqual(stat.S_IMODE((tmp / "out.ini").stat().st_mode), 0o600)
            self.assertNotIn("s3cr3t", said.getvalue())          # never echoed
            self.assertFalse((tmp / "handoff.key").exists())     # one use only

    def test_empty_secret_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            h = load(Path(tmp) / "handoff.key")
            with mock.patch.dict(os.environ, {"SOME_TOKEN": ""}):
                self.assertEqual(h.main(["seal", "nowhere.pub", "SOME_TOKEN"]), 1)


if __name__ == "__main__":
    unittest.main()
