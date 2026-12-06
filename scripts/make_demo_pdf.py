"""Write the synthetic demo PDF and its archived text for the demo vault (CT-B35 item 4).

The demo vault needs one real PDF so the PDF reader, the page pager and placing hypotheses in
"Split: PDF + Passages" can be tried. It must be free of copyright and clearly fictional, so the
text is written here and the PDF is assembled with the standard library only: 14 A4 pages, the
built-in Helvetica font, a real text layer (the text can be selected, searched and quoted) and no
dates or random IDs, so running the script again gives the same bytes.

Outputs:
  examples/exoplanet_vault/papers/_pdfs/s42_campaign2026.pdf
  examples/exoplanet_vault/papers/s42_campaign2026.md   (page text + SHA-256 of the PDF)
"""

from __future__ import annotations

import hashlib
import textwrap
from pathlib import Path

KEY = "s42_campaign2026"
TITLE = "S-42 Follow-up Campaign 2026 (Fictional Demo Report)"
VAULT = Path(__file__).resolve().parents[1] / "examples" / "exoplanet_vault" / "papers"
PDF_OUT = VAULT / "_pdfs" / f"{KEY}.pdf"
MD_OUT = VAULT / f"{KEY}.md"
NOTICE = "Fictional demo document written for Claimthinking. Not a real observation."

# One list per page; each string is one paragraph. Plain ASCII only (the PDF uses WinAnsi).
PAGES = [
    [
        TITLE,
        "Claimthinking demo team. " + NOTICE,
        "This report collects the made-up results of a follow-up campaign on the transit signal S-42. "
        "It exists so that the demo can show a long PDF with a real text layer: a reader with many pages, "
        "quotes that can be checked word for word, and hypotheses placed on paragraphs.",
        "Summary. Over 41 nights we observed S-42 in four filters, took 12 radial velocity spectra and "
        "timed 9 transits. The depth agrees across filters, no rotational modulation was seen, and the "
        "timing shows no drift. The numbers are invented for the demo.",
    ],
    [
        "1. Why this campaign",
        "Three explanations compete for the periodic dips of S-42: a planet crossing the star, a "
        "background eclipsing binary blended into the aperture, and dark starspots rotating with the star.",
        "Each explanation predicts something different. A planet gives the same depth in every filter. "
        "A blend usually gives a colour-dependent depth and a shift of the light centre. Spots change "
        "with time and with colour.",
    ],
    [
        "2. Instruments",
        "Photometry came from a fictional 1.2 m telescope with filters g, r, i and z. Spectra came from a "
        "fictional echelle spectrograph with a resolution of 55000.",
        "All times are given in hours from the predicted mid-transit. Exposure times were 60 s in g and r "
        "and 45 s in i and z.",
    ],
    [
        "3. Observing log",
        "Of 41 planned nights, 33 were usable. Eight nights were lost to clouds or to the Moon closer "
        "than 20 degrees.",
        "Nine nights covered a full transit. The remaining nights served as out-of-transit baseline for "
        "the search for rotational modulation.",
    ],
    [
        "4. Transit depth in four filters",
        "The transit depth measured in the z band agrees with the depth in the g band within 0.4 sigma, "
        "as expected for an opaque body that blocks all colours equally.",
        "The depths are 8120 ppm in g, 8090 ppm in r, 8105 ppm in i and 8075 ppm in z, each with an "
        "uncertainty of about 70 ppm.",
    ],
    [
        "5. Light centre during transit",
        "We measured the position of the light centre in every frame. During transit it moved by less "
        "than 0.6 milliarcseconds, which is within the noise.",
        "A blended eclipsing binary at the separation allowed by earlier imaging would move the light "
        "centre by about 3 milliarcseconds. We do not see such a shift.",
    ],
    [
        "6. Radial velocities",
        "Twelve spectra give a velocity amplitude of 9 m/s with an uncertainty of 4 m/s. This is "
        "consistent with a planet of a few Earth masses but does not detect it with confidence.",
        "No second set of lines appears in the spectra, so a bright companion star in the aperture is "
        "unlikely.",
    ],
    [
        "7. Transit timing",
        "Nine transit times scatter around a constant period of 4.182 days with a standard deviation of "
        "1.9 minutes.",
        "A linear fit gives no drift of the period over the campaign. The timing alone cannot separate a "
        "planet from a blend, but it rules out the irregular timing that spots would cause.",
    ],
    [
        "8. Out-of-transit brightness",
        "Between transits the star was flat within 0.03 percent in all four filters.",
        "This baseline is the input for the search for rotational modulation in section 10.",
    ],
    [
        "9. Systematic checks",
        "We repeated the depth measurement with three aperture sizes and two comparison stars. The "
        "depths changed by less than 25 ppm.",
        "Removing the two nights with the highest airmass did not change any result.",
    ],
    [
        "10. Search for rotational modulation",
        "No rotational modulation larger than 0.05 percent was found in 33 usable nights, at any period "
        "between 1 and 30 days.",
        "Starspots large enough to cause a dip of 0.8 percent would produce a modulation about ten times "
        "larger than this limit.",
    ],
    [
        "11. What the results say about the three explanations",
        "The equal depth in four filters and the still light centre speak for a planet and against a "
        "blend. The flat baseline speaks against starspots.",
        "The radial velocities neither confirm nor rule out a planet. A longer series of spectra is "
        "needed to measure its mass.",
    ],
    [
        "12. Limits of this report",
        "All numbers in this report are invented. They are internally consistent so the demo can show how "
        "quotes, hypotheses and contradictions work, but they say nothing about any real star.",
        "The report has 14 pages on purpose: long enough to show the page pager of the reader.",
    ],
    [
        "13. Data and reuse",
        "The text of this report may be copied and changed without limits. It was generated by "
        "scripts/make_demo_pdf.py in the Claimthinking repository.",
        "Run the script again to get the same PDF, byte for byte.",
    ],
]

WIDTH, HEIGHT = 595, 842  # A4 in points
LEFT, TOP, LINE, WRAP = 64, 770, 15, 86


def _escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def page_stream(n: int, paras: list) -> bytes:
    ops = ["BT", f"{LEFT} {TOP} Td", f"{LINE} TL"]
    for i, para in enumerate(paras):
        heading = i == 0
        font = "/F2 13 Tf" if heading else "/F1 10.5 Tf"
        ops.append(font)
        for line in textwrap.wrap(para, 70 if heading else WRAP):
            ops.append(f"({_escape(line)}) Tj T*")
        ops.append("T*")  # blank line between paragraphs
    ops.append("ET")
    footer = f"{NOTICE} Page {n} of {len(PAGES)}."
    ops += ["BT", "/F1 8 Tf", f"{LEFT} 40 Td", f"({_escape(footer)}) Tj", "ET"]
    return ("\n".join(ops) + "\n").encode("latin-1")


def build_pdf() -> bytes:
    objs: list = []  # object bodies; object n is objs[n - 1]

    def add(body: bytes) -> int:
        objs.append(body)
        return len(objs)

    add(b"")  # 1: catalog, filled below
    add(b"")  # 2: page tree, filled below
    f1 = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    f2 = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
    kids = []
    for n, paras in enumerate(PAGES, start=1):
        data = page_stream(n, paras)
        content = add(b"<< /Length %d >>\nstream\n" % len(data) + data + b"endstream")
        kids.append(add(
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %d %d] /Resources << /Font << /F1 %d 0 R /F2 %d 0 R >> >> /Contents %d 0 R >>"
            % (WIDTH, HEIGHT, f1, f2, content)
        ))
    objs[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objs[1] = b"<< /Type /Pages /Kids [%s] /Count %d >>" % (b" ".join(b"%d 0 R" % k for k in kids), len(kids))
    info = add(b"<< /Title (%s) /Author (Claimthinking demo) /Producer (scripts/make_demo_pdf.py) >>" % _escape(TITLE).encode("latin-1"))

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for i, body in enumerate(objs, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    for off in offsets:
        out += b"%010d 00000 n \n" % off
    # A fixed document ID derived from the content keeps the bytes reproducible.
    doc_id = hashlib.md5(bytes(out[:xref])).hexdigest().encode()
    out += b"trailer\n<< /Size %d /Root 1 0 R /Info %d 0 R /ID [<%s> <%s>] >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objs) + 1, info, doc_id, doc_id, xref)
    return bytes(out)


def build_markdown(pdf_sha: str) -> str:
    front = f"""---
id: {KEY}
type: paper
title: "{TITLE}"
authors:
  - "Claimthinking demo"
year: 2026
venue: "Demo document, not a publication"
tlp: "TLP:CLEAR"
source_format: "application/pdf"
pdf_file: "_pdfs/{KEY}.pdf"
sha256: "{pdf_sha}"
pdf_sha256: "{pdf_sha}"
tags:
  - demo
  - pdf
abstract: "Made-up results of a follow-up campaign on S-42, written by scripts/make_demo_pdf.py so the demo has a long PDF with a real text layer. Fictional, not a real observation."
---

# {TITLE}
"""
    body = [f"## Page {n}\n\n" + "\n\n".join(paras) + "\n" for n, paras in enumerate(PAGES, start=1)]
    return front + "\n" + "\n".join(body)


def main() -> None:
    pdf = build_pdf()
    PDF_OUT.parent.mkdir(parents=True, exist_ok=True)
    PDF_OUT.write_bytes(pdf)
    sha = hashlib.sha256(pdf).hexdigest()
    MD_OUT.write_text(build_markdown(sha), encoding="utf-8")
    print(f"{PDF_OUT} ({len(pdf)} bytes, {len(PAGES)} pages, sha256 {sha})")


if __name__ == "__main__":
    main()
