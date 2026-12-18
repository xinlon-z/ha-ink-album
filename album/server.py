import asyncio, io, json, os, random, sqlite3, time
from datetime import datetime
from pathlib import Path
from functools import partial
from zoneinfo import ZoneInfo

import aiohttp
from aiohttp import web
from PIL import Image, ImageOps
from pillow_heif import register_heif_opener
import frame

register_heif_opener()
ROOT = Path(__file__).resolve().parent
TOKEN = os.getenv("SUPERVISOR_TOKEN")
DATA = Path("/data") if TOKEN else ROOT.parent / ".private/album"
DATA.mkdir(parents=True, exist_ok=True)
HA = "http://supervisor/core/api"
options = json.loads((DATA / "options.json").read_text()) if TOKEN else {}
SAMPLE = options.get("sample_entity", "sensor.e_paper_4_2_panel_sample")
RESULT = options.get("result_entity", "sensor.e_paper_4_2_panel_result")
FALLBACK = options.get(
    "fallback_automation", "automation.e_paper_4_2_san_se_wen_shi_du"
)
clock = lambda: datetime.now(ZoneInfo("Asia/Shanghai"))
db = sqlite3.connect(DATA / "album.sqlite")
db.executescript("""
CREATE TABLE IF NOT EXISTS photos(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT,pos INTEGER,crop TEXT,src BLOB,thumb BLOB);
CREATE TABLE IF NOT EXISTS prefs(k TEXT PRIMARY KEY,v TEXT);
""")


def put(**items):
    with db:
        db.executemany(
            "INSERT OR REPLACE INTO prefs VALUES(?,?)",
            [(k, json.dumps(v)) for k, v in items.items()],
        )


def settings():
    s = dict(
        style="B2",
        mode="order",
        last=None,
        queue=[],
        pick=None,
        reading=["23.6", "56.2"],
        result="等待设备唤醒",
        sent="",
        enabled=False,
    )
    s.update({k: json.loads(v) for k, v in db.execute("SELECT * FROM prefs")})
    return s


def photos():
    return [
        dict(id=i, name=n, crop=json.loads(c))
        for i, n, c in db.execute("SELECT id,name,crop FROM photos ORDER BY pos,id")
    ]


def select(s, ids):
    if s["pick"] in ids:
        return s["pick"]
    if s["mode"] == "order":
        return (
            ids[(ids.index(s["last"]) + 1) % len(ids)] if s["last"] in ids else ids[0]
        )
    q = [i for i in s["queue"] if i in ids]
    if not q:
        q = ids.copy()
        random.shuffle(q)
        if len(q) > 1 and q[0] == s["last"]:
            q.reverse()
        put(queue=q)
    return q[0]


def encode(im, fmt="PNG"):
    b = io.BytesIO()
    im.save(b, fmt, quality=94)
    return b.getvalue()


def normalize(raw):
    with Image.open(io.BytesIO(raw)) as im:
        if im.width * im.height > 55000000:
            raise ValueError()
        im.draft("RGB", (2560, 2560))
        im.thumbnail((2560, 2560), Image.Resampling.LANCZOS)
        a = ImageOps.exif_transpose(im).convert("RGBA")
        photo = Image.new("RGB", a.size, "white")
        photo.paste(a, mask=a.getchannel("A"))
        source = encode(photo, "JPEG")
        photo.thumbnail((240, 180))
        return source, encode(photo, "JPEG")


def add(name, pair):
    with db:
        row = db.execute(
            "INSERT INTO photos(name,pos,crop,src,thumb) VALUES(?,(SELECT coalesce(max(pos),0)+1 FROM photos),'{}',?,?)",
            (name, *pair),
        )
    put(queue=[])
    return row.lastrowid


def entry(i):
    r = db.execute("SELECT src,crop FROM photos WHERE id=?", (i,)).fetchone()
    if not r:
        raise web.HTTPNotFound()
    return r[0], json.loads(r[1])


def params(c):
    out = {}
    for k, lo, hi, v in [
        ("x", 0, 1, 0.5),
        ("y", 0, 1, 0.5),
        ("zoom", 1, 5, 1),
        ("red", 0, 2, 1),
        ("rotate", 0, 3, 0),
    ]:
        n = float(c.get(k, v))
        if not lo <= n <= hi:
            raise ValueError()
        out[k] = int(n) if k == "rotate" else n
    return out


def paint(source, crop, style, reading, now):
    p = params(crop)
    im = (
        Image.open(io.BytesIO(source))
        .convert("RGB")
        .rotate(-90 * p["rotate"], expand=True)
    )
    h = 254 if style == "B1" else 300
    scale = max(400 / im.width, h / im.height) * p["zoom"]
    w, v = 400 / scale, h / scale
    x = max(0, min(im.width - w, p["x"] * im.width - w / 2))
    y = max(0, min(im.height - v, p["y"] * im.height - v / 2))
    photo = im.resize(
        (400, h),
        Image.Resampling.LANCZOS,
        box=(x, y, min(im.width, x + w), min(im.height, y + v)),
    )
    screened = frame.halftone(photo, 8, p["red"])
    return frame.decorate(
        screened,
        (now.strftime("%H:%M"), *reading),
        "print" if style == "B1" else "overlay",
        now.strftime("%m/%d"),
        0.45,
    )


online = False
gate = asyncio.Semaphore(2)


async def compute(fn, *a):
    async with gate:
        return await asyncio.to_thread(fn, *a)


@web.middleware
async def guard(req, handler):
    if TOKEN and req.remote != "172.30.32.2":
        raise web.HTTPForbidden()
    if req.method == "POST" and req.headers.get("X-Album") != "1":
        raise web.HTTPForbidden()
    try:
        r = await handler(req)
        r.headers["Cache-Control"] = (
            "private, max-age=3600" if handler is asset else "no-store"
        )
        return r
    except (ValueError, TypeError, KeyError, OSError, Image.DecompressionBombError):
        raise web.HTTPBadRequest(text="图片或参数无效，请检查格式及尺寸")


async def state(req):
    s = settings()
    rows = photos()
    return web.json_response(
        dict(
            **s,
            photos=rows,
            online=online,
            local=not TOKEN,
            next=select(s, [r["id"] for r in rows]) if rows else None,
        )
    )


async def upload(req):
    pair = await compute(normalize, await req.read())
    return web.json_response(add(req.query.get("name", "照片")[:160], pair))


async def asset(req):
    col = "src" if req.match_info["kind"] == "source" else "thumb"
    row = db.execute(
        f"SELECT {col} FROM photos WHERE id=?", (int(req.match_info["id"]),)
    ).fetchone()
    if not row:
        raise web.HTTPNotFound()
    return web.Response(body=row[0], content_type="image/jpeg")


async def change(req):
    d = await req.json()
    op = d["op"]
    if op == "style" and d["value"] in ("B1", "B2"):
        put(style=d["value"])
    elif op == "mode" and d["value"] in ("order", "shuffle"):
        put(mode=d["value"], queue=[])
    elif op == "enable" and type(d["value"]) is bool:
        if not online:
            raise web.HTTPServiceUnavailable(text="请先连接 HA")
        enabled = d["value"]
        entity = FALLBACK
        target = "off" if enabled else "on"
        async with aiohttp.ClientSession(
            headers={"Authorization": "Bearer " + TOKEN},
            timeout=aiohttp.ClientTimeout(total=8),
        ) as session:
            if enabled:
                for sensor in (SAMPLE, RESULT):
                    async with session.get(HA + "/states/" + sensor) as resp:
                        if resp.status != 200:
                            raise web.HTTPConflict(
                                text="请检查相框配置中的实体 " + sensor
                            )
            await send(
                session, "/services/automation/turn_" + target, {"entity_id": entity}
            )
            async with session.get(HA + "/states/" + entity) as resp:
                if (await resp.json()).get("state") != target:
                    raise web.HTTPConflict(text="原温湿度自动化切换失败")
        put(
            enabled=enabled,
            pending=None,
            result="等待设备唤醒" if enabled else "温湿度模式",
        )
    else:
        i = int(d["id"])
        src, c = entry(i)
        if op == "preview":
            im = await compute(
                paint, src, d["crop"], d["style"], settings()["reading"], clock()
            )
            return web.Response(body=encode(im), content_type="image/png")
        if op == "pick":
            put(pick=i)
        elif op == "crop":
            with db:
                db.execute(
                    "UPDATE photos SET crop=? WHERE id=?",
                    (json.dumps(params(d["crop"])), i),
                )
        elif op == "remove":
            with db:
                db.execute("DELETE FROM photos WHERE id=?", (i,))
        elif op == "move":
            ids = [r["id"] for r in photos()]
            n = ids.index(i)
            ids.remove(i)
            ids.insert(max(0, min(len(ids), n + int(d["step"]))), i)
            with db:
                db.executemany("UPDATE photos SET pos=? WHERE id=?", enumerate(ids))
        else:
            raise ValueError()
    return await state(req)


async def send(session, path, payload):
    async with session.post(HA + path, json=payload) as resp:
        resp.raise_for_status()
        return await resp.text()


async def deliver(session, sample):
    s = settings()
    parts = sample.split()
    if len(parts) != 3 or sample == s.get("seen"):
        return
    t, h = map(float, parts[:2])
    if not (-50 <= t <= 150 and 0 <= h <= 100):
        return
    reading = [f"{t:.1f}", f"{h:.1f}"]
    put(reading=reading, seen=sample, pending=None)
    if not s["enabled"]:
        return
    ids = [r["id"] for r in photos()]
    if not ids:
        tpl = (
            (ROOT / "fallback.jinja")
            .read_text()
            .replace("trigger.to_state.state", repr(" ".join(reading)))
        )
        picture = await send(session, "/template", {"template": tpl})
        await send(session, "/services/esphome/e_paper_42_draw", {"picture": picture})
        put(result="已下发温湿度页")
        return
    i = select(s, ids)
    src, c = entry(i)
    now = clock()
    im = await compute(paint, src, c, s["style"], reading, now)
    buf = frame.pack(im)
    for b in range(30):
        await send(
            session,
            "/services/esphome/e_paper_42_bitmap",
            dict(block=b, pixels=buf[b * 1000 : b * 1000 + 1000].hex()),
        )
    put(pending=i, sent=now.strftime("%m/%d %H:%M"), result="已发送，等待刷新")


def confirm(value):
    s = settings()
    if not s["enabled"] or value in ("unknown", "unavailable", ""):
        return
    if value == "Refresh complete" and s.get("pending"):
        i = s["pending"]
        put(
            last=i,
            pending=None,
            queue=[x for x in s["queue"] if x != i],
            pick=None if s["pick"] == i else s["pick"],
            result="刷新完成",
        )
    else:
        put(
            result={"Refreshing": "正在刷新", "Refresh complete": "刷新完成"}.get(
                value, value
            )
        )


async def listen():
    global online
    token = os.environ["SUPERVISOR_TOKEN"]
    async with aiohttp.ClientSession(
        headers={"Authorization": "Bearer " + token},
        timeout=aiohttp.ClientTimeout(total=10),
    ) as session:
        while True:
            try:
                async with session.ws_connect(
                    "ws://supervisor/core/websocket", heartbeat=30
                ) as ws:
                    await ws.receive_json()
                    await ws.send_json(dict(type="auth", access_token=token))
                    if (await ws.receive_json())["type"] != "auth_ok":
                        raise RuntimeError("auth")
                    await ws.send_json(
                        dict(id=1, type="subscribe_events", event_type="state_changed")
                    )
                    if not (await ws.receive_json()).get("success"):
                        raise RuntimeError("subscribe")
                    online = True
                    print("HA connected")
                    async for msg in ws:
                        event = msg.json().get("event", {}).get("data", {})
                        entity = event.get("entity_id")
                        value = (event.get("new_state") or {}).get("state", "")
                        if entity == RESULT:
                            confirm(value)
                        if entity == SAMPLE:
                            try:
                                await asyncio.wait_for(deliver(session, value), 17)
                            except Exception as err:
                                print(
                                    "delivery failed",
                                    type(err).__name__,
                                    getattr(err, "status", None),
                                )
                                put(result="发送失败，下次唤醒重试", pending=None)
            except Exception as err:
                print(
                    "HA disconnected", type(err).__name__, getattr(err, "status", None)
                )
            online = False
            await asyncio.sleep(5)


async def lifecycle(app):
    if not settings().get("initialized"):
        for name in ("coffee", "chelsea", "astronaut"):
            path = ROOT / "samples" / (name + ".jpg")
            if path.exists():
                i = add(name, normalize(path.read_bytes()))
                with db:
                    db.execute(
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
        put(initialized=True)
    if TOKEN:
        task = asyncio.create_task(listen())
    yield
    if TOKEN:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


async def index(req):
    return web.FileResponse(ROOT / "index.html")


app = web.Application(middlewares=[guard], client_max_size=32 * 1024 * 1024)
app.cleanup_ctx.append(lifecycle)
app.add_routes(
    [
        web.get("/", index),
        web.get("/state", state),
        web.post("/upload", upload),
        web.post("/change", change),
        web.get("/{kind:thumb|source}/{id}", asset),
    ]
)
if __name__ == "__main__":
    web.run_app(app, host="0.0.0.0" if TOKEN else "127.0.0.1", port=8099)
