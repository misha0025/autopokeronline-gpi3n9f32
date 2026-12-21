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
    "stack_dialog": (60, 295, 300, 455),
    # Tight crop around the centered 60 label; excludes the balance (945),
    # title text and slider track that contaminated the previous OCR region.
    "stack_value": (150, 352, 174, 375),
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
        # Dialog layout can shift with emulator density/insets. Detect its
        # semantic labels instead of pixel-matching a stale fixed template.
        from difflib import SequenceMatcher
        from poker_engine.reader import ocr_crop
        rows = ocr_crop(image, BOXES["stack_dialog"], 4)
        texts = [row["text"].strip().casefold() for row in rows
                 if row["confidence"] >= .65]
        title = any("select" in text and "stack" in text for text in texts)
        cancel = any(text == "cancel" for text in texts)
        ok = any(text == "ok" for text in texts)
        if title and cancel and ok:
            return True
        # Some OCR builds split the title into several fragments.
        joined = " ".join(texts)
        title_parts = ("select", "size", "stack")
        return (all(part in joined for part in title_parts)
                and cancel and ok)

    def removed_game_dialog_visible(image):
        # Fail closed: OCR fragments from lobby rows must never trigger a tap.
        # The real Android alert is a centered white rectangular modal over a
        # dimmed game screen, with the full message and a separate OK button.
        from difflib import SequenceMatcher
        from poker_engine.reader import ocr_crop

        modal = image.crop((35, 335, 330, 465)).resize((59, 26))
        pixels = list(modal.get_flattened_data())
        white_ratio = sum(1 for r, g, b in pixels
                          if min(r, g, b) >= 185 and max(r, g, b) >= 205) / len(pixels)
        if white_ratio < .62:
            return False

        # Require the message itself in the message band, not scattered
        # matches from player names/table rows elsewhere on the screen.
        message_rows = ocr_crop(image, (48, 350, 305, 415), 5)
        message = " ".join(row["text"].strip().casefold()
                           for row in message_rows if row["confidence"] >= .65)
        expected = "the game was removed or finished"
        compact = " ".join(message.split())
        if SequenceMatcher(None, compact, expected).ratio() < .82:
            return False

        # The OK label must independently appear in the bottom-right button
        # region of the same modal.
        button_rows = ocr_crop(image, (275, 375, 315, 420), 6)
        return any(row["text"].strip().casefold() in {"ok", "0k"}
                   and row["confidence"] >= .72 for row in button_rows)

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
        if removed_game_dialog_visible(image):
            # Confirm on a second independent screenshot before touching UI.
            time.sleep(.35)
            confirm_image = screen()
            if not removed_game_dialog_visible(confirm_image):
                continue
            print("Lobby alert: verified expired game/table modal; dismissing OK.")
            tap(294, 388)
            searching = False
            tried_opened = False
            continue
        if stack_dialog_visible(image):
            # A buy-in dialog may already be open when the launcher attaches
            # to an existing table/session. It is safe to accept the game's
            # offered default after verifying the displayed value.
            if accepted:
                time.sleep(1)
                continue
            # Keep the game's offered default buy-in (currently 60 chips).
            # Never move the slider: verify the displayed amount before accepting.
            from poker_engine.reader import ocr_crop
            values = []
            verified_default = False
            # Read only the number printed above the slider. The balance and
            # title are deliberately outside this crop, so "945" cannot be
            # mistaken for the offered buy-in.
            for sample in range(8):
                if sample:
                    time.sleep(.25)
                    image = screen()
                values = []
                for scale in (6, 8, 10, 12):
                    rows = ocr_crop(image, BOXES["stack_value"], scale)
                    for row in rows:
                        token = row["text"].strip().replace("O", "0").replace("o", "0")
                        values.append((token, round(row["confidence"], 2)))
                        if token == "60" and row["confidence"] >= .35:
                            verified_default = True
                            break
                    if verified_default:
                        break
                if verified_default:
                    break
            if not verified_default:
                raise RuntimeError(
                    f"Could not read 60 in the isolated slider-value area after 8 samples; "
                    f"no UI tap was sent (OCR: {values})."
                )
            # Blinds were already verified from the lobby row or saved table
            # configuration. The buy-in modal covers the table header, so do
            # not attempt to OCR blinds through this dialog.
            print("Buy-in dialog verified: accepting offered 60 chips.", flush=True)
            # Do not silently assume the tap worked. Re-screenshot and only
            # retry while the same verified 60-chip dialog is still present.
            dialog_closed = False
            for tap_attempt in range(1, 4):
                tap(235, 431)
                post_tap = screen()
                if not stack_dialog_visible(post_tap):
                    dialog_closed = True
                    print(f"Buy-in dialog closed after OK tap {tap_attempt}/3.", flush=True)
                    image = post_tap
                    break
                retry_values = []
                for scale in (4, 6, 8):
                    retry_values.extend(
                        row["text"].strip()
                        for row in ocr_crop(post_tap, BOXES["stack_value"], scale)
                        if row["confidence"] >= .45
                    )
                if not any(value.replace("O", "0").replace("o", "0") == "60"
                           for value in retry_values):
                    raise RuntimeError(
                        f"Buy-in dialog remains but offered amount is no longer verified: "
                        f"{retry_values}; refusing another tap."
                    )
                print(f"Buy-in dialog still visible; verified OK retry {tap_attempt}/3.", flush=True)
            if not dialog_closed:
                raise RuntimeError("Buy-in OK did not dismiss the verified dialog after 3 taps.")
            created = True
            accepted = True
            seat_pending = False
            print("Buy-in accepted; waiting for table/lobby transition.", flush=True)
            continue
        if accepted and args.prefer_opened:
            from poker_engine.lobby import opened
            if opened(image):
                print("Buy-in closed to lobby; resuming table search.", flush=True)
                created = accepted = False
                seat_pending = False
                searching = True
                tried_opened = True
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
