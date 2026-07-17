"""Safe policy-expression VM for v0.10 rulepack experiments.

This is intentionally not Python ``eval``.  It accepts a tiny expression subset
that is useful for compliance rules and static analysis: booleans, comparisons,
arithmetic, names from a provided context, and a few safe built-ins.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from typing import Any


class PolicyExpressionError(ValueError):
    """Raised when a policy expression is unsafe or unsupported."""


_ALLOWED_NODES = {
    ast.Expression,
    ast.BoolOp,
    ast.UnaryOp,
    ast.BinOp,
    ast.Compare,
    ast.Name,
    ast.Load,
    ast.Constant,
    ast.And,
    ast.Or,
    ast.Not,
    ast.Add,
    ast.Sub,
    ast.Mult,
    ast.Div,
    ast.Mod,
    ast.Pow,
    ast.USub,
    ast.Eq,
    ast.NotEq,
    ast.Lt,
    ast.LtE,
    ast.Gt,
    ast.GtE,
    ast.In,
    ast.NotIn,
    ast.Call,
}

_SAFE_FUNCTIONS = {
    "min": min,
    "max": max,
    "abs": abs,
    "round": round,
    "exists": lambda value: value is not None,
}


@dataclass(frozen=True)
class CompiledPolicy:
    expression: str
    required_names: tuple[str, ...]
    ast_depth: int
    node_count: int

    def evaluate(self, context: dict[str, Any]) -> Any:
        return evaluate_expression(self.expression, context)


def compile_policy(expression: str) -> CompiledPolicy:
    tree = ast.parse(expression, mode="eval")
    _validate_tree(tree)
    names = sorted({node.id for node in ast.walk(tree) if isinstance(node, ast.Name) and node.id not in _SAFE_FUNCTIONS})
    return CompiledPolicy(
        expression=expression,
        required_names=tuple(names),
        ast_depth=_depth(tree),
        node_count=sum(1 for _ in ast.walk(tree)),
    )


def static_analyze_policies(policies: list[dict[str, Any]]) -> dict[str, Any]:
    diagnostics = []
    compiled_count = 0
    for policy in policies:
        expression = str(policy.get("expression", ""))
        try:
            compiled = compile_policy(expression)
            compiled_count += 1
            diagnostics.append({
                "policy_id": policy.get("policy_id"),
                "status": "compiled",
                "required_names": list(compiled.required_names),
                "ast_depth": compiled.ast_depth,
                "node_count": compiled.node_count,
            })
        except Exception as exc:  # noqa: BLE001 - returned as diagnostics on purpose
            diagnostics.append({"policy_id": policy.get("policy_id"), "status": "rejected", "error": str(exc)})
    return {
        "vm_version": "v0.10-safe-policy-vm",
        "policy_count": len(policies),
        "compiled_count": compiled_count,
        "rejected_count": len(policies) - compiled_count,
        "diagnostics": diagnostics,
    }


def evaluate_expression(expression: str, context: dict[str, Any]) -> Any:
    tree = ast.parse(expression, mode="eval")
    _validate_tree(tree)
    return _eval(tree.body, dict(context))


def _validate_tree(tree: ast.AST) -> None:
    for node in ast.walk(tree):
        if type(node) not in _ALLOWED_NODES:
            raise PolicyExpressionError(f"Unsupported policy expression node: {type(node).__name__}")
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in _SAFE_FUNCTIONS:
                raise PolicyExpressionError("Only whitelisted function calls are allowed")


def _depth(node: ast.AST) -> int:
    children = list(ast.iter_child_nodes(node))
    if not children:
        return 1
    return 1 + max(_depth(child) for child in children)


def _eval(node: ast.AST, context: dict[str, Any]) -> Any:
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        if node.id in context:
            return context[node.id]
        if node.id in _SAFE_FUNCTIONS:
            return _SAFE_FUNCTIONS[node.id]
        raise PolicyExpressionError(f"Missing variable in policy context: {node.id}")
    if isinstance(node, ast.BoolOp):
        values = [_eval(value, context) for value in node.values]
        if isinstance(node.op, ast.And):
            return all(values)
        if isinstance(node.op, ast.Or):
            return any(values)
    if isinstance(node, ast.UnaryOp):
        value = _eval(node.operand, context)
        if isinstance(node.op, ast.Not):
            return not value
        if isinstance(node.op, ast.USub):
            return -value
    if isinstance(node, ast.BinOp):
        left = _eval(node.left, context)
        right = _eval(node.right, context)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            return left / right
        if isinstance(node.op, ast.Mod):
            return left % right
        if isinstance(node.op, ast.Pow):
            return left**right
    if isinstance(node, ast.Compare):
        left = _eval(node.left, context)
        for op, comparator in zip(node.ops, node.comparators):
            right = _eval(comparator, context)
            if isinstance(op, ast.Eq) and not (left == right):
                return False
            if isinstance(op, ast.NotEq) and not (left != right):
                return False
            if isinstance(op, ast.Lt) and not (left < right):
                return False
            if isinstance(op, ast.LtE) and not (left <= right):
                return False
            if isinstance(op, ast.Gt) and not (left > right):
                return False
            if isinstance(op, ast.GtE) and not (left >= right):
                return False
            if isinstance(op, ast.In) and not (left in right):
                return False
            if isinstance(op, ast.NotIn) and not (left not in right):
                return False
            left = right
        return True
    if isinstance(node, ast.Call):
        func = _eval(node.func, context)
        args = [_eval(arg, context) for arg in node.args]
        return func(*args)
    raise PolicyExpressionError(f"Unsupported expression branch: {type(node).__name__}")
