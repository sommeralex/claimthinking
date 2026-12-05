"""Build the publication-ready English Claimthinking guide & comparison PDF.

Converts `docs/UPDATED_GUIDE_AND_COMPARISON.md` via Pandoc + styled print CSS +
headless Google Chrome into `docs/assets/claimthinking-updated-guide-en.pdf`.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE_MD = ROOT / "docs" / "UPDATED_GUIDE_AND_COMPARISON.md"
OUT_PDF = ROOT / "docs" / "assets" / "claimthinking-updated-guide-en.pdf"
CHROME_BIN = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")

PRINT_CSS = """
@page {
  size: A4 portrait;
  margin: 14mm 13mm 14mm 13mm;
}
* { box-sizing: border-box; }
body {
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
  color: #111827;
  font-size: 9.1pt;
  line-height: 1.42;
  margin: 0;
}
.hero {
  border-bottom: 2px solid #1d4ed8;
  padding-bottom: 10px;
  margin-bottom: 14px;
}
.hero-kicker {
  font-size: 8pt;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: #1d4ed8;
  font-weight: 700;
}
h1 {
  font-size: 18pt;
  line-height: 1.2;
  margin: 4px 0 6px 0;
  color: #0f172a;
}
h2 {
  font-size: 12.5pt;
  color: #1e3a8a;
  border-bottom: 1px solid #cbd5e1;
  padding-bottom: 3px;
  margin-top: 16px;
  margin-bottom: 8px;
  break-after: avoid;
}
h3 {
  font-size: 10.5pt;
  color: #0f172a;
  margin-top: 12px;
  margin-bottom: 5px;
  break-after: avoid;
}
p, li { margin: 4px 0; }
blockquote {
  margin: 8px 0;
  padding: 8px 12px;
  background: #f8fafc;
  border-left: 3px solid #2563eb;
  font-size: 8.8pt;
  color: #334155;
}
a { color: #1d4ed8; text-decoration: none; }
code {
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  font-size: 8.3pt;
  background: #f1f5f9;
  padding: 1px 4px;
  border-radius: 3px;
}
pre {
  background: #0f172a;
  color: #e2e8f0;
  padding: 8px 10px;
  border-radius: 6px;
  font-size: 8.2pt;
  overflow-wrap: break-word;
  white-space: pre-wrap;
  break-inside: avoid;
}
pre code { background: transparent; color: inherit; padding: 0; }
table {
  width: 100%;
  border-collapse: collapse;
  margin: 8px 0 12px 0;
  font-size: 8.4pt;
}
th, td {
  border: 1px solid #cbd5e1;
  padding: 5px 6px;
  text-align: left;
  vertical-align: top;
}
th {
  background: #eff6ff;
  color: #1e293b;
  font-weight: 700;
}
tr { break-inside: avoid; }
hr {
  border: none;
  border-top: 1px solid #e2e8f0;
  margin: 12px 0;
}
.pill {
  display: inline-block;
  padding: 1px 6px;
  border-radius: 999px;
  font-size: 7.5pt;
  font-weight: 700;
  text-transform: uppercase;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
}
.pill-good { background: #dcfce7; color: #166534; border: 1px solid #86efac; }
.pill-warn { background: #fef3c7; color: #92400e; border: 1px solid #fcd34d; }
.pill-bad  { background: #fee2e2; color: #991b1b; border: 1px solid #fca5a5; }
"""


def render_html_from_markdown(md_path: Path) -> str:
    """Convert Markdown source into standalone print-styled HTML."""
    pandoc = shutil.which("pandoc")
    if not pandoc:
        raise RuntimeError("pandoc is required to build the English PDF guide.")
    res = subprocess.run(
        [pandoc, str(md_path), "-f", "gfm", "-t", "html5"],
        capture_output=True,
        text=True,
        check=True,
    )
    body = res.stdout
    body = body.replace("<code>implemented</code>", '<span class="pill pill-good">implemented</span>')
    body = body.replace("<code>partial</code>", '<span class="pill pill-warn">partial</span>')
    body = body.replace("<code>missing</code>", '<span class="pill pill-bad">missing</span>')
    logo_path = ROOT / "docs" / "assets" / "claimthinking-logo.svg"
    logo_svg = logo_path.read_text(encoding="utf-8").replace('width="48" height="48"', 'width="32" height="32"') if logo_path.exists() else ""
    return (
        "<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'/>"
        "<title>Claimthinking — Updated Research System Guide &amp; Alignment</title>"
        f"<style>{PRINT_CSS}</style></head><body>"
        f"<div class='hero' style='display:flex;align-items:center;gap:10px;'>{logo_svg}<div class='hero-kicker'>Claimthinking · Updated Architecture &amp; Alignment Brief</div></div>"
        f"{body}</body></html>"
    )


def build_pdf(md_path: Path = SOURCE_MD, out_pdf: Path = OUT_PDF) -> Path:
    """Render Markdown guide and alignment report into a distributable PDF."""
    if not CHROME_BIN.exists():
        raise RuntimeError(f"Google Chrome binary not found at {CHROME_BIN}")
    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    html = render_html_from_markdown(md_path)
    with tempfile.TemporaryDirectory() as tmp:
        html_path = Path(tmp) / "guide.html"
        html_path.write_text(html, encoding="utf-8")
        subprocess.run(
            [
                str(CHROME_BIN),
                "--headless",
                "--disable-gpu",
                "--no-pdf-header-footer",
                f"--print-to-pdf={out_pdf}",
                html_path.as_uri(),
            ],
            capture_output=True,
            text=True,
            check=True,
            timeout=30,
        )
    if not out_pdf.exists() or out_pdf.stat().st_size < 1024:
        raise RuntimeError(f"Failed to generate valid PDF at {out_pdf}")
    return out_pdf


def main() -> int:
    pdf_path = build_pdf()
    print(f"Built updated English PDF: {pdf_path} ({pdf_path.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
