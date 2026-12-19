# Architecture and releases

## Runtime

The aiohttp application owns one SQLite connection on the event loop. The storage module holds preferences, original JPEG copies, thumbnails and normalized crop coordinates. The browser edits a working copy and sends preview requests. Only a save changes the stored crop. The image module delegates CPU work to a bounded worker pool. The renderer performs a multiscale direct search over three inks and draws the information strip at native resolution.

The bridge subscribes to Home Assistant state events over the Supervisor WebSocket. A sample contains two readings and a nonce. Repeated samples do not trigger retransmission. Each accepted sample gets a 17-second delivery budget inside the firmware's 22-second wait. The firmware subtracts awake time from a 300-second cycle, with a five-second minimum sleep. The scheduler targets the nearest five-minute wake and carries the planned deadline forward after confirmation. A manual pick, a clock rollback or a missed deadline by more than 165 seconds resets the anchor. A skipped wake sends bitmap block -1 with the exact sample string. Only a matching sample before image transfer can release the frame wait. This path leaves the panel and playback cursor untouched. Older receivers reject the negative block and sleep after the timeout.

Updated devices send a third sample field of the form `v2-xxxxxxxx` (eight lowercase hex digits). For these devices the app prefixes every image block with that field and a colon. The device checks all blocks against the current sample and appends the same field to its refresh reports. Plain packets still produce plain reports for legacy senders. Only matching, unexpired results for existing photos may advance the queue. Legacy devices cannot disambiguate old reports inside the 90-second acceptance window. A reconnect clears ambiguous in-flight state and may replay one photo.

The bitmap action accepts blocks 0 through 29 in order. Each block carries 1,000 bytes as 2,000 hex characters. The first 15,000 bytes encode black as zero. The second 15,000 encode red as one. Both planes use the most significant bit first. The device handles the original B panel's red polarity. A refresh acknowledgement commits the pending photo. A reported panel failure clears it without consuming the queue.

Ingress restricts the remote address to the Supervisor proxy. State-changing requests require the custom X-Album header. The Supervisor token stays on the server. Never distribute the database, private configuration, OTA keys or compiled firmware.

## Release procedure

Use a release branch and keep main on the last verified version. Home Assistant follows main. Do not merge an unreleased store manifest.

1. Change the quoted version in ink_album/config.yaml. Update the changelog and docs/release-notes.md. For dependency changes, edit src/requirements.in and regenerate the lock with the command below.
2. Run the checks and pin the store download. Commit the version, code, lock and installer together. Push the branch and wait for **verify**.
3. Tag that exact commit with a stable tag such as v1.2.0 and push the tag. Only the tag job has release write permission. It verifies the tag, manifest and digest before creating a GitHub Release with ink-album.tar and SHA256SUMS.
4. Wait for **store**. This builds the unmodified installer from the published archive and renders both layouts. Confirm that the public asset is downloadable. Fast-forward main to the verified tag and refresh the HA store. Confirm the repository app version before offering an update.
5. If verification fails, keep main on the previous version. Never retarget a published tag or replace an asset. Correct the problem in a new patch release. Restore an app backup to roll back an installed version.

```sh
uv pip compile src/requirements.in --python-version 3.13 --no-header --generate-hashes --only-binary :all: --output-file src/requirements.txt
ruff check src scripts tests
ruff format --check src scripts tests
bash scripts/check.sh
python scripts/pin_release.py
python scripts/pin_release.py --check
```

The payload uses a fixed file list and deterministic tar headers. The store pin protects those bytes. The Python base image and Debian build tools can change between builds. The release archive is not a prebuilt container. CI runs the candidate and store image checks on native amd64 and arm64 Linux runners.

## Cooperative panel refresh

The original 4.2 B panel shares GPIO18 and GPIO19 with the SHT30. Keep the sensor suspended until deep sleep. Drive reset low and high for 200 ms each using scheduler delays. Panel Probe reports settled BUSY levels before and during the pull checks. It no longer samples the reset edge in a tight loop.

Each 15,000-byte plane uses ten 1,500-byte writes. Release CS after every byte and yield between chunks. Send the red plane inverted and issue 0x12 only after both planes. Bound the shutdown wait before power-off to one second. Keep the OTA grace period and the final API flush on both wake paths.

### Measuring changes

Use a five-minute photo interval for the refresh check, then restore the original setting and observe a sample-only wake. Check for a matching refresh report and the absence of long-operation warnings from reset through shutdown. Compare ordinary wakes separately from OTA reboots. Wake processing time excludes the final API flush, maintenance and sleep entry.

The first two hardware refreshes with the cooperative writer completed in 31.989 s after OTA and 29.569 s after a normal wake. Neither produced a blocking warning. Both spent about 24.47 s between the refreshing and completion reports. The following sample-only wake took 3.458 s and preserved the displayed frame. These are individual timing observations, not a power benchmark.

At a 30-minute interval, a day normally includes 240 sample-only wakes and 48 refreshes. Removing one 500 ms delay per wake removes 144 seconds of fixed waits per day before scheduler overhead. Measure charge at the battery during Wi-Fi connection, transfer, panel BUSY and deep sleep before predicting battery life. Keep Wi-Fi available for refresh acknowledgements and OTA until a lower-power alternative passes reconnect and delivery tests.

### Power and sample diagnostics

The firmware requests 80 MHz and Wi-Fi maximum modem sleep only while BUSY is asserted after the refresh command. It preserves the association, restores the previous configuration before reporting completion or timeout, and restores on OTA start. Maintenance mode bypasses this optimization. Check the power log for the actual clock and power-save mode (1 = minimum modem sleep, 2 = maximum). The router's beacon and DTIM intervals affect the result. A mode change alone does not quantify energy savings.

Fast connect remains enabled. The API batches state changes for 15 ms to limit bursts. The next wake replays the previous refresh clock and modem settings from RTC memory, without writing flash. The wake log records milliseconds from boot to Wi-Fi connection, first bitmap action and end of the response wait. A zero first reply means no bitmap action was observed. The difference between the first two includes HA reconnection, event handling and, for a photo, rendering. Compare like wake types under similar network conditions.

The SHT30 driver waits 50 ms after a high-repeatability request and checks each word's CRC. The firmware schedules up to five requests 100 ms apart, stopping after three valid conversions. It publishes the channel medians and logs the range of each channel before the display reuses the bus. Missing samples are skipped. A small range indicates repeatability, not absolute accuracy. Compare the assembled device with a reference in stable air to assess enclosure and charging heat. See the [SHT3x-DIS datasheet](https://admin.sensirion.com/media/documents/213E6A3B/63A5A569/Datasheet_SHT3x_DIS.pdf).

### Temperature-dependent refresh timeout

The original 4.2 B panel took about 39 seconds at a measured 13.6 °C. Use the SHT30 median from this wake as an ambient proxy. Keep the 40 s BUSY limit at or above 20 °C, add 2 s per degree below 20 °C and cap it at 56 s at or below 12 °C. A missing temperature selects the cap if a frame is already being handled. The normal sampling path still skips invalid readings.

This is a conservative timeout policy, not a panel calibration curve. The ready signal always ends the wait early. The cap leaves 34 s of the 90 s HA acknowledgement window for communication and startup. It does not extend the [panel operating range](https://www.waveshare.com/wiki/4.2inch_e-Paper_Module_%28B%29_Manual). Check the panel log for the temperature and selected limit in milliseconds.
