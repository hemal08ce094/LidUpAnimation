#!/usr/bin/env python3
"""Checks every render: 2880x1800, baseline JPEG, sRGB, no alpha, not blank,
10 per locale, all five locales. Also writes the en-US contact sheet.

    python3 validate.py        # exit 1 on any failure
"""
import io, sys
from pathlib import Path
from PIL import Image, ImageCms, ImageStat

HERE = Path(__file__).resolve().parent
LOCALES = ["en-US", "en-GB", "en-AU", "en-CA", "es-MX"]
SIZE, COUNT = (2880, 1800), 10
fails = []
for loc in LOCALES:
    files = sorted((HERE / "render" / "mac" / loc).glob("*.jpg"))
    if [f.name for f in files] != [f"{i:02d}.jpg" for i in range(1, COUNT + 1)]:
        fails.append(f"mac/{loc}: expected 01..10.jpg, found {[f.name for f in files]}")
    for f in files:
        im = Image.open(f)
        tag = f"mac/{loc}/{f.name}"
        if im.format != "JPEG": fails.append(f"{tag}: format {im.format}")
        if im.size != SIZE: fails.append(f"{tag}: size {im.size}")
        if im.mode != "RGB": fails.append(f"{tag}: mode {im.mode} (alpha or non-RGB)")
        icc = im.info.get("icc_profile")
        if not icc: fails.append(f"{tag}: no ICC profile")
        else:
            desc = ImageCms.getProfileDescription(ImageCms.ImageCmsProfile(io.BytesIO(icc))).strip()
            if "sRGB" not in desc: fails.append(f"{tag}: profile {desc}")
        st = ImageStat.Stat(im.convert("L"))
        if st.stddev[0] < 12: fails.append(f"{tag}: looks blank (stddev {st.stddev[0]:.1f})")
        if f.stat().st_size < 150_000: fails.append(f"{tag}: suspiciously small file")

# Contact sheet: en-US, all 10 in a row, ~2400 px wide.
files = sorted((HERE / "render" / "mac" / "en-US").glob("*.jpg"))
if files:
    tw, gap = 232, 8
    th = round(tw * SIZE[1] / SIZE[0])
    sheet = Image.new("RGB", (len(files) * tw + (len(files) + 1) * gap, th + 2 * gap), "#FFFFFF")
    for i, f in enumerate(files):
        sheet.paste(Image.open(f).resize((tw, th), Image.LANCZOS), (gap + i * (tw + gap), gap))
    sheet.save(HERE / "sheet-mac.jpg", quality=90)

if fails:
    print("\n".join(fails)); print(f"FAIL ({len(fails)})"); sys.exit(1)
print(f"PASS: {len(LOCALES)} locales x {COUNT} = {len(LOCALES) * COUNT} renders at {SIZE[0]}x{SIZE[1]}, JPEG, sRGB, no alpha")
