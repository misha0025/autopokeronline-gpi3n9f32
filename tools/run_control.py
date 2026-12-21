"""Run guarded call/fold decisions on the Pixel 8 interface."""
import argparse
from collections import Counter
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PIL import Image
from poker_engine.confirmation import confirmed
from poker_engine.control import action_for_state, verified_state
from poker_engine.frame_sampler import FrameSampler
from poker_engine.reader import HERO_BET_BOX, read_blinds, read_frame
from poker_engine.seats import STRIPS, active_opponents

p = argparse.ArgumentParser()
p.add_argument("--opponents", type=int, choices=range(1, 5),
               help="Override automatic opponent count")
p.add_argument("--serial")
p.add_argument("--execute", action="store_true", help="Actually tap the game")
p.add_argument("--launch", action="store_true", help="Run the table launcher first")
p.add_argument("--expected-blinds", metavar="SMALL/BIG",
               help="Check table blinds in chips (default with --launch: 0.50/1)")
p.add_argument("--max-actions", type=int, default=10)
p.add_argument("--call-budget", type=float, default=10, help="Maximum total calls in chips")
p.add_argument("--raise-profile", type=Path, help="Verified raise dialog profile")
p.add_argument("--raise-budget", type=float, default=0, help="Maximum total added raise cost in chips")
p.add_argument("--min-stack", type=float, default=0,
               help="Stop if the visible hero stack falls below this many chips")
p.add_argument("--track-dir", type=Path, help="Record only verified idle-bracketed hands")
p.add_argument("--hero-name", help="Exact in-game name for idle boundary verification")
p.add_argument("--big-blind-cents", type=int, help="Big blind in hundredths of a chip")
p.add_argument("--seconds", type=int, default=60)
p.add_argument("--log", type=Path, default=Path("runs/control.jsonl"))
p.add_argument("--trace-frames", type=Path, help="Save timestamped screenshots for timing analysis")
a = p.parse_args()
if a.max_actions < 1 or a.call_budget < 0 or a.raise_budget < 0 or a.min_stack < 0 or a.seconds < 1:
    p.error("Invalid limits")
if a.raise_profile and (not a.execute or a.raise_budget <= 0):
    p.error("--raise-profile requires --execute and a positive --raise-budget")
if a.track_dir and (not a.hero_name or not a.big_blind_cents or a.big_blind_cents < 1):
    p.error("--track-dir requires --hero-name and --big-blind-cents")
expected_blinds = None
if a.expected_blinds or a.launch:
    from poker_engine.reader import number
    try:
        small, big = (number(chips) for chips in (a.expected_blinds or "0.50/1").split("/"))
        if not 0 < small <= big:
            raise ValueError("Invalid blinds")
    except ValueError:
        p.error("--expected-blinds requires positive SMALL/BIG amounts")
    expected_blinds = small, big
    if a.launch and expected_blinds != (50, 100):
        p.error("--launch opens a 0.50/1 table")
    if a.track_dir and big != a.big_blind_cents:
        p.error("--big-blind-cents must match the expected big blind")
if a.execute:
    from poker_engine.vision import TEMPLATES
    missing = set("23456789TJQKA") - {f.name[0] for f in TEMPLATES.glob("*.png")}
    if missing:
        p.error("Missing verified card ranks: " + "".join(sorted(missing)))
if a.launch:
    launcher = Path(__file__).resolve().parent.parent / "launcher.py"
    subprocess.run([sys.executable, str(launcher), "--prefer-opened"]
                   + (["--serial", a.serial] if a.serial else []),
                   check=True)
adb = shutil.which("adb") or str(Path.home() / "Library/Android/sdk/platform-tools/adb")
base = [adb] + (["-s", a.serial] if a.serial else [])
profile = None
if a.raise_profile:
    from poker_engine.raise_panel import ExecutionProfile
    profile = ExecutionProfile.load(a.raise_profile)
monitor = None
if a.track_dir:
    from poker_engine.boundaries import BoundaryMonitor
    from poker_engine.tracker import HandTracker
    monitor = BoundaryMonitor(HandTracker(a.track_dir), a.big_blind_cents)
if a.trace_frames:
    a.trace_frames.mkdir(parents=True, exist_ok=True)

def observe_boundary(image, captured):
    if monitor:
        from poker_engine.reader import boundary_observation
        monitor.observe(boundary_observation(image, a.hero_name), now=captured)

def frame():
    png = subprocess.check_output(base + ["exec-out", "screencap", "-p"], timeout=2)
    if a.trace_frames:
        (a.trace_frames / f"frame-{time.time_ns()}.png").write_bytes(png)
    return Image.open(io.BytesIO(png)).convert("RGB")

def verify_blinds(image):
    if expected_blinds is not None and read_blinds(image) != expected_blinds:
        raise OSError("Table blinds changed")

def foreground():
    activity = subprocess.check_output(
        base + ["shell", "dumpsys", "activity", "activities"], timeout=10
    ).decode(errors="replace")
    if not any("com.rstgames.poker" in line for line in activity.splitlines()
               if "topResumedActivity" in line or "mResumedActivity" in line):
        raise OSError("Poker app is not in the foreground")

def send(x, y):
    foreground()
    subprocess.run(base + ["shell", "input", "tap", str(x), str(y)], check=True, timeout=10)
    time.sleep(.8)

def action_matches(last, latest, state, opponents):
    if latest.size != last.size:
        return False
    regions = ((125, 0, 220, 30), (135, 258, 225, 294),
               (0, 298, 360, 394), HERO_BET_BOX, (138, 654, 223, 710), (0, 709, 360, 778))
    if a.opponents is None:
        regions += tuple(STRIPS)
    if all(last.crop(box).tobytes() == latest.crop(box).tobytes() for box in regions):
        return True
    verify_blinds(latest)
    return read_frame(latest) == state and (
        a.opponents is not None or active_opponents(latest) == opponents
    )

a.log.parent.mkdir(parents=True, exist_ok=True)
deadline = time.monotonic() + a.seconds
budget = round(a.call_budget * 100)
raise_budget = round(a.raise_budget * 100)
count = 0
rejections = Counter()
waiting_for_change = False
sequence = 0
pending = None
outcomes = Counter()
outcome_path = a.log.with_suffix(a.log.suffix + ".outcomes.jsonl")


def record_outcome(attempt, status):
    row, _, _, _ = attempt
    outcome = {"tap_sent_at": row["tap_sent_at"], "action": row["action"],
               "status": status, "observed_at": time.time()}
    with outcome_path.open("a") as log:
        log.write(json.dumps(outcome) + "\n")
    outcomes[status] += 1


def observe_outcome(attempt, captured, image):
    if attempt is None:
        return None
    row, cost, before, sent = attempt
    if captured < sent:
        return attempt
    if captured - sent > 2.5:
        record_outcome(attempt, "unconfirmed")
    elif confirmed(row["action"], cost, before, image):
        record_outcome(attempt, "confirmed")
    else:
        return attempt
    return None


with FrameSampler(frame) as sampler, a.log.open("a") as log:
    while time.monotonic() < deadline and count < a.max_actions:
        try:
            pair = sampler.pair(sequence, deadline)
            if pair is None:
                break
            previous_sequence = sequence
            (first_sequence, started, first), (sequence, captured, second) = pair
            verify_blinds(second)
            pending = observe_outcome(pending, captured, second)
            if first_sequence > previous_sequence:
                observe_boundary(first, started)
            observe_boundary(second, captured)
            state, opponents = verified_state(first, second, a.opponents)
            stack = None
            if a.min_stack:
                from poker_engine.reader import read_hero_stack
                stack = read_hero_stack(second)
                if stack < round(a.min_stack * 100):
                    rejections["Minimum stack reached"] += 1
                    break
            key = (state, opponents)
            if waiting_for_change and key == last_key:
                continue
            action = None
            cost = 0
            tap_sent_at = None
            if profile and state["raise_visible"] and raise_budget > 0:
                from poker_engine.panel_flow import plan_with_panel
                foreground()
                latest = frame()
                verify_blinds(latest)
                if read_frame(latest) != state:
                    continue
                cap = raise_budget if stack is None else min(raise_budget, stack - round(a.min_stack * 100))
                if cap > 0:
                    try:
                        action, cost = plan_with_panel(state, opponents, profile, cap, frame, send)
                    except ValueError as exc:
                        raise OSError(f"Raise panel needs inspection: {exc}") from exc
                    if action != "raise":
                        time.sleep(.8)
                        if read_frame(frame()) != state:
                            raise OSError("Action screen changed after closing raise panel")
            if action is None:
                tap, cost = action_for_state(state, opponents, budget)
                action = "fold" if tap[0] == 60 else "check" if cost == 0 else "call"
            else:
                tap = (60, 735) if action == "fold" else (180, 735)
                if action == "call":
                    cost = state["call_cents"]
                    if cost > budget:
                        raise ValueError("Call budget exhausted")
            if stack is not None and stack - cost < round(a.min_stack * 100):
                rejections["Minimum stack reached"] += 1
                break
            if a.execute:
                if action != "raise":
                    foreground()
                    latest = frame()
                    captured = time.monotonic()
                    if not action_matches(second, latest, state, opponents):
                        continue
                    if time.monotonic() - captured > 1 or time.monotonic() >= deadline:
                        rejections["Action verification too late"] += 1
                        continue
                    tap_sent_at = time.time()
                    sent = time.monotonic()
                    subprocess.run(base + ["shell", "input", "tap", *map(str, tap)],
                                   check=True, timeout=10)
            row = {"time": time.time(), "state": state, "opponents": opponents, "action": action,
                   "elapsed_ms": round((time.monotonic() - started) * 1000),
                   "tap_sent_at": tap_sent_at,
                   "stack_cents": stack, "mode": "execute" if a.execute else "dry_run"}
            log.write(json.dumps(row) + "\n")
            log.flush()
            if tap_sent_at is not None:
                if pending is not None:
                    record_outcome(pending, "unconfirmed")
                pending = row, cost, latest, sent
            if action == "raise":
                raise_budget -= cost
            else:
                budget -= cost
            count += 1
            last_key, waiting_for_change = key, True
        except ValueError as exc:
            rejections[str(exc)] += 1
        except (OSError, subprocess.SubprocessError) as exc:
            rejections[str(exc)] += 1
            print(f"Stopped: {exc}", file=sys.stderr)
            break
    if pending is not None:
        finish = pending[3] + 2.5
        try:
            while pending is not None and time.monotonic() < finish:
                pair = sampler.pair(sequence, finish)
                if pair is None:
                    break
                _, (sequence, captured, image) = pair
                verify_blinds(image)
                pending = observe_outcome(pending, captured, image)
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            rejections[str(exc)] += 1
        if pending is not None:
            record_outcome(pending, "unconfirmed")
summary = {"decisions": count, "rejections": dict(rejections), "execute": a.execute,
           "action_outcomes": dict(outcomes),
           "frames": sampler.count, "max_frame_gap_ms": round(sampler.max_gap * 1000),
           "frame_gaps_over_one_second": sampler.gaps_over_second}
summary_path = a.log.with_suffix(a.log.suffix + ".summary.json")
summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")
print(f"Processed {count} decisions; log {a.log}; summary {summary_path}")
