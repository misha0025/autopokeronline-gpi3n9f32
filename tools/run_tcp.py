"""Replay a local emulator PCAP or follow a new, temporary Pixel 8 capture."""
import argparse
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from poker_engine.adb_pilot import Device, live
from poker_engine.pilot import Pilot, replay


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--replay", type=Path)
    source.add_argument("--live", action="store_true")
    parser.add_argument("--attempts", type=Path, help="Historical timestamped UI attempts for replay only")
    parser.add_argument("--serial", default="emulator-5554")
    parser.add_argument("--launch", action="store_true")
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--seconds", type=int, default=60)
    parser.add_argument("--max-actions", type=int, default=3)
    parser.add_argument("--call-budget", type=float, default=3)
    parser.add_argument("--raise-budget", type=float, default=0)
    parser.add_argument("--log", type=Path, required=True)
    args = parser.parse_args()
    if args.replay and (args.execute or args.launch) or args.live and args.attempts:
        parser.error("Replay cannot launch or tap. Live cannot use recorded attempts.")
    if args.seconds < 1 or args.max_actions < 1 or min(args.call_budget, args.raise_budget) < 0:
        parser.error("Invalid limits")
    args.log.parent.mkdir(parents=True, exist_ok=True)
    mode = "replay" if args.replay else ("live" if args.execute else "observe")
    with args.log.open("x") as output:
        def log(kind, **fields):
            row = json.dumps(dict(source=mode, kind=kind, logged=time.time(), **fields))
            print(row, file=output, flush=True)
            print(row, flush=True)

        pilot = Pilot(log, round(args.call_budget*100), round(args.raise_budget*100), bool(args.replay))
        try:
            if args.replay:
                attempts = [json.loads(s) for s in args.attempts.read_text().splitlines()] if args.attempts else []
                replay(args.replay, pilot, attempts)
            else:
                live(pilot, Device(args.serial), args)
        finally:
            if pilot.pending:
                pilot.outcome("interrupted", time.time())
            log("summary", turns=pilot.attempted, taps=pilot.sent, confirmed=pilot.confirmed)


if __name__ == "__main__":
    main()
