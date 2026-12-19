#!/usr/bin/env bash
set -euo pipefail
node --check src/ink_album/static/app.js
node --check src/ink_album/static/locale.js
node --test tests/sidebar.test.cjs
python scripts/package.py
python tests/test_album.py
python -m tests.test_protocol
