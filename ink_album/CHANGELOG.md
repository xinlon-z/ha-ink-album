# Changelog

## 1.4.1

Follow the last confirmed display image without redrawing it on sensor-only wakes. Select a photo to edit it independently, then choose Follow display to return. The first successful refresh after upgrading captures the display time, readings, crop and style.

## 1.4.0

Show the running app version, photo and thumbnail size, and used and available space on the shared data volume. No database or firmware changes are needed.

## 1.3.3

Increase the refresh acknowledgement window to 120 seconds from sample processing. Matching reports still advance playback immediately. Missing, stale and mismatched reports cannot advance the queue.

Upgrade the app first, then install the reference firmware separately. It sets a 60-second panel BUSY limit, removes Panel Probe and development traces, and logs warnings and errors. Keep the Panel Sample and Panel Result diagnostic entities enabled. Existing photos, schedules and device credentials require no changes.

## 1.3.2

Upgrade the app first. Existing photos, preferences and five-minute sampling are preserved. The scheduler now targets the nearest wake to each planned photo change. The clock follows Home Assistant. Missing, late and deleted-photo acknowledgements no longer advance playback.

Install the reference ESPHome firmware separately to match each image block and refresh report to its wake. Older devices still work without that additional protection. The firmware adds one-shot maintenance, limited Wi-Fi recovery and processing time and signal diagnostics. Preserve your device-specific settings and encryption key.

## 1.3.1

- Localize the sidebar entry on opening Ink Album without installing a separate script.
- Follow the Home Assistant language in automatic mode and preserve manual editor preferences.

## 1.3.0

- Choose a photo schedule independently of five-minute sensor sampling.
- Support English and Chinese, system appearance and manual theme controls.
- Upgrade existing settings in place and preserve the playback queue.
- Add optional early sleep and wake-time compensation to the reference firmware.

## 1.2.1

- Import a verified standalone database from the read-only app configuration folder on first startup.
- Preserve photos, thumbnails, crops, order, playback mode and queue. Start imported albums paused.
- Run container and rendering checks on native AMD64 and ARM64 runners.

## 1.2.0

- Install from the versioned GitHub Release with a pinned SHA-256 digest.
- Lock Python dependencies and verify both rendering styles inside the built image.
- Use English throughout the interface, documentation and source.
- Separate storage, rendering, device delivery and HTTP handling.
- Discard a pending frame after a panel error. Keep the existing database format.

## 1.1.0

- Add the Home Assistant repository and configurable entity IDs.
- Check sensor availability before disabling the fallback automation.

## 1.0.0

- Local installation with cropping, rotation, three-color previews and two playback modes.
