#!/bin/zsh
# Raw captures for the Dec 2026 framed Mac set, all from the real app.
#
#   capture.sh <path to Debug LidUpAnimation.app>
#
# Build the Debug app first (through devlock), e.g.
#   devlock run xcodebuild -project LidUpAnimation.xcodeproj -scheme LidUpAnimation \
#     -configuration Debug -destination platform=macOS -derivedDataPath <dd> build
#
# Desktop scenes use the DEBUG-only StoreStage harness (real MenuPanelView,
# StyleGalleryView, OnboardingView and Siri snippet views over a macOS system
# wallpaper), snapped from the window's own backing store. Fold frames come
# from the real Metal FoldRenderer (`--store-stage sweep`) run over the
# desktop capture, at the listed lid angles. Nothing is drawn by hand.
#
# Stage: 1512x951 points (the 14-inch default "looks like" size), snapped at
# 2.2963x = 3472x2184 px, which is the screen opening of Apple's
# MacBook Pro (PROLED XDR) 16-inch bezel. Preferences are restored on exit.
set -euo pipefail
APP=${1:?usage: capture.sh <LidUpAnimation.app>}
BIN="$APP/Contents/MacOS/LidUpAnimation"
HERE=${0:A:h}
RAW=$HERE/raw; WALL=$HERE/raw/wallpaper; mkdir -p "$RAW" "$WALL"

# macOS ships these wallpapers; convert the two we use to PNG once.
for w in "Mac Purple" "iMac Silver"; do
  out="$WALL/${w// /_}.png"
  # Cropped to the screen's 1.59:1 so the stage's aspect-fill wallpaper does
  # not widen the layout (a square image pushes the panels off the right edge).
  [[ -f $out ]] || { sips -s format png -Z 3600 "/System/Library/Desktop Pictures/$w.heic" --out "$out" >/dev/null
                     sips -c 2264 3600 "$out" >/dev/null; }
done

# No `timeout` on this Mac, and a GUI binary started as a background job exits
# at once, so the stage runs in the foreground and relies on its own exit
# timer: it quits after the last snap, or `seconds + 1.5` at the latest.

# The shipping app is sandboxed and can only write inside its container, which
# other processes cannot read. capture.sh therefore runs an ad-hoc re-signed
# copy of the same Debug binary with no entitlements (code unchanged).
STAGEAPP=${TMPDIR:-/tmp}/LidUpStage.app
if [[ ! -d $STAGEAPP || "$APP/Contents/MacOS/LidUpAnimation.debug.dylib" -nt "$STAGEAPP" ]]; then
  rm -rf "$STAGEAPP"; cp -R "$APP" "$STAGEAPP"; codesign --force --deep --sign - "$STAGEAPP" 2>/dev/null
fi
BIN="$STAGEAPP/Contents/MacOS/LidUpAnimation"
# A launched binary may not write into ~/Documents (privacy protection), so
# it works in a temp folder and the results are copied into raw/ at the end.
BOX=${LIDUP_STAGE_DIR:-/private/tmp/lidup-stage}; rm -rf "$BOX"; mkdir -p "$BOX/fold"; cp "$WALL"/*.png "$BOX/"

SIZE=1512x951; SCALE=2.2963
stage() { # name scene wallpaper snap-time [extra env...]
  local name=$1 scene=$2 wall=$3 t=$4; shift 4
  # Launched through /usr/bin/env the binary exits at once on this Mac, so the
  # variables are exported in a subshell instead.
  for try in 1 2 3; do
    ( export STAGE_SNAP="$BOX/tmp_$name:$t" STAGE_SNAP_SCALE=$SCALE STAGE_ANGLE=112.0
      for kv in "$@"; do export "$kv"; done
      "$BIN" --store-stage "$scene" "$BOX/$wall.png" $SIZE 20 \
        -debugForceScreenRecordingGranted YES >/dev/null 2>&1 ) || true
    [[ -f "$BOX/tmp_${name}_$t.png" ]] && break
    sleep 2
  done
  mv "$BOX/tmp_${name}_$t.png" "$BOX/$name.png"
  echo "captured $name"
}

# Note: the stage window sometimes comes up inactive (macOS refuses activation
# to a background launch); switches and default buttons then draw grey instead
# of accent blue. Check the captures and re-run a scene if that happens.
stage desk-menu      menu       Mac_Purple 2.5
stage gallery        gallery    Mac_Purple 2   STAGE_STYLE=auroraGlass
stage tuning         tuning     Mac_Purple 3.2
stage voice          voice      Mac_Purple 8
stage onboarding     onboarding Mac_Purple 2
stage desk-silver    menu       iMac_Silver 2.5
# Close-up crops: the same scenes snapped at 3.2x (4838x3043), so the bezel is
# scaled up to the capture instead of the capture being upscaled.
stage desk-menu-hi   menu       Mac_Purple 2.5 STAGE_SNAP_SCALE=3.2

# Fold frames: the real renderer over the desktop captures (sweep renders at 2x
# of the point size, so 1736x1092 points = 3472x2184 px).
fold() { # source style angles outdir
  "$BIN" --store-stage sweep "$BOX/fold/$4" "$BOX/$1.png" 1736x1092 "$2" "$3" >/dev/null
  echo "folded $1 $2 $3"
}
fold desk-menu   classic     "112,90,70,62,50,40,32" classic
fold desk-menu   auroraGlass "70,58,48"              auroraGlass
fold desk-silver coolDusk    "70,58,48"              coolDusk
rm -rf "$RAW/fold"; cp -R "$BOX/fold" "$RAW/fold"
for f in "$BOX"/*.png; do [[ ${f:t} == (Mac_Purple|iMac_Silver).png ]] || cp "$f" "$RAW/"; done
ls -1 "$RAW" "$RAW/fold"/*
