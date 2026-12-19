# Configure Ink Album

## Device requirements

The [reference firmware](https://github.com/xinlon-z/ha-ink-album/blob/main/firmware/e-paper-42.yaml) targets a custom ESP32 board and the original 4.2-inch B panel. Check the wiring before flashing.

| Signal | GPIO |
| --- | --- |
| SCK / SHT30 SCL | 18 |
| MOSI / SHT30 SDA | 19 |
| CS | 12 |
| Reset | 17 |
| DC | 0 |
| BUSY | 32 |

The board suspends the SHT30 after sampling because the display shares its pins. Supply the five secret references in ESPHome. Keep local credentials and compiled firmware private. The app does not flash the board.

### Encrypted firmware updates

The reference firmware requires encrypted ESPHome OTA using the existing native API key. Keep that key unchanged and backed up. Use ESPHome 2026.9.0 or later for uploads.

Before migrating a password-based device, check its OTA log for `Encryption: offered, plaintext accepted`. If encryption is not offered yet, follow the [ESPHome migration guide](https://esphome.io/components/ota/esphome/#configuration-variables) before switching. Replace only the OTA platform password with `encryption:`, retain the sleep callbacks, then install and verify `Encryption: required` in the device log.

## Home Assistant

1. Verify that Developer Tools lists `esphome.e_paper_42_bitmap` and `esphome.e_paper_42_draw`.
2. Create or reuse a [fallback automation](https://github.com/xinlon-z/ha-ink-album/blob/main/examples/automation.yaml) for this panel alone. Change its trigger to the actual Panel Sample entity.
3. In the app configuration, set the three entity IDs below. Existing installations should keep their current IDs, including the original fallback automation ID.
4. Save, restart the app and enable **Show in sidebar**. Open Ink Album and wait for **Connected**. Select **Enable frame** to turn off the fallback automation and begin listening for samples.

| Option | Expected entity |
| --- | --- |
| sample_entity | Panel Sample sensor with temperature, humidity and a unique sample ID |
| result_entity | Panel Result sensor reporting Refreshing and Refresh complete |
| fallback_automation | The automation that sends a climate-only frame |

**Pause frame** restores the fallback automation. Pause before stopping or uninstalling. If the app cannot start, stop it and enable the automation manually. Only one sender should control a panel.

## Photos and playback

Select **Add photos** to import multiple JPEG, PNG or HEIC files. Each file must be under 32 MiB and at most 55 megapixels. The app applies orientation, scales the longer edge to at most 2560 pixels and stores a JPEG copy. Keep the originals. All users with access to the app share the album.

Drag to pan, pinch or use the zoom slider, rotate and adjust red intensity. Select **Save crop**. Both layouts share the focal point and zoom. **White footer** uses a 400 × 254 crop and white footer. **Translucent overlay** uses a full photo with a 45% transparent strip. The preview uses the panel renderer. The app reads the HA time zone on connection and reconnect. It keeps the previous zone on failure and uses system time until the first successful lookup.

**Earlier** and **Later** change the order. **Shuffle** plays a shuffled round before starting another. Adding photos or changing modes resets the queue. **Show next** takes priority. A manual selection overrides the schedule on the next wake. A confirmed refresh advances playback. An empty album uses the climate template.

## Appearance and timing

Open Ink Album from the sidebar. In automatic mode the editor follows the Home Assistant user language, with the browser language as a fallback. Chinese locales use Simplified Chinese. Other locales use English. The sidebar follows Home Assistant even when you override the editor language.

Home Assistant registers a fixed English panel title. After a full Home Assistant page reload, the sidebar can show **Ink Album** until you first open the app. The bundled script updates the current sidebar entry and its tooltip on supported same-origin frontends. It needs no extra configuration or permissions. It does not modify Home Assistant files. If the sidebar is rebuilt or the language changes while the app is closed, reopen Ink Album to refresh its label. Unsupported layouts retain the default title.

System appearance is the default. Select English or Chinese and Light or Dark to override them on this browser. Choose the system options to resume automatic switching.

Set **Photo interval** from 5 to 10,080 minutes in five-minute steps and press **Apply**. The next wake checks the new interval against the last confirmed photo. Between refreshes the screen retains its previous time and readings. The app shows the latest sensor sample separately. Pausing hands control to the climate automation. An empty album also uses climate mode.

Install the updated reference firmware for a five-minute target wake cycle and early sleep. Network delays, clock drift, restarts and maintenance can affect upload times. Older firmware waits out the frame timeout when skipping a photo.

## Device diagnostics and recovery

Keep Panel Sample and Panel Result enabled under Diagnostics. The app allows 120 seconds for a matching report. The 1.3.3 firmware leaves the BUSY wait immediately when the panel is ready, up to a 60-second limit. It removes Panel Probe. Force Stay Awake appears under Configuration.

The reference firmware reports processing time in milliseconds before the maintenance wait and Wi-Fi signal in dBm. Processing time excludes final shutdown and does not measure energy. Force Stay Awake resets on boot and ends when turned off or after ten minutes. After five consecutive failed joins, the device stays awake for up to 210 additional seconds to allow password-protected fallback provisioning. Restoring power resets the failure counter.

## Updates and migration

On startup, version 1.3 upgrades an existing unversioned repository database in place. It preserves all photos, crops and playback settings and adds a five-minute default. Keep a local backup before upgrading.

Back up the app before updates. The database is stored at `/data/album.sqlite`. Updating the same repository installation preserves this directory. The host downloads the versioned release during a build and needs access to GitHub Releases, Docker Hub, Debian and PyPI. A checksum mismatch stops the build. Refresh the store and check the release notes before retrying. Restore the app backup if necessary.

Home Assistant gives local and repository installations separate IDs and storage. Adding the repository leaves a running local app unchanged.

### Migrate from a local installation

1. Install the repository app but leave it stopped. Do not start the new app before staging the snapshot. Set its sensor and fallback automation IDs. A normal update within the same repository needs no import.
2. Make a local backup of the source app. Use a consistent, standalone copy of its data/album.sqlite from a trusted backup. Never copy an active database or omit a required write-ahead log. Keep a separate copy of the backup for rollback.
3. In the new app's own configuration folder, place the snapshot as import.sqlite and its lowercase SHA-256 digest alone as import.sha256. Supervisor mounts that folder read-only at /config. These files contain private album data. Keep them on the HA host.
4. Start the repository app. On first launch only, it verifies the digest, checks SQLite integrity, copies rows into a new database and compares every stored photo, thumbnail, crop, position and playback setting. A failed check stops startup. An existing destination database always takes precedence.
5. Look for the verified photo count in the logs. Compare the two albums while the new app is paused. Remove the staged files after verification. Keep the original backup.
6. Pause the old app, disable its automatic startup and stop it. Enable the repository app and verify a completed refresh on the next wake. Never enable both senders.
7. To roll back, pause and stop the repository app, then restore automatic startup and playback on the original installation.
