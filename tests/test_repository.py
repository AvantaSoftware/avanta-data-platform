"""Comprobaciones estáticas del repositorio (no requieren el stack en marcha)."""

from __future__ import annotations

import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests" / "infrastructure"))
from conftest import read_env_file  # noqa: E402

EXCLUDED_DIRS = {".venv", ".git", "backups", "__pycache__", ".pytest_cache", "node_modules"}
EXCLUDED_FILES = {".env", ".env.bak"}

# Tecnologías excluidas expresamente en la fase cero.
FORBIDDEN_PACKAGES = {
    "pandas", "dask", "ruff", "pyarrow", "langchain", "langchain-core", "openai", "anthropic",
    "transformers", "torch", "tensorflow", "scikit-learn", "sentence-transformers",
    "chromadb", "faiss-cpu", "pymilvus", "qdrant-client", "pgvector", "kubernetes",
}  # fmt: skip


def _repository_files() -> list[Path]:
    files = []
    for path in ROOT.rglob("*"):
        if path.is_file() and not EXCLUDED_DIRS.intersection(path.relative_to(ROOT).parts):
            if path.name not in EXCLUDED_FILES and not path.name.endswith((".tar.gz", ".pyc")):
                files.append(path)
    return files


def test_no_secret_from_env_is_committed_to_files():
    env_path = ROOT / ".env"
    if not env_path.exists():
        pytest.skip("sin .env local")
    secrets = {
        value
        for key, value in read_env_file(env_path).items()
        if re.search(r"(PASSWORD|SECRET|FERNET|JWT)", key) and len(value) >= 12
    }
    leaks = []
    for path in _repository_files():
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        leaks.extend(str(path.relative_to(ROOT)) for s in secrets if s in text)
    assert not leaks, f"secretos de .env presentes en: {sorted(set(leaks))}"


def test_forbidden_packages_are_not_locked():
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    locked = {p["name"] for p in lock["package"]}
    assert not locked & FORBIDDEN_PACKAGES, locked & FORBIDDEN_PACKAGES


def test_python_and_uv_are_pinned():
    assert (ROOT / ".python-version").read_text().strip() == "3.12.16"
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert pyproject["tool"]["uv"]["required-version"] == ">=0.13.14,<0.14"


def test_compose_images_are_pinned_by_digest():
    compose = (ROOT / "compose.yaml").read_text(encoding="utf-8")
    images = re.findall(r"^\s+image:\s*(\S+)", compose, flags=re.MULTILINE)
    external = [i for i in images if not i.startswith("avanta/")]
    assert external, "no se encontraron imágenes"
    for image in external:
        assert ":latest" not in image and "@sha256:" in image, f"imagen sin digest: {image}"


def test_dockerfile_base_images_are_pinned_by_digest():
    for dockerfile in (ROOT / "infrastructure" / "docker").glob("*.Dockerfile"):
        references = re.findall(r"^ARG \w+_IMAGE=(\S+)", dockerfile.read_text(encoding="utf-8"), re.MULTILINE)
        assert references, dockerfile.name
        for reference in references:
            assert "@sha256:" in reference and ":latest" not in reference, f"{dockerfile.name}: {reference}"


def test_lock_matches_airflow_constraints():
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "sync_airflow_constraints.py"), "--check"],
        capture_output=True,
        text=True,
        cwd=ROOT,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
