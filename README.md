# Klipper-Backup 💾 
Klipper backup script for manual or automated GitHub backups 

This backup is provided by [Klipper-Backup](https://github.com/Staubgeborener/klipper-backup).

The default [.env file](https://github.com/Staubgeborener/Klipper-Backup/blob/main/.env.example) is used with the proper configuration variables set at the top of the file. The .env file is located at `~/klipper-backup/.env`

The GitHub token is a fine-grained token with access to this repository only (Contents: read and write) and no expiry date. If it is ever revoked or replaced, update the `github_token` variable in `~/klipper-backup/.env`, then run `~/klipper-backup/script.sh` once to push anything that piled up.

Klipper-Backup hides its output, so a failed push is silent. To check, run `git -C ~/config_backup status -sb` on the Pi: `ahead N` means N backups haven't reached GitHub.

# OrcaSlicer profiles 🖨️

OrcaSlicer isn't covered by Klipper-Backup. Its profiles are backed up by hand on the `orcaslicer-config-folder` branch: copy `OrcaSlicer.conf` and `user/default/` from `%APPDATA%\OrcaSlicer` into `orcaslicer_config_folder/` after changing a profile or updating Orca. The machine profile holds the `PRINT_START` line used by the spool check below.

# Z offset Calibration Instructions 📏

1. Home the printer.
2. From the console, type `PROBE_CALIBRATE` and press enter.
3. Use a piece of paper to gauge the distance between the nozzle and the bed.
4. Adjust the Z offset in the printer's settings until the paper has a slight drag when pulled out.
5. Type `SAVE_CONFIG` in the console to save the new Z offset.
6. Run the command `PROBE_ACCURACY` to verify the Z offset accuracy.
7. Fine-tune the Z offset as needed based on the first layer quality.

# Spool check 🧵

`PRINT_START` stops a print before it heats or homes if the active Spoolman spool isn't the material the file was sliced for (for example a TPU file with a PLA spool active).

- **OrcaSlicer** passes the material. The machine start G-code must be a single line:
  ```
  PRINT_START TOTAL_LAYER=[total_layer_count] NOZZLE_TEMP=[nozzle_temperature_initial_layer] BED_TEMP=[bed_temperature_initial_layer_single] FILAMENT_TYPE="{filament_type[0]}"
  ```
  A line break inside it turns the rest into an unknown command that Klipper skips, losing the bed temperature and the check.
- **`scripts/spool_check_sync.py`** polls Moonraker every 5 seconds and copies the active spool's id, material and name into the `_SPOOL_CHECK` macro. It runs from the user crontab on the Pi (`crontab -e`):
  ```
  @reboot python3 /home/nelson/printer_data/config/scripts/spool_check_sync.py >> /home/nelson/printer_data/logs/spool_check_sync.log 2>&1
  ```
  It logs only changes and errors to `~/printer_data/logs/spool_check_sync.log`. To check it's running: `pgrep -af spool_check_sync`.
- **Matching:** the slicer's type must equal Spoolman's material, or be a whole word in it, ignoring case. `PLA` matches `Silk PLA`, `PLA Matte` and `PLA+`; `TPU` matches `TPU 95A`; `PLA` does not match `PETG`, and `PLA-CF` does not match `PLA`.
- **Blocked** when the materials differ, when no spool is active, or when the sync script hasn't reported since Klipper started.
- **Override:** run `SPOOL_CHECK_SKIP`, then start the print again. It applies to the next print only.
- Files sliced without `FILAMENT_TYPE` print as before, with a console note that the check was skipped.

# PID tuning 🔥

SAVE_CONFIG can only write PID values into the auto-saved block at the bottom of `printer.cfg`, and refuses if an included file sets the same options. The extruder PID lives there (its old lines in `printer_cfg_extends/extruder.cfg` are commented out). The bed PID is still in `printer_cfg_extends/bed.cfg`: before saving a new one from `PID_CALIBRATE HEATER=heater_bed TARGET=60`, comment out its `control` and `pid_K*` lines.

# Pi system changes 🛠️

Klipper-Backup only covers `printer_data/config`, so the changes made to the Pi itself are kept in `pi_system/` by hand. Update the copy here when changing one on the Pi.

| File | Installed at | What it does |
|---|---|---|
| `99-klipper.conf` | `/etc/sysctl.d/99-klipper.conf` | Sets `vm.swappiness=10` |
| `wifi-watchdog.sh` | `/usr/local/sbin/wifi-watchdog.sh` | Temporary Wi-Fi recovery |
| `wifi-watchdog.service` | `/etc/systemd/system/wifi-watchdog.service` | Runs the watchdog at boot |
| `netwatch.sh` | `~/netwatch.sh` | Temporary Wi-Fi logger |

## Swappiness

With the default `vm.swappiness=60`, Linux moves parts of idle programs to swap on the SD card even with plenty of RAM free. On Dec 27 2026 Klipper froze for 2.9 seconds a minute into a print, likely waiting for part of its memory to come back from the slow SD card. The printer board ran out of moves and shut down with `MCU 'mcu' shutdown: Timer too close`. Swappiness 10 keeps programs in RAM unless memory is actually short. Applied with:

```
echo vm.swappiness=10 | sudo tee /etc/sysctl.d/99-klipper.conf && sudo sysctl --system
```

Check with `cat /proc/sys/vm/swappiness`. If `Timer too close` comes back anyway, suspect the SD card itself.

## Wi-Fi watchdog and logger (temporary)

The Pi 3B's built-in Wi-Fi (`brcmfmac` driver) sometimes stops passing traffic without disconnecting, which used to need a reboot. Both scripts stay only until the Pi is on ethernet.

- **`wifi-watchdog`** pings the gateway every 10 seconds. After about a minute of failures it bounces `wlan0`, then reloads the `brcmfmac` driver, then restarts `dhcpcd`, logging each step and a snapshot of the link. It never reboots. Logs: `journalctl -u wifi-watchdog`. Installed with:
  ```
  sudo install -m 755 wifi-watchdog.sh /usr/local/sbin/
  sudo install -m 644 wifi-watchdog.service /etc/systemd/system/
  sudo systemctl daemon-reload && sudo systemctl enable --now wifi-watchdog
  ```
- **`netwatch.sh`** logs gateway reachability, temperature, throttling, CPU clock, Wi-Fi signal and load every 5 seconds to `~/netwatch.log`. It buffers in RAM and writes to the SD card once a minute. It isn't started at boot, so a reboot stops it. Start it with `setsid nohup ~/netwatch.sh >/dev/null 2>&1 < /dev/null &`, check it with `pgrep -af netwatch.sh`.

Removing both once the Pi is on ethernet:

```
sudo systemctl disable --now wifi-watchdog
sudo rm /etc/systemd/system/wifi-watchdog.service /usr/local/sbin/wifi-watchdog.sh
pkill -f /home/nelson/netwatch.sh; rm ~/netwatch.sh ~/netwatch.log*
```
