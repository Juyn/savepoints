#!/bin/sh
# Restarts the tablet's Wi-Fi when its chip stops answering (Surface Go, Qualcomm QCA6174, ath10k:
# the firmware can hang while the router still lists the tablet as connected).
# Run every minute by wifi-watchdog.timer. After 3 failed checks in a row it reloads the driver,
# then waits 10 minutes before it may do it again. State in /run (reset at boot).
set -u
STATE=/run/wifi-watchdog
mkdir -p "$STATE"
GW=$(ip -4 route show default | awk '{print $3; exit}')
[ -n "$GW" ] || GW=192.168.51.1

if ping -c 2 -W 2 -q "$GW" >/dev/null 2>&1; then
  echo 0 > "$STATE/fails"
  exit 0
fi
FAILS=$(( $(cat "$STATE/fails" 2>/dev/null || echo 0) + 1 ))
echo "$FAILS" > "$STATE/fails"
echo "gateway $GW not answering ($FAILS)"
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
