"""Generate deterministic supplemental documents before either trial."""

import hashlib
import json
import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from reportlab.pdfgen.canvas import Canvas


def generate(root: Path) -> None:
    root.mkdir(mode=0o700)
    font = ImageFont.truetype("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc", 30)
    noisy = "Shipment 4527\nSeven cartons received.\nTotal 315.25"
    img = Image.new("L", (920, 480), 230)
    ImageDraw.Draw(img).multiline_text((50, 80), noisy, fill=60, font=font, spacing=24)
    rng = random.Random(781)
    for _ in range(16000):
        img.putpixel((rng.randrange(img.width), rng.randrange(img.height)), rng.randrange(256))
    img.rotate(1.3, fillcolor=230).save(root / "noisy.jpg", quality=45)
    rows = [["品名", "Product", "件數", "Total"]]
    for i, (cn, en) in enumerate(
        zip("茶米糖盐豆油", ["Tea", "Rice", "Sugar", "Salt", "Beans", "Oil"], strict=True)
    ):
        rows.append([cn, en, str(20 + i), str(120 + i * 6)])
    img = Image.new("RGB", (930, 530), "white")
    draw = ImageDraw.Draw(img)
    for i, row in enumerate(rows):
        for j, value in enumerate(row):
            x, y = 40 + j * 210, 40 + i * 60
            draw.rectangle((x, y, x + 210, y + 60), outline="black", width=2)
            draw.text((x + 12, y + 8), value, fill="black", font=font)
    img.save(root / "bilingual.png")
    text = "Library catalogue 2048"
    pdf = Canvas(str(root / "searchable.pdf"), pagesize=(480, 320), invariant=1)
    pdf.setFont("Helvetica", 20)
    pdf.drawString(40, 220, text)
    pdf.save()
    cases = {
        "noisy": {"pages": [noisy], "extension": "jpg", "numeric_fields": ["4527", "315.25"]},
        "bilingual": {
            "pages": ["\n".join(" ".join(row) for row in rows)],
            "table": rows,
            "numeric_fields": [n for row in rows[1:] for n in row[2:]],
        },
        "searchable": {"pages": [text], "extension": "pdf", "numeric_fields": ["2048"]},
    }
    files = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(root.iterdir())}
    (root / "references.json").write_text(json.dumps({"cases": cases}, sort_keys=True))
    (root / "manifest.json").write_text(json.dumps({"files": files}, sort_keys=True))


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
