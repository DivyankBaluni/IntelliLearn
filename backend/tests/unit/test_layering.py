"""AST import-layering test enforcing docs/02_ARCHITECTURE.md §5–7 boundaries (T-502)."""

import ast
from pathlib import Path

_APP_ROOT = Path(__file__).resolve().parents[2] / "app"


def _imports_in_file(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
    return found


def test_module_layering_boundaries() -> None:
    violations: list[str] = []

    for py_file in _APP_ROOT.rglob("*.py"):
        rel = py_file.relative_to(_APP_ROOT).as_posix()
        imports = _imports_in_file(py_file)

        # 1. core/ must not depend on routers, workflows, rag, or ml (except sanctioned core hooks)
        if rel.startswith("core/"):
            for imp in imports:
                if imp.startswith(("app.ai", "app.rag", "app.ml", "app.modules.")) and not (
                    (rel == "core/events.py" and imp == "app.modules.analytics.models")
                    or (
                        rel == "core/security.py"
                        and imp in {"app.modules.users.models", "app.modules.users.service"}
                    )
                ):
                    violations.append(f"{rel} imports forbidden {imp}")

        # 2. ai/ and rag/ and ml/ must never import FastAPI or module routers/services
        if rel.startswith(("ai/", "rag/", "ml/")):
            for imp in imports:
                if imp == "fastapi" or imp.startswith("fastapi."):
                    violations.append(f"{rel} imports web framework {imp}")
                if imp.startswith("app.modules.") and (
                    imp.endswith(".router") or imp.endswith(".service")
                ):
                    violations.append(f"{rel} imports module layer {imp}")

        # 3. Module routers must not import other modules' routers or services directly
        if rel.startswith("modules/") and rel.endswith("/router.py"):
            mod_name = rel.split("/")[1]
            for imp in imports:
                if imp.startswith("app.modules."):
                    parts = imp.split(".")
                    if (
                        len(parts) >= 3
                        and parts[2] != mod_name
                        and parts[-1] in {"router", "service"}
                    ):
                        violations.append(f"{rel} crosses module boundary via {imp}")

    assert not violations, "Layering violations:\n" + "\n".join(violations)
