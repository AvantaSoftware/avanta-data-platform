"""Clean-architecture dependency rule of the extraction layer, enforced on the source code.

Dependencies point inwards only: the domain imports nothing from the platform, the use cases know
only the domain, adapters never reach the interface, and the interface reaches the adapters only
through the composition root (``runtime``).
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

import avanta_data.extraction as extraction

PACKAGE = "avanta_data.extraction"
ROOT = Path(extraction.__file__).parent

# Layer -> modules of the extraction package it may import (besides itself).
ALLOWED: dict[str, set[str]] = {
    "domain": set(),
    "application": {"domain"},
    "catalog": {"domain"},
    "infrastructure": {"domain"},
    "api": {"domain", "application", "catalog", "config", "runtime"},
}
# Platform modules (outside the extraction package) a layer may import: only the package root,
# which carries the version shown in the API metadata.
PLATFORM_ALLOWED: dict[str, set[str]] = {"api": {"avanta_data"}}
# Third-party packages a layer must not use (the inner layers stay framework-free).
FORBIDDEN_THIRD_PARTY: dict[str, set[str]] = {
    "domain": {"httpx", "fastapi", "pydantic", "starlette", "structlog"},
    "application": {"httpx", "fastapi", "pydantic", "starlette"},
    "catalog": {"httpx", "fastapi", "pydantic", "starlette"},
    "infrastructure": {"fastapi", "starlette"},
}


def imported_modules(path: Path) -> set[str]:
    """Absolute module names imported by a source file."""
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            names.add(node.module)
    return names


def layer_files(layer: str) -> list[Path]:
    return sorted((ROOT / layer).rglob("*.py"))


@pytest.mark.parametrize("layer", sorted(ALLOWED))
def test_layers_only_import_inner_layers(layer):
    violations = []
    for path in layer_files(layer):
        for module in imported_modules(path):
            if module in PLATFORM_ALLOWED.get(layer, set()):
                continue
            if module == "avanta_data" or (
                module.startswith("avanta_data.") and not module.startswith(PACKAGE)
            ):
                violations.append(f"{path.name} -> {module} (outside the extraction layer)")
            elif module.startswith(PACKAGE + "."):
                target = module.removeprefix(PACKAGE + ".").split(".")[0]
                if target != layer and target not in ALLOWED[layer]:
                    violations.append(f"{path.name} -> {module}")
    assert not violations, f"{layer} breaks the dependency rule: {violations}"


@pytest.mark.parametrize("layer", sorted(FORBIDDEN_THIRD_PARTY))
def test_inner_layers_are_framework_free(layer):
    forbidden = FORBIDDEN_THIRD_PARTY[layer]
    used = {
        f"{path.name} -> {module}"
        for path in layer_files(layer)
        for module in imported_modules(path)
        if module.split(".")[0] in forbidden
    }
    assert not used, f"{layer} depends on frameworks: {sorted(used)}"


def test_every_module_belongs_to_a_known_layer():
    top_level = {p.name for p in ROOT.iterdir() if not p.name.startswith("__")}
    assert top_level <= {*ALLOWED, "config.py", "runtime.py"}, top_level
