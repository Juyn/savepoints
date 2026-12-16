#!/usr/bin/python3
# Rebinds the tablet's touchscreen driver when the chip stops answering (Surface Go, ELAN9038 on i2c):
# the chip stops raising interrupts while Chromium keeps running, so the screen looks frozen.
# Long-running service (touch-watchdog.service), not a timer: it only logs on failures and recoveries.
# Every EVERY_S seconds it asks the chip for a HID feature report (answers in ~2 ms when healthy).
# If that fails it keeps the LPSS I2C controller awake, unbinds and rebinds i2c_hid_acpi, then waits
# COOLDOWN_S before it may do it again. Python 3 standard library only.
import fcntl
import os
import sys
import threading
import time

HID = 'i2c-ELAN9038:00'
DRIVER = '/sys/bus/i2c/drivers/i2c_hid_acpi'
PCI = '/sys/bus/pci/devices/0000:00:15.1'
REPORT_ID = 10
EVERY_S = 30
PROBE_TIMEOUT_S = 5
COOLDOWN_S = 120

# Overridable roots, for tests. DRIVER and PCI are absolute /sys paths: they follow SYSFS.
SYSFS = os.environ.get('SYSFS', '/sys')
DEV = os.environ.get('DEV', '/dev')

# HIDIOCGFEATURE(len) = (3 << 30) | (len << 16) | (ord('H') << 8) | 0x07
HIDIOCGFEATURE_64 = (3 << 30) | (64 << 16) | (ord('H') << 8) | 0x07


def _under(path):
    return os.path.join(SYSFS, path[len('/sys/'):]) if SYSFS != '/sys' else path


def find_hidraw(sysfs=None, dev=None):
    """Path of the touchscreen's /dev/hidrawN, or None when the device is unbound or missing."""
    sysfs = SYSFS if sysfs is None else sysfs
    dev = DEV if dev is None else dev
    base = os.path.join(sysfs, 'bus/i2c/devices', HID)
    try:
        for sub in sorted(os.listdir(base)):
            try:
                names = sorted(os.listdir(os.path.join(base, sub, 'hidraw')))
            except OSError:
                continue
            for name in names:
                if name.startswith('hidraw'):
                    return os.path.join(dev, name)
    except OSError:
        pass
    return None


def probe(find=find_hidraw, ioctl=fcntl.ioctl, timeout=PROBE_TIMEOUT_S):
    """True when the chip answers a feature report within the timeout."""
    path = find()
    if path is None:
        return False
    result = []

    def work():
        try:
            fd = os.open(path, os.O_RDWR)
            try:
                buf = bytearray(64)
                buf[0] = REPORT_ID
                ioctl(fd, HIDIOCGFEATURE_64, buf)
            finally:
                os.close(fd)
            result.append(True)
        except OSError:
            pass

    t = threading.Thread(target=work, daemon=True)
    t.start()
    t.join(timeout)
    return bool(result)


def _write(path, value):
    with open(path, 'w') as f:
        f.write(value)


def recover():
    """Keep the I2C controller awake, then unbind and rebind the touchscreen driver."""
    try:
        _write(os.path.join(_under(PCI), 'power/control'), 'on')
    except OSError:
        pass
    try:
        _write(os.path.join(_under(DRIVER), 'unbind'), HID)
    except OSError:
        pass  # already unbound
    time.sleep(1)
    try:
        _write(os.path.join(_under(DRIVER), 'bind'), HID)
    except OSError as e:
        log('bind failed: %s' % e)
    time.sleep(2)


def log(msg):
    print(msg, flush=True)


def new_state():
    return {'last_recovery': None, 'waiting_logged': False}


def step(state, now, probe_fn, recover_fn, log_fn):
    """One check. Silent when healthy; recovers at most once per COOLDOWN_S."""
    if probe_fn():
        state['waiting_logged'] = False
        return
    last = state['last_recovery']
    if last is None or now - last >= COOLDOWN_S:
        state['last_recovery'] = now
        state['waiting_logged'] = False
        log_fn('touchscreen not answering: rebinding %s' % HID)
        recover_fn()
        if probe_fn():
            log_fn('touchscreen back')
        else:
            log_fn('touchscreen still not answering after the rebind')
    elif not state['waiting_logged']:
        state['waiting_logged'] = True
        log_fn('touchscreen not answering, rebound less than %d s ago: waiting' % COOLDOWN_S)


def main():
    log('touch-watchdog started: probing %s every %d s' % (HID, EVERY_S))
    state = new_state()
    while True:
        try:
            step(state, time.monotonic(), probe, recover, log)
        except Exception as e:  # never let the loop die
            log('touch-watchdog error: %r' % (e,))
        time.sleep(EVERY_S)


if __name__ == '__main__':
    sys.exit(main())
