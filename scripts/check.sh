#!/usr/bin/env bash
set -euo pipefail
node --check src/ink_album/static/app.js
python scripts/package.py
python tests/test_album.py
python -m tests.test_protocol
