import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from poker_engine.ledger import load_results, summarize

p = argparse.ArgumentParser(description="Summarize settled hands from a JSONL ledger")
p.add_argument("ledger", type=Path)
a = p.parse_args()
print(json.dumps(summarize(load_results(a.ledger)), indent=2))
