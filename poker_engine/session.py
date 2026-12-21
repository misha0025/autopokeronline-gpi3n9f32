"""Resumable deterministic local poker sessions."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
from .ledger import load_results, summarize
from .simulate import play_hand
from .tracker import HandTracker


def run_session(directory, hands, seed, players, version, opponent, trials):
    if hands < 1 or trials < 1 or not 2 <= players <= 5 or version not in (1, 2, 3, 4, 5):
        raise ValueError("Invalid session settings")
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    config = dict(hands=hands, seed=seed, players=players, version=version,
                  opponent=opponent, trials=trials, format=1)
    manifest = directory / "session.json"
    if manifest.exists():
        if json.loads(manifest.read_text()) != config:
            raise ValueError("Session settings differ from saved settings")
    else:
        if any(directory.iterdir()):
            raise ValueError("Session directory must be empty or contain a manifest")
        manifest.write_text(json.dumps(config, indent=2) + "\n")
    tracker = HandTracker(directory)
    results = load_results(tracker.ledger_path)
    expected = [str(seed + i) for i in range(len(results))]
    if len(results) > hands or [h.hand_id for h in results] != expected:
        raise ValueError("Ledger is not a contiguous session prefix")
    current = tracker.current()
    if current:
        if current.hand_id == str(seed + len(results) - 1) and results:
            tracker.finish(results[-1].end_cents)
        elif current.hand_id == str(seed + len(results)) and len(results) < hands:
            # Local hands are deterministic and can be replayed from the beginning.
            tracker.abort()
        else:
            raise ValueError("Open hand does not match session position")
    for i in range(len(results), hands):
        hand_id = str(seed + i)
        tracker.begin(hand_id, 20000, 200)
        net_chips = play_hand(seed + i, i % players, opponent, trials, players, version)
        tracker.finish((200 + net_chips) * 100)
    report = summarize(load_results(tracker.ledger_path))
    (directory / "summary.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path)
    p.add_argument("--hands", type=int, default=100)
    p.add_argument("--seed", type=int, default=1234)
    p.add_argument("--players", type=int, choices=range(2, 6), default=2)
    p.add_argument("--version", type=int, choices=range(1, 6), default=2)
    p.add_argument("--opponent", choices=["calling", "aggressive", "random", "tight", "loose", "baseline"], default="calling")
    p.add_argument("--trials", type=int, default=40)
    a = p.parse_args()
    print(json.dumps(run_session(a.directory, a.hands, a.seed, a.players, a.version,
                                 a.opponent, a.trials), indent=2))


if __name__ == "__main__":
    main()
