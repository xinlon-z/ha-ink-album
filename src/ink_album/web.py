"""Ingress HTTP API and application lifecycle."""

import asyncio
import json
from datetime import datetime
from pathlib import Path

from aiohttp import web
from PIL import Image

from .config import DATA, ROOT, TOKEN, VERSION, clock
from .home_assistant import Bridge
from .images import compute, encode, normalize, paint, params
from .migration import import_once
from .storage import Album, PhotoNotFound, valid_interval


@web.middleware
async def guard(req, handler):
    if TOKEN and req.remote != "172.30.32.2":
        raise web.HTTPForbidden()
    if req.method == "POST" and req.headers.get("X-Album") != "1":
        raise web.HTTPForbidden()
    try:
        r = await handler(req)
        r.headers["Cache-Control"] = (
            "private, max-age=3600" if req.match_info.get("kind") else "no-store"
        )
        return r
    except PhotoNotFound:
        raise web.HTTPNotFound()
    except (ValueError, TypeError, KeyError, Image.DecompressionBombError):
        raise web.HTTPBadRequest(text="Invalid image or parameters")


class API:
    def __init__(self, album, bridge):
        self.album = album
        self.bridge = bridge

    async def state(self, req):
        s = self.album.settings()
        rows = self.album.photos()
        return web.json_response(
            dict(
                **s,
                photos=rows,
                version=VERSION,
                photo_bytes=self.album.photo_bytes(),
                disk=await asyncio.to_thread(self.album.disk_space),
                online=self.bridge.online,
                local=not TOKEN,
                next=self.album.select(s, [r["id"] for r in rows]) if rows else None,
            )
        )

    async def upload(self, req):
        try:
            pair = await compute(normalize, await req.read())
        except OSError as err:
            raise web.HTTPBadRequest(text="Unsupported or corrupt image") from err
        return web.json_response(self.album.add(req.query.get("name", "Photo")[:160], pair))

    async def asset(self, req):
        data = self.album.asset(int(req.match_info["id"]), req.match_info["kind"] == "thumb")
        return web.Response(body=data, content_type="image/jpeg")

    async def change(self, req):
        d = await req.json()
        if not isinstance(d, dict):
            raise ValueError()
        op = d["op"]
        if op == "style" and d["value"] in ("B1", "B2"):
            self.album.put(style=d["value"])
        elif op == "interval":
            if not valid_interval(d["value"]):
                raise ValueError()
            self.album.put(interval=d["value"])
        elif op == "mode" and d["value"] in ("order", "shuffle"):
            self.album.put(mode=d["value"], queue=[])
        elif op == "enable" and type(d["value"]) is bool:
            await self.bridge.set_enabled(d["value"])
        else:
            i = int(d["id"])
            if op == "preview":
                src, _ = self.album.entry(i)
                settings = self.album.settings()
                if d.get("confirmed"):
                    view = settings.get("panel_view")
                    if not view or i != settings["last"]:
                        raise web.HTTPConflict(text="Panel image changed")
                    when = datetime.fromisoformat(view["time"])
                    im = await compute(
                        paint, src, view["crop"], view["style"], view["reading"], when
                    )
                else:
                    im = await compute(
                        paint, src, d["crop"], d["style"], settings["reading"], clock()
                    )
                return web.Response(body=encode(im), content_type="image/png")
            if op == "crop":
                d["crop"] = params(d["crop"])
            self.album.edit(op, i, d)
        return await self.state(req)

    async def lifecycle(self, app):
        if not self.album.settings().get("initialized"):
            for name in ("coffee", "chelsea", "astronaut"):
                path = ROOT / "samples" / (name + ".jpg")
                if path.exists():
                    i = self.album.add(name, normalize(path.read_bytes()))
                    with self.album.db:
                        self.album.db.execute(
                            "UPDATE photos SET crop=? WHERE id=?",
                            (
                                json.dumps(
                                    {
                                        "red": dict(coffee=0.62, chelsea=0.5, astronaut=1)[
                                            name
                                        ],
                                        "y": 0.35 if name == "astronaut" else 0.5,
                                    }
                                ),
                                i,
                            ),
                        )
            self.album.put(initialized=True)
        if TOKEN:
            task = asyncio.create_task(self.bridge.listen())
        yield
        if TOKEN:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

        self.album.db.close()


async def index(req):
    return web.FileResponse(ROOT / "static/index.html")


def create_app(data=DATA, bridge=None):
    if bridge is None:
        if TOKEN:
            import_once(Path("/config"), data / "album.sqlite")
        bridge = Bridge(Album(data / "album.sqlite"))
    api = API(bridge.album, bridge)
    app = web.Application(middlewares=[guard], client_max_size=32 * 1024 * 1024)
    app.cleanup_ctx.append(api.lifecycle)
    app.add_routes(
        [
            web.get("/", index),
            web.get("/state", api.state),
            web.post("/upload", api.upload),
            web.post("/change", api.change),
            web.get("/{kind:thumb|source}/{id}", api.asset),
            web.static("/static", ROOT / "static"),
        ]
    )
    return app
