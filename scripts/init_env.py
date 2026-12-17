"""Genera `.env` a partir de `.env.example` con secretos aleatorios.

- `__SECRET__` → secreto aleatorio URL-safe de 32 caracteres (sin @ : / ? # %).
- `__FERNET__` → clave Fernet (32 bytes en base64 URL-safe) para Airflow.
- No sobrescribe un `.env` existente salvo con `--force` (que antes crea una copia `.env.bak`).
- Nunca imprime los secretos generados.

Uso:  uv run python scripts/init_env.py [--force]
Solo usa la biblioteca estándar.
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
    parser.add_argument("--force", action="store_true", help="reemplaza .env (guarda copia en .env.bak)")
    args = parser.parse_args()

    if TARGET.exists() and not args.force:
        print(".env ya existe; no se modifica (use --force para regenerarlo).")
        return 0
    if TARGET.exists():
        shutil.copy2(TARGET, TARGET.with_suffix(".bak"))

    content, count = render(TEMPLATE.read_text(encoding="utf-8"))
    TARGET.write_text(content, encoding="utf-8")
    try:
        TARGET.chmod(0o600)
    except OSError:
        pass  # en Windows los permisos POSIX no aplican
    print(f".env generado con {count} secretos nuevos. No lo comparta ni lo versione.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
