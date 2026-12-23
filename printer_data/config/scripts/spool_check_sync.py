#!/usr/bin/env python3
"""Keep Klipper told which spool is active in Spoolman, for the PRINT_START spool check.

Klipper macros can't ask Spoolman anything, so this polls Moonraker for the active
spool and copies its id, material and name into the _SPOOL_CHECK macro's variables.
It re-sends whenever the spool changes or Klipper restarts (the variables reset to
spool_id=-1 on every Klipper start).

Started at boot from the user crontab:
    @reboot python3 ~/printer_data/config/scripts/spool_check_sync.py >> ~/printer_data/logs/spool_check_sync.log 2>&1

Standard library only (the Pi runs Python 3.9). Logs only changes and errors.
"""

import json
import re
import sys
import time
import urllib.parse
import urllib.request

MOONRAKER = "http://localhost:7125"
SPOOLMAN = "http://localhost:7912"
POLL_SECONDS = 5
MACRO = "_SPOOL_CHECK"


def log(msg):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), msg, flush=True)


def get_json(url):
    with urllib.request.urlopen(url, timeout=5) as resp:
        return json.load(resp)


def klipper_state():
    """Return (klippy_ready, spool_id Klipper currently holds)."""
    query = urllib.parse.quote(f"gcode_macro {MACRO}")
    data = get_json(f"{MOONRAKER}/printer/objects/query?webhooks&{query}=spool_id")
    status = data["result"]["status"]
    ready = status.get("webhooks", {}).get("state") == "ready"
    held = status.get(f"gcode_macro {MACRO}", {}).get("spool_id")
    return ready, held


def active_spool():
    """Return (spool_id, material, name); spool_id 0 means no active spool."""
    spool_id = get_json(f"{MOONRAKER}/server/spoolman/spool_id")["result"]["spool_id"]
    if not spool_id:
        return 0, "", ""
    spool = get_json(f"{SPOOLMAN}/api/v1/spool/{spool_id}")
    filament = spool.get("filament", {})
    return int(spool_id), filament.get("material") or "", filament.get("name") or ""


def clean(text):
    # Keep the values safe to pass inside a quoted gcode parameter.
    return re.sub(r"[^A-Za-z0-9 +._-]", "", text).strip()


def send_gcode(script):
    url = f"{MOONRAKER}/printer/gcode/script?" + urllib.parse.urlencode({"script": script})
    req = urllib.request.Request(url, method="POST")
    with urllib.request.urlopen(req, timeout=10):
        pass


def push(spool_id, material, name):
    for var, value in (("material", clean(material)), ("name", clean(name))):
        send_gcode(f"SET_GCODE_VARIABLE MACRO={MACRO} VARIABLE={var} VALUE='\"{value}\"'")
    # spool_id last: the check treats -1 as "not synced yet", so set it once the rest is in.
    send_gcode(f"SET_GCODE_VARIABLE MACRO={MACRO} VARIABLE=spool_id VALUE={spool_id}")


def main():
    log("spool_check_sync started")
    last_error = None
    while True:
        try:
            ready, held = klipper_state()
            # held is None when the macro isn't in the loaded config; don't spam errors then.
            if ready and held is not None:
                spool_id, material, name = active_spool()
                if held != spool_id:
                    push(spool_id, material, name)
                    log(f"sent spool {spool_id or 'none'}: {material} / {name}")
            last_error = None
        except Exception as exc:  # keep running through Klipper/Moonraker/Spoolman restarts
            err = f"{type(exc).__name__}: {exc}"
            if err != last_error:
                log(f"error: {err}")
                last_error = err
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    sys.exit(main())
