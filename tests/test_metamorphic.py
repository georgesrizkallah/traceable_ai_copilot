"""Metamorphic tests for the Eurocode 2 analysis library.

Metamorphic testing checks *relations between outputs* that must hold for any
input, rather than a single hard-coded value — the right tool for numerical
engineering code where exact outputs are hard to enumerate but physical
monotonicities are known. Each test encodes a property a structural engineer
would insist on (more steel -> more moment capacity, more load -> more
utilisation, and so on). Randomised over many sections with a fixed seed.
"""

from __future__ import annotations

import random

import pytest

from src.traceable_copilot import structural_analysis as sa


def _rng():
    return random.Random(20260621)


def test_flexure_monotonic_in_steel_area():
    rng = _rng()
    for _ in range(120):
        b = rng.uniform(250, 400); d = rng.uniform(350, 650)
        fck = rng.choice([25, 30, 35, 40]); As = rng.uniform(400, 1800)
        m1 = sa.flexural_capacity(b, d, As, fck, 500).Mrd_kNm
        m2 = sa.flexural_capacity(b, d, As * 1.15, fck, 500).Mrd_kNm
        assert m2 >= m1 - 1e-6        # more tension steel never reduces M_Rd (pre-balanced)


def test_flexure_monotonic_in_effective_depth():
    rng = _rng()
    for _ in range(120):
        b = rng.uniform(250, 400); d = rng.uniform(350, 600)
        As = rng.uniform(500, 1500); fck = rng.choice([25, 30, 35])
        assert sa.flexural_capacity(b, d * 1.1, As, fck, 500).Mrd_kNm >= \
               sa.flexural_capacity(b, d, As, fck, 500).Mrd_kNm - 1e-6


def test_flexure_lever_arm_bounds():
    rng = _rng()
    for _ in range(120):
        b = rng.uniform(250, 400); d = rng.uniform(350, 650)
        As = rng.uniform(400, 2500); fck = rng.choice([25, 30, 35, 40])
        fr = sa.flexural_capacity(b, d, As, fck, 500)
        assert 0 < fr.z_mm < d           # lever arm strictly inside the section
        assert 0 < fr.x_mm < d           # neutral axis inside the section


def test_utilisation_monotonic_in_applied_moment():
    fr_lo = sa.flexural_capacity(300, 450, 1470, 30, 500, Med_kNm=100)
    fr_hi = sa.flexural_capacity(300, 450, 1470, 30, 500, Med_kNm=200)
    assert fr_hi.utilisation > fr_lo.utilisation


def test_shear_links_increase_capacity():
    rng = _rng()
    for _ in range(60):
        bw = rng.uniform(250, 400); d = rng.uniform(350, 600)
        s1 = sa.shear_capacity(bw, d, 1200, 30, 500, Asw_mm2=100, s_mm=250)
        s2 = sa.shear_capacity(bw, d, 1200, 30, 500, Asw_mm2=100, s_mm=150)  # tighter spacing
        assert s2.VRd_s_kN >= s1.VRd_s_kN


def test_shear_vrdc_increases_with_steel_ratio():
    a = sa.shear_capacity(300, 450, 800, 30, 500).VRd_c_kN
    b = sa.shear_capacity(300, 450, 1600, 30, 500).VRd_c_kN
    assert b >= a


def test_crack_width_monotonic_in_steel_stress():
    w1 = sa.crack_width(16, 45, 150, 35, 500, 300, 247, 1000, 1340)["wk_mm"]
    w2 = sa.crack_width(16, 45, 250, 35, 500, 300, 247, 1000, 1340)["wk_mm"]
    assert w2 > w1                       # higher service stress -> wider crack


def test_crack_width_monotonic_in_bar_diameter():
    w1 = sa.crack_width(12, 45, 200, 35, 500, 300, 247, 1000, 1340)["wk_mm"]
    w2 = sa.crack_width(25, 45, 200, 35, 500, 300, 247, 1000, 1340)["wk_mm"]
    assert w2 > w1                       # larger bars -> wider cracks (fewer, larger)


def test_anchorage_linear_in_diameter():
    a1 = sa.anchorage_length(16, 30, 500)["lb_rqd_mm"]
    a2 = sa.anchorage_length(32, 30, 500)["lb_rqd_mm"]
    assert abs(a2 / a1 - 2.0) < 0.05     # l_b,rqd proportional to phi


def test_anchorage_shorter_for_higher_concrete_grade():
    low = sa.anchorage_length(20, 25, 500)["lbd_mm"]
    high = sa.anchorage_length(20, 40, 500)["lbd_mm"]
    assert high < low                    # better bond in stronger concrete


def test_column_capacity_increases_with_section_and_steel():
    base = sa.column_axial_capacity(300, 300, 1200, 30, 500)["Nrd_kN"]
    bigger = sa.column_axial_capacity(400, 400, 1200, 30, 500)["Nrd_kN"]
    more_steel = sa.column_axial_capacity(300, 300, 2400, 30, 500)["Nrd_kN"]
    assert bigger > base and more_steel > base


def test_slenderness_increases_with_length():
    short = sa.slenderness(3000, 300)["lambda"]
    tall = sa.slenderness(6000, 300)["lambda"]
    assert tall > short and abs(tall / short - 2.0) < 0.01


def test_punching_utilisation_monotonic_in_load():
    u1 = sa.punching_shear(400, 300, 300, 250, 30)["utilisation"]
    u2 = sa.punching_shear(800, 300, 300, 250, 30)["utilisation"]
    assert u2 > u1


def test_deflection_limit_positive_and_K_scales():
    ss = sa.deflection_span_depth_limit(0.005, 30, 1.0)
    cant = sa.deflection_span_depth_limit(0.005, 30, 0.4)
    assert ss > 0 and cant > 0
    assert abs(cant / ss - 0.4) < 0.01   # K scales the limit linearly


def test_partial_factors_reduce_design_strengths():
    # design strengths must be below characteristic values
    assert sa.fcd(30) < 30
    assert sa.fyd(500) < 500
    assert sa.fctd(30) < sa.fctm(30)
