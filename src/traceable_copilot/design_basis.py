"""Design Basis of Review.

A professional independent check opens with a design basis statement: which
jurisdiction, which code family and year, which occupancy, which structural
system, which units, which geotechnical approach. A review executed without a
declared basis is not conservative — it is invalid, because every threshold the
engines apply presupposes those answers. This module makes the basis a
first-class, validated, hashed, auditable input, under the platform's standing
rule: **the system never silently assumes a code family, year, risk category,
occupancy class, or geotechnical approach.** A missing required item becomes a
``DB-MISSING-*`` finding of type ``not_reviewed_missing_design_basis`` — the
explicit fourth category alongside potential issues, demo-rule non-compliance,
and advisory risks — and reduces the review readiness score and the affected
specialists' confidence.

Design decisions, stated for review:

* **Conditional criticality.** Geotechnical basis items are required only when
  the design contains foundations; the steel and concrete code declarations
  only when such members exist; transportation/site items are always advisory.
  Requiring a geotechnical design approach for a fit-out review would be noise,
  and noise trains users to ignore the meter.
* **Findings are status ``info``, never ``fail``.** An undeclared basis is not
  a code violation by the design — it is a limit on what the review can claim.
  Keeping DB-* findings out of fail/warning also keeps them structurally
  invisible to the compliance benchmark (which scores only check_type-tagged
  fail/warning findings), so the published precision/recall are untouched.
* **``False`` is an answer.** ``geotechnical_report_available = False`` is a
  *declared* (and reviewable) state, not a missing one; only absent/None/empty
  values count as undeclared. The single exception is
  ``demo_rule_warning_acknowledged``, which must be affirmatively True.
* **Deterministic readiness.** readiness = 100 − 12·(missing critical)
  − 1·(missing optional), floored at zero. No learned component.

Basis confirmation remains the responsibility of a qualified professional;
this module records and enforces declaration, it does not supply answers.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

# (field, group, criticality) — criticality: True = always required;
# "structural"/"steel"/"concrete"/"foundations" = required when the design
# contains such entities; None = optional (advisory).
FIELDS: list[tuple[str, str, Any]] = [
    # Project / legal context
    ("project_name", "project", None), ("project_id", "project", None),
    ("client", "project", None), ("location", "project", None),
    ("country", "project", True), ("city", "project", None),
    ("jurisdiction", "project", True),
    ("authority_having_jurisdiction", "project", None),
    ("project_stage", "project", None), ("review_stage", "project", None),
    ("project_type", "project", None),  # new_build/renovation/fit-out/infrastructure/mixed-use
    ("intended_use_of_review", "project", None),
    ("reviewer_role", "project", None),
    # Code and standards basis
    ("building_code_family", "codes", True),
    ("building_code_year", "codes", True),
    ("fire_code", "codes", None), ("accessibility_standard", "codes", None),
    ("structural_code_family", "codes", "structural"),
    ("concrete_code", "codes", "concrete"), ("steel_code", "codes", "steel"),
    ("loading_code", "codes", "structural"),
    ("geotechnical_code", "codes", "foundations"),
    ("transportation_standard", "codes", None),
    ("internal_client_standards", "codes", None),
    ("uploaded_code_documents", "codes", None),
    ("demo_rule_warning_acknowledged", "codes", True),
    # Architecture / life-safety basis
    ("occupancy_classification", "life_safety", True),
    ("mixed_occupancy_flag", "life_safety", None),
    ("construction_type", "life_safety", None),
    ("sprinklered_status", "life_safety", None),
    ("number_of_storeys", "life_safety", None),
    ("gross_floor_area", "life_safety", None),
    ("occupant_load_basis", "life_safety", None),
    ("egress_strategy", "life_safety", None),
    ("accessibility_scope", "life_safety", None),
    # Structural basis
    ("structural_system", "structural", "structural"),
    ("gravity_system", "structural", None), ("lateral_system", "structural", None),
    ("material_systems", "structural", None),
    ("risk_category", "structural", True),
    ("design_life", "structural", None),
    ("load_combinations_defined", "structural", "structural"),
    ("dead_load_basis", "structural", None), ("live_load_basis", "structural", None),
    ("wind_design_basis", "structural", None),
    ("seismic_design_basis", "structural", None),
    ("snow_rain_thermal_basis", "structural", None),
    ("robustness_basis", "structural", None),
    # Geotechnical basis
    ("geotechnical_report_available", "geotechnical", "foundations"),
    ("ground_investigation_available", "geotechnical", None),
    ("groundwater_known", "geotechnical", None),
    ("foundation_type_assumed", "geotechnical", None),
    ("geotechnical_design_approach", "geotechnical", "foundations"),
    ("bearing_capacity_basis", "geotechnical", None),
    ("settlement_criteria", "geotechnical", None),
    ("liquefaction_screening_required", "geotechnical", None),
    ("slope_stability_relevant", "geotechnical", None),
    ("excavation_support_relevant", "geotechnical", None),
    # Transportation / site basis (advisory in this build)
    ("site_access_type", "transport", None), ("road_classification", "transport", None),
    ("parking_basis", "transport", None), ("loading_dropoff_requirements", "transport", None),
    ("fire_truck_access_required", "transport", None),
    ("traffic_impact_study_required", "transport", None),
    ("pedestrian_access_strategy", "transport", None),
    ("service_vehicle_strategy", "transport", None),
    # Units and coordinates
    ("unit_system", "units", True),
    ("length_units", "units", None), ("force_units", "units", None),
    ("stress_units", "units", None), ("drawing_scale_basis", "units", None),
    ("coordinate_reference_system", "units", None),
]

GROUP_LABELS = {"project": "Project & legal context", "codes": "Codes & standards",
                "life_safety": "Architecture & life safety", "structural": "Structural",
                "geotechnical": "Geotechnical", "transport": "Transportation & site",
                "units": "Units & coordinates"}

DISCLAIMER = ("The design basis of review must be confirmed by a qualified "
              "professional. This module records declarations; it never supplies "
              "them, and demonstration rules remain not-legal-code regardless of "
              "the basis declared.")


def empty_basis() -> dict[str, Any]:
    return {name: None for name, _g, _c in FIELDS}


def example_complete_basis() -> dict[str, Any]:
    """A fully declared demonstration basis (used by tests and the UI preset)."""
    b = empty_basis()
    b.update({
        "project_name": "GA demonstration project", "project_id": "GA-001",
        "client": "Demonstration", "location": "Demonstration site",
        "country": "Demonstration", "city": "Demonstration",
        "jurisdiction": "Generic demonstration profile",
        "authority_having_jurisdiction": "Not applicable (demonstration)",
        "project_stage": "schematic", "review_stage": "early-stage",
        "project_type": "new_build",
        "intended_use_of_review": "internal early-stage screening",
        "reviewer_role": "independent reviewer (demonstration)",
        "building_code_family": "generic_demo", "building_code_year": "2024-demo",
        "structural_code_family": "Eurocode (demonstration)",
        "concrete_code": "EN 1992 (demonstration)",
        "steel_code": "EN 1993 (demonstration)",
        "loading_code": "EN 1990/1991 (demonstration)",
        "geotechnical_code": "EN 1997 (demonstration)",
        "demo_rule_warning_acknowledged": True,
        "occupancy_classification": "office (demonstration)",
        "structural_system": "concrete frame with steel secondary members",
        "risk_category": "II / CC2 (demonstration)",
        "load_combinations_defined": True,
        "geotechnical_report_available": False,
        "geotechnical_design_approach": "DA2 (demonstration)",
        "unit_system": "SI",
    })
    return b


def _declared(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str) and not value.strip():
        return False
    if isinstance(value, (list, dict)) and not value:
        return False
    return True   # False (bool) IS a declared answer


def _entities(design: dict[str, Any]) -> dict[str, bool]:
    d = design or {}
    concrete = bool(d.get("members"))
    steel = bool(d.get("steel_members") or d.get("connections"))
    return {"foundations": bool(d.get("foundations")), "steel": steel,
            "concrete": concrete, "structural": concrete or steel}


def required_fields(design: dict[str, Any]) -> list[str]:
    ent = _entities(design)
    out = []
    for name, _g, crit in FIELDS:
        if crit is True or (isinstance(crit, str) and ent.get(crit)):
            out.append(name)
    return out


def validate_basis(basis: dict[str, Any] | None,
                   design: dict[str, Any] | None = None) -> dict[str, Any]:
    basis = basis or {}
    req = required_fields(design or {})
    missing_critical = [f for f in req if not _declared(basis.get(f))]
    if "demo_rule_warning_acknowledged" not in missing_critical \
            and basis.get("demo_rule_warning_acknowledged") is not True:
        missing_critical.append("demo_rule_warning_acknowledged")
    optional = [n for n, _g, c in FIELDS if n not in req]
    missing_optional = [f for f in optional if not _declared(basis.get(f))]
    declared = sum(1 for n, _g, _c in FIELDS if _declared(basis.get(n)))
    readiness = max(0, 100 - 12 * len(missing_critical) - 1 * len(missing_optional))
    return {"required": req, "missing_critical": missing_critical,
            "missing_optional": missing_optional,
            "completeness": round(declared / len(FIELDS), 3),
            "readiness_score": readiness,
            "basis_declared": bool(basis) and not missing_critical}


def basis_findings(basis: dict[str, Any] | None,
                   design: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """One DB-MISSING-* finding per missing required item — status info,
    finding_type not_reviewed_missing_design_basis, never a benchmark event."""
    v = validate_basis(basis, design)
    out = []
    for i, field in enumerate(v["missing_critical"], 1):
        label = field.replace("_", " ")
        out.append({
            "finding_id": f"DB-{i:03d}",
            "rule_id": f"DB-MISSING-{field.upper().replace('_', '-')}",
            "discipline": "qa_qc", "element": {"id": "design_basis",
                                               "type": "design_basis"},
            "status": "info", "severity": "high",
            "finding_type": "not_reviewed_missing_design_basis",
            "missing_inputs": [label],
            "required_inputs": [label], "available_inputs": [],
            "assumptions": ["no assumption substituted — the platform never "
                            "silently assumes a code family, year, risk "
                            "category, occupancy class, or geotechnical "
                            "approach"],
            "human_reviewer_required": True,
            "clause_reference": None,
            "calculation": {},
            "explanation": {"answer": f"Design basis item '{label}' is not "
                                      f"declared. Checks that presuppose it are "
                                      f"limited in validity: this is 'not "
                                      f"reviewed', not 'no issue'. "
                                      f"{DISCLAIMER}"},
            "recommended_action": f"Declare '{label}' on the Design Basis page "
                                  f"(confirmed by a qualified professional) and "
                                  f"re-run the review.",
        })
    return out


def basis_hash(basis: dict[str, Any] | None) -> str:
    canonical = json.dumps(basis or {}, sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
