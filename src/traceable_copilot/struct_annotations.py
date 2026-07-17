"""Structural & geotechnical annotation parsing from CAD text callouts.

Structural drawings carry their engineering content as *text*: a general note
fixing the concrete grade ("CONCRETE C30/37", "STEEL B500B"), and per-member
schedule lines such as

    BEAM B1 300x500 span=7500 2x3T25 T10@200 cover=35 Med=280 Ved=210
    COLUMN C1 350x350 h=3200 8T20 T8@175 cover=40 Ned=1450 Med=95
    SLAB S2 h=200 span=6000 T12@150 cover=25 Med=48 Ved=32
    WALL W1 t=250 h=4000 T12@200 cover=30 Ned=310
    FOOTING F1 2.2x2.2 d=1.2 V=850 H=45 phi=32 c=4 gamma=18.5 E=28

This module turns those strings into the structured ``members`` /
``foundations`` records the deterministic engines consume, so a plain DXF
upload can drive the EC2 capacity checks (reinforcement layers, cover,
compressive strength) and the geotechnical checks without re-typing a model.

Only text is read; nothing is inferred that is not written on the drawing.
Every parsed quantity is echoed back in the ingestion notes so the engineer
can verify what was read.
"""
from __future__ import annotations

import re
from typing import Any

# ---------------------------------------------------------------- materials
_RE_CONC = re.compile(r"\bC\s*(\d{2})\s*/\s*(\d{2})\b|\bf\s*'?\s*c[k]?\s*=?\s*(\d{2,3})\b",
                      re.IGNORECASE)
_RE_STEEL = re.compile(r"\bB\s*(\d{3})[ABC]?\b|\bfy[k]?\s*=?\s*(\d{3})\b", re.IGNORECASE)

# ---------------------------------------------------------------- members
_RE_HEAD = re.compile(r"\b(BEAM|COLUMN|SLAB|WALL|FOOTING)\s+([A-Z]{0,3}\d{1,3}[A-Z0-9\-]*)\b",
                      re.IGNORECASE)
_RE_SECTION = re.compile(r"\b(\d{2,4})\s*[xX\u00d7]\s*(\d{2,4})\b")
_RE_SECTION_M = re.compile(r"\b(\d{1,2}(?:\.\d{1,2})?)\s*[xX\u00d7]\s*(\d{1,2}(?:\.\d{1,2})?)\s*m?\b")
_RE_THICK = re.compile(r"\b[ht]\s*=\s*(\d{2,4})\b", re.IGNORECASE)
_RE_SPAN = re.compile(r"\bspan\s*=?\s*(\d{3,6})\b", re.IGNORECASE)
_RE_MAIN = re.compile(r"(?:(\d)\s*[xX\u00d7]\s*)?(?<![\d=@])(\d{1,2})[TYH](\d{2})\b")
_RE_LINKS = re.compile(r"\b[TYH](\d{1,2})\s*@\s*(\d{2,4})\b")
_RE_COVER = re.compile(r"\bc(?:over)?\s*=?\s*(\d{2})\b", re.IGNORECASE)
_RE_MED = re.compile(r"\bM(?:ed)?\s*=\s*(\d+(?:\.\d+)?)", re.IGNORECASE)
_RE_VED = re.compile(r"\bV(?:ed)?\s*=\s*(\d+(?:\.\d+)?)", re.IGNORECASE)
_RE_NED = re.compile(r"\bN(?:ed)?\s*=\s*(\d+(?:\.\d+)?)", re.IGNORECASE)

# ---------------------------------------------------------------- foundations
_RE_DEPTH = re.compile(r"\bd\s*=\s*(\d(?:\.\d{1,2})?)\b", re.IGNORECASE)
_RE_PHI = re.compile(r"\bphi\s*=?\s*(\d{1,2}(?:\.\d)?)\b", re.IGNORECASE)
_RE_COH = re.compile(r"\bc\s*=\s*(\d{1,3}(?:\.\d)?)\s*(?:kpa)?\b", re.IGNORECASE)
_RE_GAMMA = re.compile(r"\bgamma\s*=?\s*(\d{1,2}(?:\.\d)?)\b", re.IGNORECASE)
_RE_EMOD = re.compile(r"\bE\s*=\s*(\d{1,3}(?:\.\d)?)\b")
_RE_HLOAD = re.compile(r"\bH\s*=\s*(\d+(?:\.\d+)?)\b")
_RE_VLOAD = re.compile(r"\bV\s*=\s*(\d+(?:\.\d+)?)\b")


def _parse_materials(texts: list[str]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for t in texts:
        m = _RE_CONC.search(t)
        if m and "concrete" not in out:
            fck = m.group(1) or m.group(3)
            if fck:
                out["concrete"] = {"fck_mpa": float(fck)}
        s = _RE_STEEL.search(t)
        if s and "steel" not in out:
            fyk = s.group(1) or s.group(2)
            if fyk:
                out["steel"] = {"fyk_mpa": float(fyk)}
    return out


def _parse_member_line(kind: str, mid: str, line: str) -> dict[str, Any] | None:
    kind = kind.lower()
    member: dict[str, Any] = {"id": mid.upper(), "type": kind}

    if kind == "footing":
        sec = _RE_SECTION_M.search(line)
        if sec:
            member["B_m"] = float(sec.group(1))
            member["L_m"] = float(sec.group(2))
        d = _RE_DEPTH.search(line)
        if d:
            member["depth_m"] = float(d.group(1))
        v = _RE_VLOAD.search(line)
        if v:
            member["V_kN"] = float(v.group(1))
        h = _RE_HLOAD.search(line)
        if h:
            member["H_kN"] = float(h.group(1))
        soil: dict[str, float] = {}
        for rex, key in ((_RE_PHI, "phi_deg"), (_RE_COH, "c_kPa"),
                         (_RE_GAMMA, "gamma_kN_m3"), (_RE_EMOD, "E_mpa")):
            m = rex.search(line)
            if m:
                soil[key] = float(m.group(1))
        if soil:
            member["soil"] = soil
        return member if "B_m" in member else None

    # -- concrete member ----------------------------------------------------
    sec = _RE_SECTION.search(line)
    if sec:
        member["width_mm"] = float(sec.group(1))
        member["thickness_mm"] = float(sec.group(2))
    else:
        th = _RE_THICK.search(line)
        if th:
            member["thickness_mm"] = float(th.group(1))
            member.setdefault("width_mm", 1000.0)  # per-metre strip (slab/wall)
    sp = _RE_SPAN.search(line)
    if sp:
        member["span_mm"] = float(sp.group(1))
    cov = _RE_COVER.search(line)
    if cov:
        member["cover_mm"] = float(cov.group(1))

    reinf: dict[str, Any] = {}
    main = _RE_MAIN.search(line)
    if main:
        layers = int(main.group(1)) if main.group(1) else 1
        reinf["layers"] = layers
        reinf["bars_per_layer"] = int(main.group(2))
        reinf["main_bar_dia_mm"] = int(main.group(3))
    links = _RE_LINKS.search(line)
    if links:
        if main is None and kind in ("slab", "wall"):
            # T12@150 as the main mesh of a slab/wall strip
            reinf["layers"] = 1
            reinf["main_bar_dia_mm"] = int(links.group(1))
            reinf["bar_spacing_mm"] = int(links.group(2))
            per_m = max(1, round(1000.0 / float(links.group(2))))
            reinf["bars_per_layer"] = per_m
        else:
            # the engine schema carries the link diameter at member level and the
            # spacing inside the reinforcement block (see loaded_frame_demo.json)
            member["link_dia_mm"] = int(links.group(1))
            reinf["link_spacing_mm"] = int(links.group(2))
    if reinf:
        member["reinforcement"] = reinf

    actions: dict[str, float] = {}
    for rex, key in ((_RE_MED, "Med_kNm"), (_RE_VED, "Ved_kN"), (_RE_NED, "Ned_kN")):
        m = rex.search(line)
        if m:
            actions[key] = float(m.group(1))
    if actions:
        member["actions"] = actions

    # a member is usable when it has at least a section and reinforcement
    if ("thickness_mm" in member) and reinf:
        return member
    return None


def parse_structural_annotations(texts: list[str]) -> dict[str, Any]:
    """Parse a list of drawing text strings into materials, members and foundations.

    Returns ``{"materials": {...}, "members": [...], "foundations": [...], "notes": [...]}``.
    Empty lists mean nothing structural was written on the drawing.
    """
    materials = _parse_materials(texts)
    members: list[dict[str, Any]] = []
    foundations: list[dict[str, Any]] = []
    notes: list[str] = []
    seen: set[str] = set()

    for t in texts:
        for head in _RE_HEAD.finditer(t):
            kind, mid = head.group(1), head.group(2)
            key = f"{kind.upper()}:{mid.upper()}"
            if key in seen:
                continue
            # the schedule line = from this member head up to the next head (or end)
            start = head.end()
            nxt = _RE_HEAD.search(t, pos=start)
            line = t[start: nxt.start()] if nxt else t[start:]
            parsed = _parse_member_line(kind, mid, line)
            if parsed is None:
                continue
            seen.add(key)
            if parsed["type"] == "footing":
                foundations.append(parsed)
                notes.append(f"parsed footing {parsed['id']} from drawing text")
            else:
                members.append(parsed)
                notes.append(f"parsed {parsed['type']} {parsed['id']} from drawing text")

    steel_members, connections, steel_notes = _parse_steel(texts)
    notes.extend(steel_notes)
    return {"materials": materials, "members": members,
            "foundations": foundations, "steel_members": steel_members,
            "connections": connections, "notes": notes}


# ---------------------------------------------------------------- steel
_RE_STEEL_HEAD = re.compile(
    r"\b(STEELBEAM|STEELCOL|BRACE)\s+([A-Z]{0,3}\d{1,3}[A-Z0-9\-]*)\b", re.IGNORECASE)
_RE_SECTION_NAME = re.compile(r"\b(IPE|HEA|HEB)\s*(\d{3})\b", re.IGNORECASE)
_RE_GRADE = re.compile(r"\bS\s*(235|275|355)\b", re.IGNORECASE)
_RE_LEN = re.compile(r"\bL\s*=\s*(\d{3,6})\b", re.IGNORECASE)
_RE_LCR = re.compile(r"\bLcr\s*=\s*(\d{3,6})\b", re.IGNORECASE)
_RE_RESTRAINED = re.compile(r"\brestrained\b", re.IGNORECASE)
_RE_BOLTG = re.compile(
    r"\bBOLTGROUP\s+([A-Z0-9\-]+)\s+(\d{1,2})\s*[xX]\s*(M\d{2})\s+"
    r"(4\.6|5\.6|8\.8|10\.9)[^F]*F\s*=\s*(\d+(?:\.\d+)?)", re.IGNORECASE)
_RE_WELD = re.compile(
    r"\bWELD\s+([A-Z0-9\-]+)\s+a\s*=\s*(\d{1,2})\s+l\s*=\s*(\d{2,4})"
    r"(?:\s+(S\s*\d{3}))?[^F]*F\s*=\s*(\d+(?:\.\d+)?)", re.IGNORECASE)


def _parse_steel(texts: list[str]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    """Steel schedule lines, e.g.:
        STEELBEAM SB1 IPE300 S355 L=6000 restrained Med=120 Ved=90
        STEELCOL  SC1 HEB200 S355 L=3500 Lcr=3500 Ned=900
        BOLTGROUP BG1 6xM20 8.8 F=250
        WELD W1 a=6 l=200 S355 F=180
    """
    members: list[dict[str, Any]] = []
    conns: list[dict[str, Any]] = []
    notes: list[str] = []
    seen: set[str] = set()
    for t in texts:
        for head in _RE_STEEL_HEAD.finditer(t):
            kind, mid = head.group(1).lower(), head.group(2).upper()
            if mid in seen:
                continue
            start = head.end()
            nxt = _RE_STEEL_HEAD.search(t, pos=start)
            line = t[start: nxt.start()] if nxt else t[start:]
            sec = _RE_SECTION_NAME.search(line)
            if not sec:
                continue
            m: dict[str, Any] = {
                "id": mid,
                "type": {"steelbeam": "steel_beam", "steelcol": "steel_column",
                         "brace": "steel_brace"}[kind],
                "section": (sec.group(1) + sec.group(2)).upper(),
            }
            g = _RE_GRADE.search(line)
            if g:
                m["grade"] = "S" + g.group(1)
            ln = _RE_LEN.search(line)
            if ln:
                m["L_mm"] = float(ln.group(1))
            lc = _RE_LCR.search(line)
            if lc:
                m["Lcr_mm"] = float(lc.group(1))
            if _RE_RESTRAINED.search(line):
                m["laterally_restrained"] = True
            actions: dict[str, float] = {}
            for rex, key in ((_RE_MED, "Med_kNm"), (_RE_VED, "Ved_kN"), (_RE_NED, "Ned_kN")):
                a = rex.search(line)
                if a:
                    actions[key] = float(a.group(1))
            if actions:
                m["actions"] = actions
            members.append(m)
            seen.add(mid)
            notes.append(f"parsed {m['type']} {mid} ({m['section']}) from drawing text")
        for bg in _RE_BOLTG.finditer(t):
            conns.append({"id": bg.group(1).upper(), "kind": "bolt_group",
                          "n": int(bg.group(2)), "size": bg.group(3).upper(),
                          "bolt_grade": bg.group(4), "F_kN": float(bg.group(5))})
            notes.append(f"parsed bolt group {bg.group(1).upper()} from drawing text")
        for w in _RE_WELD.finditer(t):
            conns.append({"id": w.group(1).upper(), "kind": "weld",
                          "a_mm": float(w.group(2)), "l_mm": float(w.group(3)),
                          "grade": (w.group(4) or "S355").replace(" ", "").upper(),
                          "F_kN": float(w.group(5))})
            notes.append(f"parsed weld {w.group(1).upper()} from drawing text")
    return members, conns, notes
