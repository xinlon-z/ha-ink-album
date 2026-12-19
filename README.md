# Ink Album

[![Verification](https://github.com/xinlon-z/ha-ink-album/actions/workflows/check.yml/badge.svg?branch=main)](https://github.com/xinlon-z/ha-ink-album/actions/workflows/check.yml)
[![Releases](https://img.shields.io/github/v/release/xinlon-z/ha-ink-album)](https://github.com/xinlon-z/ha-ink-album/releases)

A Home Assistant sidebar app for a 400 × 300 black, white and red e-paper photo frame. Import photos, adjust the crop and preview the panel pixels. Each time the ESP32 wakes, it sends temperature and humidity. When a photo is due, the app combines the readings with a photo and sends a new frame through the ESPHome API.

![Ink Album in dark mode showing a coffee photo beside its black, white and red e-paper preview with time, temperature and humidity](docs/images/ink-album-dark.png)

[![Add the repository to Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fxinlon-z%2Fha-ink-album)

## Install

Use a Home Assistant installation with the app store on amd64 or aarch64. The [reference firmware](firmware/e-paper-42.yaml) targets a specific custom board. Check the pin mapping before using it.

1. Open **Settings → Apps → Install app → Repositories** and add `https://github.com/xinlon-z/ha-ink-album`.
2. Install **Ink Album**. Follow the [configuration guide](ink_album/DOCS.md) to set the sensor and automation IDs.
3. Open the sidebar, add photos and select **Enable frame**.

Already running a local copy? Read [Updates and migration](ink_album/DOCS.md#updates-and-migration) before switching. Local and repository installations use separate databases.

| Layout | Photo area | Information strip |
| --- | --- | --- |
| White footer | 400 × 254 | White footer, red icons and a time divider |
| Translucent overlay | 400 × 300 | 45% transparent overlay with black icons |

Choose a photo interval in five-minute steps. Open Ink Album to localize its sidebar label and editor using your Home Assistant language. Standalone previews use the browser language. Light and dark themes follow system appearance. Both settings can be overridden. Choose ordered playback or shuffle. Photos, crops and preferences stay on the Home Assistant host.

## Releases

Home Assistant checks the version in [the store manifest](ink_album/config.yaml). For each stable version its Dockerfile downloads a specific [release](https://github.com/xinlon-z/ha-ink-album/releases) and verifies the archive before compiling the renderer. The host builds the container locally. Native ESPHome OTA remains independent.

## Development

Use Python 3.13, a C++17 compiler, Node.js and DejaVu Sans or macOS Avenir Next. Run these commands from the repository root.

```sh
python3.13 -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes --only-binary=:all: -r src/requirements.txt
python -m pip install Jinja2 PyYAML
bash scripts/check.sh
PYTHONPATH=src python -m ink_album
```

Open http://127.0.0.1:8099 for local preview. Leave SUPERVISOR_TOKEN unset. Local preview uses a separate database and cannot send frames.

| Path | Responsibility |
| --- | --- |
| src/ink_album | HTTP API, browser assets, database, image processing and Home Assistant bridge |
| ink_album | Home Assistant store manifest, installer and app documentation |
| firmware, examples | ESPHome configuration and fallback automation |
| tests | Release archive tests and native firmware packet checks |
| scripts | Packaging, pinning, verification and standalone conversion |

Read the [architecture and release guide](docs/engineering.md) for the device protocol, build checks and promotion procedure.

## Sample credits

The [scikit-image](https://scikit-image.org/docs/stable/api/skimage.data.html) sample images are JPEG conversions. Coffee is by Rachel Michetti and Chelsea by Stefan van der Walt, both CC0. The astronaut portrait of Eileen Collins is a public-domain NASA photograph.
