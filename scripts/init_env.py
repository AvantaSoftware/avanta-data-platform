"""Generate `.env` from `.env.example` with random secrets.

- `__SECRET__` → random 32-character URL-safe secret (no @ : / ? # %).
- `__FERNET__` → Fernet key (32 bytes, URL-safe base64) for Airflow.
- Does not overwrite an existing `.env` unless `--force` is given (which first saves `.env.bak`).
- Never prints the generated secrets.

Usage:  uv run python scripts/init_env.py [--force]
Standard library only.
"""

from __future__ import annotations

import argparse
import base64
import secrets
import shutil
import string
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / ".env.example"
TARGET = ROOT / ".env"
ALPHABET = string.ascii_letters + string.digits


def random_secret(length: int = 32) -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(length))


def fernet_key() -> str:
    return base64.urlsafe_b64encode(secrets.token_bytes(32)).decode()


def render(template: str) -> tuple[str, int]:
    count = 0
    lines = []
    for line in template.splitlines():
        if "=__SECRET__" in line:
            line = line.replace("__SECRET__", random_secret(), 1)
            count += 1
        elif "=__FERNET__" in line:
            line = line.replace("__FERNET__", fernet_key(), 1)
            count += 1
        lines.append(line)
    return "\n".join(lines) + "\n", count


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--force", action="store_true", help="replace .env (saves a copy to .env.bak)")
    args = parser.parse_args()

    if TARGET.exists() and not args.force:
        print(".env already exists; left unchanged (use --force to regenerate it).")
        return 0
    if TARGET.exists():
        shutil.copy2(TARGET, TARGET.with_suffix(".bak"))

    content, count = render(TEMPLATE.read_text(encoding="utf-8"))
    TARGET.write_text(content, encoding="utf-8")
    try:
        TARGET.chmod(0o600)
    except OSError:
        pass  # POSIX permissions do not apply on Windows
    print(f".env generated with {count} new secrets. Do not share it or commit it.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
