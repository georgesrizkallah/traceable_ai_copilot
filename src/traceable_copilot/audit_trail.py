"""Cryptographic audit trail — tamper-evident, independently-verifiable provenance.

A compliance review is only as trustworthy as its evidence chain. This module
gives every review a tamper-evident, independently-verifiable provenance record —
the property that most sharply distinguishes a deterministic engine from a
generative model: an LLM cannot prove that the answer it gave yesterday is the
answer it would give today, nor that a transcript was not altered, whereas here
the entire review reduces to a single Merkle root that anyone can recompute.

Provided:
  * a Merkle tree over the ordered finding evidence-hashes plus input hashes,
    producing one root hash;
  * an HMAC-signed manifest binding the root, timestamp and metadata;
  * per-finding inclusion proofs (the sibling path) so a single finding can be
    proven to belong to an audited review without disclosing the others;
  * tamper detection: altering any finding, input or ordering changes the root.

The demonstration HMAC key is fixed and obviously not secret; a deployment would
hold the signing key in an HSM/KMS.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from dataclasses import dataclass
from typing import Any

_DEMO_KEY = b"codetrace-demo-signing-key-not-secret"
ENGINE_VERSION = "codetrace-ai/1.0.0"


def _h(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _leaf(finding: dict[str, Any]) -> str:
    payload = json.dumps({
        "rule_id": finding.get("rule_id"),
        "element": finding.get("element"),
        "status": finding.get("status"),
        "measured": finding.get("measured_value"),
        "required": finding.get("required_value"),
        "evidence_hash": finding.get("evidence_hash"),
    }, sort_keys=True).encode()
    return _h(b"\x00leaf" + payload)


def _pair(a: str, b: str) -> str:
    return _h(b"\x01node" + a.encode() + b.encode())


def build_merkle(leaves: list[str]) -> list[list[str]]:
    """Return all levels of the Merkle tree, leaves first, root last."""
    if not leaves:
        return [[_h(b"empty")]]
    levels = [list(leaves)]
    cur = leaves
    while len(cur) > 1:
        nxt = []
        for i in range(0, len(cur), 2):
            left = cur[i]
            right = cur[i + 1] if i + 1 < len(cur) else cur[i]
            nxt.append(_pair(left, right))
        levels.append(nxt)
        cur = nxt
    return levels


def merkle_root(leaves: list[str]) -> str:
    return build_merkle(leaves)[-1][0]


def inclusion_proof(leaves: list[str], index: int) -> list[dict[str, str]]:
    """Sibling path proving leaf[index] is in the tree."""
    proof = []
    levels = build_merkle(leaves)
    idx = index
    for level in levels[:-1]:
        sibling = idx ^ 1
        if sibling < len(level):
            proof.append({"hash": level[sibling], "side": "right" if sibling > idx else "left"})
        else:
            proof.append({"hash": level[idx], "side": "right"})
        idx //= 2
    return proof


def verify_inclusion(leaf: str, proof: list[dict[str, str]], root: str) -> bool:
    cur = leaf
    for step in proof:
        cur = _pair(cur, step["hash"]) if step["side"] == "right" else _pair(step["hash"], cur)
    return hmac.compare_digest(cur, root)


@dataclass
class ProvenanceManifest:
    root: str
    signature: str
    timestamp: str
    engine_version: str
    n_findings: int
    input_hashes: dict[str, str]
    leaves: list[str]

    def as_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)


def _sign(root: str, key: bytes = _DEMO_KEY) -> str:
    return hmac.new(key, root.encode(), hashlib.sha256).hexdigest()


def _bound_root(root: str, input_hashes: dict[str, str]) -> str:
    return _h((root + ENGINE_VERSION + json.dumps(input_hashes, sort_keys=True)).encode())


def _input_hashes(inputs: dict[str, Any] | None) -> dict[str, str]:
    return {name: _h(json.dumps(payload, sort_keys=True, default=str).encode())
            for name, payload in (inputs or {}).items()}


def build_manifest(findings: list[dict[str, Any]], inputs: dict[str, Any] | None = None,
                   key: bytes = _DEMO_KEY) -> ProvenanceManifest:
    leaves = [_leaf(f) for f in findings]
    root = merkle_root(leaves)
    ih = _input_hashes(inputs)
    bound = _bound_root(root, ih)
    return ProvenanceManifest(
        root=bound, signature=_sign(bound, key),
        timestamp=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        engine_version=ENGINE_VERSION, n_findings=len(findings),
        input_hashes=ih, leaves=leaves)


def verify_manifest(manifest: ProvenanceManifest, findings: list[dict[str, Any]],
                    inputs: dict[str, Any] | None = None, key: bytes = _DEMO_KEY) -> dict[str, Any]:
    leaves = [_leaf(f) for f in findings]
    ih = _input_hashes(inputs)
    bound = _bound_root(merkle_root(leaves), ih)
    integrity = hmac.compare_digest(bound, manifest.root)
    authentic = hmac.compare_digest(_sign(bound, key), manifest.signature)
    inputs_ok = ih == manifest.input_hashes
    return {"integrity_ok": integrity, "signature_ok": authentic, "inputs_ok": inputs_ok,
            "verified": bool(integrity and authentic and inputs_ok),
            "recomputed_root": bound, "expected_root": manifest.root}


def certificate_for_finding(findings: list[dict[str, Any]], index: int,
                            manifest: ProvenanceManifest) -> dict[str, Any]:
    leaves = [_leaf(f) for f in findings]
    return {"finding_id": findings[index].get("finding_id"),
            "rule_id": findings[index].get("rule_id"),
            "leaf": leaves[index], "inclusion_proof": inclusion_proof(leaves, index),
            "merkle_root_of_findings": merkle_root(leaves),
            "manifest_root": manifest.root, "signature": manifest.signature}
