"""Load the public, versioned Home replay shipped with the example project."""

import json
from pathlib import Path

REPLAY_PATH = Path("spaces/analyst-subscription/replay/home_replay.json")


def load_demo_replay(example_vault: Path):
    path = example_vault / REPLAY_PATH
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    if data["version"] != 1:
        raise ValueError(f"Unsupported demo replay version: {data['version']}")
    return data
