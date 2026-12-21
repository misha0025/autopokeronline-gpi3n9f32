"""Pixel 8 UI guard and temporary capture on the emulator's mobile interface."""
from contextlib import contextmanager
import io
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

from PIL import Image

from .pcap import Capture
from .reader import number, ocr_crop

BUTTONS = (0, 709, 360, 778)
PANEL = (187, 398, 360, 779)
UI_SETTLE_SECONDS = 1.0


def wait_for_ui(plan, valid, drain, delay=UI_SETTLE_SECONDS,
                clock=time.monotonic, sleep=time.sleep):
    """Allow Android to render the turn controls without ignoring new events."""
    until = clock() + delay
    while clock() < until:
        drain()
        if not valid(plan):
            return False
        sleep(min(.02, max(0, until - clock())))
    return valid(plan)


def buttons(image, state, action):
    """Recognize only the requested action; tolerate common OCR substitutions."""
    from difflib import SequenceMatcher

    if image.size != (360, 800):
        return False
    rows = ocr_crop(image, BUTTONS)
    labels = {row["text"].strip() for row in rows}
    # A slash label or Cancel/Min/Max means a modal/preset panel is still open.
    # "Call Any" is a persistent side option in this app, not a modal warning.
    if any("/" in s or s in {"Cancel", "Min", "Max"} for s in labels):
        return False

    def has(label, lo, hi, fuzzy=False):
        for row in rows:
            text = row["text"].strip()
            if row["confidence"] < .72 or not lo < row["x"] < hi:
                continue
            aliases = {"chei": "check", "chek": "check", "cal": "call"}
            normalized = aliases.get(text.casefold(), text.casefold())
            if normalized == label.casefold():
                return True
            if fuzzy and SequenceMatcher(None, normalized, label.casefold()).ratio() >= .78:
                return True
        return False

    # Fold is a separate left-hand button; it does not depend on the center
    # Call/Check label being present or on the always-visible Call Any option.
    if action == "fold":
        return has("Fold", 0, .34, fuzzy=True)

    left_anchor = has("Fold", 0, .34, fuzzy=True)
    # OCR may miss the narrow Fold label. A clearly recognized right-side
    # action (Raise/Bet) is an alternative anchor; Call Any is not accepted.
    right_anchor = has("Raise", .66, 1, fuzzy=True) or has("Bet", .66, 1, fuzzy=True)
    if action == "check":
        return has("Check", .34, .66, fuzzy=True) and (left_anchor or right_anchor)
    if action == "call":
        return has("Call", .34, .66, fuzzy=True) and (left_anchor or right_anchor)
    if action == "raise":
        middle = "Call" if state["call_cents"] else "Check"
        return (has(middle, .34, .66, fuzzy=True) and
                (has("Raise", .66, 1, fuzzy=True) or has("Bet", .66, 1, fuzzy=True)))
    return False


def minimum(image, target):
    """Verify the Min preset and the amount shown by the raise slider."""
    if image.size != (360, 800):
        return False

    def words(box, scale):
        return [r["text"].strip() for r in ocr_crop(image, box, scale)
                if r["confidence"] >= .78]

    # The Min preset is the second row from the bottom of the panel. Its
    # amount sits immediately below the label (not in the old 690..717 crop).
    options = words((187, 645, 275, 778), 5)
    min_amount = words((202, 680, 265, 710), 6)
    slider_amount = words((285, 420, 346, 465), 6)
    try:
        return ("Min" in options and "Cancel" in options
                and len(min_amount) == 1 and len(slider_amount) == 1
                and number(min_amount[0]) == target
                and number(slider_amount[0]) == target)
    except ValueError:
        return False


class Device:
    def __init__(self, serial):
        self.serial = serial
        adb = shutil.which("adb") or str(Path.home() / "Library/Android/sdk/platform-tools/adb")
        self.base = [adb, "-s", serial]

    def adb(self, *args):
        return subprocess.check_output(self.base + list(args), timeout=4)

    def screen(self):
        return Image.open(io.BytesIO(self.adb("exec-out", "screencap", "-p"))).convert("RGB")

    def foreground(self):
        windows = self.adb("shell", "dumpsys", "window")
        if not any(b"mCurrentFocus=" in line and b" com.rstgames.poker/" in line
                   for line in windows.splitlines()):
            raise RuntimeError("Poker app lost focus")

    def tap(self, x, y):
        self.adb("shell", "input", "tap", str(x), str(y))

    def launch(self):
        path = Path(__file__).resolve().parent.parent / "launcher.py"
        # Always recover the foreground app/table before opening the live capture.
        # This avoids waiting for an authorized game connection that cannot exist
        # yet because the game itself has not been started.
        subprocess.run([sys.executable, str(path), "--restart-app", "--prefer-opened",
                        "--serial", self.serial],
                       check=True, timeout=150)

    @contextmanager
    def capture(self, duration):
        wifi, data = [self.adb("shell", "settings", "get", "global", key).strip()
                      for key in ("wifi_on", "mobile_data")]
        if wifi not in (b"0", b"1") or data not in (b"0", b"1"):
            raise RuntimeError("Cannot determine network settings")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "mobile.pcap"
            path.touch(mode=0o600)
            if b"OK" not in self.adb("emu", "network", "capture", "start", str(path)):
                raise RuntimeError("Emulator capture unavailable")
            ping = None
            try:
                self.adb("shell", "svc data enable; svc wifi disable")
                time.sleep(.7)
                # Local ICMP fills the emulator's stdio buffer even between game packets.
                ping_args = (["-i", "0.2", "-s", "6000", "10.0.2.2"] if duration is None
                             else ["-w", str(duration + 140), "-i", "0.2", "-s", "6000", "10.0.2.2"])
                ping = subprocess.Popen(self.base + ["shell", "ping", *ping_args],
                                        stdout=subprocess.DEVNULL)
                with path.open("rb") as source:
                    yield source, ping
            finally:
                try:
                    if ping is not None:
                        ping.terminate()
                        ping.wait(timeout=3)
                finally:
                    try:
                        self.adb("emu", "network", "capture", "stop")
                    finally:
                        wifi_cmd = "enable" if wifi == b"1" else "disable"
                        data_cmd = "enable" if data == b"1" else "disable"
                        self.adb("shell", f"svc wifi {wifi_cmd}; svc data {data_cmd}")


def live(pilot, device, args):
    # Launch/join the table BEFORE waiting for the first authorized packet.
    # Previously this happened after authorization, creating a startup deadlock
    # on a freshly booted emulator with no poker process running.
    if args.launch:
        device.launch()
    stream = Capture()
    last_game_event = time.monotonic()
    with device.capture(None if args.forever else args.seconds) as (source, ping):
        def drain():
            if ping.poll() is not None:
                raise RuntimeError("Local capture heartbeat stopped")
            nonlocal last_game_event
            while chunk := source.read(65536):
                for at, name, obj in stream.feed(chunk):
                    last_game_event = time.monotonic()
                    if name == "mode" and obj.get(str(pilot.table.hero)) == 2:
                        pilot.log("turn_received", at=at, age_ms=round((time.time()-at)*1000))
                    pilot.event(at, name, obj)
            pilot.tick(time.time())

        start = time.monotonic()
        while pilot.table.account is None or not 0 <= time.time()-stream.latest < .4:
            drain()
            if time.monotonic()-start > 180:
                raise RuntimeError("No fresh authorized inbound connection after game launch")
            time.sleep(.02)
        # Reconnection initially draws vacant seats before restore arrives.
        settle = time.monotonic() + 2
        while time.monotonic() < settle:
            drain()
            time.sleep(.02)
        deadline = None if args.forever else time.monotonic() + args.seconds

        def valid(plan):
            drain()
            now = time.time()
            t = pilot.table
            try:
                current = t.state()
            except ValueError:
                return False
            return (pilot.plan is plan and pilot.pending is None and stream.flow is not None
                    and not stream.partial and (deadline is None or time.monotonic() < deadline)
                    and 0 <= now-stream.latest < .4 and 0 <= now-stream.last_data < 2
                    and t.turn_at is not None and now >= t.turn_at
                    and current == plan[1])

        def retry_pause(plan, attempt, reason, attempt_started):
            # Each retry cycle takes at least one full second, including cases
            # where the freshness guard aborts the UI wait early.
            until = attempt_started + 1.0
            while time.monotonic() < until:
                drain()
                if pilot.plan is not plan or pilot.pending is not None:
                    return False
                time.sleep(min(.02, max(0, until - time.monotonic())))
            pilot.log("ui_retry", turn=plan[0], attempt=attempt,
                      reason=reason, retry_delay_ms=1000)
            return True

        def guarded_tap(plan, panel):
            turn, state, action, cost = plan
            box = PANEL if panel else BUTTONS

            for attempt in range(20):
                attempt_started = time.monotonic()
                # Give Android a full second to render, draining packets throughout.
                # A failed readiness check retries observation, never a blind tap.
                ready = wait_for_ui(plan, valid, drain, delay=1.0)
                if pilot.plan is not plan or pilot.pending is not None or pilot.table.turn != turn:
                    return False
                if not ready:
                    if not retry_pause(plan, attempt + 1, "freshness_or_plan_guard", attempt_started):
                        return False
                    continue

                if not valid(plan):
                    if not retry_pause(plan, attempt + 1, "state_changed", attempt_started):
                        return False
                    continue
                image = device.screen()
                ok = minimum(image, state["bounds"][0]) if panel else buttons(image, state, action)
                if not ok:
                    observed = [{"text": row["text"], "confidence": round(row["confidence"], 2),
                                 "x": round(row["x"], 3), "y": round(row["y"], 3)}
                                for row in ocr_crop(image, box)]
                    pilot.log("ui_controls", turn=turn, attempt=attempt + 1,
                              expected=action, observed=observed)
                    if not retry_pause(plan, attempt + 1, "controls_not_visible", attempt_started):
                        return False
                    continue

                device.foreground()
                last = device.screen()
                if last.size != image.size or last.crop(box).tobytes() != image.crop(box).tobytes():
                    if not retry_pause(plan, attempt + 1, "controls_changed_during_check", attempt_started):
                        return False
                    continue
                if not valid(plan):
                    if not retry_pause(plan, attempt + 1, "turn_no_longer_fresh", attempt_started):
                        return False
                    continue

                if action == "raise" and not panel:
                    device.tap(300, 735)
                    pilot.log("open_panel", turn=turn)
                    return guarded_tap(plan, True)

                # Exactly one physical action tap is sent after the UI is verified.
                # The verified Min preset is an immediate raise action.
                # Its center is at x≈230, y≈718 in the 360x800 app frame.
                xy = {"fold": (60, 735), "call": (180, 735), "check": (180, 735),
                      "raise": (230, 718)}[action]
                sent = time.time()
                device.tap(*xy)
                pilot.register(sent, action, cost, xy=xy, adb_ms=round((time.time()-sent)*1000),
                               capture_age_ms=round((sent-stream.latest)*1000))
                return True
            return False

        while pilot.pending or (args.forever or
                                (time.monotonic() < deadline and pilot.sent < args.max_actions)):
            drain()
            if args.forever and time.monotonic() - last_game_event > 240:
                raise RuntimeError("Game event stream idle for 240s; restarting app/table via supervisor")
            if not args.forever and pilot.sent >= args.max_actions and not pilot.pending:
                break
            if args.execute and pilot.plan and not pilot.pending:
                plan = pilot.plan
                if not guarded_tap(plan, False):
                    pilot.log("skip", turn=plan[0], reason="panel_or_freshness")
                    if pilot.plan is plan:
                        pilot.plan = None
            time.sleep(.01)
