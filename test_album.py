"""Run with .album-env/bin/python test_album.py after packaging."""

import asyncio, io, sys, tarfile, tempfile
from pathlib import Path
from unittest.mock import AsyncMock
from PIL import Image
from aiohttp.test_utils import TestClient, TestServer


async def check(tmp):
    with tarfile.open("dist/ink_album.tar.gz") as tar:
        tar.extractall(tmp, filter="data")
    sys.path.insert(0, str(Path(tmp) / "ink_album"))
    import server as s

    async with TestClient(TestServer(s.app)) as client:

        async def post(**d):
            r = await client.post("/change", json=d, headers={"X-Album": "1"})
            assert r.status == 200, await r.text()
            return await r.read() if d["op"] == "preview" else await r.json()

        ids = [p["id"] for p in s.photos()]
        assert len(ids) == 3
        assert (await client.post("/upload", data=b"x")).status == 403
        bad = await client.post(
            "/upload", data=b"not a photo", headers={"X-Album": "1"}
        )
        assert bad.status == 400
        with Image.open(s.ROOT / "samples/coffee.jpg") as photo:
            heic = io.BytesIO()
            photo.save(heic, format="HEIF")
            normalized, _ = s.normalize(heic.getvalue())
            assert Image.open(io.BytesIO(normalized)).size == photo.size
            portrait = io.BytesIO()
            exif = photo.getexif()
            exif[274] = 6
            photo.save(portrait, format="JPEG", exif=exif)
            normalized, _ = s.normalize(portrait.getvalue())
            assert Image.open(io.BytesIO(normalized)).size == photo.size[::-1]
        reply = await client.post(
            "/upload?name=test",
            headers={"X-Album": "1"},
            data=(s.ROOT / "samples/coffee.jpg").read_bytes(),
        )
        i = await reply.json()
        crop = dict(x=0.15, y=0.99, zoom=1.5, rotate=1, red=0.6)
        assert (await post(op="crop", id=i, crop=crop))["photos"][-1]["crop"] == crop
        for style in ["B1", "B2"]:
            im = Image.open(
                io.BytesIO(await post(op="preview", style=style, crop=crop, id=i))
            )
            assert len(s.frame.pack(im)) == 30000
        assert (await post(op="move", id=i, step=-1))["photos"][-2]["id"] == i
        assert (await post(op="pick", id=i))["next"] == i
        assert (await post(op="remove", id=i))["next"] == ids[0]
        s.send = AsyncMock()
        s.put(enabled=True)
        await s.deliver(None, "20.2 33.5 abc")
        assert [c.args[2]["block"] for c in s.send.await_args_list] == list(range(30))
        assert s.select(s.settings(), ids) == ids[0]
        s.confirm("Refresh timeout")
        assert s.select(s.settings(), ids) == ids[0]
        await s.deliver(None, "20.2 33.5 def")
        s.confirm("Refresh complete")
        assert s.select(s.settings(), ids) == ids[1]
        await post(op="mode", value="shuffle")
        for _ in range(12):
            cycle = []
            for _ in ids:
                i = s.select(s.settings(), ids)
                assert i != s.settings()["last"]
                cycle.append(i)
                s.put(pending=i)
                s.confirm("Refresh complete")
            assert sorted(cycle) == ids
        for i in ids:
            await post(op="remove", id=i)
        s.send.reset_mock()
        s.send.return_value = "BWR1;"
        await s.deliver(None, "18.9 45.1 9900")
        assert [call.args[1] for call in s.send.await_args_list] == [
            "/template",
            "/services/esphome/e_paper_42_draw",
        ]
        print("Album checks passed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        asyncio.run(check(tmp))
