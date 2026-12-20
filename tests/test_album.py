"""Exercise the actual release payload in an isolated data directory."""

import asyncio
import io
import sys
import tarfile
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, patch

from aiohttp.test_utils import TestClient, TestServer
from PIL import Image


async def check(tmp):
    with tarfile.open("dist/ink-album.tar") as tar:
        tar.extractall(tmp, filter="data")
    sys.path.insert(0, tmp)
    from ink_album import frame, images
    from ink_album import home_assistant as ha
    from ink_album.config import ROOT
    from ink_album.storage import Album
    from ink_album.web import create_app

    data = Path(tmp) / "data"
    album = Album(data / "album.sqlite")
    bridge = ha.Bridge(album)
    app = create_app(bridge=bridge)

    async with TestClient(TestServer(app)) as client:

        async def post(**d):
            r = await client.post("/change", json=d, headers={"X-Album": "1"})
            assert r.status == 200, await r.text()
            return await r.read() if d["op"] == "preview" else await r.json()

        for path in (
            "/",
            "/static/app.js",
            "/static/locale.js",
            "/static/sidebar.js",
            "/static/app.css",
            "/state",
        ):
            assert (await client.get(path)).status == 200
        assert (await client.get("/static/../config.py")).status == 404
        for bad_input in ([], {"op": "preview", "id": 1, "crop": {}, "style": "invalid"}):
            assert (
                await client.post("/change", json=bad_input, headers={"X-Album": "1"})
            ).status == 400
        state = await (await client.get("/state")).json()
        assert f'version: "{state["version"]}"' in Path("ink_album/config.yaml").read_text()
        assert state["photo_bytes"] > 0
        assert state["disk"]["used"] > 0 and state["disk"]["free"] >= 0
        with patch("ink_album.storage.shutil.disk_usage", side_effect=OSError) as usage:
            degraded = await (await client.get("/state")).json()
            usage.assert_called_once_with(data)
            assert degraded["disk"] is None and degraded["photos"] == state["photos"]
        ids = [p["id"] for p in album.photos()]
        assert len(ids) == 3
        assert (await client.post("/upload", data=b"x")).status == 403
        bad = await client.post("/upload", data=b"not a photo", headers={"X-Album": "1"})
        assert bad.status == 400
        with Image.open(ROOT / "samples/coffee.jpg") as photo:
            heic = io.BytesIO()
            photo.save(heic, format="HEIF")
            normalized, _ = images.normalize(heic.getvalue())
            assert Image.open(io.BytesIO(normalized)).size == photo.size
            portrait = io.BytesIO()
            exif = photo.getexif()
            exif[274] = 6
            photo.save(portrait, format="JPEG", exif=exif)
            normalized, _ = images.normalize(portrait.getvalue())
            assert Image.open(io.BytesIO(normalized)).size == photo.size[::-1]
        reply = await client.post(
            "/upload?name=test",
            headers={"X-Album": "1"},
            data=(ROOT / "samples/coffee.jpg").read_bytes(),
        )
        i = await reply.json()
        crop = dict(x=0.15, y=0.99, zoom=1.5, rotate=1, red=0.6)
        assert (await post(op="crop", id=i, crop=crop))["photos"][-1]["crop"] == crop
        for style in ["B1", "B2"]:
            im = Image.open(io.BytesIO(await post(op="preview", style=style, crop=crop, id=i)))
            assert len(frame.pack(im)) == 30000
        assert (await post(op="move", id=i, step=-1))["photos"][-2]["id"] == i
        assert (await post(op="pick", id=i))["next"] == i
        assert (await post(op="remove", id=i))["next"] == ids[0]
        ha.send = AsyncMock()
        album.put(enabled=True)
        await bridge.deliver(None, "20.2 33.5 abc")
        assert [c.args[2]["block"] for c in ha.send.await_args_list] == list(range(30))
        assert album.select(album.settings(), ids) == ids[0]
        await bridge.deliver(None, "20.2 33.5 abc")
        assert ha.send.await_count == 30
        bridge.confirm("Refresh timeout")
        bridge.confirm("Refresh complete")
        assert album.settings()["last"] is None
        assert album.select(album.settings(), ids) == ids[0]
        await bridge.deliver(None, "20.2 33.5 def")
        bridge.confirm("Refresh complete")
        assert album.select(album.settings(), ids) == ids[1]
        assert album.settings()["interval"] == 5
        for bad in (0, 4, 6, True, "15", 5.0, 10085):
            response = await client.post(
                "/change", json={"op": "interval", "value": bad}, headers={"X-Album": "1"}
            )
            assert response.status == 400
        assert (await post(op="interval", value=15))["interval"] == 15
        shown = await post(op="preview", confirmed=True, id=ids[0])
        assert album.settings()["panel_view"]["reading"] == ["20.2", "33.5"]
        start = album.settings()["refreshed_at"]
        assert not ha.refresh_due(album.settings(), start + 600)
        assert ha.refresh_due(album.settings(), start + 900)
        ha.send.reset_mock()
        await bridge.deliver(None, "18.1 42.8 ghi")
        assert ha.send.await_count == 1
        assert ha.send.await_args.args[2] == dict(block=-1, pixels="18.1 42.8 ghi")
        bridge.confirm("Sample only")
        assert album.settings()["reading"] == ["18.1", "42.8"]
        assert album.settings()["last"] == ids[0]
        assert await post(op="preview", confirmed=True, id=ids[0]) == shown
        await post(op="pick", id=ids[2])
        await bridge.deliver(None, "18.1 42.8 jkl")
        assert ha.send.await_count == 31
        assert album.settings()["panel_view"]["reading"] == ["20.2", "33.5"]
        bridge.confirm("Refresh complete")
        assert album.settings()["last"] == ids[2]
        assert album.settings()["panel_view"]["reading"] == ["18.1", "42.8"]
        await post(op="mode", value="shuffle")
        for _ in range(12):
            cycle = []
            for _ in ids:
                i = album.select(album.settings(), ids)
                assert i != album.settings()["last"]
                cycle.append(i)
                album.put(pending=i)
                bridge.confirm("Refresh complete")
            assert sorted(cycle) == ids
        from reliability import verify_reliability

        await verify_reliability(Path(tmp))
        from tests_migration import verify_import

        verify_import(Path(tmp), album)
        for i in ids:
            await post(op="remove", id=i)
        ha.send.reset_mock()
        ha.send.return_value = "BWR1;"
        await bridge.deliver(None, "18.9 45.1 9900")
        assert [call.args[1] for call in ha.send.await_args_list] == [
            "/template",
            "/services/esphome/e_paper_42_draw",
        ]
        await post(op="style", value="B1")
    async with TestClient(TestServer(create_app(data))) as restarted:
        state = await (await restarted.get("/state")).json()
        assert state["photo_bytes"] == 0
        assert state["interval"] == 15
        assert state["photos"] == [] and state["style"] == "B1"
    print("Album checks passed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        asyncio.run(check(tmp))
