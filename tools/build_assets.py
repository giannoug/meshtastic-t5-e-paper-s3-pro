#!/usr/bin/env python3
"""Build the site's images from real firmware renders. Run from the site root.

    python3 -I tools/build_assets.py --shots <dir of *.pbm> --model <device model dir>
    python3 -I tools/build_assets.py --og

<dir of *.pbm>: output of `T5_SHOT_DIR=<dir> platformio test -e native-t5-screens -f test_t5_screens`
(run in the Dockerfile.test image on a develop checkout). Writes screens/ and device/.
Screen content is never edited: frames are only converted and, for CARRY, rotated upright.
"""

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_site import GALLERY, ROOT  # noqa: E402

MODES = ("carry", "console")
HERO_WIDTHS = (1000, 1600)


def upright(pbm, mode):
    im = Image.open(pbm).convert("1")
    return im.rotate(-90, expand=True) if mode == "carry" else im


def build_screens(shots):
    out = ROOT / "screens"
    out.mkdir(exist_ok=True)
    missing = [f"{s}-canonical-{m}.pbm" for s in GALLERY for m in MODES
               if not (shots / f"{s}-canonical-{m}.pbm").exists()]
    if missing:
        sys.exit("missing renders: " + ", ".join(missing))
    for s in GALLERY:
        for m in MODES:
            upright(shots / f"{s}-canonical-{m}.pbm", m).save(out / f"{s}-{m}.png", optimize=True)


def build_hero(model):
    out = ROOT / "device"
    out.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for m in MODES:
            composite = Path(tmp) / f"hero-{m}.png"
            subprocess.run([sys.executable, "-I", str(model / "source/swap_screen.py"),
                            str(model / f"renders/t5-v2-three-quarter-{m}-empty.png"),
                            str(ROOT / f"screens/home-{m}.png"), str(composite),
                            "--quads", str(model / "renders/screen-quads.json")], check=True)
            im = Image.open(composite).convert("RGBA")
            for w in HERO_WIDTHS:
                small = im.resize((w, round(im.height * w / im.width)), Image.LANCZOS)
                small.save(out / f"hero-{m}-{w}.webp", quality=82, method=6)
                if w == 1000:
                    small.save(out / f"hero-{m}-{w}.png", optimize=True)


def wrap(draw, text, font, width):
    lines, line = [], ""
    for word in text.split():
        trial = (line + " " + word).strip()
        if draw.textlength(trial, font=font) <= width:
            line = trial
        else:
            lines.append(line)
            line = word
    return lines + [line]


def build_og():
    from PIL import ImageDraw, ImageFont
    paper, ink = (244, 241, 234), (17, 17, 17)
    fonts = ROOT / "fonts"
    card = Image.new("RGB", (1200, 630), paper)
    draw = ImageDraw.Draw(card)
    draw.rectangle((0, 0, 1199, 1), fill=ink)
    draw.rectangle((0, 628, 1199, 629), fill=ink)

    device = Image.open(ROOT / "device/hero-console-1600.webp").convert("RGBA")
    device.thumbnail((640, 550), Image.LANCZOS)
    card.paste(device, (1180 - device.width, 40 + (550 - device.height) // 2), device)

    title = ImageFont.truetype(str(fonts / "archivo-latin-800-normal.woff2"), 116)
    body = ImageFont.truetype(str(fonts / "archivo-latin-400-normal.woff2"), 32)
    label = ImageFont.truetype(str(fonts / "ibm-plex-mono-latin-600-normal.woff2"), 22)
    draw.text((64, 128), "melani", font=title, fill=ink)
    y = 290
    for line in wrap(draw, "A full touch interface for the LilyGo T5 S3 ePaper Pro V2, built on Meshtastic firmware.",
                     body, 470):
        draw.text((64, y), line, font=body, fill=ink)
        y += 44
    draw.text((64, y + 28), "UNOFFICIAL COMMUNITY FIRMWARE", font=label, fill=ink)
    card.save(ROOT / "og.png", optimize=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shots", type=Path)
    ap.add_argument("--model", type=Path, help="device model folder (renders/ and source/swap_screen.py), kept outside this repo")
    ap.add_argument("--og", action="store_true", help="write og.png from the console hero and the fonts")
    args = ap.parse_args()
    if args.shots:
        if not args.model:
            ap.error("--shots needs --model <device model dir>")
        build_screens(args.shots)
        build_hero(args.model)
    if args.og:
        build_og()


if __name__ == "__main__":
    main()
