#!/usr/bin/env python3
"""Lid Up, Mac App Store set (Dec 2026): real captures inside Apple's MacBook bezels.

    python3 compose.py [locale ...]        # default: all five locales

Look: the laptop stands on a tabletop horizon, seen straight on, the way
Apple shoots a MacBook. Colours come from the app icon (plum, rose, sunset);
headlines are set in New York, the lid angle of each fold frame is printed as
a thin SF numeral, because that number is what drives the effect.

Devices are Apple's bezel PNGs exactly as supplied: uniform scale, a translate,
and cropping by the canvas edge. No rotation is used for an upright laptop,
no perspective, nothing drawn onto a device.
"""
import json, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from scipy import ndimage

HERE = Path(__file__).resolve().parent
RAW, BEZ, OUT = HERE / "raw", HERE / "bezels", HERE / "render" / "mac"
W, H = 2880, 1800

PRO_BLACK = "MacBook Pro with PROLED XDR Display 16-inch Space Black.png"
PRO_SILVER = "MacBook Pro with PROLED XDR Display 16-inch Silver.png"
AIR_SKY = "MacBook Air M5 15-inch Sky Blue.png"
AIR_MIDNIGHT = "MacBook Air M5 15-inch Midnight.png"
AIR_STARLIGHT = "MacBook Air M5 15-inch Starlight.png"

# Palettes: background, tabletop (or None), headline, subline, numeral.
PLUM = dict(bg="#2B2150", table="#231A43", head="#FFFFFF", sub="#D9CFEA", num="#F0A27A")
PAPER = dict(bg="#F2ECEF", table="#E6DDE3", head="#2B2150", sub="#5A4E6E", num="#B4436F")
INK = dict(bg="#131017", table="#0D0B10", head="#FFFFFF", sub="#C9C2D3", num="#DA7679")
TEAL = dict(bg="#12292C", table="#0D2023", head="#FFFFFF", sub="#C4DEDA", num="#7FD8C0")
INDIGO = dict(bg="#17183D", table="#111232", head="#FFFFFF", sub="#CFD2F0", num="#9DB1F2")

ANGLE_LABEL = {"es-MX": "ángulo de la tapa"}  # default "lid angle"

# One entry per shot. Devices, either standing on the tabletop
#   base=(x of the body's left edge, y of the line its feet stand on, body width)
# or a close crop with the laptop running off the canvas edges
#   focus=(fx, fy as fractions of the screen, canvas x, canvas y), scale 1:1
# with the capture. text: (x, y, max width). num: (lid angle, x, y).
SHOTS = [
    dict(pal=PLUM, horizon=1640, text=(170, 140, 2000), num=(70, 2440, 140),
         dev=[dict(file=PRO_BLACK, screen="fold/classic/a070.png", base=(450, 1640, 1981))]),
    dict(pal=INK, horizon=1620, text=(170, 600, 880), num=(40, 170, 1200),
         dev=[dict(file=PRO_SILVER, screen="fold/classic/a040.png", base=(1080, 1620, 1980))]),
    dict(pal=PAPER, text=(170, 140, 2000), num=(112, 2440, 140),
         dev=[dict(file=PRO_BLACK, screen="desk-menu-hi.png", focus=(0.828, 0.20, 1800, 1198))]),
    dict(pal=PLUM, text=(2010, 600, 740),
         dev=[dict(file=AIR_STARLIGHT, screen="gallery.png", focus=(0.79, 0.33, 1100, 860))]),
    dict(pal=TEAL, horizon=1610, text=(1940, 600, 800), num=(58, 1940, 1180),
         dev=[dict(file=AIR_SKY, screen="fold/auroraGlass/a058.png", base=(60, 1610, 1760))]),
    dict(pal=INDIGO, text=(170, 140, 2000), num=(58, 2440, 140),
         dev=[dict(file=PRO_BLACK, screen="fold/coolDusk/a058.png", base=(190, 2000, 2500))]),
    dict(pal=PAPER, text=(2010, 600, 740),
         dev=[dict(file=PRO_BLACK, screen="voice.png", focus=(0.78, 0.35, 1100, 900))]),
    dict(pal=PAPER, horizon=1600, text=(170, 140, 2000),
         dev=[dict(file=PRO_BLACK, screen="desk-menu.png", base=(860, 1600, 1880)),
              dict(file=AIR_STARLIGHT, screen="desk-menu.png", base=(160, 1660, 1590))]),
    dict(pal=PLUM, text=(1880, 600, 860),
         dev=[dict(file=PRO_SILVER, screen="tuning.png", focus=(0.83, 0.40, 1100, 960))]),
    dict(pal=INK, text=(170, 140, 2000),
         dev=[dict(file=AIR_MIDNIGHT, screen="onboarding.png", focus=(0.77, 0.33, 1860, 1191))]),
]


def font(path, size, weight, opsz=None):
    f = ImageFont.truetype(path, size)
    axes = {a["name"]: a for a in f.get_variation_axes()}
    vals = []
    for a in f.get_variation_axes():
        n = a["name"]
        if n == b"Weight": vals.append(weight)
        elif n == b"Optical Size": vals.append(min(max(opsz or size, a["minimum"]), a["maximum"]))
        elif n == b"Width": vals.append(100)
        elif n == b"GRAD": vals.append(a["minimum"] if path.endswith("NewYork.ttf") else 400)
        else: vals.append(a["default"] if "default" in a else a["minimum"])
    f.set_variation_by_axes(vals)
    return f


NY, SF = "/System/Library/Fonts/NewYork.ttf", "/System/Library/Fonts/SFNS.ttf"
_dev_cache = {}


def device(file, screen):
    """Bezel with the capture in its screen opening, at the capture's resolution.

    When the capture has more pixels than the bezel's opening (the 3.2x
    close-ups), the bezel is scaled up uniformly to meet it, so the screen
    content is never resampled upwards."""
    key = (file, screen)
    if key in _dev_cache: return _dev_cache[key]
    bez = Image.open(BEZ / file).convert("RGBA")
    shot = Image.open(RAW / screen).convert("RGB")

    def opening(b):
        a = np.array(b)[:, :, 3]
        lab, _ = ndimage.label(a < 8)
        inside = lab == lab[a.shape[0] // 2, a.shape[1] // 2]
        ys, xs = np.where(inside)
        return inside, (xs.min(), ys.min(), xs.max() + 1, ys.max() + 1)

    inside, (x0, y0, x1, y1) = opening(bez)
    k = shot.width / (x1 - x0)
    if k > 1.001:
        bez = bez.resize((round(bez.width * k), round(bez.height * k)), Image.LANCZOS)
        inside, (x0, y0, x1, y1) = opening(bez)
    # The opening mask grown by 3 px runs under the bezel's anti-aliased edge,
    # so no background shows through between glass and frame.
    grown = ndimage.binary_dilation(inside, iterations=3)
    if shot.size != (x1 - x0, y1 - y0):
        shot = shot.resize((x1 - x0, y1 - y0), Image.LANCZOS)
    layer = Image.new("RGBA", bez.size, (0, 0, 0, 0))
    layer.paste(shot, (x0, y0))
    layer.putalpha(Image.fromarray((grown * 255).astype(np.uint8)))
    layer.alpha_composite(bez)
    body = Image.fromarray(np.array(layer)[:, :, 3]).getbbox()
    _dev_cache[key] = (layer, body, (x0, y0, x1, y1))
    return _dev_cache[key]


def place(canvas, spec):
    img, (bx0, by0, bx1, by1), (x0, y0, x1, y1) = device(spec["file"], spec["screen"])
    if "base" in spec:
        x, y, width = spec["base"]
        s = width / (bx1 - bx0)
        img = img.resize((round(img.width * s), round(img.height * s)), Image.LANCZOS)
        bx0, by1 = round(bx0 * s), round(by1 * s)
        shadow(canvas, x, width, y)
        canvas.paste(img, (x - bx0, y - by1), img)
    else:
        fx, fy, cx, cy = spec["focus"]
        px, py = x0 + fx * (x1 - x0), y0 + fy * (y1 - y0)
        canvas.paste(img, (round(cx - px), round(cy - py)), img)


def shadow(canvas, x, w, y):
    """Soft contact shadow under the base, as from overhead studio light."""
    sh = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(sh)
    d.ellipse((x + w * 0.02, y - 14, x + w * 0.98, y + 26), fill=150)
    sh = sh.filter(ImageFilter.GaussianBlur(22))
    d2 = ImageDraw.Draw(sh2 := Image.new("L", (W, H), 0))
    d2.ellipse((x + w * 0.06, y - 5, x + w * 0.94, y + 7), fill=170)
    sh = Image.fromarray(np.maximum(np.array(sh), np.array(sh2.filter(ImageFilter.GaussianBlur(5)))))
    canvas.paste((0, 0, 0), (0, 0), Image.fromarray((np.array(sh) * 0.55).astype(np.uint8)))


def greedy(draw, text, f, maxw):
    words, lines, cur = text.split(), [], ""
    for w_ in words:
        t = (cur + " " + w_).strip()
        if draw.textlength(t, font=f) <= maxw or not cur: cur = t
        else: lines.append(cur); cur = w_
    lines.append(cur)
    return lines


def wrap(draw, text, f, maxw):
    """Greedy wrap, then narrowed while the line count holds, so lines come
    out even and no single word is left alone on the last line."""
    lines = greedy(draw, text, f, maxw)
    if len(lines) == 1: return lines
    best, w_ = lines, maxw
    while w_ > maxw * 0.5:
        w_ -= 20
        trial = greedy(draw, text, f, w_)
        if len(trial) != len(lines): break
        best = trial
    return best


def caption(canvas, pal, head, sub, x, y, maxw):
    d = ImageDraw.Draw(canvas)
    size = 118
    while True:
        fh = font(NY, size, 640, opsz=size)
        lines = wrap(d, head, fh, maxw)
        if len(lines) <= (1 if maxw > 1400 else 3) or size <= 84: break
        size -= 4
    lh = round(size * 1.08)
    for i, ln in enumerate(lines):
        d.text((x, y + i * lh), ln, font=fh, fill=pal["head"])
    y += len(lines) * lh + 34
    fs = font(SF, 46, 420, opsz=28)
    for i, ln in enumerate(wrap(d, sub, fs, maxw)):
        d.text((x, y + i * 62), ln, font=fs, fill=pal["sub"])


def numeral(canvas, pal, angle, x, y, locale):
    d = ImageDraw.Draw(canvas)
    fn = font(SF, 150, 180, opsz=96)
    d.text((x, y), f"{angle}°", font=fn, fill=pal["num"])
    fl = font(SF, 34, 560, opsz=20)
    d.text((x + 6, y + 186), ANGLE_LABEL.get(locale, "lid angle"), font=fl, fill=pal["sub"])


def render(locale, captions):
    out = OUT / locale
    out.mkdir(parents=True, exist_ok=True)
    for i, shot in enumerate(SHOTS):
        pal = shot["pal"]
        canvas = Image.new("RGB", (W, H), pal["bg"])
        if shot.get("horizon"):
            canvas.paste(pal["table"], (0, shot["horizon"], W, H))
        for spec in shot["dev"]:
            place(canvas, spec)
        head, sub = captions[i]
        caption(canvas, pal, head, sub, *shot["text"])
        if shot.get("num"):
            numeral(canvas, pal, *shot["num"], locale)
        canvas.save(out / f"{i + 1:02d}.jpg", "JPEG", quality=90, subsampling=0,
                    icc_profile=SRGB)
        print(locale, i + 1)


def srgb_profile():
    from PIL import ImageCms
    return ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()


SRGB = srgb_profile()

if __name__ == "__main__":
    caps = json.loads((HERE / "captions.json").read_text())
    for loc in sys.argv[1:] or list(caps):
        render(loc, caps[loc])
