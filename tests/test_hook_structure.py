"""Presupuesto de tamaño y complejidad del parser Bash del hook (F6, S41).

El audit 2026-12-03 midió `_bash_analysis` con complejidad 372 en 867 líneas. S41 sustituyó
esa máquina de estados por una gramática segura pequeña; el techo medido sigue igual:
ninguna función pasa de `MAX_COMPLEXITY` ramas ni de `MAX_LINES` líneas.
"""

import ast
from pathlib import Path

from cairn_mem.setup import CC_HOOK_ASSET

MAX_COMPLEXITY = 60
MAX_LINES = 160


def _complexity(node: ast.AST) -> int:
    score = 1
    for child in ast.walk(node):
        if child is node:
            continue
        if isinstance(
            child,
            (
                ast.If,
                ast.For,
                ast.While,
                ast.AsyncFor,
                ast.IfExp,
                ast.Assert,
                ast.ExceptHandler,
                ast.comprehension,
                ast.Match,
            ),
        ):
            score += 1
        elif isinstance(child, ast.BoolOp):
            score += len(child.values) - 1
    return score


def _functions() -> list[tuple[str, int, int]]:
    tree = ast.parse(Path(CC_HOOK_ASSET).read_text(encoding="utf-8"))
    return [
        (
            node.name,
            _complexity(node),
            (node.end_lineno or node.lineno) - node.lineno + 1,
        )
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]


def test_no_hook_function_exceeds_the_complexity_budget():
    offenders = [
        f"{name}: complexity {score}, {lines} lines"
        for name, score, lines in _functions()
        if score > MAX_COMPLEXITY or lines > MAX_LINES
    ]
    assert not offenders, "\n".join(offenders)


def test_bash_parser_is_split_into_named_units():
    names = {name for name, _, _ in _functions()}
    assert {
        "_bash_save",
        "_split_commands",
        "_strip_command_prefixes",
        "_cairn_save_segment",
        "_segment_save",
        "_saving_substitution",
        "_personal_option",
        "_cairn_dir_override",
    } <= names
