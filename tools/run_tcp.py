"""Replay a local emulator PCAP or follow a new, temporary Pixel 8 capture."""
import argparse
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from poker_engine.adb_pilot import Device, live
from poker_engine.pilot import Pilot, replay



def brief(kind, fields):
    """Human-readable one-line console output; the JSONL file stays complete."""
    turn = fields.get("turn", "-")
    hand = fields.get("hand", "-")
    if kind == "decision":
        state = fields.get("state") or {}
        cards = " ".join(state.get("hero", ())) or "??"
        board = " ".join(state.get("board", ()))
        pot = state.get("pot_cents")
        call = state.get("call_cents")
        action = str(fields.get("action", "?")).upper()
        call_text = f" | call {call/100:.2f}" if isinstance(call, (int, float)) else ""
        pot_text = f" | pot {pot/100:.2f}" if isinstance(pot, (int, float)) else ""
        return (f"DECISION H{hand} T{turn} | {cards}"
                f"{' | board ' + board if board else ''} | {action}{pot_text}{call_text}")
    if kind == "tap":
        return f"TAP       T{turn} | {str(fields.get('action', '?')).upper()} | {fields.get('xy', '')} | {fields.get('event_to_tap_ms', '?')}ms since turn"
    if kind == "confirmed":
        return f"CONFIRMED T{turn} | {str(fields.get('action', '?')).upper()} | server ack {fields.get('tap_to_event_ms', '?')}ms"
    if kind in ("skip", "timeout", "mismatch", "interrupted"):
        return f"{kind.upper():9} T{turn} | {fields.get('reason', fields.get('action', ''))}"
    if kind == "state":
        return f"STATE     | {fields.get('event', '')} | hand {fields.get('hand', '-')}"
    if kind == "summary":
        return (f"SUMMARY   | turns {fields.get('turns', 0)} | taps {fields.get('taps', 0)}"
                f" | confirmed {fields.get('confirmed', 0)}")
    if kind == "turn_received":
        return f"TURN      | server turn received | age {fields.get('age_ms', '?')}ms"
    if kind == "open_panel":
        return f"PANEL     T{turn} | opening raise controls"
    if kind == "ui_retry":
        return f"UI RETRY  T{turn} | {fields.get('attempt', '?')}/20 | {fields.get('reason', '')}"
    if kind == "ui_controls":
        seen = ", ".join(f"{r['text']}@{r['x']:.2f}" for r in fields.get("observed", []))
        return f"UI OCR    T{turn} | expected {fields.get('expected', '?')} | {seen or 'no labels recognized'}"
    return None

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
    parser.add_argument("--forever", action="store_true",
                        help="Run until interrupted (Ctrl-C); ignores --seconds and --max-actions")
    parser.add_argument("--max-actions", type=int, default=3)
    parser.add_argument("--call-budget", type=float, default=3)
    parser.add_argument("--raise-budget", type=float, default=0)
    parser.add_argument("--log", type=Path, required=True)
    args = parser.parse_args()
    if args.replay and (args.execute or args.launch) or args.live and args.attempts:
        parser.error("Replay cannot launch or tap. Live cannot use recorded attempts.")
    if ((not args.forever and args.seconds < 1) or args.max_actions < 1
            or min(args.call_budget, args.raise_budget) < 0):
        parser.error("Invalid limits")
    if args.forever and not args.live:
        parser.error("--forever is available only with --live")
    args.log.parent.mkdir(parents=True, exist_ok=True)
    mode = "replay" if args.replay else ("live" if args.execute else "observe")
    with args.log.open("x") as output:
        def log(kind, **fields):
            row = json.dumps(dict(source=mode, kind=kind, logged=time.time(), **fields))
            print(row, file=output, flush=True)
            line = brief(kind, fields)
            if line:
                print(line, flush=True)

        pilot = Pilot(log, round(args.call_budget*100), round(args.raise_budget*100), bool(args.replay))
        try:
            if args.replay:
                attempts = [json.loads(s) for s in args.attempts.read_text().splitlines()] if args.attempts else []
                replay(args.replay, pilot, attempts)
            else:
                live(pilot, Device(args.serial), args)
        except KeyboardInterrupt:
            print("\nStopped by user; restoring emulator network and closing log...", flush=True)
        finally:
            if pilot.pending:
                pilot.outcome("interrupted", time.time())
            log("summary", turns=pilot.attempted, taps=pilot.sent, confirmed=pilot.confirmed)


if __name__ == "__main__":
    main()
