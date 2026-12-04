"""Rebuild the opening map from the same generator as the live API."""
import json
from pathlib import Path
from dnd_world import generate
from generate_cities import add_cities

if __name__ == "__main__":
    world = add_cities(generate(128, 80, 74219, 30, -0.08))
    (Path(__file__).parent / "web/preset.js").write_text(
        "window.initialWorld=" + json.dumps(world, separators=(",", ":"), ensure_ascii=False) + ";",
        encoding="utf-8")
