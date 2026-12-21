"""End-to-end controller replay against a synthetic ADB endpoint, without a device."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from poker_engine.vision import HERO, read_cards
from poker_engine.reader import read_frame
from poker_engine.raise_panel import ExecutionProfile, panel_bounds

with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp)
    action = Image.open(ROOT / "tests/fixtures/call-frame.png").convert("RGB")
    for box, sample in zip(HERO, ["A_c_new.png", "A_s_board5.png"]):
        crop = Image.open(ROOT / "card_templates" / sample).convert("RGB")
        action.paste(crop.resize((box[2] - box[0], box[3] - box[1])), box[:2])
    assert read_cards(action)[0] == ["Ac", "As"]
    assert read_frame(action)["call_cents"] == 100
    action.save(d / "action.png")
    panel = Image.new("RGB", (360, 800), "white")
    draw = ImageDraw.Draw(panel)
    font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 22)
    draw.text((100, 255), "Raise amount", font=font, fill="black")
    for xy, text in [((120, 340), "2.00"), ((120, 365), "4.50"), ((120, 430), "0.00")]:
        draw.text(xy, text, font=font, fill="black")
    panel.save(d / "panel.png")
    profile = {
        "panel": {"slider_start": [30, 400], "slider_end": [280, 400],
                  "amount_box": [110, 298, 200, 333], "confirm": [240, 480],
                  "cancel": [100, 480], "marker_box": [90, 250, 280, 292],
                  "marker_text": "Raise amount"},
        "open_point": [300, 735], "minimum_box": [110, 336, 200, 362],
        "maximum_box": [110, 363, 200, 392], "hero_bet_box": [110, 425, 200, 458]
    }
    (d / "profile.json").write_text(json.dumps(profile))
    (d / "state.json").write_text(json.dumps({"screen": "action", "amount": 200, "taps": []}))
    # The only adb on PATH in this subprocess is the synthetic endpoint.
    adb = d / "adb"
    adb.write_text(f"#!{sys.executable}\n" + (ROOT / "tests/fake_adb.py").read_text())
    adb.chmod(0o755)
    env = dict(os.environ, PATH=str(d), POKER_REPLAY_DIR=str(d))
    subprocess.run([sys.executable, str(ROOT / "tools/run_control.py"), "--execute",
                    "--expected-blinds", "0.50/1",
                    "--opponents", "1", "--raise-profile", str(d / "profile.json"),
                    "--raise-budget", "10", "--max-actions", "1", "--seconds", "45",
                    "--log", str(d / "actions.jsonl")], env=env, check=True, timeout=60)
    state = json.loads((d / "state.json").read_text())
    rows = [json.loads(line) for line in (d / "actions.jsonl").read_text().splitlines()]
    assert state["screen"] == "done", state
    assert state["confirmed"] == 217, state
    assert len(rows) == 1 and rows[0]["action"] == "raise", rows
    print(json.dumps({"synthetic": True, "confirmed_cents": state["confirmed"],
                      "tap_count": len(state["taps"]), "logged_actions": len(rows)}, indent=2))
