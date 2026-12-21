#!/usr/bin/env python3
"""Open Poker Online and prepare the saved public Holdem table on Android."""
import argparse
import io
from pathlib import Path
import shutil
import subprocess
import sys
import time

from PIL import Image, ImageChops, ImageStat

ROOT = Path(__file__).resolve().parent
PACKAGE = "com.rstgames.poker"
ACTIVITY = PACKAGE + "/.StartActivity"
SIZE = (360, 800)
BOXES = {
    "create_title": (92, 8, 268, 42),
    "holdem": (25, 184, 335, 225),
    "nolimit": (236, 439, 334, 476),
    "small": (25, 536, 97, 575),
    "fast": (263, 536, 335, 575),
    "private": (19, 606, 62, 650),
    "buyin": (242, 55, 345, 103),
    "stack_dialog": (71, 347, 289, 465),
    "stack_value": (161, 374, 198, 394),
    "table_deck": (145, 29, 215, 81),
    "create_tab": (271, 758, 359, 775),
}
REFS = {key: Image.open(ROOT / "assets" / (key + ".png")).convert("RGB")
        for key in BOXES}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", help="ADB device serial, if more than one device is connected")
    parser.add_argument("--restart-app", action="store_true", help="Stop and relaunch the app first")
    parser.add_argument("--start-emulator", action="store_true", help="Start Pixel_8 if no device is connected")
    parser.add_argument("--prepare-only", action="store_true", help="Restore settings without pressing Create")
    parser.add_argument("--prefer-opened", action="store_true",
                        help="Look for an occupied 0.50/1 table before using Create")
    parser.add_argument("--debug-dir", type=Path, help="Save the last screen here for troubleshooting")
    args = parser.parse_args()
    adb = shutil.which("adb") or str(Path.home() / "Library/Android/sdk/platform-tools/adb")
    if args.start_emulator and not args.serial:
        devices = subprocess.run([adb, "devices"], check=True, capture_output=True, text=True).stdout
        if not any("\tdevice" in line for line in devices.splitlines()):
            emulator = Path.home() / "Library/Android/sdk/emulator/emulator"
            subprocess.Popen([str(emulator), "-avd", "Pixel_8"], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
    base = [adb] + (["-s", args.serial] if args.serial else [])
    dimensions = SIZE

    def run(*cmd):
        return subprocess.run(base + list(cmd), check=True, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, timeout=30).stdout

    def screen():
        nonlocal dimensions
        image = Image.open(io.BytesIO(run("exec-out", "screencap", "-p"))).convert("RGB")
        dimensions = image.size
        if abs(dimensions[0] / dimensions[1] - SIZE[0] / SIZE[1]) > 0.015:
            raise RuntimeError(f"Unsupported screen size {dimensions}; expected 360:800 portrait")
        if args.debug_dir:
            args.debug_dir.mkdir(parents=True, exist_ok=True)
            image.save(args.debug_dir / "last-screen.png")
        return image.resize(SIZE, Image.Resampling.LANCZOS) if dimensions != SIZE else image

    def tap(x, y):
        run("shell", "input", "tap", str(round(x * dimensions[0] / SIZE[0])),
            str(round(y * dimensions[1] / SIZE[1])))
        time.sleep(0.9)

    def matches(image, key, tolerance=7):
        delta = ImageChops.difference(image.crop(BOXES[key]), REFS[key])
        return sum(ImageStat.Stat(delta).mean) / 3 <= tolerance

    def stack_dialog_visible(image):
        # The slider thumb and number are dynamic; match only the stable
        # title and bottom-button bands of the dialog template.
        ref = REFS["stack_dialog"]
        x0, y0, _, _ = BOXES["stack_dialog"]
        for band in ((0, 0, 218, 24), (0, 84, 218, 118)):
            current = image.crop((x0 + band[0], y0 + band[1],
                                  x0 + band[2], y0 + band[3]))
            expected = ref.crop(band)
            delta = ImageChops.difference(current, expected)
            if sum(ImageStat.Stat(delta).mean) / 3 > 12:
                return False
        return True

    def verify_table_blinds(image):
        from poker_engine.reader import read_blinds
        try:
            blinds = read_blinds(image)
        except ValueError as exc:
            raise RuntimeError("Could not verify the table blinds") from exc
        if blinds != (50, 100):
            raise RuntimeError("Expected a 0.50/1 table")

    subprocess.run(base + ["wait-for-device"], check=True, timeout=180,
                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    boot_deadline = time.monotonic() + 180
    while run("shell", "getprop", "sys.boot_completed").strip() != b"1":
        if time.monotonic() >= boot_deadline:
            raise RuntimeError("Android did not finish booting.")
        time.sleep(2)
    if args.restart_app:
        run("shell", "am", "force-stop", PACKAGE)
    foreground = run("shell", "dumpsys", "activity", "activities").decode(errors="replace")
    if args.restart_app or not any(PACKAGE in line for line in foreground.splitlines()
                                   if "topResumedActivity" in line or "mResumedActivity" in line):
        run("shell", "am", "start", "-n", ACTIVITY)

    created = False
    accepted = False
    tried_create = False
    tried_opened = False
    searching = False
    tried_rows = 0
    seat_pending = False
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        image = screen()
        if stack_dialog_visible(image):
            if not created:
                raise RuntimeError("Stack dialog already open. Inspect it before continuing.")
            if accepted:
                time.sleep(1)
                continue
            # The buy-in dialog uses a horizontal slider. Move it to the far
            # right, then OCR-verify the displayed amount before confirming.
            # Coordinates are in the launcher's normalized 360x800 space.
            # The slider track is below the value label; y=392 hits above it
            # on this dialog, leaving the default 60-chip value unchanged.
            tap(280, 426)
            image = screen()
            from poker_engine.reader import ocr_crop
            values = [row["text"].strip() for row in ocr_crop(image, (78, 395, 285, 455), 5)
                      if row["confidence"] >= .85]
            if not any(value == "200" or value.endswith("200") for value in values):
                raise RuntimeError(f"Could not verify maximum 200-chip stack after moving slider (OCR: {values}).")
            verify_table_blinds(image)
            # OK button is below the slider, not on the slider track.
            tap(235, 486)
            accepted = True
            continue
        if matches(image, "table_deck", 5):
            from poker_engine.lobby import spectator, empty_seat
            verify_table_blinds(image)
            if spectator(image):
                if args.prepare_only:
                    print("Table is open in spectator mode.")
                    return
                if seat_pending:
                    time.sleep(1)
                    continue
                seat = empty_seat(image)
                if seat:
                    latest = screen()
                    if not spectator(latest) or empty_seat(latest) != seat:
                        continue
                    tap(*seat)
                    created = True
                    seat_pending = True
                    accepted = False
                    continue
                # Full table. Return to the lobby and look for an available seat.
                run("shell", "input", "keyevent", "4")
                searching = True
                created = accepted = False
                time.sleep(1)
                continue
            if created and not accepted:
                time.sleep(1)
                continue
            print("Table is open. No gameplay automation started.")
            return
        if args.prefer_opened and not args.prepare_only and not tried_opened and not created:
            from poker_engine.lobby import opened
            if opened(image):
                searching = tried_opened = True
            elif matches(image, "create_tab", 10) or matches(image, "create_title", 4):
                tap(135, 740)
                continue
        if matches(image, "create_title", 4):
            if created:
                time.sleep(1)
                continue
            # Restore each selected option and verify it before continuing.
            for key, point in [("holdem", (180, 204)), ("nolimit", (285, 458)),
                               ("small", (60, 555)), ("fast", (300, 555))]:
                if not matches(image, key):
                    tap(*point)
                    image = screen()
                    if not matches(image, key):
                        raise RuntimeError(f"Could not restore {key}.")
            if not matches(image, "private"):
                tap(40, 628)
                image = screen()
                if not matches(image, "private"):
                    raise RuntimeError("Could not restore public table setting.")
            if not matches(image, "buyin"):
                tap(26, 130)
                image = screen()
                if not matches(image, "buyin"):
                    raise RuntimeError("Could not restore buy-in 20–200 / blinds 0.50–1.")
            if args.prepare_only:
                print("Saved settings restored. Create was not pressed.")
                return
            tap(269, 629)
            created = True
            tried_create = True
            time.sleep(2)
            continue
        if searching:
            from poker_engine.lobby import opened, candidate_rows
            if opened(image):
                rows = candidate_rows(image) if tried_rows < 3 else []
                if rows:
                    tap(*rows[0])
                    tried_rows += 1
                    searching = False
                    continue
                if tried_create:
                    raise RuntimeError("No available low-stakes seat found. Try again later.")
                searching = False
                tap(315, 740)
                continue
        if matches(image, "create_tab", 10) and not created:
            tap(315, 740)
            continue
        time.sleep(1)
    raise RuntimeError("Timed out without a verified table. Inspect the app screen before retrying.")


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
        print(f"Stopped: {exc}", file=sys.stderr)
        sys.exit(1)
