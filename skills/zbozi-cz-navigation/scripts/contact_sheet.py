# /// script
# requires-python = ">=3.9"
# dependencies = ["pillow"]
# ///
"""Build one small labelled contact sheet from product image URLs, to judge looks
(shape, colour, density) across many products for the cost of a single image.

  contact_sheet.py OUT.jpg "LABEL=URL" ["LABEL=URL" ...] [--tile 240] [--cols 4]
  contact_sheet.py OUT.jpg - < lines-of-LABEL=URL     (.jpg is ~5x smaller than .png)

Run: uv run contact_sheet.py ...   (or pip install pillow, then python3 -I contact_sheet.py ...)
Keep a sheet to 12 tiles; make a second sheet rather than a bigger one.
"""
import argparse
import io
import sys
import unicodedata
import urllib.request

from PIL import Image, ImageDraw, ImageFont, ImageOps

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0 Safari/537.36"}


def label_font():
    """A system font with Czech glyphs when one is found by name, else Pillow's own font
    with labels folded to ASCII (its glyphs stop at Latin-1: č, ř, ě come out as boxes)."""
    for name in ("DejaVuSans.ttf", "LiberationSans-Regular.ttf", "NotoSans-Regular.ttf",
                 "Arial.ttf", "arial.ttf", "Helvetica.ttc"):
        try:
            return ImageFont.truetype(name, 12), False
        except OSError:
            continue
    return ImageFont.load_default(), True


FONT, ASCII_ONLY = label_font()


def fold(text):
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode() if ASCII_ONLY else text


def tile(label, url, size):
    """A size×size tile with the image fitted on white and the label underneath."""
    canvas = Image.new("RGB", (size, size + 18), "white")
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
            img = Image.open(io.BytesIO(r.read())).convert("RGB")
        img = ImageOps.contain(img, (size, size))
        canvas.paste(img, ((size - img.width) // 2, (size - img.height) // 2))
    except Exception as e:  # one dead image should not sink the sheet
        ImageDraw.Draw(canvas).text((6, size // 2), f"failed: {type(e).__name__}", fill="red")
    ImageDraw.Draw(canvas).text((4, size + 3), fold(label)[: size // 7], fill="black", font=FONT)
    return canvas


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out")
    ap.add_argument("items", nargs="+", help='"LABEL=URL", or - to read them from stdin')
    ap.add_argument("--tile", type=int, default=240)
    ap.add_argument("--cols", type=int, default=4)
    a = ap.parse_args()
    items = [l.strip() for l in sys.stdin] if a.items == ["-"] else a.items
    pairs = [i.split("=", 1) for i in items if "=" in i]
    if not pairs:
        sys.exit("contact_sheet: no LABEL=URL items")
    tiles = [tile(label, url, a.tile) for label, url in pairs]
    cols = min(a.cols, len(tiles))
    rows = -(-len(tiles) // cols)
    w, h = tiles[0].size
    sheet = Image.new("RGB", (cols * (w + 4), rows * (h + 4)), "#ddd")
    for n, t in enumerate(tiles):
        sheet.paste(t, ((n % cols) * (w + 4), (n // cols) * (h + 4)))
    sheet.save(a.out, quality=80) if a.out.lower().endswith((".jpg", ".jpeg")) else sheet.save(a.out)
    print(f"{a.out}: {len(tiles)} tiles, {sheet.width}x{sheet.height}")


if __name__ == "__main__":
    main()
