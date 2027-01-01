"""Keeps the code in small modules: a file may have at most 400 lines and a
function at most 60. What gets bigger is split, there are no exceptions."""

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAX_FILE_LINES = 400
MAX_FUNCTION_LINES = 60


def _source_files() -> list:
    app, tests = ROOT / "rugby_sim", ROOT / "tests"
    found = [p for pattern in ("*.py", "*.js", "*.css") for p in app.rglob(pattern)] + list(tests.rglob("*.py"))
    return sorted(p for p in found if "cache" not in p.parts and "__pycache__" not in p.parts)


def _python_functions(source: str):
    def walk(node, prefix):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                yield f"{prefix}{child.name}", child.end_lineno - child.lineno + 1
            elif isinstance(child, ast.ClassDef):
                yield from walk(child, f"{prefix}{child.name}.")

    yield from walk(ast.parse(source), "")


def _javascript_functions(source: str):
    """Top-level functions only: from the declaration to the first `}` that
    starts a line, which is how every script here is laid out."""
    lines = source.splitlines()
    for start, line in enumerate(lines):
        name = re.match(r"(?:export )?(?:async )?function (\w+)", line)
        if name:
            end = next((i for i in range(start, len(lines)) if lines[i].startswith("}")), start)
            yield name.group(1), end - start + 1


def test_files_and_functions_stay_small():
    too_big = []
    for path in _source_files():
        name, source = path.relative_to(ROOT).as_posix(), path.read_text(encoding="utf-8")
        lines = source.count("\n") + 1
        if lines > MAX_FILE_LINES:
            too_big.append(f"{name}: {lines} lines")
        finder = {".py": _python_functions, ".js": _javascript_functions}.get(path.suffix)
        too_big += [f"{name}::{function}: {length} lines" for function, length in (finder(source) if finder else ()) if length > MAX_FUNCTION_LINES]
    assert not too_big, "split these:\n" + "\n".join(too_big)
