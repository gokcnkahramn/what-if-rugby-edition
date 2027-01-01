"""Every name the code uses has to exist, also where no test gets to: moving a function to
another module easily leaves one behind that only some users would meet."""

import ast
import builtins
import importlib
import symtable
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILES = sorted(path for folder in ("rugby_sim", "scripts", "tests") for path in (ROOT / folder).rglob("*.py") if "__pycache__" not in path.parts)
OF_A_MODULE = {*dir(builtins), "__file__", "__name__", "__path__", "__doc__", "__package__"}


def _parts(table: symtable.SymbolTable):
    yield table
    for child in table.get_children():
        yield from _parts(child)


def _undefined(path: Path) -> set:
    module = symtable.symtable(path.read_text(encoding="utf-8"), str(path), "exec")
    known = OF_A_MODULE | {name.get_name() for name in module.get_symbols() if name.is_assigned() or name.is_imported()}
    used = {name.get_name() for part in _parts(module) for name in part.get_symbols() if name.is_referenced() and (name.is_global() or part is module)}
    return used - known


def test_no_name_is_undefined():
    found = {path.relative_to(ROOT).as_posix(): _undefined(path) for path in FILES}
    assert {path: names for path, names in found.items() if names} == {}


def _imports(path: Path):
    """(module, name) of every `from ... import ...` of the game's own code, wherever it stands."""
    package = path.relative_to(ROOT).with_suffix("").parts[:-1]
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom):
            inside = package[:len(package) - node.level + 1] if node.level else ()
            module = ".".join([*inside, *filter(None, [node.module])])
            if module.startswith("rugby_sim"):
                yield from ((module, name.name) for name in node.names)


def test_everything_imported_exists():
    missing = []
    for module, name in sorted({found for path in FILES for found in _imports(path)}):
        if not hasattr(importlib.import_module(module), name):
            try:
                importlib.import_module(f"{module}.{name}")
            except ModuleNotFoundError:
                missing.append(f"{module}.{name}")
    assert missing == []
