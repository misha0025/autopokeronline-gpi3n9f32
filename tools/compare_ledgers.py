"""Compare results on identical hand IDs; matching seeds are required."""
import argparse
import json
from pathlib import Path
import statistics
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from poker_engine.ledger import load_results

p = argparse.ArgumentParser()
p.add_argument("baseline", type=Path)
p.add_argument("candidate", type=Path)
a = p.parse_args()
def index(path):
    hands = load_results(path)
    result = {h.hand_id: h for h in hands}
    if len(result) != len(hands):
        raise ValueError("Duplicate hand IDs")
    return result
base, candidate = index(a.baseline), index(a.candidate)
if base.keys() != candidate.keys() or len(base) < 2:
    p.error("Matching sets of at least two hand IDs required")
if any(base[k].big_blind_cents != candidate[k].big_blind_cents for k in base):
    p.error("Big blinds must match")
diffs = [candidate[k].net_bb - base[k].net_bb for k in base]
mean = statistics.mean(diffs)
se = statistics.stdev(diffs) / len(diffs) ** .5
print(json.dumps({"paired_hands": len(diffs), "difference_bb_per_100": 100 * mean,
                  "approximate_95pct_interval": [100 * (mean - 1.96 * se),
                                                  100 * (mean + 1.96 * se)]}, indent=2))
