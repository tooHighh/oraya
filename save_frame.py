import hashlib
from getpass import getpass
from pathlib import Path
from uuid import uuid4

import mysql.connector
import pytesseract
from PIL import Image, ImageOps

from test_ocr_regions import find_text_lines

PROJECT_DIR = Path(__file__).resolve().parent
SOURCE_PATH = PROJECT_DIR / "data" / "sample.jpg"
FRAMES_DIR = (PROJECT_DIR / "data" / "frames").resolve()

pytesseract.pytesseract.tesseract_cmd = (
    r"C:\Program Files\Tesseract-OCR\tesseract.exe"
)


def load_image(path):
    with Image.open(path) as source:
        return ImageOps.exif_transpose(source).convert("RGB")


def image_fingerprint(image):
    # Keep the same fingerprint format as the existing database records.
    digest = hashlib.sha256()
    digest.update(f"RGB:{image.width}:{image.height}:".encode("ascii"))
    digest.update(image.tobytes())
    return digest.hexdigest()


def extract_text(image):
    grayscale = image.convert("L")

    text = pytesseract.image_to_string(
        grayscale, lang="eng", config="--psm 11", timeout=30
    ).strip()

    if text:
        return text, "full image"

    lines = []
    for region in find_text_lines(grayscale):
        line = pytesseract.image_to_string(
            region, lang="eng", config="--psm 7", timeout=30
        ).strip()
        if line:
            lines.append(line)

    if lines:
        return "\n".join(lines), "line detection"

    return "", "no text detected"


def backfill_fingerprints(connection, cursor):
    cursor.execute(
        "SELECT id, image_path FROM frames WHERE image_sha256 IS NULL"
    )
    records = cursor.fetchall()

    for frame_id, relative_path in records:
        path = (PROJECT_DIR / relative_path).resolve()
        if not path.is_relative_to(FRAMES_DIR) or not path.is_file():
            raise ValueError(f"Frame {frame_id}: saved image unavailable.")

        with load_image(path) as image:
            fingerprint = image_fingerprint(image)

        cursor.execute(
            "UPDATE frames SET image_sha256 = %s WHERE id = %s",
            (fingerprint, frame_id),
        )

    if records:
        connection.commit()
        print(f"Added fingerprints to {len(records)} existing frame(s).")


def main():
    if not SOURCE_PATH.is_file():
        print(f"Image not found: {SOURCE_PATH}")
        return

    password = getpass("Enter the password for oraya_app: ")

    with mysql.connector.connect(
        host="127.0.0.1",
        port=3306,
        user="oraya_app",
        password=password,
        database="oraya",
        charset="utf8mb4",
        time_zone="+00:00",
        connection_timeout=10,
    ) as connection, connection.cursor() as cursor:
        backfill_fingerprints(connection, cursor)

        with load_image(SOURCE_PATH) as image:
            fingerprint = image_fingerprint(image)
            cursor.execute(
                """
                SELECT id FROM frames
                WHERE image_sha256 = %s
                ORDER BY id LIMIT 1
                """,
                (fingerprint,),
            )
            existing = cursor.fetchone()

            if existing:
                print(f"Exact duplicate detected. Existing frame ID: {existing[0]}")
                print("Skipped OCR. No new image or record was created.")
                return

            text, method = extract_text(image)
            print(f"OCR method: {method}")
            print(text or "[No text detected]")

            FRAMES_DIR.mkdir(parents=True, exist_ok=True)
            saved_path = FRAMES_DIR / f"{uuid4().hex}.png"
            relative_path = saved_path.relative_to(PROJECT_DIR).as_posix()
            image.save(saved_path)

            try:
                cursor.execute(
                    """
                    INSERT INTO frames
                        (image_path, width, height, ocr_text, ocr_language,
                         captured_at, image_sha256)
                    VALUES (%s, %s, %s, %s, 'eng', NULL, %s)
                    """,
                    (relative_path, image.width, image.height, text, fingerprint),
                )
            except mysql.connector.Error:
                # The insert failed. Remove the copy made for this record.
                saved_path.unlink(missing_ok=True)
                raise

            frame_id = cursor.lastrowid
            connection.commit()
            print(f"Saved frame {frame_id}: {relative_path}")


if __name__ == "__main__":
    main()