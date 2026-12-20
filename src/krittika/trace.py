"""Python AST call-graph and reference tracer for krittika trace."""

from __future__ import annotations

import argparse
import ast
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_SKIP_DIRS = frozenset(
    {
        ".git",
        ".venv",
        "venv",
        "__pycache__",
        ".pytest_cache",
        ".ruff_cache",
        ".mypy_cache",
        ".nox",
        ".eggs",
        "node_modules",
        "site-packages",
        ".tox",
        "build",
        "dist",
    }
)


def _format_rel_path(path: Path, repo_dir: Path) -> str:
    """Return path relative to repo_dir when possible, else POSIX string."""
    try:
        return path.resolve().relative_to(repo_dir.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def _dotted_name(node: ast.AST) -> str:
    """Extract a dotted name from an AST call target."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        prefix = _dotted_name(node.value)
        return f"{prefix}.{node.attr}" if prefix else node.attr
    if hasattr(ast, "unparse"):
        return ast.unparse(node)
    return type(node).__name__


def _find_definition(
    tree: ast.AST,
    symbol: str,
    rel_file: str,
) -> Tuple[Optional[ast.AST], Optional[Dict[str, Any]]]:
    """Locate the AST node and metadata for symbol in tree."""
    parts = symbol.split(".")
    if len(parts) == 2:
        class_name, method_name = parts
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef) and node.name == class_name:
                for child in node.body:
                    if (
                        isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
                        and child.name == method_name
                    ):
                        kind = "async_function" if isinstance(child, ast.AsyncFunctionDef) else "function"
                        return child, {
                            "file": rel_file,
                            "line": child.lineno,
                            "end_line": getattr(child, "end_lineno", child.lineno),
                            "kind": kind,
                            "symbol": symbol,
                            "location": f"{rel_file}:{child.lineno}",
                        }
        return None, None

    target = parts[-1]
    if isinstance(tree, ast.Module):
        for node in tree.body:
            if (
                isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                and node.name == target
            ):
                kind = (
                    "class"
                    if isinstance(node, ast.ClassDef)
                    else ("async_function" if isinstance(node, ast.AsyncFunctionDef) else "function")
                )
                return node, {
                    "file": rel_file,
                    "line": node.lineno,
                    "end_line": getattr(node, "end_lineno", node.lineno),
                    "kind": kind,
                    "symbol": symbol,
                    "location": f"{rel_file}:{node.lineno}",
                }

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name == target:
            kind = (
                "class"
                if isinstance(node, ast.ClassDef)
                else ("async_function" if isinstance(node, ast.AsyncFunctionDef) else "function")
            )
            return node, {
                "file": rel_file,
                "line": node.lineno,
                "end_line": getattr(node, "end_lineno", node.lineno),
                "kind": kind,
                "symbol": symbol,
                "location": f"{rel_file}:{node.lineno}",
            }

    return None, None


def _extract_calls(def_node: ast.AST, rel_file: str) -> List[Dict[str, Any]]:
    """Extract all call sites inside def_node ordered by line and column."""
    calls: List[Tuple[int, int, str]] = []
    for node in ast.walk(def_node):
        if isinstance(node, ast.Call):
            callee = _dotted_name(node.func)
            calls.append((node.lineno, node.col_offset, callee))
    calls.sort(key=lambda item: (item[0], item[1], item[2]))
    return [
        {
            "callee": callee,
            "file": rel_file,
            "line": line,
            "location": f"{rel_file}:{line}",
        }
        for line, _col, callee in calls
    ]


def _iter_python_files(repo_dir: Path) -> List[Path]:
    """Return sorted Python files under repo_dir, skipping cache/VCS directories."""
    py_files: List[Path] = []
    for root, dirs, files in os.walk(repo_dir):
        dirs[:] = sorted(d for d in dirs if d not in _SKIP_DIRS and not d.endswith(".egg-info"))
        for filename in sorted(files):
            if filename.endswith(".py"):
                py_files.append(Path(root) / filename)
    return py_files


def _collect_references(
    repo_dir: Path,
    symbol: str,
    def_file: str,
    def_line: Optional[int],
) -> List[Dict[str, Any]]:
    """Find all AST references to symbol across Python files in repo_dir."""
    target_name = symbol.split(".")[-1]
    references: List[Dict[str, Any]] = []

    for py_file in _iter_python_files(repo_dir):
        try:
            source = py_file.read_text(encoding="utf-8")
            if target_name not in source:
                continue
            tree = ast.parse(source, filename=str(py_file))
        except (OSError, UnicodeDecodeError, SyntaxError):
            continue

        rel_path = _format_rel_path(py_file, repo_dir)
        call_func_ids = {id(node.func) for node in ast.walk(tree) if isinstance(node, ast.Call)}

        for node in ast.walk(tree):
            kind: Optional[str] = None
            if isinstance(node, ast.Name) and node.id == target_name:
                kind = "call" if id(node) in call_func_ids else "name"
            elif isinstance(node, ast.Attribute) and node.attr == target_name:
                kind = "call" if id(node) in call_func_ids else "attribute"
            elif isinstance(node, ast.ImportFrom):
                if any(alias.name == target_name for alias in node.names):
                    kind = "import"
            elif isinstance(node, ast.Import):
                if any(alias.name.split(".")[-1] == target_name for alias in node.names):
                    kind = "import"

            if kind is None:
                continue
            if def_line is not None and rel_path == def_file and node.lineno == def_line:
                continue

            references.append(
                {
                    "file": rel_path,
                    "line": node.lineno,
                    "col": getattr(node, "col_offset", 0),
                    "kind": kind,
                    "location": f"{rel_path}:{node.lineno}",
                }
            )

    references.sort(key=lambda item: (item["file"], item["line"], item["col"], item["kind"]))
    return references


def run_trace(args: argparse.Namespace) -> int:
    """Execute `krittika trace` and print JSON call-graph and reference data."""
    repo_dir = args.repo_dir.resolve()
    target_file = args.file if args.file.is_absolute() else (repo_dir / args.file)
    if not target_file.exists() and args.file.exists():
        target_file = args.file.resolve()

    if not target_file.is_file():
        print(
            json.dumps(
                {
                    "passed": False,
                    "error": f"Target file not found: {target_file}",
                },
                indent=2,
            )
        )
        return 2

    try:
        source = target_file.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(target_file))
    except (OSError, UnicodeDecodeError, SyntaxError) as exc:
        print(
            json.dumps(
                {
                    "passed": False,
                    "error": f"Failed to parse {target_file}: {exc}",
                },
                indent=2,
            )
        )
        return 2

    rel_file = _format_rel_path(target_file, repo_dir)
    def_node, definition = _find_definition(tree, args.symbol, rel_file)
    calls = _extract_calls(def_node, rel_file) if def_node is not None else []
    def_line = definition["line"] if definition is not None else None
    references = _collect_references(repo_dir, args.symbol, rel_file, def_line)

    payload: Dict[str, Any] = {
        "file": rel_file,
        "symbol": args.symbol,
        "repo_dir": str(repo_dir),
        "definition": definition,
        "calls": calls,
        "references": references,
    }
    print(json.dumps(payload, indent=2))
    return 0
