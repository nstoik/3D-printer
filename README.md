# Klipper-Backup 💾 
Klipper backup script for manual or automated GitHub backups 

This backup is provided by [Klipper-Backup](https://github.com/Staubgeborener/klipper-backup).

The default [.env file](https://github.com/Staubgeborener/Klipper-Backup/blob/main/.env.example) is used with the proper configuration variables set at the top of the file. The .env file is located at `~/klipper-backup/.env`

The GitHub token is a fine-grained token with access to this repository only (Contents: read and write). When it is about to expire, create a new one and update the `github_token` variable in `~/klipper-backup/.env`, then run `~/klipper-backup/script.sh` once to push anything that piled up. Set a long expiry. The default is 30 days, which is the likely reason the previous token stopped working on 2026-02-01; no backups reached GitHub again until 2026-12-23.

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
