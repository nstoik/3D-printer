#!/usr/bin/env python3
"""Keep Klipper told which spool is active in Spoolman, for the PRINT_START spool check.

Klipper macros can't ask Spoolman anything, so this polls Moonraker for the active
spool and copies its id, material and name into the _SPOOL_CHECK macro's variables.
It re-sends whenever the spool changes or Klipper restarts (the variables reset to
spool_id=-1 on every Klipper start). Spoolman is reached through Moonraker's proxy,
so its address lives only in moonraker.conf.

Started at boot from the user crontab; see "Spool check" in the repo README.
Standard library only (the Pi runs Python 3.9). Logs only changes and errors.
"""

import json
import re
import time
import urllib.parse
import urllib.request

MOONRAKER = "http://localhost:7125"
POLL_SECONDS = 5
MACRO = "_SPOOL_CHECK"
STATE_URL = (f"{MOONRAKER}/printer/objects/query?webhooks&"
             + urllib.parse.quote(f"gcode_macro {MACRO}") + "=spool_id")


def log(msg):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), msg, flush=True)


def request_json(url, body=None):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, method="GET" if body is None else "POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.load(resp)["result"]


def klipper_state():
    """Return (klippy_ready, spool_id Klipper currently holds)."""
    status = request_json(STATE_URL)["status"]
    ready = status.get("webhooks", {}).get("state") == "ready"
    held = status.get(f"gcode_macro {MACRO}", {}).get("spool_id")
    return ready, held


def active_spool_id():
    """Return the active spool id, or 0 when none is set."""
    return int(request_json(f"{MOONRAKER}/server/spoolman/spool_id")["spool_id"] or 0)


def spool_details(spool_id):
    """Return (material, name) of a spool, via Moonraker's Spoolman proxy."""
    spool = request_json(f"{MOONRAKER}/server/spoolman/proxy",
                         {"request_method": "GET", "path": f"/v1/spool/{spool_id}"})
    filament = spool.get("filament", {})
    return filament.get("material") or "", filament.get("name") or ""


def clean(text):
    # Keep the values safe to pass inside a quoted gcode parameter.
    return re.sub(r"[^A-Za-z0-9 +._-]", "", text).strip()


def push(spool_id, material, name):
    # One script, run in order; spool_id goes last because -1 means "not synced yet".
    lines = [f"SET_GCODE_VARIABLE MACRO={MACRO} VARIABLE={var} VALUE='\"{clean(value)}\"'"
             for var, value in (("material", material), ("name", name))]
    lines.append(f"SET_GCODE_VARIABLE MACRO={MACRO} VARIABLE=spool_id VALUE={spool_id}")
    url = f"{MOONRAKER}/printer/gcode/script?" + urllib.parse.urlencode({"script": "\n".join(lines)})
    with urllib.request.urlopen(urllib.request.Request(url, method="POST"), timeout=10):
        pass


def main():
    log("spool_check_sync started")
    last_error = None
    while True:
        try:
            ready, held = klipper_state()
            # held is None when the macro isn't in the loaded config; don't spam errors then.
            if ready and held is not None:
                spool_id = active_spool_id()
                if held != spool_id:
                    material, name = spool_details(spool_id) if spool_id else ("", "")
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
    main()
