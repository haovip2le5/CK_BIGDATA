"""Rasterize Word's PDF export for a visual review."""

from pathlib import Path
import fitz
from PIL import Image

root = Path(__file__).resolve().parent.parent
pdf = fitz.open(root / ".hm_article_qa.pdf")
out_dir = root / ".hm_article_pages"
out_dir.mkdir(exist_ok=True)
thumbs = []
for index, page in enumerate(pdf, 1):
    pix = page.get_pixmap(matrix=fitz.Matrix(1.4, 1.4), alpha=False)
    image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    image.save(out_dir / f"page_{index}.png")
    thumbs.append(image.resize((420, 594)))
montage = Image.new("RGB", (420 * len(thumbs), 594), "white")
for index, image in enumerate(thumbs):
    montage.paste(image, (420 * index, 0))
montage.save(root / ".hm_article_montage.png")
print(f"{len(thumbs)} pages")
