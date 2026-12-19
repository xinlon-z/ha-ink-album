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

The board suspends the SHT30 after sampling because the display shares its pins. Supply the six secret references in ESPHome. Keep local credentials and compiled firmware private. The app does not flash the board.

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

Drag to pan, pinch or use the zoom slider, rotate and adjust red intensity. Select **Save crop**. Both layouts share the focal point and zoom. B1 uses a 400 × 254 crop and white footer. B2 uses a full photo with a 45% transparent strip. The preview uses the panel renderer. The clock uses Asia/Shanghai.

**Earlier** and **Later** change the order. **Shuffle** plays a shuffled round before starting another. Adding photos or changing modes resets the queue. **Show next** takes priority. The device updates on its next wake. A confirmed refresh advances playback. An empty album uses the climate template.

## Updates and migration

Back up the app before updates. The database is stored at `/data/album.sqlite`. Updating the same repository installation preserves this directory. The host downloads the versioned release during a build and needs access to GitHub Releases, Docker Hub, Debian and PyPI. A checksum mismatch stops the build. Refresh the store and check the release notes before retrying. Restore the app backup if necessary.

Home Assistant gives local and repository installations separate IDs and storage. Adding the repository leaves a running local app unchanged. There is no automatic database transfer.

1. Back up the local app and keep it installed. Install the repository app with playback disabled. Configure its entities, import your originals and check the crops.
2. Pause the local app, disable its automatic startup and stop it. Enable the repository app. Check for a completed refresh on the next wake.
3. To revert, pause and stop the repository app, restore startup on the local app and enable playback there.
