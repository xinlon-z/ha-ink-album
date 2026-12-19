"""Convert a photo to a Home Assistant automation for the original Waveshare B."""

import argparse
from pathlib import Path

import yaml
from PIL import Image, ImageOps

PALETTE = ((0, 0, 0), (255, 255, 255), (255, 0, 0))


def convert(source):
    src = ImageOps.fit(ImageOps.exif_transpose(source).convert("RGBA"), (400, 300))
    dst = Image.new("RGB", src.size, "white")
    dst.paste(src, mask=src.getchannel("A"))
    frame = bytearray(b"\xff" * 15000 + bytes(15000))
    row = [[0.0] * 3 for _ in range(400)]
    for y in range(300):
        below = [[0.0] * 3 for _ in range(400)]
        for x in range(400):
            rgb = [a + b for a, b in zip(dst.getpixel((x, y)), row[x])]
            ink = min(PALETTE, key=lambda p: sum((a - b) ** 2 for a, b in zip(rgb, p)))
            dst.putpixel((x, y), ink)
            i, mask = 50 * y + x // 8, 128 >> (x % 8)
            if ink == PALETTE[0]:
                frame[i] &= ~mask
            elif ink == PALETTE[2]:
                frame[15000 + i] |= mask
            # EPaperPicture redistributes the missing neighbors at both edges.
            for c in range(3):
                e = (rgb[c] - ink[c]) / 16
                if x < 399:
                    row[x + 1][c] += 7 * e
                    below[x + 1][c] += (2 if x == 0 else 1) * e
                if x:
                    below[x - 1][c] += (7 if x == 399 else 3) * e
                below[x][c] += (7 if x == 0 else 9 if x == 399 else 5) * e
        row = below
    return dst, frame


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("photo")
    args = parser.parse_args()
    with Image.open(args.photo) as source:
        preview, frame = convert(source)
    preview.save("photo-preview.png")
    config = yaml.safe_load(
        (Path(__file__).resolve().parents[1] / "examples/automation.yaml").read_text()
    )
    config["alias"] = "E-Paper 4.2 Photo"
    config["actions"] = [
        dict(
            action="esphome.e_paper_42_bitmap",
            data=dict(block=i, pixels=frame[i * 1000 : i * 1000 + 1000].hex()),
        )
        for i in range(30)
    ]
    Path("photo.yaml").write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False))
