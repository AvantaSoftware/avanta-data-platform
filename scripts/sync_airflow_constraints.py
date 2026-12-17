"""Aplica las restricciones oficiales de Airflow a la resolución de uv.

Airflow publica, para cada versión y cada versión de Python, un archivo de restricciones con
las versiones exactas con las que se probó. uv no lee ese archivo por sí solo, así que este
script copia en `pyproject.toml` ([tool.uv] constraint-dependencies) solo las restricciones de
los paquetes que aparecen en `uv.lock`, entre los marcadores BEGIN/END.

Uso (desde la raíz del proyecto):

    uv lock                                   # resolución inicial
    uv run --no-sync python scripts/sync_airflow_constraints.py
    uv lock                                   # vuelve a resolver con las restricciones
    uv run --no-sync python scripts/sync_airflow_constraints.py --check

`--check` termina con código 1 si alguna versión de uv.lock difiere de las restricciones.
Solo usa la biblioteca estándar.
"""

from __future__ import annotations

import argparse
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PYPROJECT = ROOT / "pyproject.toml"
LOCKFILE = ROOT / "uv.lock"
CONSTRAINTS = ROOT / "infrastructure" / "airflow" / "constraints-3.4.1-python3.12.txt"

BEGIN = "    # BEGIN airflow-constraints (generado por scripts/sync_airflow_constraints.py; no editar a mano)"
END = "    # END airflow-constraints"


def normalize(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def read_constraints() -> dict[str, str]:
    pins: dict[str, str] = {}
    for raw in CONSTRAINTS.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "==" not in line:
            continue
        name, version = line.split("==", 1)
        pins[normalize(name)] = version.strip()
    return pins


def read_locked() -> dict[str, str]:
    lock = tomllib.loads(LOCKFILE.read_text(encoding="utf-8"))
    return {normalize(p["name"]): p["version"] for p in lock.get("package", []) if "version" in p}


def render_block(pins: dict[str, str], names: set[str]) -> str:
    lines = [BEGIN]
    lines += [f'    "{name}=={pins[name]}",' for name in sorted(names)]
    lines.append(END)
    return "\n".join(lines)


def write_block(block: str) -> None:
    text = PYPROJECT.read_text(encoding="utf-8")
    if BEGIN in text:
        start = text.index(BEGIN)
        end = text.index(END, start) + len(END)
        text = text[:start] + block + text[end:]
    else:
        anchor = "[tool.uv]\n"
        if anchor not in text:
            sys.exit("pyproject.toml no tiene sección [tool.uv]")
        insertion = f"constraint-dependencies = [\n{block}\n]\n"
        text = text.replace(anchor, anchor + insertion, 1)
    PYPROJECT.write_text(text, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="solo verifica uv.lock frente a las restricciones")
    args = parser.parse_args()

    pins = read_constraints()
    locked = read_locked()
    shared = {name for name in locked if name in pins}

    if args.check:
        drift = sorted((n, locked[n], pins[n]) for n in shared if locked[n] != pins[n])
        for name, got, expected in drift:
            print(f"DIFERENCIA {name}: uv.lock={got} restricciones={expected}")
        print(f"{len(shared)} paquetes compartidos con las restricciones; {len(drift)} diferencias.")
        return 1 if drift else 0

    write_block(render_block(pins, shared))
    print(f"{len(shared)} restricciones escritas en pyproject.toml. Ejecute `uv lock` de nuevo.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
