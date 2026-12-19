Ink Album 1.2.1 adds a one-time offline importer for local installations moving to the Home Assistant repository. Existing albums are never replaced. A new import starts paused, verifies every photo, thumbnail, crop, position and playback preference, and leaves the original backup intact.

The app requests read-only access to its own configuration folder for the optional import. Before the first start, follow the instructions in DOCS.md. An existing installation needs no import when updating from the same repository.

Native AMD64 and ARM64 runners now build and render both layouts before release. The device protocol and ESPHome OTA are unchanged.
