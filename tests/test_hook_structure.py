"""Presupuesto de tamaño y complejidad del parser Bash del hook (F6).

El audit 2026-12-03 midió `_bash_analysis` con complejidad 372 en 867 líneas, frente a 29
del siguiente. El parser vive dentro de un asset que se instala tal cual, así que la única
forma de que no vuelva a crecer como un bloque es un techo medido: ninguna función pasa de
`MAX_COMPLEXITY` ramas ni de `MAX_LINES` líneas.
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
        "_bash_analysis",
        "_process_segment",
        "_command",
        "_cairn_facts",
        "_uv_facts",
        "_apply_cairn_scope",
        "_apply_uv_scope",
        "_apply_control_flow",
        "_resolve_save",
        "_arbitrate",
        "_finish_statement",
        "_finish_pipeline",
        "_verdict",
    } <= names
