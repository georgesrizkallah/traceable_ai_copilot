"""A declarative rule language for authoring compliance checks (CodeTrace-RL).

Hardcoding every check in Python does not scale to a real, multi-jurisdiction code
base: the people who know the codes are not the people who write the engine. This
module implements a small but real domain-specific language so a domain expert can
author a rule as data, and the engine compiles and runs it deterministically.

A rule reads, for example:

    rule MIN-HABITABLE-AREA:
        scope room
        applies when room.use in ["bedroom", "living", "habitable"]
        require room.area_m2 >= 7.0
        clause "DEMO-ARCH-AREA-1"
        basis code
        severity fail
        message "Habitable room area below the 7.0 m^2 minimum."

The implementation is a complete little language pipeline: a tokeniser, a
recursive-descent / precedence-climbing expression parser producing an AST, a
static field/operator validator, and a tree-walking evaluator that runs a compiled
rule over the entities of a design and emits findings in the engine's schema.
Authoring rules as data — rather than code — is what lets the knowledge base grow
to thousands of provisions across jurisdictions without touching the engine.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Any, Callable

# --------------------------------------------------------------------------- lexer
_TOKEN_SPEC = [
    ("NUMBER", r"\d+\.\d+|\d+"),
    ("STRING", r'"[^"]*"'),
    ("OP", r"<=|>=|==|!=|<|>|\+|\-|\*|/"),
    ("LBRACK", r"\["), ("RBRACK", r"\]"),
    ("LPAREN", r"\("), ("RPAREN", r"\)"),
    ("COMMA", r","), ("DOT", r"\."), ("COLON", r":"),
    ("NAME", r"[A-Za-z_][A-Za-z0-9_\-]*"),
    ("WS", r"[ \t]+"),
    ("NL", r"\n"),
]
_MASTER = re.compile("|".join(f"(?P<{n}>{p})" for n, p in _TOKEN_SPEC))
_KEYWORDS = {"and", "or", "not", "in", "true", "false", "rule", "scope", "applies",
             "when", "require", "clause", "basis", "severity", "message", "priority"}


@dataclass
class Token:
    kind: str
    value: str
    pos: int


def tokenize(src: str) -> list[Token]:
    out: list[Token] = []
    for m in _MASTER.finditer(src):
        kind = m.lastgroup
        val = m.group()
        if kind == "WS":
            continue
        if kind == "NAME" and val in _KEYWORDS:
            kind = val.upper()
        out.append(Token(kind, val, m.start()))
    out.append(Token("EOF", "", len(src)))
    return out


class DSLError(ValueError):
    pass


# --------------------------------------------------------------------------- AST
@dataclass
class Node:
    pass


@dataclass
class Lit(Node):
    value: Any


@dataclass
class ListLit(Node):
    items: list[Node]


@dataclass
class FieldRef(Node):
    path: tuple[str, ...]


@dataclass
class BinOp(Node):
    op: str
    left: Node
    right: Node


@dataclass
class UnOp(Node):
    op: str
    operand: Node


# --------------------------------------------------------------------------- parser
_COMPARISON = {"<", ">", "<=", ">=", "==", "!="}


class Parser:
    """Precedence-climbing expression parser over the token stream."""

    def __init__(self, tokens: list[Token]):
        self.toks = [t for t in tokens if t.kind != "NL"]
        self.i = 0

    def peek(self) -> Token:
        return self.toks[self.i]

    def next(self) -> Token:
        t = self.toks[self.i]; self.i += 1; return t

    def expect(self, kind: str) -> Token:
        t = self.next()
        if t.kind != kind:
            raise DSLError(f"expected {kind}, got {t.kind} '{t.value}' at {t.pos}")
        return t

    def parse_expr(self) -> Node:
        return self._or()

    def _or(self) -> Node:
        node = self._and()
        while self.peek().kind == "OR":
            self.next(); node = BinOp("or", node, self._and())
        return node

    def _and(self) -> Node:
        node = self._not()
        while self.peek().kind == "AND":
            self.next(); node = BinOp("and", node, self._not())
        return node

    def _not(self) -> Node:
        if self.peek().kind == "NOT":
            self.next(); return UnOp("not", self._not())
        return self._comparison()

    def _comparison(self) -> Node:
        node = self._additive()
        t = self.peek()
        if t.kind == "OP" and t.value in _COMPARISON:
            self.next(); return BinOp(t.value, node, self._additive())
        if t.kind == "IN":
            self.next(); return BinOp("in", node, self._additive())
        return node

    def _additive(self) -> Node:
        node = self._multiplicative()
        while self.peek().kind == "OP" and self.peek().value in {"+", "-"}:
            op = self.next().value; node = BinOp(op, node, self._multiplicative())
        return node

    def _multiplicative(self) -> Node:
        node = self._primary()
        while self.peek().kind == "OP" and self.peek().value in {"*", "/"}:
            op = self.next().value; node = BinOp(op, node, self._primary())
        return node

    def _primary(self) -> Node:
        t = self.peek()
        if t.kind == "LPAREN":
            self.next(); node = self.parse_expr(); self.expect("RPAREN"); return node
        if t.kind == "NUMBER":
            self.next(); return Lit(float(t.value) if "." in t.value else int(t.value))
        if t.kind == "STRING":
            self.next(); return Lit(t.value[1:-1])
        if t.kind in ("TRUE", "FALSE"):
            self.next(); return Lit(t.kind == "TRUE")
        if t.kind == "LBRACK":
            self.next(); items = []
            while self.peek().kind != "RBRACK":
                items.append(self.parse_expr())
                if self.peek().kind == "COMMA":
                    self.next()
            self.expect("RBRACK"); return ListLit(items)
        if t.kind == "NAME":
            parts = [self.next().value]
            while self.peek().kind == "DOT":
                self.next(); parts.append(self.expect("NAME").value)
            return FieldRef(tuple(parts))
        raise DSLError(f"unexpected token {t.kind} '{t.value}' at {t.pos}")


# --------------------------------------------------------------------------- evaluator
def _resolve(path: tuple[str, ...], ctx: dict[str, Any]) -> Any:
    cur: Any = ctx
    for p in path:
        if isinstance(cur, dict):
            cur = cur.get(p)
        else:
            cur = getattr(cur, p, None)
        if cur is None:
            return None
    return cur


def evaluate(node: Node, ctx: dict[str, Any]) -> Any:
    if isinstance(node, Lit):
        return node.value
    if isinstance(node, ListLit):
        return [evaluate(i, ctx) for i in node.items]
    if isinstance(node, FieldRef):
        return _resolve(node.path, ctx)
    if isinstance(node, UnOp):
        return not _truthy(evaluate(node.operand, ctx))
    if isinstance(node, BinOp):
        if node.op == "and":
            return _truthy(evaluate(node.left, ctx)) and _truthy(evaluate(node.right, ctx))
        if node.op == "or":
            return _truthy(evaluate(node.left, ctx)) or _truthy(evaluate(node.right, ctx))
        left = evaluate(node.left, ctx); right = evaluate(node.right, ctx)
        if node.op == "in":
            try:
                return left in (right or [])
            except TypeError:
                return False
        if left is None or right is None:
            return None if node.op in {"+", "-", "*", "/"} else False
        return _apply(node.op, left, right)
    raise DSLError(f"cannot evaluate node {type(node).__name__}")


def _truthy(v: Any) -> bool:
    return bool(v)


def _apply(op: str, a: Any, b: Any) -> Any:
    try:
        return {
            "<": a < b, ">": a > b, "<=": a <= b, ">=": a >= b,
            "==": a == b, "!=": a != b,
            "+": a + b, "-": a - b, "*": a * b, "/": (a / b if b else None),
        }[op]
    except TypeError:
        return False


# --------------------------------------------------------------------------- rule model
@dataclass
class CompiledRule:
    rule_id: str
    scope: str                       # entity collection: room / door / member / project
    applies: Node | None
    require: Node
    clause: str
    basis: str
    severity: str
    message: str
    priority: str = "P2"
    source: str = ""

    def fingerprint(self) -> str:
        return hashlib.sha256((self.source or self.rule_id).encode()).hexdigest()[:16]


_BLOCK_RE = re.compile(r"rule\s+([A-Za-z0-9_\-]+)\s*:(.*?)(?=\nrule\s|\Z)", re.S)


def parse_rules(text: str) -> list[CompiledRule]:
    """Parse a .rules document into compiled rules."""
    rules: list[CompiledRule] = []
    for m in _BLOCK_RE.finditer(text):
        rid = m.group(1)
        body = m.group(2)
        fields = _parse_block_fields(body)
        applies_src = fields.get("applies")
        require_src = fields.get("require")
        if not require_src:
            raise DSLError(f"rule {rid}: missing 'require'")
        applies_ast = Parser(tokenize(applies_src)).parse_expr() if applies_src else None
        require_ast = Parser(tokenize(require_src)).parse_expr()
        rules.append(CompiledRule(
            rule_id=rid,
            scope=fields.get("scope", "room").strip(),
            applies=applies_ast,
            require=require_ast,
            clause=fields.get("clause", "").strip().strip('"'),
            basis=fields.get("basis", "code").strip(),
            severity=fields.get("severity", "fail").strip(),
            message=fields.get("message", "").strip().strip('"'),
            priority=fields.get("priority", "P2").strip(),
            source=m.group(0).strip(),
        ))
    return rules


def _parse_block_fields(body: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    for raw in body.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("applies when "):
            fields["applies"] = line[len("applies when "):].strip()
        elif line.startswith("require "):
            fields["require"] = line[len("require "):].strip()
        elif line.startswith("scope "):
            fields["scope"] = line[len("scope "):].strip()
        elif line.startswith("clause "):
            fields["clause"] = line[len("clause "):].strip()
        elif line.startswith("basis "):
            fields["basis"] = line[len("basis "):].strip()
        elif line.startswith("severity "):
            fields["severity"] = line[len("severity "):].strip()
        elif line.startswith("priority "):
            fields["priority"] = line[len("priority "):].strip()
        elif line.startswith("message "):
            fields["message"] = line[len("message "):].strip()
    return fields


_SCOPE_KEY = {"room": "rooms", "door": "doors", "member": "members",
              "corridor": "corridors", "exit": "exits"}


def validate_rule(rule: CompiledRule) -> list[str]:
    """Static checks: known scope, severity, parseable expressions, referenced root matches scope."""
    problems = []
    if rule.scope not in _SCOPE_KEY and rule.scope != "project":
        problems.append(f"{rule.rule_id}: unknown scope '{rule.scope}'")
    if rule.severity not in {"fail", "warning", "info", "pass"}:
        problems.append(f"{rule.rule_id}: invalid severity '{rule.severity}'")
    for nm, ast in (("applies", rule.applies), ("require", rule.require)):
        for ref in _field_roots(ast):
            if ref not in {rule.scope, "project"}:
                problems.append(f"{rule.rule_id}: {nm} references '{ref}' but scope is '{rule.scope}'")
    return problems


def _field_roots(node: Node | None) -> set[str]:
    roots: set[str] = set()
    if node is None:
        return roots
    if isinstance(node, FieldRef):
        roots.add(node.path[0])
    elif isinstance(node, BinOp):
        roots |= _field_roots(node.left) | _field_roots(node.right)
    elif isinstance(node, UnOp):
        roots |= _field_roots(node.operand)
    elif isinstance(node, ListLit):
        for it in node.items:
            roots |= _field_roots(it)
    return roots


def run_dsl_rules(design: dict[str, Any], rules: list[CompiledRule]) -> list[dict[str, Any]]:
    """Evaluate compiled rules over a design, producing findings in the engine schema."""
    project = design.get("project", {})
    findings: list[dict[str, Any]] = []
    idx = 1
    for rule in rules:
        if rule.scope == "project":
            entities = [(None, project)]
        else:
            entities = [(e.get("id"), e) for e in design.get(_SCOPE_KEY.get(rule.scope, ""), [])]
        for eid, entity in entities:
            ctx = {rule.scope: entity, "project": project}
            if rule.applies is not None and not _truthy(evaluate(rule.applies, ctx)):
                continue
            ok = evaluate(rule.require, ctx)
            if ok is None:                       # required field absent -> not applicable
                continue
            status = "pass" if _truthy(ok) else rule.severity
            findings.append(_to_finding(rule, eid, status, ctx, idx))
            idx += 1
    return findings


def _to_finding(rule: CompiledRule, eid, status, ctx, idx) -> dict[str, Any]:
    msg = _interpolate(rule.message, ctx)
    sev = {"fail": 1.0, "warning": 0.5, "info": 0.15, "pass": 0.0}.get(status, 0.3)
    f = {
        "finding_id": f"DSL-{idx:03d}", "rule_id": rule.rule_id, "rule_name": rule.rule_id,
        "check_type": rule.rule_id, "discipline": "architectural", "basis": rule.basis,
        "clause_reference": rule.clause, "status": status, "severity": status,
        "priority": rule.priority, "message": msg, "authored_in_dsl": True,
        "rule_fingerprint": rule.fingerprint(),
        "element": {"type": rule.scope, "id": eid} if eid else {"type": rule.scope},
        "risk_weight": 80, "risk_score": round(80 * sev, 1), "suggested_actions": [],
    }
    f["evidence_hash"] = hashlib.sha256(
        f"{rule.rule_id}|{eid}|{status}|{rule.fingerprint()}".encode()).hexdigest()[:16]
    return f


def _interpolate(template: str, ctx: dict[str, Any]) -> str:
    def repl(m):
        path = tuple(m.group(1).split("."))
        val = _resolve(path, ctx)
        return str(round(val, 2) if isinstance(val, float) else val)
    return re.sub(r"\{([A-Za-z0-9_.]+)\}", repl, template)


def compile_and_run(text: str, design: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
    rules = parse_rules(text)
    problems = []
    for r in rules:
        problems.extend(validate_rule(r))
    findings = run_dsl_rules(design, rules)
    return findings, problems
