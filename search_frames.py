from getpass import getpass
from pathlib import Path

import mysql.connector
from PIL import Image

PROJECT_DIR = Path(__file__).resolve().parent


def main():
    keyword = input("Text to search for: ").strip()

    if not keyword:
        print("Please enter a word or phrase.")
        return

    password = getpass("Enter the password for oraya_app: ")

    connection = None
    cursor = None

    try:
        connection = mysql.connector.connect(
            host="127.0.0.1",
            port=3306,
            user="oraya_app",
            password=password,
            database="oraya",
            charset="utf8mb4",
            time_zone="+00:00",
            connection_timeout=10,
        )

        cursor = connection.cursor(dictionary=True)

        # LOCATE searches for a literal substring.
        # Parameters keep the user's input separate from SQL.
        cursor.execute(
            """
            SELECT
                id,
                image_path,
                ocr_text,
                captured_at,
                created_at
            FROM frames
            WHERE LOCATE(%s, ocr_text) > 0
            ORDER BY created_at DESC, id DESC
            LIMIT 10
            """,
            (keyword,),
        )

        results = cursor.fetchall()

    except mysql.connector.Error as error:
        print(f"Database error ({error.errno}): {error.msg}")
        return

    finally:
        if cursor is not None:
            cursor.close()

        if connection is not None:
            connection.close()

    if not results:
        print(f'\nNo stored OCR text matches "{keyword}".')
        return

    print(f"\nShowing {len(results)} match(es), newest saved first:")

    for frame in results:
        print(f"\nFrame ID: {frame['id']}")
        print(f"Text: {frame['ocr_text']}")
        print(f"Captured at (UTC): {frame['captured_at'] or 'Unknown'}")
        print(f"Saved at (UTC): {frame['created_at']}")
        print(f"Image: {frame['image_path']}")

    selected_id = input(
        "\nEnter a listed frame ID to view it, or press Enter to finish: "
    ).strip()

    if not selected_id:
        return

    selected_frame = next(
        (frame for frame in results if str(frame["id"]) == selected_id),
        None,
    )

    if selected_frame is None:
        print("That ID is not in the displayed results.")
        return

    image_path = (PROJECT_DIR / selected_frame["image_path"]).resolve()

    if not image_path.is_relative_to(PROJECT_DIR):
        print("The stored image path is outside the project folder.")
        return

    if not image_path.is_file():
        print(f"The database record exists, but its image is missing: {image_path}")
        return

    with Image.open(image_path) as image:
        image.show()


if __name__ == "__main__":
    main()