from pathlib import Path
from time import perf_counter

import pytesseract
from PIL import Image, ImageOps

PROJECT_DIR = Path(__file__).resolve().parent
IMAGE_PATH = PROJECT_DIR / "data" / "sample.jpg"
CROP_PATH = PROJECT_DIR / "data" / "ocr_debug_crop.png"

pytesseract.pytesseract.tesseract_cmd = (
    r"C:\Program Files\Tesseract-OCR\tesseract.exe"
)


def main():
    if not IMAGE_PATH.is_file():
        print(f"Image not found: {IMAGE_PATH}")
        return

    with Image.open(IMAGE_PATH) as source:
        original = ImageOps.exif_transpose(source).convert("RGB")

    width, height = original.size

    # Diagnostic crop for this specific ROAD CLOSED image.
    cropped = original.crop(
        (
            round(width * 0.19),
            round(height * 0.28),
            round(width * 0.81),
            round(height * 0.64),
        )
    )

    # Give the text some surrounding space.
    padded = ImageOps.expand(cropped, border=20, fill="white")
    padded.save(CROP_PATH)
    padded.show()

    variants = {
        "Full original": original,
        "Tighter crop": cropped,
        "Tighter crop with margin": padded,
    }

    for label, image in variants.items():
        start = perf_counter()

        text = pytesseract.image_to_string(
            image,
            lang="eng",
            config="--psm 6",
            timeout=30,
        ).strip()

        elapsed = perf_counter() - start

        print(f"\n--- {label}, PSM 6 ---")
        print(text if text else "[No text detected]")
        print(f"Time: {elapsed:.2f} seconds")


if __name__ == "__main__":
    main()