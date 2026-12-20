import importlib.util
import os
import socket
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('wifi_heard', os.path.join(HERE, 'wifi-heard.py'))
wh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wh)

OWN = 'aa:bb:cc:00:00:01'
OTHER = bytes.fromhex('112233445566')
OWN_B = bytes.fromhex('aabbcc000001')
BCAST = bytes.fromhex('ffffffffffff')
MCAST = bytes.fromhex('01005e000001')


def frame(dst, src, payload=b'\x08\x00' + b'\x00' * 20):
    return dst + src + payload


class HeardFromOtherTest(unittest.TestCase):
    def test_broadcast_from_other(self):
        self.assertTrue(wh.heard_from_other(frame(BCAST, OTHER), 1, OWN))

    def test_multicast_from_other(self):
        self.assertTrue(wh.heard_from_other(frame(MCAST, OTHER), 2, OWN))

    def test_unicast_to_us(self):
        self.assertFalse(wh.heard_from_other(frame(OWN_B, OTHER), 0, OWN))

    def test_group_from_own_mac(self):
        self.assertFalse(wh.heard_from_other(frame(BCAST, OWN_B), 1, OWN))

    def test_outgoing(self):
        self.assertFalse(wh.heard_from_other(frame(BCAST, OTHER), socket.PACKET_OUTGOING, OWN))

    def test_truncated(self):
        self.assertFalse(wh.heard_from_other(frame(BCAST, OTHER)[:13], 1, OWN))


class FakeSock:
    """recvfrom() pops scripted items: (frame, pkttype), or None for a timeout."""
    def __init__(self, items, clock):
        self.items, self.clock = list(items), clock
        self.timeouts = []

    def settimeout(self, t):
        self.timeouts.append(t)

    def recvfrom(self, n):
        self.clock.t += 1
        item = self.items.pop(0) if self.items else None
        if item is None:
            raise socket.timeout()
        data, pkttype = item
        return data, ('eth', 0, pkttype, 1, b'')


class Clock:
    t = 0.0

    def __call__(self):
        return self.t


class ListenTest(unittest.TestCase):
    def test_returns_true_on_first_good_frame(self):
        clock = Clock()
        sock = FakeSock([(frame(OWN_B, OTHER), 0), (frame(BCAST, OTHER), 1)], clock)
        self.assertTrue(wh.listen(sock, OWN, 30, clock))
        self.assertEqual(sock.items, [])

    def test_times_out_with_only_unicast(self):
        clock = Clock()
        sock = FakeSock([(frame(OWN_B, OTHER), 0)] * 100, clock)
        self.assertFalse(wh.listen(sock, OWN, 5, clock))

    def test_times_out_on_silence(self):
        clock = Clock()
        self.assertFalse(wh.listen(FakeSock([], clock), OWN, 5, clock))


if __name__ == '__main__':
    unittest.main()
