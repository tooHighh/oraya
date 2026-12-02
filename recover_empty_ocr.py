from getpass import getpass
from pathlib import Path

import mysql.connector
import pytesseract
from PIL import Image

from test_ocr_regions import find_text_lines

PROJECT_DIR = Path(__file__).resolve().parent
FRAMES_DIR = (PROJECT_DIR / "data" / "frames").resolve()


def recover_text(image_path):
    with Image.open(image_path) as image:
        grayscale = image.convert("L")

    lines = []
    for region in find_text_lines(grayscale):
        text = pytesseract.image_to_string(
            region, lang="eng", config="--psm 7", timeout=30
        ).strip()
        if text:
            lines.append(text)

    return "\n".join(lines)


def main():
    password = getpass("Enter the password for oraya_app: ")

    with mysql.connector.connect(
        host="127.0.0.1",
        port=3306,
        user="oraya_app",
        password=password,
        database="oraya",
        charset="utf8mb4",
        connection_timeout=10,
    ) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT id, image_path
                FROM frames
                WHERE ocr_text = '' AND ocr_language = 'eng'
                ORDER BY id
                """
            )
            frames = cursor.fetchall()

            if not frames:
                print("No English OCR records have empty text.")
                return

            for frame_id, relative_path in frames:
                image_path = (PROJECT_DIR / relative_path).resolve()

                if not image_path.is_relative_to(FRAMES_DIR) or not image_path.is_file():
                    print(f"Frame {frame_id}: saved image unavailable.")
                    continue

                text = recover_text(image_path)
                if not text:
                    print(f"Frame {frame_id}: no text recovered.")
                    continue

                cursor.execute(
                    """
                    UPDATE frames
                    SET ocr_text = %s
                    WHERE id = %s AND ocr_text = ''
                    """,
                    (text, frame_id),
                )
                updated = cursor.rowcount
                connection.commit()

                if updated:
                    print(f"Frame {frame_id} updated:")
                    print(text)


if __name__ == "__main__":
    main()