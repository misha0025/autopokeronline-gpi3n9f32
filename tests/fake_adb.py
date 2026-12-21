"""Synthetic ADB endpoint for controller integration tests. Never connects to Android."""
import json
import os
from pathlib import Path
import sys
from PIL import Image, ImageDraw, ImageFont

root = Path(os.environ["POKER_REPLAY_DIR"])
state_file = root / "state.json"
state = json.loads(state_file.read_text())
args = sys.argv[1:]
if args == ["shell", "dumpsys", "activity", "activities"]:
    print("topResumedActivity=com.rstgames.poker")
elif args == ["exec-out", "screencap", "-p"]:
    if state["screen"] == "action":
        image = Image.open(root / "action.png")
    elif state["screen"] == "panel":
        image = Image.open(root / "panel.png").copy()
        draw = ImageDraw.Draw(image)
        font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 22)
        draw.text((120, 302), f'{state["amount"] / 100:.2f}', font=font, fill="black")
    else:
        image = Image.new("RGB", (360, 800), "white")
    image.save(sys.stdout.buffer, format="PNG")
elif args[:3] == ["shell", "input", "tap"]:
    x, y = map(int, args[3:5])
    state["taps"].append([x, y])
    if state["screen"] == "action" and (x, y) == (300, 735):
        state.update(screen="panel", amount=200)
    elif state["screen"] == "panel" and y == 400 and 30 <= x <= 280:
        state["amount"] = 200 + x - 30
    elif state["screen"] == "panel" and (x, y) == (240, 480):
        state.update(screen="done", confirmed=state["amount"])
    elif state["screen"] == "panel" and (x, y) == (100, 480):
        state["screen"] = "action"
    else:
        raise SystemExit("Unexpected synthetic tap")
    state_file.write_text(json.dumps(state))
else:
    raise SystemExit("Unsupported synthetic ADB command")
