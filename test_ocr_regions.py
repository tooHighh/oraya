from itertools import groupby
from pathlib import Path

import pytesseract
from PIL import Image, ImageDraw, ImageOps

PROJECT_DIR = Path(__file__).resolve().parent
FRAMES_DIR = PROJECT_DIR / "data" / "frames"

pytesseract.pytesseract.tesseract_cmd = (
    r"C:\Program Files\Tesseract-OCR\tesseract.exe"
)


def find_text_lines(grayscale):
    # Turn dark pixels black and lighter pixels white.
    binary = grayscale.point(lambda value: 0 if value < 110 else 255)
    width, height = binary.size

    # Remove dark shapes connected to the outer edge.
    # On the ROAD CLOSED image, this removes the diamond outline.
    edges = (
        [(x, y) for x in range(width) for y in (0, height - 1)]
        + [(x, y) for y in range(height) for x in (0, width - 1)]
    )
    for point in edges:
        if binary.getpixel(point) == 0:
            ImageDraw.floodfill(binary, point, 255)

    # Invert so Pillow treats the remaining dark marks as foreground.
    ink = ImageOps.invert(binary)
    _, occupied_rows = ink.getprojection()

    # Consecutive occupied rows form a candidate text line.
    for occupied, group in groupby(range(height), key=occupied_rows.__getitem__):
        rows = list(group)
        if not occupied or len(rows) < 3:
            continue

        top, bottom = rows[0], rows[-1] + 1
        bounds = ink.crop((0, top, width, bottom)).getbbox()
        left, _, right, _ = bounds

        line = binary.crop((left, top, right, bottom))
        yield ImageOps.expand(line, border=12, fill=255)


def main():
    paths = sorted(FRAMES_DIR.glob("*.png"))
    if not paths:
        print(f"No saved PNG frames found in {FRAMES_DIR}")
        return

    for path in paths:
        with Image.open(path) as image:
            grayscale = image.convert("L")

        # Baseline: the same OCR settings used by save_frame.py.
        baseline = pytesseract.image_to_string(
            grayscale, lang="eng", config="--psm 11", timeout=30
        ).strip()

        # Experiment: recognize each candidate as one line.
        lines = []
        for region in find_text_lines(grayscale):
            text = pytesseract.image_to_string(
                region, lang="eng", config="--psm 7", timeout=30
            ).strip()
            if text:
                lines.append(text)

        print(f"\nFile: {path.name}")
        print(f"Current OCR: {baseline or '[No text detected]'}")
        print("Line detection:", " | ".join(lines) or "[No text detected]")


if __name__ == "__main__":
    main()