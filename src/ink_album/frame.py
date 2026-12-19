"""Photo frame renderer for a 400 x 300 black/white/red panel."""

import subprocess
from pathlib import Path
from threading import Lock

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

_compile_lock = Lock()
ROOT = Path(__file__).resolve().parent
FONT = "/System/Library/Fonts/Avenir Next.ttc"
NATIVE = Path(FONT).exists()


def render(path, height=300, strength=1.0, passes=8, focus=0.5):
    with Image.open(path) as raw:
        crop = ImageOps.fit(
            ImageOps.exif_transpose(raw).convert("RGBA"),
            (400, height),
            method=Image.Resampling.LANCZOS,
            centering=(0.5, focus),
        )
        img = Image.new("RGB", crop.size, "white")
        img.paste(crop, mask=crop.getchannel("A"))
    return halftone(img, passes, strength)


def halftone(img, passes, strength):
    src = ROOT / "halftone.cpp"
    exe = ROOT / ".private/halftone"
    exe.parent.mkdir(exist_ok=True)
    with _compile_lock:
        if not exe.exists() or exe.stat().st_mtime < src.stat().st_mtime:
            subprocess.run(["c++", "-std=c++17", "-O3", src, "-o", exe], check=True)
    result = subprocess.run(
        [exe, str(img.height), str(passes), str(strength)],
        input=img.tobytes(),
        stdout=subprocess.PIPE,
        timeout=12,
        check=True,
    )
    out = Image.frombytes("P", img.size, result.stdout)
    out.putpalette([0, 0, 0, 255, 255, 255, 255, 0, 0])
    return out.convert("RGB")


def glyphs(d, x, y, kind, color="red"):
    """Pixel icons, drawn at the native panel resolution."""
    if kind == "temp":
        d.rounded_rectangle(
            (x - 4, y - 11, x + 4, y + 5), 4, fill="white", outline=color, width=2
        )
        d.ellipse((x - 6, y - 1, x + 6, y + 11), fill="white", outline=color, width=2)
        d.line((x, y - 5, x, y + 5), fill=color, width=2)
        d.ellipse((x - 4, y + 1, x + 4, y + 9), fill=color)
    else:
        d.polygon(
            [(x, y - 11), (x - 7, y), (x - 8, y + 3), (x + 8, y + 3), (x + 7, y)],
            fill=color,
        )
        d.ellipse((x - 8, y - 4, x + 8, y + 11), fill=color)
        d.arc((x - 5, y - 2, x + 5, y + 8), 100, 175, fill="white", width=2)


def label(d, x, y, text, size, weight=2, color="black", limit=110):
    # Align by actual ink bounds, then snap the strokes to solid panel pixels.
    while True:
        if NATIVE:
            f = ImageFont.truetype(FONT, size, index=weight)
        else:
            f = ImageFont.truetype(
                "DejaVuSans-Bold.ttf" if weight < 5 else "DejaVuSans.ttf", size
            )
        left, top, right, bottom = f.getbbox(text)
        if right - left <= limit or size <= 12:
            break
        size -= 1
    mask = Image.new("L", (right - left, bottom - top))
    ImageDraw.Draw(mask).text((-left, -top), text, font=f, fill=255)
    d.bitmap(
        (x - mask.width // 2, y - mask.height // 2),
        mask.point(lambda v: 255 if v >= 116 else 0),
        fill=color,
    )


def footer(time, temp, humidity, style="clean", date="12/18", accent=False):
    h = {"clean": 50, "print": 46, "overlay": 46, "float": 40}[style]
    im = Image.new("RGB", (400, h), "white")
    d = ImageDraw.Draw(im)
    if style == "clean":
        label(d, 61, 25, time, 35)
        d.line((126, 15, 126, 35), fill="black")
        glyphs(d, 159, 24, "temp")
        label(d, 213, 25, temp + "°C", 24, limit=84)
        glyphs(d, 288, 24, "drop")
        label(d, 343, 25, humidity + "%", 24, limit=87)
    elif style in ("print", "overlay"):
        month, day = date.split("/")
        d.rounded_rectangle((11, 6, 46, 40), radius=4, outline="black", width=2)
        d.rounded_rectangle((11, 6, 46, 18), radius=3, fill="red")
        d.rectangle((11, 14, 46, 18), fill="red")
        label(
            d,
            29,
            12,
            "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()[int(month) - 1],
            12,
            0,
            "white",
            32,
        )
        label(d, 29, 28, day, 19, 0)
        label(d, 102, 24, time, 30)
        red_icons = style == "print" or accent
        x = 161 if style == "print" else 152
        d.line((x, 11, x, 35), fill="black", width=1)
        glyphs(d, 186, 23, "temp", "red" if red_icons else "black")
        label(d, 235, 24, temp + "°C", 22, 5, limit=75)
        glyphs(d, 302, 23, "drop", "red" if red_icons else "black")
        label(d, 351, 24, humidity + "%", 22, 5, limit=74)
    else:
        label(d, 95, 20, time, 24, 0, "red", 75)
        for x in (148, 252):
            d.ellipse((x - 1, 19, x + 1, 21), fill="black")
        label(d, 200, 20, temp + "°C", 21, limit=86)
        label(d, 305, 20, humidity + "%", 21, limit=86)
    return im


def translucent_strip(img, strip, transparency, passes):
    # Smooth the existing dots before screening the lighter background again.
    band = img.crop((0, 242, 400, 288)).filter(ImageFilter.GaussianBlur(1.6))
    band = Image.blend(Image.new("RGB", band.size, "white"), band, transparency)
    backing = halftone(band, passes, 1).crop((12, 0, 388, 46))
    # Keep a white keyline around every glyph, including tiny decimal points.
    keep = strip.getchannel("G").point(lambda v: 255 - v).filter(ImageFilter.MaxFilter(3))
    ImageDraw.Draw(keep).rectangle((10, 5, 47, 41), fill=255)
    backing.paste(strip, (0, 0), keep)
    return backing


def compose(
    path,
    bar,
    focus=0.5,
    sample=("14:35", "23.6", "56.2"),
    style="clean",
    date="12/18",
    transparency=0,
    accent=False,
    **opts,
):
    if not 0 <= transparency <= 1:
        raise ValueError("transparency must be 0..1")
    if not bar:
        return render(path, 300, focus=focus, **opts)
    height = 300 if style in ("float", "overlay") else 300 - footer(*sample, style=style).height
    photo = render(path, height, focus=focus, **opts)
    return decorate(photo, sample, style, date, transparency, accent, opts.get("passes", 8))


def decorate(photo, sample, style, date, transparency=0, accent=False, passes=8):
    strip = footer(*sample, style=style, date=date, accent=accent)
    if style in ("float", "overlay"):
        img = photo.copy()
        mask = Image.new("1", strip.size)
        if style == "float":
            ImageDraw.Draw(mask).rounded_rectangle((41, 0, 359, 39), 20, fill=1)
        else:
            # Remove inter-group space only. Keep glyphs on the pixel grid.
            compact = Image.new("RGB", (376, 46), "white")
            compact.paste(strip.crop((0, 0, 156, 46)))
            compact.paste(strip.crop((171, 0, 278, 46)), (156, 0))
            compact.paste(strip.crop((287, 0, 400, 46)), (263, 0))
            strip = compact
            if transparency:
                strip = translucent_strip(img, strip, transparency, passes)
            mask = Image.new("1", strip.size)
            ImageDraw.Draw(mask).rounded_rectangle((0, 0, 375, 45), 10, fill=1)
        img.paste(strip, ((400 - strip.width) // 2, 288 - strip.height), mask)
    else:
        img = Image.new("RGB", (400, 300), "white")
        img.paste(photo)
        img.paste(strip, (0, 300 - strip.height))
    return img


def pack(img):
    """MSB-first black/white and red planes for the ESPHome bitmap action."""
    if img.size != (400, 300):
        raise ValueError("400x300 required")
    palette = {(0, 0, 0): 0, (255, 255, 255): 1, (255, 0, 0): 2}
    frame = bytearray(30000)
    for i, pixel in enumerate(img.get_flattened_data()):
        color = palette[pixel]
        bit = 128 >> (i % 8)
        if color:
            frame[i // 8] |= bit
        if color == 2:
            frame[15000 + i // 8] |= bit
    return frame


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("photo", type=Path)
    parser.add_argument(
        "--focus", type=float, default=0.5, help="vertical crop position (0..1)"
    )
    parser.add_argument("--red", type=float, default=1.0)
    parser.add_argument("--output", type=Path, default=ROOT / ".private/previews")
    parser.add_argument("--sample", nargs=3, default=("14:35", "23.6", "56.2"))
    parser.add_argument(
        "--style", choices=["clean", "print", "float", "overlay"], default="clean"
    )
    parser.add_argument("--date", default="12/18")
    parser.add_argument(
        "--accent", action="store_true", help="use red B2 icons instead of black"
    )
    parser.add_argument(
        "--transparency", type=float, default=0, help="B2 background visibility (0..1)"
    )
    args = parser.parse_args()
    if not 0 <= args.transparency <= 1 or (args.transparency and args.style != "overlay"):
        parser.error("use --style overlay with --transparency 0..1")
    if not (0 <= args.focus <= 1 and 0 <= args.red <= 2):
        parser.error("focus must be 0..1 and red 0..2")
    args.output.mkdir(parents=True, exist_ok=True)
    for name, bar in [("status", True), ("full", False)]:
        im = compose(
            args.photo,
            bar,
            args.focus,
            args.sample,
            strength=args.red,
            style=args.style,
            date=args.date,
            transparency=args.transparency,
            accent=args.accent,
        )
        encoded = pack(im)
        assert len(encoded) == 30000
        im.save(args.output / (args.photo.stem + "-" + name + ".png"))
