from pathlib import Path
import secrets
import shutil

HERE = Path(__file__).resolve().parent
secret_dir = HERE / "secrets"
secret_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
for name, value in (
    ("room_token", secrets.token_urlsafe(32)),
    ("db_app_password", secrets.token_urlsafe(40)),
    ("db_root_password", secrets.token_urlsafe(40)),
    ("gemini_api_key", ""),
):
    path = secret_dir / name
    if not path.exists():
        path.write_text(value + "\n", encoding="ascii")
        try:
            path.chmod(0o600)
        except OSError:
            pass
if not (HERE / ".env").exists():
    shutil.copyfile(HERE / ".env.example", HERE / ".env")
print("Created missing deployment secrets and deploy/.env. Values were not printed.")
print("Set ORAYA_DOMAIN in deploy/.env before enabling the hosted proxy.")
