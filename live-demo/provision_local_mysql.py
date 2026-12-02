"""Privately provision a new localhost-only account for Oraya's live memory."""

import argparse
import getpass
import json
import re
import sys
import warnings

import mysql.connector

from live_mysql_migrations import MigrationBlocked, validate_live_schema
from prepare_live_mysql import Stop, inspect_schema, quoted, rows


HOST = "127.0.0.1"
TABLE_GRANTS = {
    "live_sessions": "SELECT, INSERT, UPDATE, DELETE",
    "live_observations": "SELECT, INSERT, UPDATE, DELETE",
    "live_embedding_models": "SELECT, INSERT",
    "live_observation_embeddings": "SELECT, INSERT, DELETE",
}


def connect(port, user, password, database):
    return mysql.connector.connect(
        host=HOST, port=port, user=user, password=password, database=database,
        connection_timeout=5, read_timeout=5, write_timeout=5,
    )


def provision(admin, database, port, user, password):
    validate_live_schema(inspect_schema(admin, database), database)
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,31}", user) or user in ("root", "admin", "mysql"):
        raise ValueError("Use a new lowercase application account name.")
    if not password:
        raise ValueError("The application account needs a password.")
    database_sql = quoted(database)
    account = (user, HOST)
    created = False
    with admin.cursor() as cursor:
        try:
            cursor.execute("CREATE USER %s@%s IDENTIFIED BY %s", (*account, password))
            created = True
            for table, privileges in TABLE_GRANTS.items():
                cursor.execute(
                    f"GRANT {privileges} ON {database_sql}.{quoted(table)} TO %s@%s", account
                )
            with connect(port, user, password, database) as application:
                identity = rows(application, "SELECT CURRENT_USER() AS identity")[0]["identity"]
                if identity != f"{user}@{HOST}":
                    raise RuntimeError("The connection matched a different MySQL account.")
                validate_live_schema(inspect_schema(application, database), database)
        except Exception:
            if created:
                try:
                    cursor.execute("DROP USER %s@%s", account)
                except mysql.connector.Error:
                    raise RuntimeError("The new account may be partially provisioned. Inspect it as an administrator.") from None
            raise


def read_password(prompt):
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        return getpass.getpass(prompt)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--admin-user", default="root")
    parser.add_argument("--app-user", default="oraya_native")
    parser.add_argument("--database", default="oraya")
    parser.add_argument("--port", type=int, default=3306)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Use a valid local MySQL port.")
    if not sys.stdin.isatty():
        parser.error("Run this in your own PowerShell window for the private password prompts.")

    stage = "administrator login"
    try:
        with connect(args.port, args.admin_user, read_password("Existing MySQL administrator password: "), args.database) as admin:
            validate_live_schema(inspect_schema(admin, args.database), args.database)
            stage = "application account setup"
            password = read_password(f"Choose a new password for {args.app_user}: ")
            if password != read_password("Confirm the new application password: "):
                raise ValueError("The new passwords did not match.")
            provision(admin, args.database, args.port, args.app_user, password)
    except mysql.connector.Error as error:
        message = {
            1045: "MySQL rejected the login. Check the account and password privately.",
            1049: "The named database does not exist on this MySQL instance.",
            1396: "The chosen account already exists or could not be created. Existing accounts are preserved.",
        }.get(error.errno, "MySQL refused the operation. Check administrator grants or the password policy.")
        print(json.dumps({"status": "mysql_error", "stage": stage, "mysql_errno": error.errno, "message": message}))
        return 2
    except (ValueError, RuntimeError, Stop, MigrationBlocked) as error:
        print(json.dumps({"status": "blocked", "stage": stage, "message": str(error)}))
        return 2
    except (getpass.GetPassWarning, EOFError, KeyboardInterrupt):
        print("A private password prompt was cancelled or unavailable.")
        return 2
    print(json.dumps({"status": "ready", "user": args.app_user, "host": HOST, "database": args.database}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
