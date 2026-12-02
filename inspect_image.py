from pathlib import Path

from PIL import Image

PROJECT_DIR = Path(__file__).resolve().parent
IMAGE_PATH = PROJECT_DIR / "data" / "sample.jpg"


def main():
    # Check that the original image exists.
    if not IMAGE_PATH.is_file():
        print(f"Image not found: {IMAGE_PATH}")
        print("Place a JPG image in data and name it sample.jpg.")
        return

    with Image.open(IMAGE_PATH) as image:
        # Display the original image's properties.
        print(f"File: {IMAGE_PATH.name}")
        print(f"Format: {image.format}")
        print(f"Width: {image.width} pixels")
        print(f"Height: {image.height} pixels")
        print(f"Color mode: {image.mode}")

        # Convert to grayscale: 0 = black, 255 = white.
        grayscale = image.convert("L")

        # Save a separate copy, preserving the original.
        output_path = PROJECT_DIR / "data" / "sample_gray.png"
        grayscale.save(output_path)

        print(f"Grayscale mode: {grayscale.mode}")
        print(f"Saved to: {output_path}")

        # Open the grayscale image in your image viewer.
        grayscale.show()


if __name__ == "__main__":
    main()