"""Known-answer tests. Expected values are computed by hand or taken from textbook values
(cited inline), never from the implementation under test."""

import math

import pytest

from app.calculators import CALCULATORS, REGISTRY, CalculationError, run


def out(result: dict, key: str):
    return next(o["value"] for o in result["outputs"] if o["key"] == key)


def calc(cid: str, **inputs):
    return run(REGISTRY[cid], {k: ({"value": v[0], "unit": v[1]} if isinstance(v, tuple) else v) for k, v in inputs.items()})


def test_every_calculator_runs_with_defaults():
    for c in CALCULATORS:
        res = run(c, {})
        assert res["outputs"], c.id
        assert any(o["primary"] for o in res["outputs"]), c.id
        assert c.equations and c.assumptions, c.id
        for f in c.inputs:
            if f.kind == "number":
                assert f.default is not None, (c.id, f.key)


def test_reynolds():
    r = calc("reynolds", rho=(998, "kg/m^3"), velocity=(1, "m/s"), diameter=(0.05, "m"), mu=(1.002e-3, "Pa*s"))
    assert out(r, "re") == pytest.approx(998 * 0.05 / 1.002e-3)
    assert out(r, "regime") == "turbulent"
    r2 = calc("reynolds", rho=(998, "kg/m^3"), velocity=(1, "m/s"), diameter=(50, "mm"), mu=(1.002, "cP"))
    assert out(r2, "re") == pytest.approx(out(r, "re"))


def test_pressure_drop_laminar_matches_hagen_poiseuille():
    mu, d, length, q = 0.5, 0.05, 10.0, 1e-4  # viscous oil -> laminar
    r = calc("pipe_pressure_drop", flow=(q, "m^3/s"), diameter=(d, "m"), length=(length, "m"), roughness=(0.045, "mm"),
             rho=(900, "kg/m^3"), mu=(mu, "Pa*s"), k_minor=0)
    expected = 128 * mu * length * q / (math.pi * d**4)
    assert out(r, "dp") * 1000 == pytest.approx(expected, rel=1e-9)


def test_colebrook_smooth_pipe_moody_value():
    # Smooth pipe at Re = 1e5: f_D = 0.0180 (Moody chart / Prandtl–Karman)
    from app.calculators.library import colebrook

    assert colebrook(1e5, 0.0) == pytest.approx(0.0180, rel=0.01)
    # rough: Re=1e6, e/D=0.001 -> f ≈ 0.0199 (Moody)
    assert colebrook(1e6, 0.001) == pytest.approx(0.0199, rel=0.01)


def test_pump_power():
    r = calc("pump_power", flow=(0.01, "m^3/s"), head=(30, "m"), rho=(1000, "kg/m^3"), efficiency=0.7)
    assert out(r, "hydraulic_power") == pytest.approx(1000 * 9.80665 * 0.01 * 30 / 1000)
    assert out(r, "shaft_power") == pytest.approx(2.941995 / 0.7, rel=1e-6)


def test_lmtd_counter_and_parallel():
    base = dict(th_in=(150, "degC"), th_out=(90, "degC"), tc_in=(30, "degC"), tc_out=(70, "degC"), f_factor=1)
    r = calc("lmtd", arrangement="counter", **base)
    assert out(r, "lmtd") == pytest.approx(20 / math.log(80 / 60))
    p = calc("lmtd", arrangement="parallel", **base)
    assert out(p, "lmtd") == pytest.approx(100 / math.log(120 / 20))
    # equal terminal differences -> LMTD = ΔT
    e = calc("lmtd", arrangement="counter", th_in=(100, "degC"), th_out=(60, "degC"), tc_in=(20, "degC"), tc_out=(60, "degC"), f_factor=1)
    assert out(e, "lmtd") == pytest.approx(40)
    # Fahrenheit input gives the same answer in K
    f = calc("lmtd", arrangement="counter", th_in=(302, "degF"), th_out=(194, "degF"), tc_in=(86, "degF"), tc_out=(158, "degF"), f_factor=1)
    assert out(f, "lmtd") == pytest.approx(out(r, "lmtd"), rel=1e-9)


def test_lmtd_temperature_cross_rejected():
    with pytest.raises(CalculationError):
        calc("lmtd", arrangement="parallel", th_in=(150, "degC"), th_out=(60, "degC"), tc_in=(30, "degC"), tc_out=(100, "degC"), f_factor=1)


def test_hx_duty_area():
    r = calc("hx_duty_area", mdot=(2, "kg/s"), cp=(4.18, "kJ/(kg*K)"), t_in=(30, "degC"), t_out=(70, "degC"),
             u=(500, "W/(m^2*K)"), lmtd=(69.5212, "K"), f_factor=1)
    assert out(r, "duty") == pytest.approx(334.4)
    assert out(r, "area") == pytest.approx(334400 / (500 * 69.5212))


def test_effectiveness_ntu_balanced_counterflow():
    # Cr = 1 counter-current: eps = NTU/(1+NTU). UA = 2000, C = 1000 W/K -> NTU 2, eps 2/3
    r = calc("effectiveness_ntu", u=(200, "W/(m^2*K)"), area=(10, "m^2"), m_h=(1, "kg/s"), cp_h=(1000, "J/(kg*K)"),
             m_c=(1, "kg/s"), cp_c=(1000, "J/(kg*K)"), th_in=(130, "degC"), tc_in=(30, "degC"), arrangement="counter")
    assert out(r, "effectiveness") == pytest.approx(2 / 3)
    assert out(r, "duty") == pytest.approx(2 / 3 * 1000 * 100 / 1000)
    assert out(r, "th_out") == pytest.approx(130 - 66.6667, rel=1e-4)


def test_ntu_formulas_against_incropera_table():
    from app.calculators.library import ntu_effectiveness

    # Incropera Fig. 11.14/11.15 values: counter NTU=1, Cr=0.5 -> 0.565; parallel -> 0.518
    assert ntu_effectiveness(1, 0.5, "counter") == pytest.approx(0.5647, abs=1e-3)
    assert ntu_effectiveness(1, 0.5, "parallel") == pytest.approx(0.5179, abs=1e-3)
    # 1-2 shell-and-tube, NTU=1, Cr=0.5 -> 0.5399 (eq. 11.30a, by hand: 2/(1.5+1.1180*1.3269/0.6731))
    assert ntu_effectiveness(1, 0.5, "shell_1_2") == pytest.approx(0.5399, abs=1e-3)
    assert ntu_effectiveness(2, 0.0, "counter") == pytest.approx(1 - math.exp(-2))


def test_overall_u():
    r = calc("overall_u", h_i=(1000, "W/(m^2*K)"), h_o=(2000, "W/(m^2*K)"), rf_i=(0.0002, "m^2*K/W"), rf_o=(0.0002, "m^2*K/W"),
             k_wall=(50, "W/(m*K)"), thickness=(2, "mm"))
    assert out(r, "u_fouled") == pytest.approx(1 / 0.00194)
    assert out(r, "u_clean") == pytest.approx(1 / 0.00154)


def test_conduction():
    r = calc("plane_wall_conduction", k=(0.8, "W/(m*K)"), area=(10, "m^2"), thickness=(0.2, "m"), t_hot=(40, "degC"), t_cold=(20, "degC"))
    assert out(r, "q") == pytest.approx(800)


def test_gas_density_air():
    # Air at 1 atm, 25 °C: 1.184 kg/m³ (handbook value)
    r = calc("gas_density", pressure=(101.325, "kPa"), temperature=(25, "degC"), mw=(28.97, "g/mol"), z=1)
    assert out(r, "rho") == pytest.approx(1.184, abs=0.001)
    # molar volume at STP-ish 0 °C, 1 atm = 22.414 L/mol
    r0 = calc("gas_density", pressure=(1, "atm"), temperature=(0, "degC"), mw=(28.97, "g/mol"), z=1)
    assert out(r0, "vm") == pytest.approx(22.414, abs=0.001)


def test_raoult():
    r = calc("raoult_binary", x1=0.4, p1sat=(100, "kPa"), p2sat=(40, "kPa"))
    assert out(r, "p_bubble") == pytest.approx(64)
    assert out(r, "y1") == pytest.approx(0.625)


def test_arrhenius():
    r = calc("arrhenius", a=(1e13, "1/s"), ea=(100, "kJ/mol"), t1=(500, "K"), t2=(510, "K"))
    assert out(r, "k1") == pytest.approx(1e13 * math.exp(-100000 / (8.314462618 * 500)))
    assert out(r, "ratio") == pytest.approx(math.exp(100000 / 8.314462618 * (1 / 500 - 1 / 510)))


def test_first_order_reactors():
    # k = 0.23 min^-1, X = 0.9, v0 = 10 L/min -> V_CSTR = 391.3 L, V_PFR = 100.1 L
    r = calc("first_order_reactors", k=(0.23, "1/min"), conversion=0.9, v0=(10, "L/min"))
    assert out(r, "v_cstr") == pytest.approx(0.39130, rel=1e-4)
    assert out(r, "v_pfr") == pytest.approx(10 * math.log(10) / 0.23 / 1000, rel=1e-9)


def test_conversion_selectivity_yield():
    r = calc("conversion_selectivity_yield", na0=100, na=20, nd=60, nu=10, stoich=1)
    assert out(r, "x") == pytest.approx(0.8)
    assert out(r, "yield") == pytest.approx(0.6)
    assert out(r, "sel_frac") == pytest.approx(0.75)
    assert out(r, "sel_du") == pytest.approx(6)
    with pytest.raises(CalculationError):
        calc("conversion_selectivity_yield", na0=10, na=20, nd=0, nu=0, stoich=1)


def test_fick():
    r = calc("fick_diffusion", d=(1e-9, "m^2/s"), c1=(100, "mol/m^3"), c2=(0, "mol/m^3"), length=(1, "mm"))
    assert out(r, "flux") == pytest.approx(1e-4)


def test_distillation_shortcut_classic_case():
    # xF=0.5, xD=0.95, xB=0.05, α=2.5, saturated liquid: Nmin = ln(361)/ln(2.5), Rmin = 1.1 (closed form)
    r = calc("distillation_shortcut", xf=0.5, xd=0.95, xb=0.05, alpha=2.5, q=1.0, r_factor=1.3)
    assert out(r, "nmin") == pytest.approx(math.log(361) / math.log(2.5))
    assert out(r, "rmin") == pytest.approx(1.1, abs=1e-6)
    assert out(r, "r") == pytest.approx(1.43, abs=1e-6)
    x = (1.43 - 1.1) / 2.43
    y = 0.75 * (1 - x**0.5668)
    assert out(r, "n_stages") == pytest.approx((y + math.log(361) / math.log(2.5)) / (1 - y), rel=1e-6)
    # saturated vapor feed needs more reflux
    rv = calc("distillation_shortcut", xf=0.5, xd=0.95, xb=0.05, alpha=2.5, q=0.0, r_factor=1.3)
    assert out(rv, "rmin") > 1.1


def test_mixing():
    r = calc("stream_mixing", m1=(1, "kg/s"), t1=(80, "degC"), cp1=(4.18, "kJ/(kg*K)"), w1=0.3,
             m2=(2, "kg/s"), t2=(20, "degC"), cp2=(4.18, "kJ/(kg*K)"), w2=0.0)
    assert out(r, "t_mix") == pytest.approx(40)
    assert out(r, "w_mix") == pytest.approx(0.1)


@pytest.mark.parametrize(
    "cid,inputs",
    [
        ("reynolds", {"rho": {"value": -1, "unit": "kg/m^3"}}),
        ("reynolds", {"rho": {"value": "abc", "unit": "kg/m^3"}}),
        ("reynolds", {"rho": {"value": 1, "unit": "furlong"}}),
        ("pump_power", {"efficiency": 1.5}),
        ("lmtd", {"th_in": {"value": -300, "unit": "degC"}}),
        ("lmtd", {"arrangement": "sideways"}),
        ("distillation_shortcut", {"xf": 0.99}),
    ],
)
def test_validation_errors(cid, inputs):
    with pytest.raises(CalculationError):
        run(REGISTRY[cid], inputs)


def test_calculator_api(client):
    lst = client.get("/api/calculators").json()["calculators"]
    assert len(lst) >= 15
    spec = client.get("/api/calculators/lmtd").json()
    assert spec["inputs"][0]["units"][0] == "degC"
    r = client.post("/api/calculators/reynolds/run", json={"inputs": {"rho": {"value": 0, "unit": "kg/m^3"}}})
    assert r.status_code == 422 and r.json()["detail"]["field"] == "rho"
    assert client.get("/api/calculators/nope").status_code == 404


def test_save_and_list_calculations(user_client):
    r = user_client.post("/api/calculations", json={"calculator_id": "lmtd", "title": "E-101", "inputs": {}})
    assert r.status_code == 201
    saved = r.json()
    assert saved["result"]["outputs"][0]["key"] == "lmtd"
    assert user_client.get("/api/calculations").json()[0]["title"] == "E-101"
    assert user_client.delete(f"/api/calculations/{saved['id']}").status_code == 204
    assert user_client.get("/api/calculations").json() == []
