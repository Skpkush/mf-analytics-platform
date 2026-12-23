"""Check that every name imported from this project still exists where it is imported from.

Some loaders can't be imported in tests because they need a database driver, so this reads the code.
"""

from __future__ import annotations

import ast
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
APP_DIR = PROJECT_ROOT / "streamlit"
ROOTS = {"scripts": PROJECT_ROOT, "utils": APP_DIR}


def _names(path: Path) -> set[str]:
    """Return the names a module defines or imports at any level."""
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.FunctionDef | ast.ClassDef):
            names.add(node.name)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            names.add(node.id)
        elif isinstance(node, ast.Import | ast.ImportFrom):
            names |= {alias.asname or alias.name for alias in node.names}
    return names


def test_internal_imports_exist() -> None:
    missing = []
    checked = 0
    for folder in (PROJECT_ROOT / "scripts", APP_DIR):
        for path in folder.rglob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if not isinstance(node, ast.ImportFrom) or not node.module:
                    continue
                parts = node.module.split(".")
                if parts[0] not in ROOTS:
                    continue
                target = ROOTS[parts[0]].joinpath(*parts)
                module = target.with_suffix(".py")
                for alias in node.names:
                    checked += 1
                    found = (
                        alias.name in _names(module)
                        if module.exists()
                        else (target / f"{alias.name}.py").exists()
                    )
                    if not found:
                        missing.append(f"{path.name}: {node.module}.{alias.name}")
    assert checked > 0
    assert missing == []
