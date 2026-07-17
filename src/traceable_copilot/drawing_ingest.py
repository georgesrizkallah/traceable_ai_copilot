"""Drawing ingestion layer.

Turns an uploaded drawing into the normalized design case consumed by the rule
engine. Supported inputs, dispatched by file extension:

* ``.dxf``                     - CAD drawing (ezdxf): closed polylines -> rooms,
                                 text near a room -> name/use, door-layer lines
                                 / door blocks -> openings.
* ``.pdf``                     - vector plan/shop drawing (pdfplumber): rectangles
                                 -> rooms, lines -> openings, words -> labels.
* ``.ifc``                     - BIM metadata (ifc_extractor, optional IfcOpenShell).
* ``.json``                    - an existing design case (pass-through) or a vector
                                 floor plan (geometry extraction).
* ``.png/.jpg/.jpeg/.bmp/.tif``- raster image: not auto-parsed (CV plan parsing is
                                 out of scope); returns an explicit, honest stub
                                 that asks for a vector source, with any provided
                                 manual room schedule respected.

Every parser is *transparent*: it records the heuristics it used, a confidence
band, and a warnings list, so the traceable report can disclose exactly how the
structured model was derived from the drawing. Real-world scale is mandatory for
dimensional checks and is either read from the file (DXF units) or supplied by
the caller; when it cannot be established the ingestion says so rather than
guessing.
"""

from __future__ import annotations

import os
import re
from typing import Any

from .floorplan_extractor import extract_design_from_floorplan

# ---- use / layer inference -------------------------------------------------

_USE_KEYWORDS: list[tuple[str, str]] = [
    ("classroom", "classroom"),
    ("class", "classroom"),
    ("office", "office"),
    ("meeting", "office"),
    ("conference", "office"),
    ("corridor", "corridor"),
    ("corr", "corridor"),
    ("hall", "corridor"),
    ("lobby", "lobby"),
    ("stair", "stair"),
    ("retail", "retail"),
    ("shop", "retail"),
    ("store", "retail"),
    ("lab", "lab"),
    ("kitchen", "kitchen"),
    ("ward", "ward"),
    ("bed", "bedroom"),
    ("assembly", "assembly"),
    ("exit", "exit"),
    ("toilet", "toilet"),
    ("wc", "toilet"),
    ("rest", "toilet"),
]


def infer_use(*texts: str) -> str:
    """Infer a room use from labels/layer names using whole-word matching.

    Word-boundary matching avoids false hits such as 'lab' inside 'label' or
    'corr' inside 'corrosion'; layer-style tokens (e.g. 'A-ROOM-OFFICE') split
    on non-alphanumerics so embedded keywords are still found.
    """
    blob = " ".join(t for t in texts if t).lower()
    tokens = set(re.split(r"[^a-z0-9]+", blob))
    for keyword, use in _USE_KEYWORDS:
        if keyword in tokens or re.search(rf"\b{re.escape(keyword)}\b", blob):
            return use
    return "habitable"


def _label_use_from_text(text: str) -> str:
    return infer_use(text)


# ---- DXF unit handling -----------------------------------------------------

# AutoCAD $INSUNITS code -> metres-per-unit.
_DXF_INSUNITS_TO_M = {
    0: None,   # unitless / unknown
    1: 0.0254,  # inches
    2: 0.3048,  # feet
    4: 0.001,   # millimetres
    5: 0.01,    # centimetres
    6: 1.0,     # metres
    21: 0.001,  # millimetres (alt)
}


def _polygon_area(points: list[tuple[float, float]]) -> float:
    if len(points) < 3:
        return 0.0
    s = 0.0
    for i in range(len(points)):
        x1, y1 = points[i]
        x2, y2 = points[(i + 1) % len(points)]
        s += x1 * y2 - x2 * y1
    return abs(s) / 2.0


def _polygon_centroid(points: list[tuple[float, float]]) -> tuple[float, float]:
    if not points:
        return (0.0, 0.0)
    return (sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points))


def _point_in_polygon(pt: tuple[float, float], poly: list[tuple[float, float]]) -> bool:
    x, y = pt
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi):
            inside = not inside
        j = i
    return inside


# ===========================================================================
# DXF
# ===========================================================================
def _read_dxf_document(path: str):
    """Open a DXF, falling back to ezdxf's recovery reader for damaged or
    non-conforming files so a slightly malformed export still parses."""
    import ezdxf
    try:
        return ezdxf.readfile(path)
    except (ezdxf.DXFStructureError, IOError, Exception):
        # recover mode tolerates structural defects an exporter may introduce
        from ezdxf import recover
        doc, auditor = recover.readfile(path)
        return doc


def convert_dwg_to_dxf(path: str) -> str:
    """Convert a binary DWG to DXF using whatever converter is installed, returning
    the DXF path. DWG is Autodesk's proprietary binary format and cannot be read
    directly; this tries the common open converters and, failing that, raises a
    clear, actionable error rather than a cryptic parser failure."""
    import shutil
    import subprocess
    import tempfile

    out_dir = tempfile.mkdtemp()
    stem = os.path.splitext(os.path.basename(path))[0]
    out_dxf = os.path.join(out_dir, stem + ".dxf")

    # 1) LibreDWG's dwg2dxf, if present
    if shutil.which("dwg2dxf"):
        subprocess.run(["dwg2dxf", "-o", out_dxf, path], check=True,
                       capture_output=True, timeout=120)
        if os.path.exists(out_dxf):
            return out_dxf
    # 2) ODA File Converter (headless), if present
    for oda in ("ODAFileConverter", "ODAFileConverter.exe"):
        if shutil.which(oda):
            subprocess.run([oda, os.path.dirname(path) or ".", out_dir, "ACAD2018",
                            "DXF", "0", "1", os.path.basename(path)],
                           check=True, capture_output=True, timeout=120)
            if os.path.exists(out_dxf):
                return out_dxf

    raise ValueError(
        "DWG is a proprietary binary CAD format and cannot be parsed directly. "
        "Export the drawing to DXF from your CAD tool (in AutoCAD: Save As -> AutoCAD DXF; "
        "this is a one-click export), then upload the .dxf. Alternatively, install the "
        "ODA File Converter or LibreDWG's 'dwg2dxf' so the system can convert it for you."
    )


def ingest_dxf(path: str, *, scale_m_per_unit: float | None = None) -> dict[str, Any]:
    import ezdxf  # local import keeps base install light

    doc = _read_dxf_document(path)
    msp = doc.modelspace()

    warnings: list[str] = []
    # Resolve real-world scale.
    factor = scale_m_per_unit
    if factor is None:
        try:
            factor = _DXF_INSUNITS_TO_M.get(int(doc.header.get("$INSUNITS", 0)))
        except Exception:
            factor = None
    if factor is None:
        factor = 0.001  # assume millimetres, the most common CAD default
        warnings.append(
            "DXF drawing units were not set ($INSUNITS=0); assumed millimetres. "
            "Provide an explicit scale if areas look wrong."
        )

    # 1) Candidate room polygons from closed polylines.
    rooms: list[dict[str, Any]] = []
    room_idx = 0
    polygons: list[tuple[str, list[tuple[float, float]]]] = []
    for ent in list(msp.query("LWPOLYLINE")) + list(msp.query("POLYLINE")):
        try:
            if ent.dxftype() == "LWPOLYLINE":
                pts = [(p[0], p[1]) for p in ent.get_points("xy")]
                closed = bool(ent.closed)
            else:  # POLYLINE
                pts = [(v.dxf.location.x, v.dxf.location.y) for v in ent.vertices]
                closed = bool(ent.is_closed)
        except Exception:
            continue
        if len(pts) < 3:
            continue
        area_units = _polygon_area(pts)
        if not closed and area_units <= 0:
            continue
        # Filter out tiny artifacts (< 0.5 m^2 after scaling).
        if area_units * factor * factor < 0.5:
            continue
        layer = str(getattr(ent.dxf, "layer", "")).lower()
        rid = f"R{room_idx + 1}"
        room_idx += 1
        polygons.append((rid, pts))
        rooms.append(
            {
                "id": rid,
                "name": layer or rid,
                "use": infer_use(layer),
                "polygon": [[x, y] for x, y in pts],
                "_layer": layer,
            }
        )

    # 2) Assign text labels to the polygon that contains them (name + use).
    label_count = 0
    for ent in list(msp.query("TEXT")) + list(msp.query("MTEXT")):
        try:
            text = ent.plain_text() if ent.dxftype() == "MTEXT" else ent.dxf.text
            ins = ent.dxf.insert
            tp = (ins.x, ins.y)
        except Exception:
            continue
        if not text:
            continue
        for rid, pts in polygons:
            if _point_in_polygon(tp, pts):
                room = next(r for r in rooms if r["id"] == rid)
                room["name"] = text.strip()[:60]
                inferred = _label_use_from_text(text)
                if inferred != "habitable":
                    room["use"] = inferred
                label_count += 1
                break

    # 3) Doors: lines on a door layer, or door block inserts.
    doors: list[dict[str, Any]] = []
    door_idx = 0
    for ent in msp.query("LINE"):
        layer = str(getattr(ent.dxf, "layer", "")).lower()
        if "door" not in layer:
            continue
        s, e = ent.dxf.start, ent.dxf.end
        door_idx += 1
        doors.append({"id": f"D{door_idx}", "segment": [[s.x, s.y], [e.x, e.y]], "is_egress": True})
    for ins in msp.query("INSERT"):
        name = str(getattr(ins.dxf, "name", "")).lower()
        if "door" not in name:
            continue
        p = ins.dxf.insert
        # Represent a door block as a short opening segment around its insertion point.
        w_units = 0.9 / factor  # default ~0.9 m opening expressed in drawing units
        door_idx += 1
        doors.append(
            {
                "id": f"D{door_idx}",
                "segment": [[p.x - w_units / 2, p.y], [p.x + w_units / 2, p.y]],
                "is_egress": True,
            }
        )

    if not rooms:
        warnings.append("No closed room polygons were found in the DXF model space; check the layer/closed-polyline structure.")
    if not doors:
        warnings.append("No door entities were found (looked for LINEs on a 'door' layer or 'door' block inserts).")

    for r in rooms:
        r.pop("_layer", None)

    plan = {
        "project": {
            "name": os.path.basename(path),
            "building_type": "unknown",
            "code_profile": "DEMO_AEC_STARTUP_PROFILE_V2",
            "jurisdiction": "demo-not-legal",
            "design_stage": "schematic",
            "source": "dxf_ingestion",
        },
        "units": "m",  # geometry below is pre-scaled to metres
        "rooms": [{**r, "polygon": [[x * factor, y * factor] for x, y in (tuple(pt) for pt in r["polygon"])]} for r in rooms],
        "doors": [
            {**d, "segment": [[d["segment"][0][0] * factor, d["segment"][0][1] * factor],
                              [d["segment"][1][0] * factor, d["segment"][1][1] * factor]]}
            for d in doors
        ],
        "exits": [],
    }
    design = extract_design_from_floorplan(plan)

    # 4) Structural & geotechnical annotations: schedule lines written as text on the
    #    drawing (e.g. "BEAM B1 300x500 2x3T25 T10@200 cover=35 Med=280 Ved=210",
    #    "CONCRETE C30/37", "FOOTING F1 2.2x2.2 d=1.2 V=850 phi=32 gamma=18.5").
    #    Parsed members feed the EC2 capacity engine (reinforcement layers, cover,
    #    compressive strength); parsed footings feed the geotechnical checks.
    all_texts: list[str] = []
    for ent in list(msp.query("TEXT")) + list(msp.query("MTEXT")):
        try:
            all_texts.append(ent.plain_text() if ent.dxftype() == "MTEXT" else ent.dxf.text)
        except Exception:
            continue
    from .struct_annotations import parse_structural_annotations
    struct = parse_structural_annotations(all_texts)
    struct_notes: list[str] = list(struct["notes"])
    if struct["members"]:
        design["members"] = struct["members"]
        proj = design.setdefault("project", {})
        for key, val in struct["materials"].items():
            proj.setdefault(key, val)
        if "concrete" not in struct["materials"]:
            struct_notes.append(
                "no concrete grade note found (e.g. 'CONCRETE C30/37'); EC2 checks will use defaults")
    if struct["foundations"]:
        design["foundations"] = struct["foundations"]
    if struct.get("steel_members"):
        design["steel_members"] = struct["steel_members"]
        proj = design.setdefault("project", {})
        for key, val in struct["materials"].items():
            proj.setdefault(key, val)
    if struct.get("connections"):
        design["connections"] = struct["connections"]

    design["ingestion"] = {
        "format": "dxf",
        "scale_m_per_unit": factor,
        "rooms_detected": len(rooms),
        "labels_matched": label_count,
        "doors_detected": len(doors),
        "structural_members_parsed": len(struct["members"]),
        "foundations_parsed": len(struct["foundations"]),
        "steel_members_parsed": len(struct.get("steel_members", [])),
        "connections_parsed": len(struct.get("connections", [])),
        "structural_notes": struct_notes,
        "confidence": "medium" if rooms and doors else "low",
        "heuristics": [
            "closed LWPOLYLINE/POLYLINE >= 0.5 m^2 treated as rooms",
            "TEXT/MTEXT inside a polygon assigns room name/use",
            "LINEs on a 'door' layer and 'door' block inserts treated as openings",
            "member/footing schedule text parsed into structural and geotechnical inputs",
        ],
        "warnings": warnings + design.get("warnings", []),
    }
    return design


# ===========================================================================
# Vector PDF
# ===========================================================================
def ingest_pdf(path: str, *, scale_m_per_unit: float, page_number: int = 1) -> dict[str, Any]:
    import pdfplumber

    warnings: list[str] = []
    rooms: list[dict[str, Any]] = []
    doors: list[dict[str, Any]] = []

    with pdfplumber.open(path) as pdf:
        if page_number < 1 or page_number > len(pdf.pages):
            raise ValueError(f"PDF has {len(pdf.pages)} page(s); requested page {page_number}.")
        page = pdf.pages[page_number - 1]
        ph = float(page.height)
        rects = page.rects or []
        lines = page.lines or []
        words = page.extract_words() or []

        # PDF y grows downward; flip so geometry matches a plan view (y up).
        def fy(y: float) -> float:
            return ph - y

        room_idx = 0
        rect_boxes: list[tuple[str, float, float, float, float]] = []
        for r in rects:
            w = abs(r["x1"] - r["x0"])
            h = abs(r["bottom"] - r["top"])
            if w * scale_m_per_unit * h * scale_m_per_unit < 1.0:  # ignore < 1 m^2 boxes (borders, ticks)
                continue
            room_idx += 1
            rid = f"R{room_idx}"
            x0, x1 = r["x0"], r["x1"]
            y0, y1 = fy(r["bottom"]), fy(r["top"])
            rect_boxes.append((rid, min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)))
            rooms.append(
                {
                    "id": rid,
                    "name": rid,
                    "use": "habitable",
                    "polygon": [[x0, y0], [x1, y0], [x1, y1], [x0, y1]],
                }
            )

        # Assign words that fall inside a rectangle as its label.
        for word in words:
            wx = (word["x0"] + word["x1"]) / 2
            wy = fy((word["top"] + word["bottom"]) / 2)
            for rid, bx0, by0, bx1, by1 in rect_boxes:
                if bx0 <= wx <= bx1 and by0 <= wy <= by1:
                    room = next(rm for rm in rooms if rm["id"] == rid)
                    if room["name"] == rid:
                        room["name"] = word["text"][:60]
                    inferred = _label_use_from_text(word["text"])
                    if inferred != "habitable":
                        room["use"] = inferred
                    break

        door_idx = 0
        for ln in lines:
            length_m = (((ln["x1"] - ln["x0"]) ** 2 + (ln["top"] - ln["bottom"]) ** 2) ** 0.5) * scale_m_per_unit
            if 0.6 <= length_m <= 1.6:  # plausible door-opening width band
                door_idx += 1
                doors.append(
                    {
                        "id": f"D{door_idx}",
                        "segment": [[ln["x0"], fy(ln["top"])], [ln["x1"], fy(ln["bottom"])]],
                        "is_egress": True,
                    }
                )

    if not rooms:
        warnings.append("No rectangle room candidates found on the page; the PDF may be raster or use complex vector paths.")
    warnings.append("PDF geometry depends on the supplied scale (metres per PDF point); verify against a known dimension.")

    plan = {
        "project": {
            "name": f"{os.path.basename(path)} (p{page_number})",
            "building_type": "unknown",
            "code_profile": "DEMO_AEC_STARTUP_PROFILE_V2",
            "jurisdiction": "demo-not-legal",
            "design_stage": "schematic",
            "source": "pdf_vector_ingestion",
        },
        "units": "m",
        "rooms": [{**r, "polygon": [[x * scale_m_per_unit, y * scale_m_per_unit] for x, y in r["polygon"]]} for r in rooms],
        "doors": [
            {**d, "segment": [[d["segment"][0][0] * scale_m_per_unit, d["segment"][0][1] * scale_m_per_unit],
                              [d["segment"][1][0] * scale_m_per_unit, d["segment"][1][1] * scale_m_per_unit]]}
            for d in doors
        ],
        "exits": [],
    }
    design = extract_design_from_floorplan(plan)
    design["ingestion"] = {
        "format": "pdf_vector",
        "scale_m_per_unit": scale_m_per_unit,
        "page": page_number,
        "rooms_detected": len(rooms),
        "doors_detected": len(doors),
        "confidence": "low_to_medium",
        "heuristics": [
            "vector rectangles >= 1 m^2 treated as rooms",
            "words inside a rectangle assign room name/use",
            "vector line segments 0.6-1.6 m treated as door openings",
        ],
        "warnings": warnings + design.get("warnings", []),
    }
    return design


# ===========================================================================
# IFC
# ===========================================================================
def ingest_ifc(path: str) -> dict[str, Any]:
    from .ifc_extractor import extract_design_from_ifc

    design = extract_design_from_ifc(path)
    design["ingestion"] = {
        "format": "ifc",
        "confidence": "medium",
        "warnings": design.get("warnings", []),
    }
    return design


# ===========================================================================
# JSON (design case or floor plan)
# ===========================================================================
def ingest_json(path: str) -> dict[str, Any]:
    import json

    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    # Heuristic: a floor plan has room polygons; a design case has room areas.
    has_polygons = any("polygon" in r for r in data.get("rooms", []))
    if has_polygons:
        design = extract_design_from_floorplan(data)
        design.setdefault("ingestion", {})["format"] = "floorplan_json"
    else:
        design = data
        design.setdefault("ingestion", {"format": "design_case_json", "confidence": "high",
                                        "warnings": ["Structured design case used as-is; no geometry derivation."]})
    return design


# ===========================================================================
# Raster image (vision multimodal, with honest fallback)
# ===========================================================================
def ingest_image(
    path: str,
    *,
    manual_rooms: list[dict[str, Any]] | None = None,
    use_vision: bool = True,
) -> dict[str, Any]:
    """Ingest a raster plan image.

    When ``use_vision`` is set and an API key is available, a vision model
    extracts a structured room/door schedule (tagged ``vision_estimated``).
    Otherwise — or if the vision call fails — returns an explicit stub asking
    for a vector source, optionally seeded with any caller-supplied rooms.
    """
    if use_vision:
        try:
            from .vision_ingest import VisionConfig, VisionUnavailable, extract_design_from_image

            cfg = VisionConfig()
            if cfg.enabled:
                return extract_design_from_image(path, config=cfg)
        except Exception:  # vision is best-effort; fall through to the honest stub
            pass

    return {
        "project": {
            "name": os.path.basename(path),
            "building_type": "unknown",
            "code_profile": "DEMO_AEC_STARTUP_PROFILE_V2",
            "jurisdiction": "demo-not-legal",
            "design_stage": "schematic",
            "source": "raster_image",
        },
        "rooms": manual_rooms or [],
        "doors": [],
        "exits": [],
        "ingestion": {
            "format": "image",
            "confidence": "none",
            "warnings": [
                "Raster image parsing requires either the multimodal vision backend "
                "(set ANTHROPIC_API_KEY) or a vector source. Re-export the drawing as DXF, "
                "vector PDF, or IFC, or supply a structured room schedule, to obtain checks.",
            ],
        },
    }


# ===========================================================================
# Dispatcher
# ===========================================================================
_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".gif"}


def supported_extensions() -> list[str]:
    return [".dxf", ".dwg", ".pdf", ".ifc", ".json", *sorted(_IMAGE_EXTS)]


def ingest_drawing(
    path: str,
    *,
    scale_m_per_unit: float | None = None,
    page_number: int = 1,
    manual_rooms: list[dict[str, Any]] | None = None,
    use_vision: bool = True,
) -> dict[str, Any]:
    """Dispatch an uploaded drawing to the right parser and return a design case.

    ``scale_m_per_unit`` is required for vector PDF and recommended for DXF when
    the drawing carries no unit metadata. ``use_vision`` enables the multimodal
    backend for images and for scanned PDFs that yield no vector geometry (it is
    a no-op without ANTHROPIC_API_KEY).
    """
    if not os.path.exists(path):
        raise FileNotFoundError(path)
    ext = os.path.splitext(path)[1].lower()
    if ext == ".dxf":
        return ingest_dxf(path, scale_m_per_unit=scale_m_per_unit)
    if ext == ".dwg":
        # convert proprietary binary DWG to DXF (raises a clear message if no converter)
        dxf_path = convert_dwg_to_dxf(path)
        design = ingest_dxf(dxf_path, scale_m_per_unit=scale_m_per_unit)
        design.setdefault("ingestion", {})["converted_from"] = "dwg"
        return design
    if ext == ".pdf":
        # Vector path first; if it finds nothing and vision is available, fall back to OCR-by-vision.
        if scale_m_per_unit is not None:
            design = ingest_pdf(path, scale_m_per_unit=scale_m_per_unit, page_number=page_number)
            if design["rooms"] or not use_vision:
                return design
        if use_vision:
            try:
                from .vision_ingest import VisionConfig, extract_design_from_image, rasterize_pdf_page

                if VisionConfig().enabled:
                    png = rasterize_pdf_page(path, page_number=page_number)
                    design = extract_design_from_image(png)
                    design["ingestion"]["format"] = "vision_pdf_page"
                    return design
            except Exception:
                pass
        if scale_m_per_unit is None:
            raise ValueError(
                "A scale (metres per PDF point) is required to extract vector geometry from a PDF, "
                "or enable the vision backend (ANTHROPIC_API_KEY) for scanned PDFs."
            )
        return ingest_pdf(path, scale_m_per_unit=scale_m_per_unit, page_number=page_number)
    if ext == ".ifc":
        return ingest_ifc(path)
    if ext == ".json":
        return ingest_json(path)
    if ext in _IMAGE_EXTS:
        return ingest_image(path, manual_rooms=manual_rooms, use_vision=use_vision)
    raise ValueError(f"Unsupported drawing type '{ext}'. Supported: {supported_extensions()}")
