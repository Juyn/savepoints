import importlib.util
import os
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('touch_watchdog', os.path.join(HERE, 'touch-watchdog.py'))
tw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tw)


def fake_tree(root, hidraw='hidraw3'):
    """A fake /sys and /dev; hidraw=None leaves the device unbound."""
    sysfs, dev = os.path.join(root, 'sys'), os.path.join(root, 'dev')
    os.makedirs(dev)
    base = os.path.join(sysfs, 'bus/i2c/devices', tw.HID)
    os.makedirs(base)
    if hidraw:
        os.makedirs(os.path.join(base, '0018:04F3:2A1B.0001/hidraw', hidraw))
        open(os.path.join(dev, hidraw), 'w').close()
    return sysfs, dev


class FindHidrawTest(unittest.TestCase):
    def test_present(self):
        with tempfile.TemporaryDirectory() as root:
            sysfs, dev = fake_tree(root)
            self.assertEqual(tw.find_hidraw(sysfs, dev), os.path.join(dev, 'hidraw3'))

    def test_unbound(self):
        with tempfile.TemporaryDirectory() as root:
            sysfs, dev = fake_tree(root, hidraw=None)
            self.assertIsNone(tw.find_hidraw(sysfs, dev))

    def test_missing_device(self):
        with tempfile.TemporaryDirectory() as root:
            self.assertIsNone(tw.find_hidraw(os.path.join(root, 'sys'), os.path.join(root, 'dev')))


class ProbeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.sysfs, self.dev = fake_tree(self.tmp.name)
        self.find = lambda: tw.find_hidraw(self.sysfs, self.dev)

    def test_ok(self):
        seen = []

        def ioctl(fd, req, buf):
            seen.append((req, bytes(buf)[:1], len(buf)))
            return buf
        self.assertTrue(tw.probe(self.find, ioctl, timeout=1))
        self.assertEqual(seen, [(tw.HIDIOCGFEATURE_64, bytes([tw.REPORT_ID]), 64)])

    def test_oserror(self):
        def ioctl(fd, req, buf):
            raise OSError(5, 'I/O error')
        self.assertFalse(tw.probe(self.find, ioctl, timeout=1))

    def test_hang(self):
        def ioctl(fd, req, buf):
            time.sleep(1.5)
        start = time.monotonic()
        self.assertFalse(tw.probe(self.find, ioctl, timeout=0.2))
        self.assertLess(time.monotonic() - start, 1.0)

    def test_no_hidraw(self):
        self.assertFalse(tw.probe(lambda: None, lambda *a: self.fail('must not be called'), timeout=1))


class DecisionTest(unittest.TestCase):
    def run_step(self, state, now, results):
        calls, logs = [], []
        it = iter(results)
        tw.step(state, now, lambda: next(it), lambda: calls.append(now), logs.append)
        return calls, logs

    def test_healthy_is_silent(self):
        calls, logs = self.run_step(tw.new_state(), 1000, [True])
        self.assertEqual((calls, logs), ([], []))

    def test_failure_recovers_once_then_cooldown(self):
        state = tw.new_state()
        calls, logs = self.run_step(state, 1000, [False, True])
        self.assertEqual(calls, [1000])
        self.assertTrue(any('touchscreen back' in l for l in logs))
        calls, logs = self.run_step(state, 1000 + tw.COOLDOWN_S - 1, [False])
        self.assertEqual(calls, [])
        self.assertEqual(len(logs), 1)
        # waiting is logged once per cooldown, not at every probe
        calls, logs = self.run_step(state, 1000 + tw.COOLDOWN_S - 1, [False])
        self.assertEqual((calls, logs), ([], []))
        calls, logs = self.run_step(state, 1000 + tw.COOLDOWN_S + 1, [False, False])
        self.assertEqual(calls, [1000 + tw.COOLDOWN_S + 1])
        self.assertTrue(any('still not answering' in l for l in logs))


if __name__ == '__main__':
    unittest.main()
