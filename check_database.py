from getpass import getpass

import mysql.connector


def main():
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

        cursor = connection.cursor()

        cursor.execute("SELECT DATABASE(), CURRENT_USER(), VERSION()")
        database, user, version = cursor.fetchone()

        print("\nConnection successful!")
        print(f"Database: {database}")
        print(f"Account: {user}")
        print(f"MySQL version: {version}")

        cursor.execute("SELECT COUNT(*) FROM frames")
        frame_count = cursor.fetchone()[0]

        print(f"Stored frames: {frame_count}")

    except mysql.connector.Error as error:
        print(f"\nDatabase error ({error.errno}): {error.msg}")

    finally:
        if cursor is not None:
            cursor.close()

        if connection is not None:
            connection.close()


if __name__ == "__main__":
    main()