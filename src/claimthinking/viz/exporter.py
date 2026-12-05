"""Export self-contained standalone single-file HTML snapshot of the Visualization Studio."""

from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any, Dict


_UI_DIR = Path(__file__).parent / "ui"


def render_standalone_html(workspace_payload: Dict[str, Any]) -> str:
    """Inline CSS, JS, logo favicon, and snapshot JSON into a single portable zero-server HTML file."""
    html = (_UI_DIR / "index.html").read_text(encoding="utf-8")
    css = (_UI_DIR / "styles.css").read_text(encoding="utf-8")
    js = (_UI_DIR / "app.js").read_text(encoding="utf-8")
    logo_svg = (_UI_DIR / "logo.svg").read_bytes()
    logo_data_uri = "data:image/svg+xml;base64," + base64.b64encode(logo_svg).decode("ascii")

    # Escape </script> inside JSON payload safely
    safe_json = json.dumps(workspace_payload, ensure_ascii=False).replace("</", "<\\/")

    html = html.replace('<link rel="icon" type="image/svg+xml" href="/logo.svg" />', f'<link rel="icon" type="image/svg+xml" href="{logo_data_uri}" />')
    html = html.replace('<link rel="stylesheet" href="/styles.css" />', f"<style>\n{css}\n</style>")
    html = html.replace(
        '<script id="claimthinking-snapshot" type="application/json"></script>',
        f'<script id="claimthinking-snapshot" type="application/json">{safe_json}</script>',
    )
    html = html.replace('<script src="/app.js"></script>', f"<script>\n{js}\n</script>")
    return html
