"""Drawing Intelligence Layer — raster, OCR, symbols, scale, anchors, and
drawing-level diff, built to make the product more trustworthy, not more
magical.

Boundary statement, up front: nothing in this module performs computer-vision
recognition it cannot defend. Vector text is extracted deterministically with
positional anchors (pdfplumber). Raster pages are **classified and refused**
unless an optional OCR dependency is present AND its per-word confidence
clears a threshold — otherwise the page yields a fail-closed record, never a
guessed model. Symbol "recognition" is an honest semi-automatic workflow: a
human tags a label pattern once (the registry), subsequent textual matches
are **candidates requiring confirmation** through the existing extraction
ledger, and nothing a human has not confirmed is ever treated as certain.

The layer plugs into machinery that already exists rather than duplicating
it: candidates enter `extraction_confidence.py`'s ledger (source, method,
grade, confirm/reject/modify with genuine re-run); scale uncertainty enters
the assumption register; the geometric diff feeds `revision_delta.py`'s
disappearance classification with the one distinction the finding-level diff
could not make alone — an element deleted by the designer versus an element
the current extraction simply failed to read.

Scale gating (the item with teeth): dimensional conclusions are only as good
as the scale they assume. `scale_state` on the design records where the
scale came from — `structured` (JSON case: dimensions are data, not measured
from a drawing), `manual` (the reviewer supplied or confirmed it),
`detected` (a scale statement or title-block entry was text-extracted:
candidate, unconfirmed), or `unconfirmed` (nothing). Unless the state is
structured or manual, every dimensional finding is downgraded, labelled
non-final, and a DRW-SCALE-UNCONFIRMED finding (High, missing_information)
is raised — dimensional checks still run (their arithmetic is right), but
nothing dimensional is FINAL on an unconfirmed scale.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------- constants
SYMBOL_TYPES = ("door", "stair", "exit", "grid", "column", "beam",
                "foundation", "parking_access", "fire_life_safety")

_DEFAULT_PATTERNS = {   # seed patterns; the registry extends them per project
    "door": r"\bD-?\d{1,3}\b",
    "grid": r"^[A-H]$|^\d{1,2}$",
    "column": r"\bC-?\d{1,3}\b",
    "beam": r"\bB-?\d{1,3}\b",
    "foundation": r"\bF-?\d{1,3}\b",
    "exit": r"\bEXIT\b",
    "stair": r"\bSTAIR|\bST-?\d",
    "parking_access": r"\bP-?\d{1,3}\b|\bPARKING\b",
    "fire_life_safety": r"\bFHC\b|\bFE\b|\bHYDRANT\b|\bSPRINKLER\b",
}

_SCALE_RES = [
    re.compile(r"\b(?:SCALE|ECHELLE|ECH)\s*[:=]?\s*(1\s*[:/]\s*\d{1,4})", re.I),
    re.compile(r"\b(1\s*:\s*(?:20|25|50|75|100|125|200|250|500|1000))\b"),
    re.compile(r'(\d+(?:/\d+)?")\s*=\s*(\d+\'(?:-?\d+")?)'),   # 1/8" = 1'-0"
]

_DIMENSIONAL_RULE_PREFIXES = ("DIM-", "EG-", "ACC-", "LAY-", "ZONE-")

OCR_MIN_CONFIDENCE = 60  # tesseract word confidence 0-100; below this: refuse


# ------------------------------------------------------- PDF classification
def classify_pdf(path: str | Path) -> dict[str, Any]:
    """Per-page vector/raster classification, deterministic: a page with
    extractable character objects is `vector_text`; a page whose area is
    dominated by images with no characters is `raster`; otherwise `mixed`."""
    import pdfplumber
    pages = []
    with pdfplumber.open(str(path)) as pdf:
        for i, page in enumerate(pdf.pages, 1):
            chars = len(page.chars or [])
            img_area = sum((im["x1"] - im["x0"]) * (im["bottom"] - im["top"])
                           for im in page.images or [])
            page_area = float(page.width) * float(page.height)
            if chars > 0 and img_area < 0.5 * page_area:
                kind = "vector_text"
            elif chars == 0 and img_area > 0.3 * page_area:
                kind = "raster"
            elif chars == 0:
                kind = "vector_lines_only"
            else:
                kind = "mixed"
            pages.append({"page": i, "kind": kind, "chars": chars,
                          "image_area_fraction": round(img_area / page_area, 3)
                          if page_area else 0.0})
    kinds = {p["kind"] for p in pages}
    return {"pages": pages,
            "overall": ("vector_text" if kinds == {"vector_text"} else
                        "raster" if kinds == {"raster"} else "mixed")}


# --------------------------------------------------------------- OCR (opt.)
def ocr_available() -> bool:
    try:
        import pytesseract  # noqa: F401
        import shutil
        return shutil.which("tesseract") is not None
    except ImportError:
        return False


def _ocr_page(path: str | Path, page_number: int) -> dict[str, Any]:
    """Optional OCR with per-word confidence. Fail-closed contract: if OCR is
    unavailable, or mean word confidence is below OCR_MIN_CONFIDENCE, the
    result carries `usable: False` and NO text enters the model."""
    if not ocr_available():
        return {"usable": False, "reason": "OCR dependency (pytesseract + "
                "tesseract binary) not installed — raster page cannot be read; "
                "install the optional dependency or supply a vector source",
                "confidence": None, "words": []}
    import pytesseract
    from .vision_ingest import rasterize_pdf_page
    img_path = rasterize_pdf_page(str(path), page_number=page_number)
    data = pytesseract.image_to_data(img_path,
                                     output_type=pytesseract.Output.DICT)
    words = [{"text": t, "conf": float(c),
              "x": data["left"][i], "y": data["top"][i]}
             for i, (t, c) in enumerate(zip(data["text"], data["conf"]))
             if str(t).strip() and float(c) >= 0]
    mean = round(sum(w["conf"] for w in words) / len(words), 1) if words else 0.0
    usable = bool(words) and mean >= OCR_MIN_CONFIDENCE
    return {"usable": usable, "confidence": mean, "words": words,
            "reason": None if usable else
            f"OCR mean word confidence {mean} below the {OCR_MIN_CONFIDENCE} "
            f"threshold — refusing to build a model from unreliable text"}


# -------------------------------------------------------- symbol registry
def load_symbol_registry(path: str | Path | None = None) -> dict[str, Any]:
    p = Path(path) if path else None
    if p and p.exists():
        return json.loads(p.read_text())
    return {"patterns": dict(_DEFAULT_PATTERNS), "user_tags": []}


def register_symbol_tag(registry: dict[str, Any], object_type: str,
                        label_pattern: str, tagged_by: str,
                        note: str = "") -> dict[str, Any]:
    """The honest semi-automatic workflow: a human tags a pattern once; every
    later match is a CANDIDATE requiring confirmation, never a fact."""
    if object_type not in SYMBOL_TYPES:
        raise ValueError(f"unknown symbol type {object_type!r}; "
                         f"known: {SYMBOL_TYPES}")
    re.compile(label_pattern)   # validate now, fail loudly
    tag = {"object_type": object_type, "pattern": label_pattern,
           "tagged_by": tagged_by, "note": note}
    registry.setdefault("user_tags", []).append(tag)
    return tag


def save_symbol_registry(registry: dict[str, Any], path: str | Path) -> None:
    Path(path).write_text(json.dumps(registry, indent=2, sort_keys=True))


def _match_symbols(words: list[dict[str, Any]], registry: dict[str, Any],
                   page: int, source_file: str, base_conf: str
                   ) -> list[dict[str, Any]]:
    pats: list[tuple[str, re.Pattern]] = \
        [(t, re.compile(p)) for t, p in registry.get("patterns", {}).items()] \
        + [(t["object_type"], re.compile(t["pattern"]))
           for t in registry.get("user_tags", [])]
    out = []
    for w in words:
        for otype, pat in pats:
            if pat.search(str(w["text"]).strip()):
                out.append({
                    "candidate_type": otype, "label": w["text"].strip(),
                    "anchor": {"source_file": source_file, "page": page,
                               "x": round(float(w["x"]), 1),
                               "y": round(float(w["y"]), 1)},
                    "extraction": {"confidence": base_conf,
                                   "method": "symbol-pattern candidate",
                                   "warnings": ["candidate from label pattern "
                                                "match — requires human "
                                                "confirmation; NOT a "
                                                "recognised object"]},
                })
                break
    return out


# --------------------------------------------------------------- scale
def detect_scale_statements(words: list[dict[str, Any]],
                            page_height: float | None = None
                            ) -> list[dict[str, Any]]:
    """Find scale statements in extracted text; a match inside the bottom 20%
    of the sheet is flagged title_block (weakly stronger evidence — still a
    candidate requiring confirmation)."""
    hits = []
    joined = [(w, str(w.get("text", ""))) for w in words]
    for w, t in joined:
        for rx in _SCALE_RES:
            m = rx.search(t)
            if m:
                in_tb = bool(page_height and float(w.get("y", 0))
                             > 0.8 * page_height)
                hits.append({"statement": m.group(0).strip(),
                             "source": "title_block" if in_tb else "detected",
                             "anchor": {"x": w.get("x"), "y": w.get("y")}})
    return hits


def scale_state_for_design(design: dict[str, Any],
                           scale_m_per_unit: float | None,
                           detected: list[dict[str, Any]] | None = None,
                           manual_confirmation: dict[str, Any] | None = None
                           ) -> dict[str, Any]:
    fmt = str((design.get("ingestion") or {}).get("format", ""))
    if manual_confirmation and manual_confirmation.get("statement"):
        return {"status": "confirmed", "source": "manual",
                "statement": str(manual_confirmation["statement"]),
                "confirmed_by": manual_confirmation.get("confirmed_by", "")}
    if "json" in fmt:
        return {"status": "confirmed", "source": "structured",
                "statement": "dimensions are structured data, not measured "
                             "from a drawing"}
    if "dxf" in fmt:
        assumed = any("assumed millimetres" in str(w)
                      for w in (design.get("ingestion") or {})
                      .get("warnings", []) or [])
        if not assumed:
            return {"status": "confirmed", "source": "dxf_declared_units",
                    "statement": "drawing units declared in the DXF header "
                                 "($INSUNITS) — structured metadata, not an "
                                 "assumption"}
        return {"status": "unconfirmed", "source": "dxf_assumed_units",
                "statement": "millimetres ASSUMED ($INSUNITS=0 — the file "
                             "declares no units)",
                "note": "confirm the drawing units before dimensional "
                        "reliance"}
    if scale_m_per_unit:
        return {"status": "confirmed", "source": "manual",
                "statement": f"{scale_m_per_unit} m per drawing unit "
                             f"(supplied by the reviewer)"}
    if detected:
        return {"status": "unconfirmed", "source": detected[0]["source"],
                "statement": detected[0]["statement"],
                "candidates": detected,
                "note": "text-extracted scale statement is a CANDIDATE — "
                        "confirm before dimensional reliance"}
    return {"status": "unconfirmed", "source": "none", "statement": None,
            "note": "no scale statement found and none supplied"}


def apply_scale_gate(findings: list[dict[str, Any]],
                     design: dict[str, Any]) -> dict[str, Any] | None:
    """Unless scale is confirmed, dimensional findings still RUN but are not
    FINAL: confidence drops one grade, human review is forced, and each is
    labelled. Returns the DRW-SCALE-UNCONFIRMED finding (or None)."""
    state = design.get("scale_state") or {}
    if state.get("status") == "confirmed":
        return None
    down = {"high": "medium", "medium": "low", "low": "low"}
    touched = 0
    for f in findings:
        rid = str(f.get("rule_id", ""))
        if not rid.startswith(_DIMENSIONAL_RULE_PREFIXES):
            continue
        f["scale_dependent"] = True
        f["dimensional_result_final"] = False
        f["human_reviewer_required"] = True
        c = f.get("confidence")
        if isinstance(c, str):
            f["confidence"] = down.get(c, c)
        elif isinstance(c, (int, float)):
            f["confidence"] = round(float(c) * 0.6, 3)
        touched += 1
    return {
        "finding_id": "DRW-001", "rule_id": "DRW-SCALE-UNCONFIRMED",
        "discipline": "drawing_extraction",
        "element": {"id": "drawing_scale", "type": "drawing"},
        "status": "info", "finding_type": "missing_information",
        "severity": "High", "human_reviewer_required": True,
        "clause_reference": None,
        "calculation": {"scale_state": state,
                        "dimensional_findings_affected": touched},
        "explanation": {"answer":
            "The drawing scale is not confirmed"
            + (f" (candidate: {state.get('statement')}, "
               f"source {state.get('source')})" if state.get("statement")
               else "") +
            f". {touched} dimensional finding(s) were computed but are NOT "
            f"final: their arithmetic is correct for the assumed scale, and "
            f"wrong if the scale is. Confirm the scale on the Drawing "
            f"Intelligence page. [Dimensional conclusions on an unconfirmed "
            f"scale are candidates, not results.]"},
        "recommended_action": "Confirm the drawing scale (manual confirmation "
                              "or verify the detected statement) and re-run.",
    }


# ------------------------------------------------- vector-PDF intelligence
def analyze_pdf(path: str | Path,
                registry: dict[str, Any] | None = None) -> dict[str, Any]:
    """Deterministic drawing intelligence over a PDF: classification, per-page
    text words with anchors (vector pages), optional OCR for raster pages
    (fail-closed), scale-statement detection, and symbol CANDIDATES."""
    import pdfplumber
    registry = registry or load_symbol_registry()
    cls = classify_pdf(path)
    result = {"classification": cls, "pages": [], "scale_candidates": [],
              "symbol_candidates": [], "refused_pages": []}
    with pdfplumber.open(str(path)) as pdf:
        for meta in cls["pages"]:
            n = meta["page"]
            page = pdf.pages[n - 1]
            if meta["kind"] in ("vector_text", "mixed"):
                words = [{"text": w["text"], "x": w["x0"], "y": w["top"],
                          "conf": None}
                         for w in page.extract_words() or []]
                base_conf = "medium"     # vector text is exact; MEANING is not
                method = "pdfplumber vector text"
            elif meta["kind"] == "raster":
                ocr = _ocr_page(path, n)
                if not ocr["usable"]:
                    result["refused_pages"].append(
                        {"page": n, "reason": ocr["reason"],
                         "ocr_confidence": ocr["confidence"]})
                    continue
                words = ocr["words"]
                base_conf = "low"        # OCR text over threshold is still low
                method = f"OCR (mean confidence {ocr['confidence']})"
            else:   # vector_lines_only: geometry without text
                result["refused_pages"].append(
                    {"page": n, "reason": "no extractable text on this page "
                     "(lines only) — objects require the semi-automatic "
                     "symbol workflow or a structured source",
                     "ocr_confidence": None})
                continue
            result["pages"].append({"page": n, "method": method,
                                    "words": len(words)})
            result["scale_candidates"] += [
                {**h, "page": n} for h in
                detect_scale_statements(words, float(page.height))]
            result["symbol_candidates"] += _match_symbols(
                words, registry, n, str(path), base_conf)
    return result


# ------------------------------------------------- drawing-level diff
def _pos(o: dict[str, Any]) -> tuple[float, float] | None:
    p = o.get("position") or o.get("anchor")
    if isinstance(p, dict) and "x" in p and "y" in p:
        return float(p["x"]), float(p["y"])
    poly = o.get("polygon") or o.get("polyline")
    if poly:
        xs = [float(q["x"]) for q in poly if "x" in q]
        ys = [float(q["y"]) for q in poly if "y" in q]
        if xs and ys:
            return sum(xs) / len(xs), sum(ys) / len(ys)
    return None


_DIFF_COLLECTIONS = ("rooms", "doors", "walls", "grids", "members",
                     "steel_members", "foundations", "annotations",
                     "dimensions")


def diff_drawings(prev_design: dict[str, Any], curr_design: dict[str, Any],
                  move_tolerance: float = 0.05) -> dict[str, Any]:
    """Geometric + semantic diff of two extracted models: added / deleted /
    moved / modified per collection. Purely positional-and-attribute — no
    image comparison is claimed. `extraction_suspect` marks deletions on
    pages/models whose current extraction was refused or low-confidence,
    feeding the revision delta's honest disappearance classification."""
    curr_refused = bool((curr_design.get("_drawing_intelligence") or {})
                        .get("refused_pages"))
    curr_ing_conf = str((curr_design.get("ingestion") or {})
                        .get("confidence", ""))
    suspect_env = curr_refused or curr_ing_conf in ("low", "none")
    out: dict[str, Any] = {"added": [], "deleted": [], "moved": [],
                           "modified": [], "unchanged": 0,
                           "extraction_suspect_environment": suspect_env}
    for coll in _DIFF_COLLECTIONS:
        prev = {str(o.get("id")): o for o in prev_design.get(coll) or []}
        curr = {str(o.get("id")): o for o in curr_design.get(coll) or []}
        for oid in sorted(set(curr) - set(prev)):
            out["added"].append({"collection": coll, "id": oid})
        for oid in sorted(set(prev) - set(curr)):
            out["deleted"].append({"collection": coll, "id": oid,
                                   "extraction_suspect": suspect_env})
        for oid in sorted(set(prev) & set(curr)):
            a, b = prev[oid], curr[oid]
            pa, pb = _pos(a), _pos(b)
            if pa and pb and (abs(pa[0] - pb[0]) > move_tolerance
                              or abs(pa[1] - pb[1]) > move_tolerance):
                out["moved"].append({"collection": coll, "id": oid,
                                     "from": pa, "to": pb})
                continue
            attrs_a = {k: v for k, v in a.items()
                       if k not in ("position", "anchor", "polygon",
                                    "polyline", "extraction")}
            attrs_b = {k: v for k, v in b.items()
                       if k not in ("position", "anchor", "polygon",
                                    "polyline", "extraction")}
            if attrs_a != attrs_b:
                changed = sorted(k for k in set(attrs_a) | set(attrs_b)
                                 if attrs_a.get(k) != attrs_b.get(k))
                out["modified"].append({"collection": coll, "id": oid,
                                        "fields": changed})
            else:
                out["unchanged"] += 1
    out["summary"] = {k: (len(v) if isinstance(v, list) else v)
                      for k, v in out.items() if k != "summary"}
    return out
