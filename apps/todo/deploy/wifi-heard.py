#!/usr/bin/python3
# Checks that the tablet still RECEIVES broadcast/multicast frames from other hosts (used by wifi-watchdog.sh).
# Seen on the Surface Go (ath10k QCA6174): group-addressed reception can die while the tablet's own traffic
# still works, so it pings the gateway fine but is unreachable from the LAN (other hosts' ARP gets no answer).
# A healthy LAN delivers ~2 such frames per second (LLDP, mDNS, ARP, multicast).
# Usage: wifi-heard.py IFACE [SECONDS]   (root, Python 3 standard library only)
# Exit 0: heard one frame from another host. Exit 1: nothing within SECONDS (30 by default). Exit 2: setup error.
import socket
import sys
import time

ETH_P_ALL = 0x0003


def heard_from_other(frame, pkttype, own_mac):
    """True for a group-addressed frame that someone else sent us (not our own, not outgoing)."""
    if len(frame) < 14 or pkttype == socket.PACKET_OUTGOING:
        return False
    if not frame[0] & 1:
        return False
    return ':'.join('%02x' % b for b in frame[6:12]) != own_mac.strip().lower()


def listen(sock, own_mac, seconds, clock=time.monotonic):
    deadline = clock() + seconds
    while True:
        remaining = deadline - clock()
        if remaining <= 0:
            return False
        sock.settimeout(remaining)
        try:
            frame, addr = sock.recvfrom(65535)
        except socket.timeout:
            continue
        if heard_from_other(frame, addr[2], own_mac):
            return True


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        print('usage: wifi-heard.py IFACE [SECONDS]', file=sys.stderr)
        return 2
    try:
        iface = argv[0]
        seconds = float(argv[1]) if len(argv) > 1 else 30
        with open('/sys/class/net/%s/address' % iface) as f:
            own_mac = f.read().strip().lower()
        sock = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(ETH_P_ALL))
        try:
            sock.bind((iface, 0))
            heard = listen(sock, own_mac, seconds)
        finally:
            sock.close()
    except (OSError, ValueError) as e:
        print('wifi-heard: %s' % e, file=sys.stderr)
        return 2
    return 0 if heard else 1


if __name__ == '__main__':
    sys.exit(main())
