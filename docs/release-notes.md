Ink Album 1.2.0 moves the Home Assistant store build to a versioned release archive with a pinned SHA-256 digest. Runtime Python dependencies are locked and checked during installation.

- English interface, documentation, configuration and comments.
- Separate image processing, album storage, Home Assistant integration and HTTP modules.
- Failed refreshes clear the pending photo so a late completion cannot advance playback.
- Retains the album database format, device protocol, B1 and B2 layouts, and native ESPHome OTA.

Back up your app before updating. Existing users should keep their configured sensor and fallback automation IDs. Fresh installs use the English fallback automation ID. A local installation and a repository installation have separate data directories. See the migration guide before switching.

The attached tar file is a runtime payload for the store Dockerfile. It contains no firmware or credentials.
