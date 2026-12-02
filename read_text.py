from pathlib import Path
from time import perf_counter

import pytesseract
from PIL import Image, ImageOps

PROJECT_DIR = Path(__file__).resolve().parent
IMAGE_PATH = PROJECT_DIR / "data" / "sample.jpg"
TESSERACT_PATH = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")

pytesseract.pytesseract.tesseract_cmd = str(TESSERACT_PATH)


def extract_text(image, label):
    start = perf_counter()

    text = pytesseract.image_to_string(
        image,
        lang="eng",
        config="--psm 11",
        timeout=30,
    ).strip()

    elapsed = perf_counter() - start

    print(f"\n--- {label} ---")
    print(text if text else "[No text detected]")
    print(f"Processing time: {elapsed:.2f} seconds")

    return text


def main():
    if not IMAGE_PATH.is_file():
        print(f"Image not found: {IMAGE_PATH}")
        return

    if not TESSERACT_PATH.is_file():
        print(f"Tesseract not found: {TESSERACT_PATH}")
        return

    with Image.open(IMAGE_PATH) as source:
        # Apply camera orientation metadata, then standardize colors.
        original = ImageOps.exif_transpose(source).convert("RGB")

    # Derive both versions from the same image.
    grayscale = original.convert("L")

    original_text = extract_text(original, "Original image")
    grayscale_text = extract_text(grayscale, "Grayscale image")

    # Save both results for inspection.
    output_path = PROJECT_DIR / "data" / "ocr_comparison.txt"
    output_path.write_text(
        f"ORIGINAL IMAGE\n{original_text}\n\n"
        f"GRAYSCALE IMAGE\n{grayscale_text}\n",
        encoding="utf-8",
    )

    print(f"\nResults saved to: {output_path}")


if __name__ == "__main__":
    main()