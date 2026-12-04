"""Phase 3 calculators: known-answer tests (hand calculations / textbook behaviour), sweep and unit conversion."""

import math

import pytest

from app.calculators import REGISTRY, CalculationError, run
from app.calculators.workspace import f_factor_1_2, mccabe_thiele, pr_ln_phi, pr_roots


def out(calc_id: str, inputs: dict | None = None) -> dict:
    res = run(REGISTRY[calc_id], inputs or {})
    return {o["key"]: o["value"] for o in res["outputs"]} | {"_res": res}


def q(value, unit=None):
    return {"value": value, "unit": unit} if unit else value


# --------------------------------------------------------------------------- thermodynamics


def test_peng_robinson_ideal_gas_limit():
    r = out("peng_robinson", {"component": "methane", "t": q(300, "K"), "p": q(0.01, "bar")})
    assert r["z"] == pytest.approx(1.0, abs=1e-3)
    assert r["phi"] == pytest.approx(1.0, abs=1e-3)


def test_peng_robinson_reproduces_n_butane_vapor_pressure():
    """At saturation the liquid and vapor fugacities are equal; PR's P_sat for n-butane at 350 K is ≈ 9.4 bar
    (measured ≈ 9.4 bar), so the equal-fugacity pressure must land within 3 %."""
    tc, pc, w = 425.12, 37.96e5, 0.200

    def diff(p: float) -> float:
        roots, a, b = pr_roots(350.0, p, tc, pc, w)
        return pr_ln_phi(roots[0], a, b) - pr_ln_phi(roots[-1], a, b)

    lo, hi = 6e5, 13e5
    for _ in range(80):
        mid = (lo + hi) / 2
        if diff(lo) * diff(mid) <= 0:
            hi = mid
        else:
            lo = mid
    assert (lo + hi) / 2 / 1e5 == pytest.approx(9.4, rel=0.03)


def test_peng_robinson_two_roots_and_custom_component():
    r = out("peng_robinson", {"component": "n_butane", "t": q(350, "K"), "p": q(5, "bar")})
    assert r["phase"] == "vapor-like" and r["z"] > 0.8  # below P_sat -> vapor stable
    liq = out("peng_robinson", {"component": "n_butane", "t": q(350, "K"), "p": q(20, "bar")})
    assert liq["phase"] == "liquid-like" and liq["density"] > 450
    custom = out("peng_robinson", {"component": "custom", "t": q(300, "K"), "p": q(50, "bar"), "tc": q(190.56, "K"), "pc": q(45.99, "bar"), "omega": 0.011, "mw": q(16.043, "g/mol")})
    preset = out("peng_robinson", {"component": "methane", "t": q(300, "K"), "p": q(50, "bar")})
    assert custom["z"] == pytest.approx(preset["z"], rel=1e-9)


def test_antoine_water_normal_boiling_point():
    r = out("antoine", {"t": q(100, "degC"), "p_target": q(101.325, "kPa")})
    assert r["psat_mmhg"] == pytest.approx(760.0, abs=0.5)
    assert r["tsat"] == pytest.approx(100.0, abs=0.05)


def test_rachford_rice_hand_solution():
    # z = (0.5, 0.5), K = (2, 0.5): 0.5/(1+β) = 0.25/(1-0.5β) -> β = 0.5
    r = out("flash_rr", {"z1": 0.5, "k1": 2, "z2": 0.5, "k2": 0.5, "z3": 0, "k3": 1})
    assert r["beta"] == pytest.approx(0.5, abs=1e-9)
    assert r["x1"] == pytest.approx(1 / 3, abs=1e-9) and r["y1"] == pytest.approx(2 / 3, abs=1e-9)
    sub = out("flash_rr", {"z1": 0.5, "k1": 0.9, "z2": 0.5, "k2": 0.5, "z3": 0, "k3": 1})
    assert sub["beta"] == 0.0 and "subcooled" in sub["state"]


def test_flash_needs_two_components():
    with pytest.raises(CalculationError):
        run(REGISTRY["flash_rr"], {"z1": 1, "k1": 2, "z2": 0, "z3": 0})


# --------------------------------------------------------------------------- separations


def test_mccabe_thiele_bounds_and_total_reflux():
    base = {"zf": 0.5, "xd": 0.95, "xb": 0.05, "alpha": 2.5, "q": 1}
    r = out("mccabe_thiele", base | {"r_factor": 1.3})
    nmin = math.log(19 * 19) / math.log(2.5)
    assert r["rmin"] == pytest.approx((0.95 - 2.5 * 0.5 / 1.75) / (2.5 * 0.5 / 1.75 - 0.5), rel=1e-9)  # = 1.1
    assert nmin < r["stages"] < 2.5 * nmin
    assert 1 <= r["feed_stage"] <= math.ceil(r["stages"])
    near_total = out("mccabe_thiele", base | {"r_factor": 20})
    assert nmin <= near_total["stages"] <= nmin + 1.2  # approaches the Fenske minimum
    chart = r["_res"]["charts"][0]
    assert chart["title"].startswith("McCabe") and any(s["kind"] == "step" for s in chart["series"])


def test_mccabe_thiele_vapor_feed_and_pinch_guard():
    r = out("mccabe_thiele", {"zf": 0.5, "xd": 0.95, "xb": 0.05, "alpha": 2.5, "q": 0, "r_factor": 1.5})
    assert r["rmin"] > 1.1  # a saturated-vapor feed needs more reflux than a liquid feed
    with pytest.raises(CalculationError):
        mccabe_thiele(0.95, 0.05, 0.5, 1.0, 1.1001, 2.5, max_stages=30)


def test_kremser_and_ntu_hand_values():
    # A = 1.4, 90 % absorbed: N = ln(10·(1-1/1.4)+1/1.4)/ln 1.4 = 3.78; N_OG = ln(...)/(1-1/A) = 4.46
    r = out("kremser", {"y_in": 0.02, "y_out": 0.002, "x_in": 0, "m": 1, "l_over_v": 1.4, "hog": q(0.5, "m")})
    assert r["stages"] == pytest.approx(3.783, abs=0.002)
    assert r["nog"] == pytest.approx(4.455, abs=0.002)
    assert r["height"] == pytest.approx(0.5 * r["nog"])
    with pytest.raises(CalculationError):  # A = 0.8 cannot absorb 90 %
        run(REGISTRY["kremser"], {"y_in": 0.02, "y_out": 0.002, "m": 1, "l_over_v": 0.8})


# --------------------------------------------------------------------------- heat transfer


def test_tube_htc_correlations():
    # Re = 1e4, Pr = 7: Dittus–Boelter 79.4, Gnielinski 79.5 (hand calculation)
    r = out("tube_htc", {"velocity": 0.5, "d": q(0.02, "m"), "rho": 1000, "mu": q(0.001, "Pa*s"), "cp": q(4200, "J/(kg*K)"), "k": 0.6})
    assert r["re"] == pytest.approx(1e4) and r["pr"] == pytest.approx(7)
    assert r["nu_db"] == pytest.approx(79.39, abs=0.1)
    assert r["nu"] == pytest.approx(79.5, abs=0.3)
    assert r["h"] == pytest.approx(r["nu"] * 0.6 / 0.02)


def test_f_factor_known_value_and_limit():
    assert f_factor_1_2(1.0, 0.4) == pytest.approx(0.921, abs=0.001)
    r = out("lmtd_f_factor", {"th_in": q(100, "degC"), "th_out": q(60, "degC"), "tc_in": q(0, "degC"), "tc_out": q(40, "degC")})
    assert r["f"] == pytest.approx(0.921, abs=0.001) and r["dtm"] == pytest.approx(0.921 * 60, abs=0.1)
    with pytest.raises(CalculationError):  # temperature cross beyond the 1–2 limit
        run(REGISTRY["lmtd_f_factor"], {"th_in": q(100, "degC"), "th_out": q(40, "degC"), "tc_in": q(20, "degC"), "tc_out": q(90, "degC")})


def test_radiation_small_body():
    r = out("radiation", {"geometry": "enclosure", "t1": q(500, "degC"), "t2": q(25, "degC"), "e1": 0.8, "area": q(1, "m^2")})
    expected = 0.8 * 5.670374419e-8 * (773.15**4 - 298.15**4) / 1000
    assert r["q"] == pytest.approx(expected, rel=1e-9) and r["q"] == pytest.approx(15.85, abs=0.01)


# --------------------------------------------------------------------------- fluids


def test_orifice_cv_npsh_hand_values():
    assert out("orifice")["q"] == pytest.approx(31.52, abs=0.01)
    assert out("control_valve_cv", {"q": q(100, "gallon/minute"), "dp": q(25, "psi"), "sg": 1})["cv"] == pytest.approx(20.0, rel=1e-6)
    n = out("npsh_available")
    assert n["npsha"] == pytest.approx((101325 - 3170) / (997 * 9.80665) + 2 - 0.5, rel=1e-9)
    low = run(REGISTRY["npsh_available"], {"z": q(-4, "m"), "npshr": q(5, "m")})
    assert any("cavitation" in w for w in low["warnings"])


def test_compressor_single_and_multistage():
    r = out("compressor", {"eta": 1.0, "stages": 1})
    cp = 1.4 * 8.314462618 / (0.02897 * 0.4)
    t2s = 300.15 * 4 ** (0.4 / 1.4)
    assert r["t2"] == pytest.approx(t2s - 273.15, rel=1e-9)
    assert r["power"] == pytest.approx(cp * (t2s - 300.15) / 1000, rel=1e-9)  # ≈ 146.3 kW
    two = out("compressor", {"eta": 1.0, "stages": 2})
    assert two["power"] < r["power"] and two["saving"] > 5 and two["ratio"] == pytest.approx(2.0)


# --------------------------------------------------------------------------- reactions & economics


def test_reaction_calculators():
    assert out("adiabatic_rise")["dt"] == pytest.approx(100e3 * 0.9 * 2000 / (1000 * 4000))  # 45 K
    k = out("equilibrium_constant", {"t": q(400, "K")})["k_t"]  # water-gas shift, constant ΔH
    assert math.log(k) == pytest.approx(28600 / (8.314462618 * 298.15) + 41200 / 8.314462618 * (1 / 400 - 1 / 298.15), rel=1e-9)
    assert k == pytest.approx(1490, rel=0.01)
    one = out("cstr_series", {"k": q(0.1, "1/min"), "tau": q(20, "min"), "n": 1})
    assert one["x"] == pytest.approx(200 / 3, rel=1e-9)  # kτ/(1+kτ)
    three = out("cstr_series", {"k": q(0.1, "1/min"), "tau": q(20, "min"), "n": 3})
    assert three["x"] == pytest.approx(78.4, abs=1e-9) and three["x"] < three["x_pfr"]


def test_economics_hand_values():
    assert out("cost_scaling")["c2"] == pytest.approx(100000 * 2**0.6 * 1.6, rel=1e-12)
    r = out("npv_irr")
    assert r["npv"] == pytest.approx(-1e6 + 3e5 * (1 - 1.1**-5) / 0.1, rel=1e-9)  # 137 236
    assert r["irr"] == pytest.approx(15.24, abs=0.01)
    assert r["payback"] == pytest.approx(1e6 / 3e5)
    neg = out("npv_irr", {"cash_flow": -1})
    assert isinstance(neg["irr"], str) and isinstance(neg["payback"], str)


def test_every_calculator_runs_with_defaults():
    for cid, calc in REGISTRY.items():
        res = run(calc, {})
        assert res["outputs"], cid
        assert any(o["primary"] for o in res["outputs"]), cid


# --------------------------------------------------------------------------- API


def test_sweep_endpoint(client):
    r = client.post("/api/calculators/cstr_series/sweep", json={"inputs": {}, "vary": "n", "start": 1, "stop": 10, "points": 10})
    assert r.status_code == 200, r.text
    body = r.json()
    conv = next(s for s in body["outputs"] if s["key"] == "x")
    assert len(body["x"]) == 10 and conv["values"][0] == pytest.approx(200 / 3) and conv["values"] == sorted(conv["values"])

    # invalid points become null instead of failing the whole sweep
    r = client.post("/api/calculators/mccabe_thiele/sweep", json={"vary": "xb", "start": 0.01, "stop": 0.7, "points": 5})
    body = r.json()
    assert body["errors"][-1] is not None and next(s for s in body["outputs"] if s["key"] == "stages")["values"][-1] is None

    assert client.post("/api/calculators/mccabe_thiele/sweep", json={"vary": "nope", "start": 0, "stop": 1}).status_code == 422
    assert client.post("/api/calculators/lmtd/sweep", json={"vary": "th_in", "start": 0, "stop": 1, "unit": "furlong"}).status_code == 422


def test_unit_conversion_endpoint(client):
    cats = client.get("/api/units").json()["categories"]
    assert any(c["name"] == "Pressure" and "psi" in c["units"] for c in cats)
    r = client.post("/api/units/convert", json={"value": 100, "from_unit": "degC", "to_unit": "degF"}).json()
    assert r["value"] == pytest.approx(212) and r["factor"] is None
    r = client.post("/api/units/convert", json={"value": 1, "from_unit": "lbmol/h", "to_unit": "mol/s"}).json()
    assert r["value"] == pytest.approx(453.59237 / 3600) and r["factor"] == pytest.approx(r["value"])
    assert client.post("/api/units/convert", json={"value": 1, "from_unit": "bar", "to_unit": "kg"}).status_code == 422
    assert client.post("/api/units/convert", json={"value": 1, "from_unit": "bogus", "to_unit": "kg"}).status_code == 422
