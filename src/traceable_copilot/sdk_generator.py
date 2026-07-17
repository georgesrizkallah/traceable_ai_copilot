"""v0.12 SDK generator for contract-first integration."""

from __future__ import annotations

from pathlib import Path
from typing import Any

SDK_CODE = '''"""Generated minimal Python SDK for CodeTrace AI v0.12.

This client is intentionally dependency-light. It can run against the future HTTP
API, or be used in dry-run mode inside tests and notebooks.
"""

from __future__ import annotations

import json
import urllib.request
from dataclasses import dataclass
from typing import Any


class CodeTraceClientError(RuntimeError):
    pass


@dataclass(frozen=True)
class CodeTraceClient:
    base_url: str
    api_key: str | None = None
    timeout_seconds: float = 30.0

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def create_review(self, design: dict[str, Any], rulepack_id: str = "demo-v2") -> dict[str, Any]:
        payload = {"design": design, "rulepack_id": rulepack_id}
        return self._post("/v1/reviews", payload)

    def get_review(self, review_id: str) -> dict[str, Any]:
        return self._get(f"/v1/reviews/{review_id}")

    def list_findings(self, review_id: str, priority: str | None = None) -> dict[str, Any]:
        suffix = f"?priority={priority}" if priority else ""
        return self._get(f"/v1/reviews/{review_id}/findings{suffix}")

    def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        data = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(self.base_url.rstrip("/") + path, data=data, headers=self._headers(), method="POST")
        return self._send(request)

    def _get(self, path: str) -> dict[str, Any]:
        request = urllib.request.Request(self.base_url.rstrip("/") + path, headers=self._headers(), method="GET")
        return self._send(request)

    def _send(self, request: urllib.request.Request) -> dict[str, Any]:
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                return json.loads(response.read().decode("utf-8"))
        except Exception as exc:  # pragma: no cover - network path is integration-tested outside unit tests.
            raise CodeTraceClientError(str(exc)) from exc


def validate_review_response(payload: dict[str, Any]) -> bool:
    required = {"project", "summary", "findings", "review_manifest"}
    return required.issubset(payload.keys()) and isinstance(payload.get("findings"), list)
'''


def generate_python_sdk(out_path: str | Path) -> dict[str, Any]:
    p = Path(out_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(SDK_CODE, encoding="utf-8")
    lines = SDK_CODE.splitlines()
    return {
        "artifact": "python_sdk_v12",
        "path": str(p),
        "line_count": len(lines),
        "class_count": sum(1 for line in lines if line.startswith("class ") or line.startswith("@dataclass")),
        "methods": ["create_review", "get_review", "list_findings", "validate_review_response"],
        "dependency_profile": "standard_library_only",
        "status": "sdk_generated",
    }


def build_sdk_manifest(openapi_contract: dict[str, Any], out_path: str | Path) -> dict[str, Any]:
    generated = generate_python_sdk(out_path)
    paths = sorted((openapi_contract.get("paths") or {}).keys())
    supported = ["/v1/reviews", "/v1/reviews/{review_id}", "/v1/reviews/{review_id}/findings"]
    return {
        "artifact": "sdk_manifest_v12",
        "generated_sdk": generated,
        "contract_paths_seen": paths,
        "sdk_supported_paths": supported,
        "coverage_ratio": round(len([p for p in supported if p in paths]) / max(1, len(supported)), 3),
        "status": "sdk_contract_ready" if "/v1/reviews" in paths else "sdk_contract_incomplete",
    }
