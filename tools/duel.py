"""Duplicate-deal heads-up benchmark against the v2 baseline."""
import argparse
import json
from pathlib import Path
import statistics
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from poker_engine.simulate import play_hand

p = argparse.ArgumentParser()
p.add_argument("--pairs", type=int, default=100)
p.add_argument("--seed", type=int, default=100000)
p.add_argument("--version", type=int, choices=range(1, 6), default=5)
p.add_argument("--trials", type=int, default=40)
p.add_argument("--output", type=Path, required=True)
a = p.parse_args()
if a.pairs < 2 or a.trials < 1:
    p.error("At least two pairs and one trial required")
if a.output.exists():
    p.error("Output already exists")
a.output.parent.mkdir(parents=True, exist_ok=True)
values = []
with a.output.open("x") as f:
    for seed in range(a.seed, a.seed + a.pairs):
        nets = [play_hand(seed, seat, "baseline", a.trials, 2, a.version) / 2 for seat in (0, 1)]
        pair_mean = sum(nets) / 2
        values.append(pair_mean)
        f.write(json.dumps({"seed": seed, "net_bb_by_seat": nets, "mean_bb": pair_mean}) + "\n")
        f.flush()
mean = statistics.mean(values)
se = statistics.stdev(values) / len(values) ** .5
print(json.dumps({"pairs": len(values), "hands": len(values) * 2,
                  "bb_per_100": 100 * mean,
                  "approximate_95pct_interval": [100 * (mean - 1.96 * se),
                                                  100 * (mean + 1.96 * se)]}, indent=2))
