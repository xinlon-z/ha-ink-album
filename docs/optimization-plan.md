# Ink Album optimization plan

Keep the five-minute sensor cycle, user-selected photo interval, encrypted OTA, existing databases and both display layouts. Validate with disposable data before deployment. Measure time and energy separately.

| Stage | Scope | Acceptance |
| --- | --- | --- |
| 1. Reliability | Correlate refresh reports with the active sample, reject expired and deleted targets, anchor deadlines, follow HA time zone and recover after reconnects. | Replay stale, duplicate and missing reports. Simulate 297–303 second wakes, missed cycles, clock changes and DST. Verify legacy firmware compatibility. |
| 2. ESPHome | Make maintenance one-shot, provide bounded Wi-Fi recovery, report awake time and signal, preserve shared GPIO sequencing. | Validate YAML and compile with test secrets. Exercise failed joins, successful reconnect, interrupted OTA and both wake paths on hardware. |
| 3. Energy and transport | Compare Wi-Fi association, transfer and BUSY times. Benchmark larger packets and cached image layers before changing transport. | Record median and p95 for 30 cycles per path, measure current at the battery, and compare daily energy at the same refresh interval. Preserve panel acknowledgements. |
| 4. Library and playback | Add a freeze mode, paginate photos, avoid unchanged catalog downloads, and add bulk operations. | Test 5,000 entries, concurrent editing, shuffle and recovery from failed uploads. Keep climate fallback distinct from freeze. |
| 5. Display and operations | Compare physical panel calibration against the current renderer. Evaluate signed prebuilt images, health checks, local backup schedules and restore tests. | Use identical photos for comparisons. Verify AMD64 and ARM64 upgrades and restore an isolated copy. Keep NAS optional. |

## Rollout

Back up the HA app and ESPHome YAML separately. Verify pinned release downloads and both architectures before advancing the store. Upgrade the app first, check the original firmware, then install firmware by encrypted OTA. Observe a sample-only wake and a completed frame before reporting success. Verify both Supervisor and the HA update entity. If needed, restore the previous firmware configuration and app backup. Never publish secrets, photos or device binaries.
