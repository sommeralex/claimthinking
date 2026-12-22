#!/usr/bin/env python3
"""Copy the example project for a test and print where the copy is (CT-B53).

    python3 scripts/demo_vault_copy.py [target-folder]

The only way agents and tests should copy it. Never `cp -R examples/exoplanet_vault`: that takes
along documents, chats and indices somebody left in the folder, which may be private.
"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from claimthinking.example_project import copy_example_project  # noqa: E402


def main() -> int:
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp(prefix="ct-demo-")) / "vault"
    if target.exists() and any(target.iterdir()):
        print(f"{target} is not empty. Choose a new folder.", file=sys.stderr)
        return 2
    print(copy_example_project(target))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
