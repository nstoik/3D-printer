#!/bin/bash
# Diagnostic logger for Wi-Fi drops. Samples every 5s, buffers in RAM (/dev/shm),
# appends to the SD-card log once a minute. During an outage it takes a full
# snapshot on the first failure and then every 5 minutes (not every sample).
LOG=~/netwatch.log
BUF=/dev/shm/netwatch.buf
n=0; fails=0
flush() { [ -s $BUF ] && cat $BUF >> $LOG && : > $BUF; }
trap "flush; exit" TERM INT
while true; do
  ts=$(date +%FT%T)
  if ping -c1 -W2 10.10.1.1 >/dev/null 2>&1; then gw=ok; fails=0; else gw=FAIL; fails=$((fails+1)); fi
  t=$(vcgencmd measure_temp | cut -d= -f2); th=$(vcgencmd get_throttled | cut -d= -f2)
  clk=$(vcgencmd measure_clock arm | cut -d= -f2)
  w=$(awk "/wlan0/{print \$3,\$4,\$8,\$9}" /proc/net/wireless)
  dev=$(awk "/wlan0/{print \$2,\$10,\$11,\$12}" /proc/net/dev)
  ld=$(cut -d" " -f1-3 /proc/loadavg)
  echo "$ts gw=$gw temp=$t thr=$th arm=$clk wifi[q lvl retry misc]=$w dev[rx_b tx_b tx_p tx_e]=$dev load=$ld" >> $BUF
  if [ $gw = FAIL ] && [ $(( (fails - 1) % 60 )) -eq 0 ]; then
    { echo "--- dump $ts (fail #$fails)"; ip -br addr show wlan0; ip route; ip neigh show dev wlan0 | grep -v fe80; dmesg | tail -8; ps -eo pcpu,pmem,comm --sort=-pcpu | head -6; } >> $BUF 2>&1
    flush
  fi
  n=$((n+1)); [ $((n % 12)) -eq 0 ] && flush
  sleep 5
done
