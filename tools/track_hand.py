"""Record independently verified hand boundaries in a resumable ledger."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from poker_engine.tracker import HandTracker

p = argparse.ArgumentParser()
p.add_argument("--directory", type=Path, required=True)
sub = p.add_subparsers(dest="command", required=True)
b = sub.add_parser("begin")
b.add_argument("hand_id")
b.add_argument("start_cents", type=int)
b.add_argument("big_blind_cents", type=int)
a = sub.add_parser("adjust")
a.add_argument("cents", type=int)
f = sub.add_parser("finish")
f.add_argument("end_cents", type=int)
sub.add_parser("status")
sub.add_parser("abort")
args = p.parse_args()
tracker = HandTracker(args.directory)
try:
    if args.command == "begin":
        tracker.begin(args.hand_id, args.start_cents, args.big_blind_cents)
    elif args.command == "adjust":
        tracker.adjust(args.cents)
    elif args.command == "finish":
        print(json.dumps(asdict(tracker.finish(args.end_cents)), indent=2))
    elif args.command == "abort":
        tracker.abort()
    else:
        hand = tracker.current()
        print(json.dumps(asdict(hand) if hand else None, indent=2))
except ValueError as exc:
    p.error(str(exc))
