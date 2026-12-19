"""Normalize uploads and render the exact panel preview."""

import asyncio
import io

from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

from . import frame

register_heif_opener()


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


def params(c):
    if not isinstance(c, dict):
        raise ValueError()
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
    if style not in ("B1", "B2"):
        raise ValueError()
    p = params(crop)
    im = Image.open(io.BytesIO(source)).convert("RGB").rotate(-90 * p["rotate"], expand=True)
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


gate = asyncio.Semaphore(2)


async def compute(fn, *a):
    async with gate:
        return await asyncio.to_thread(fn, *a)
