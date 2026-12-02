"""Shared connection options for video integration; no connection on import."""

from getpass import getpass

import mysql.connector


def port_number(value):
    number = int(value)
    if not 1 <= number <= 65535:
        raise ValueError("port must be between 1 and 65535")
    return number


def add_database_arguments(parser):
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=port_number, default=3306)
    parser.add_argument("--user", default="oraya_app")
    parser.add_argument("--database", default="oraya")


def connect_database(args):
    """Called only for an explicitly requested live import/search operation."""
    return mysql.connector.connect(
        host=args.host, port=args.port, user=args.user, database=args.database,
        password=getpass("MySQL password: "), charset="utf8mb4",
        time_zone="+00:00", connection_timeout=10, autocommit=False,
    )


def database_error(error):
    # Do not echo connection options, passwords, or server-provided account text.
    hints = {
        1045: "Authentication failed; check the account locally.",
        1049: "The requested database does not exist.",
        1146: "A required table is missing; apply the video migration first.",
        1142: "The account lacks a required table privilege.",
        1213: "Transaction deadlock; retry the same import after checking the database.",
        1205: "Lock wait timed out; retry after checking the database.",
    }
    return f"MySQL error {error.errno} (SQLSTATE {error.sqlstate}): " + hints.get(
        error.errno, "Operation failed; inspect the server error code locally.")
