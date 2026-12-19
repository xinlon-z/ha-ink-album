#!/usr/bin/env bash
# Exercise the final image without Supervisor credentials or persistent storage.
set -euo pipefail
docker run --rm -i --network none "$1" python - <<'PY'
import asyncio
from aiohttp.test_utils import TestClient, TestServer
from ink_album.web import create_app

async def check():
    async with TestClient(TestServer(create_app())) as client:
        status = await (await client.get("/state")).json()
        assert status["local"] and len(status["photos"]) == 3
        for style in ("B1", "B2"):
            response = await client.post("/change", headers={"X-Album": "1"},
                json={"op": "preview", "id": status["next"], "style": style, "crop": {}})
            assert response.status == 200, await response.text()
            assert (await response.read()).startswith(b"\x89PNG")
asyncio.run(check())
PY
