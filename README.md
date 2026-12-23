# Klipper-Backup 💾 
Klipper backup script for manual or automated GitHub backups 

This backup is provided by [Klipper-Backup](https://github.com/Staubgeborener/klipper-backup).

The default [.env file](https://github.com/Staubgeborener/Klipper-Backup/blob/main/.env.example) is used with the proper configuration variables set at the top of the file. The .env file is located at `~/klipper-backup/.env`

The GitHub fine-grained access token lasts for one year. When you get the notification that it is about to expire, create a new token and update the `github_token` variable in your .env file (located at `~/klipper-backup/.env`).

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

- **OrcaSlicer** passes the material: the machine start G-code ends with `FILAMENT_TYPE="{filament_type[0]}"`.
- **`scripts/spool_check_sync.py`** polls Moonraker every 5 seconds and copies the active spool's id, material and name into the `_SPOOL_CHECK` macro. It runs from the user crontab on the Pi (`crontab -e`):
  ```
  @reboot python3 ~/printer_data/config/scripts/spool_check_sync.py >> ~/printer_data/logs/spool_check_sync.log 2>&1
  ```
- **Matching:** the slicer's type must equal Spoolman's material, or be a whole word in it, ignoring case. `PLA` matches `Silk PLA`, `PLA Matte` and `PLA+`; `TPU` matches `TPU 95A`; `PLA` does not match `PETG`, and `PLA-CF` does not match `PLA`.
- **Blocked** when the materials differ, when no spool is active, or when the sync script hasn't reported since Klipper started.
- **Override:** run `SPOOL_CHECK_SKIP`, then start the print again. It applies to the next print only.
- Files sliced without `FILAMENT_TYPE` print as before, with a console note that the check was skipped.
