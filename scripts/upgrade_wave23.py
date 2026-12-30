"""Upgrade an existing SG-2.2 calibration without refitting its components."""
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[1]
FILE = ROOT / "backend/detection/artifacts/calibration.json"


def upgrade(text):
    params = json.loads(text)
    if params.get("version") == "SG-2.3" and params.get("edit_contrast") == [3.4, 5.7]:
        return text
    if params.get("version") != "SG-2.2" or "edit_contrast" in params:
        raise ValueError("Expected a 2.2 reference calibration")
    # Rounded reference boundaries for unusually large differences between
    # lexical heads. See docs/AUDIT.md for development and evaluation limits.
    output = text.replace('"version": "SG-2.2",', '"version": "SG-2.3",\n  "edit_contrast": [3.4, 5.7],', 1)
    if json.loads(output) != {**params, "version": "SG-2.3", "edit_contrast": [3.4, 5.7]}:
        raise ValueError("Unexpected calibration file layout")
    return output


if __name__ == "__main__":
    text = FILE.read_text(encoding="utf8")
    result = upgrade(text)
    if result != text:
        out = FILE.with_suffix(".tmp")
        out.write_text(result, encoding="utf8", newline="\n")
        out.replace(FILE)
    print("SG-2.3 calibration ready. Run scripts/export_web_model.py --verify.")
