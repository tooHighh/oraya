"""Apply additive live-memory schema only to a verified empty Oraya schema."""
import argparse
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = [ROOT / "migrations" / name for name in (
    "002_live_memory.sql", "003_live_memory_retention.sql",
    "004_live_semantic.sql", "005_visual_observation_fields.sql",
)]
EXPECTED = {"live_sessions", "live_observations", "live_embedding_models", "live_observation_embeddings"}
EXPECTED_COLUMNS = {
    "live_sessions": {"expires_at_utc"},
    "live_observations": {"scene_description", "visual_objects", "visual_sha256", "visual_saved_at_utc", "visual_model"},
}


def connect():
    import mysql.connector
    secret_file = os.environ.get("ORAYA_DB_PASSWORD_FILE")
    password = Path(secret_file).read_text(encoding="utf-8").strip() if secret_file else os.environ.get("ORAYA_DB_PASSWORD", "")
    options = dict(host=os.environ.get("ORAYA_DB_HOST", "db"), port=int(os.environ.get("ORAYA_DB_PORT", "3306")),
                   user=os.environ.get("ORAYA_DB_USER", "oraya_app"), password=password,
                   database=os.environ.get("ORAYA_DB_NAME", "oraya"), connection_timeout=5)
    if os.environ.get("ORAYA_DB_SSL_CA"):
        options.update(ssl_ca=os.environ["ORAYA_DB_SSL_CA"], ssl_verify_cert=True, ssl_verify_identity=True)
    return mysql.connector.connect(**options)


def statements(path):
    sql = "\n".join(line for line in path.read_text(encoding="utf-8").splitlines() if not line.lstrip().startswith("--"))
    return [part.strip() for part in sql.split(";") if part.strip()]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply-empty-schema", action="store_true", help="Apply migrations 002?005 only when the selected schema has no tables")
    args = parser.parse_args()
    connection = connect()
    cursor = connection.cursor()
    try:
        cursor.execute("SELECT TABLE_NAME FROM information_schema.tables WHERE table_schema=DATABASE()")
        tables = {row[0] for row in cursor.fetchall()}
        columns = {}
        if EXPECTED <= tables:
            cursor.execute("SELECT TABLE_NAME,COLUMN_NAME FROM information_schema.columns WHERE table_schema=DATABASE()")
            for table, column in cursor.fetchall(): columns.setdefault(table, set()).add(column)
        if EXPECTED <= tables and all(required <= columns.get(table, set()) for table, required in EXPECTED_COLUMNS.items()):
            print("Live-memory tables already exist; no migration was run. Inspect columns/constraints with migrations/verify_live_memory.sql.")
            return
        if not args.apply_empty_schema:
            print(f"Schema has {len(tables)} tables and is not fully migrated. No migration was run. Back up and review migrations before applying.")
            raise SystemExit(2)
        if tables:
            print("Refusing to migrate a non-empty or partially migrated schema. No statement was executed.")
            raise SystemExit(2)
        for path in MIGRATIONS:
            for statement in statements(path):
                cursor.execute(statement)
            connection.commit()
            print(f"Applied {path.name}")
        print("Fresh live-memory schema installed. Run migrations/verify_live_memory.sql for additional verification.")
    finally:
        cursor.close()
        connection.close()


if __name__ == "__main__":
    main()
