#!/bin/bash
# Wi-Fi watchdog: recover a wedged brcmfmac link without rebooting.
IFACE=wlan0
FALLBACK_GW=10.10.1.1
INTERVAL=10          # seconds between checks
FAIL_LIMIT=6         # consecutive failures before acting (~60s)
MAX_RELOADS=3        # driver reloads in a row before backing off
BACKOFF=1800         # seconds to wait after MAX_RELOADS failed reloads

log() { echo "$*"; }   # stdout goes to the journal (systemd)

gw() { ip route show default dev $IFACE 2>/dev/null | awk '/default/{print $3; exit}'; }

link_ok() {
  local g; g=$(gw); g=${g:-$FALLBACK_GW}
  ping -c1 -W2 -I $IFACE "$g" >/dev/null 2>&1 || ping -c1 -W2 -I $IFACE "$g" >/dev/null 2>&1
}

wait_ok() {  # wait up to $1 seconds for the link to come back
  local i
  for ((i = 0; i < $1; i += 5)); do sleep 5; link_ok && return 0; done
  return 1
}

snapshot() {
  log "snapshot: temp=$(vcgencmd measure_temp 2>/dev/null | cut -d= -f2) throttled=$(vcgencmd get_throttled 2>/dev/null | cut -d= -f2)"
  log "snapshot: wireless: $(awk -v i="$IFACE:" '$1==i' /proc/net/wireless)"
  log "snapshot: dev: $(awk -v i="$IFACE:" '$1==i{print "rx_bytes="$2, "rx_pkts="$3, "tx_bytes="$10, "tx_pkts="$11, "tx_errs="$12}' /proc/net/dev)"
  log "snapshot: wpa: $(wpa_cli -i $IFACE status 2>/dev/null | grep -E '^(wpa_state|bssid|freq|ssid)=' | paste -sd' ')"
  log "snapshot: neigh: $(ip neigh show dev $IFACE | grep -v fe80 | paste -sd';')"
  dmesg | tail -5 | sed 's/^/snapshot: dmesg: /'
}

fails=0; reloads=0; down_since=0
log "wifi-watchdog started on $IFACE"
while true; do
  if link_ok; then
    if [ $fails -ge $FAIL_LIMIT ]; then log "RECOVERED on its own after $(( $(date +%s) - down_since ))s"; fi
    fails=0; reloads=0
    sleep $INTERVAL; continue
  fi

  fails=$((fails + 1))
  [ $fails -eq 1 ] && down_since=$(date +%s)
  [ $fails -lt $FAIL_LIMIT ] && { sleep $INTERVAL; continue; }

  log "LINK DOWN for $(( $(date +%s) - down_since ))s (gateway ${FALLBACK_GW} unreachable)"
  snapshot

  # Step 1: bounce the interface
  log "step 1: bouncing $IFACE"
  ip link set $IFACE down; sleep 2; ip link set $IFACE up
  if wait_ok 40; then log "RECOVERED by interface bounce after $(( $(date +%s) - down_since ))s"; fails=0; reloads=0; continue; fi

  # Step 2: reload the driver. modprobe can hang on a wedged SDIO chip, so cap it.
  reloads=$((reloads + 1))
  log "step 2: reloading brcmfmac (attempt $reloads/$MAX_RELOADS)"
  timeout 30 modprobe -r brcmfmac || log "modprobe -r brcmfmac failed or timed out (rc=$?)"
  sleep 3
  timeout 30 modprobe brcmfmac || log "modprobe brcmfmac failed or timed out (rc=$?)"
  if wait_ok 45; then log "RECOVERED by driver reload after $(( $(date +%s) - down_since ))s"; fails=0; reloads=0; continue; fi

  # Step 3: restart dhcpcd (it also restarts wpa_supplicant for wlan0 via its hook)
  log "step 3: restarting dhcpcd"
  systemctl restart dhcpcd
  if wait_ok 45; then log "RECOVERED by driver reload + dhcpcd restart after $(( $(date +%s) - down_since ))s"; fails=0; reloads=0; continue; fi

  if [ $reloads -ge $MAX_RELOADS ]; then
    log "still down after $MAX_RELOADS reloads; backing off ${BACKOFF}s (not rebooting)"
    snapshot
    sleep $BACKOFF; reloads=0
  fi
  fails=$FAIL_LIMIT   # stay in recovery mode for the next loop
done
