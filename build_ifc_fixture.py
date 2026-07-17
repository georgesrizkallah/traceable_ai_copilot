"""Authors a small but realistic structural IFC fixture for testing BIM ingestion.

Produces a water-retaining tank: a wall (custom rebar + waterstop joint psets,
Revit/Tekla style), a base slab (IfcReinforcingMesh), and a roof beam — with
concrete grade, cover and exposure — so the structural engine can review a model
nobody had to retype. Run: python build_ifc_fixture.py
"""

from __future__ import annotations

import ifcopenshell
from ifcopenshell.api import run

OUT = "data/structural/water_tank_bim.ifc"


def _pset(m, product, name, props):
    ps = run("pset.add_pset", m, product=product, name=name)
    run("pset.edit_pset", m, pset=ps, properties=props)


def _qto(m, product, name, props):
    q = run("pset.add_qto", m, product=product, name=name)
    run("pset.edit_qto", m, qto=q, properties=props)


def build() -> str:
    m = run("project.create_file", version="IFC4")
    run("root.create_entity", m, ifc_class="IfcProject", name="Buried Water Tank (BIM)")
    length = run("unit.add_si_unit", m, unit_type="LENGTHUNIT")  # metre (no prefix)
    run("unit.assign_unit", m, units=[length])

    # --- Wall: water-retaining, custom rebar pset + waterstop joint ---
    wall = run("root.create_entity", m, ifc_class="IfcWall", name="WALL-1")
    wall.ObjectType = "water_tank_wall"
    _qto(m, wall, "Qto_WallBaseQuantities", {"Width": 0.30, "Length": 6.0, "Height": 4.0})
    _pset(m, wall, "Pset_ConcreteElementGeneral",
          {"Cover": 0.045, "CompressiveStrength": 35e6, "ExposureClass": "XD2"})
    _pset(m, wall, "Pset_ReinforcementLayout",
          {"MainBarDiameter": 0.016, "Layers": 2, "BarsPerLayer": 6,
           "BarSpacing": 0.15, "LinkDiameter": 0.010})
    _pset(m, wall, "Pset_JointDetail",
          {"WaterRetaining": True, "Waterstop": True,
           "WaterstopHeightAboveBase": 0.10, "KickerHeight": 0.15})

    # --- Base slab: reinforcing mesh, tight cover for aggressive exposure ---
    slab = run("root.create_entity", m, ifc_class="IfcFooting", name="BASE-SLAB-1")
    slab.ObjectType = "raft_base"
    _qto(m, slab, "Qto_SlabBaseQuantities", {"Width": 0.40})
    _pset(m, slab, "Pset_ConcreteElementGeneral",
          {"Cover": 0.050, "CompressiveStrength": 35e6, "ExposureClass": "XD2",
           "WaterRetaining": True})
    mesh = run("root.create_entity", m, ifc_class="IfcReinforcingMesh", name="MESH-BASE")
    mesh.LongitudinalBarNominalDiameter = 0.020
    mesh.TransverseBarNominalDiameter = 0.016
    mesh.LongitudinalBarSpacing = 0.15
    mesh.TransverseBarSpacing = 0.20
    run("aggregate.assign_object", m, products=[mesh], relating_object=slab)

    # --- Roof beam: deliberately slender to exercise span/depth (deflection) ---
    beam = run("root.create_entity", m, ifc_class="IfcBeam", name="ROOF-BEAM-1")
    _qto(m, beam, "Qto_BeamBaseQuantities", {"Length": 8.0, "Width": 0.30, "Depth": 0.30})
    _pset(m, beam, "Pset_ConcreteElementGeneral",
          {"Cover": 0.035, "CompressiveStrength": 35e6, "ExposureClass": "XC3"})
    _pset(m, beam, "Pset_ReinforcementLayout",
          {"MainBarDiameter": 0.020, "Layers": 1, "BarsPerLayer": 4,
           "BarSpacing": 0.08, "LinkDiameter": 0.010, "SupportCondition": "simply_supported"})

    m.write(OUT)
    return OUT


if __name__ == "__main__":
    path = build()
    print("wrote", path)
