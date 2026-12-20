#!/bin/sh
# Restarts the tablet's Wi-Fi when its chip stops answering (Surface Go, Qualcomm QCA6174, ath10k:
# the firmware can hang while the router still lists the tablet as connected).
# The chip can also stay deaf to broadcast/multicast while its own traffic works: the gateway ping
# passes but the tablet is unreachable from the LAN. So a passing ping is followed by wifi-heard.py,
# which waits up to 30 s for one broadcast/multicast frame from another host.
# Run every minute by wifi-watchdog.timer. After 3 failed checks in a row (either kind) it reloads
# the driver, then waits 10 minutes before it may do it again. State in /run (reset at boot).
set -u
STATE=/run/wifi-watchdog
mkdir -p "$STATE"
GW=$(ip -4 route show default | awk '{print $3; exit}')
[ -n "$GW" ] || GW=192.168.51.1

IF=$(ip -4 route show default | awk '{for (i = 1; i < NF; i++) if ($i == "dev") {print $(i+1); exit}}')
[ -n "$IF" ] || IF=wlp1s0

if ping -c 2 -W 2 -q "$GW" >/dev/null 2>&1; then
  python3 /etc/savepoints/wifi-heard.py "$IF" 30
  CODE=$?
  if [ "$CODE" -ne 1 ]; then
    [ "$CODE" -eq 0 ] || echo "wifi-heard failed (code $CODE)"
    echo 0 > "$STATE/fails"
    exit 0
  fi
  MSG="no broadcast heard on $IF for 30 s"
else
  MSG="gateway $GW not answering"
fi
FAILS=$(( $(cat "$STATE/fails" 2>/dev/null || echo 0) + 1 ))
echo "$FAILS" > "$STATE/fails"
echo "$MSG ($FAILS)"
[ "$FAILS" -ge 3 ] || exit 0

LAST=$(cat "$STATE/last-reload" 2>/dev/null || echo 0)
NOW=$(date +%s)
if [ $((NOW - LAST)) -lt 600 ]; then
  echo "reloaded less than 10 minutes ago, waiting"
  exit 0
fi
echo "$NOW" > "$STATE/last-reload"
echo 0 > "$STATE/fails"
echo "reloading the Wi-Fi driver (ath10k_pci)"
modprobe -r ath10k_pci && sleep 3 && modprobe ath10k_pci
