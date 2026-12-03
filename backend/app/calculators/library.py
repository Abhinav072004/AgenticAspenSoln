"""Engineering calculator library (Phase 1). Every function works in SI units.

References used for the equations:
- Incropera, DeWitt, Bergman, Lavine. Fundamentals of Heat and Mass Transfer.
- Fogler. Elements of Chemical Reaction Engineering.
- McCabe, Smith, Harriott. Unit Operations of Chemical Engineering.
- Seader, Henley, Roper. Separation Process Principles.
- Perry's Chemical Engineers' Handbook.
"""

import math

from .core import Calc, CalculationError, Calculator, G, InputField, R, fmt

T_U = ("degC", "K", "degF")
P_U = ("kPa", "Pa", "bar", "atm", "psi", "MPa")
L_U = ("m", "mm", "cm", "inch", "ft")
RHO_U = ("kg/m^3", "g/cm^3", "lb/ft^3")
MU_U = ("cP", "Pa*s", "mPa*s")
QV_U = ("m^3/h", "m^3/s", "L/min", "L/s", "gallon/minute")
MD_U = ("kg/s", "kg/h", "lb/h")
CP_U = ("kJ/(kg*K)", "J/(kg*K)")
H_U = ("W/(m^2*K)", "kW/(m^2*K)")
RF_U = ("m^2*K/W",)
K_U = ("W/(m*K)",)
A_U = ("m^2", "ft^2")
EA_U = ("kJ/mol", "J/mol", "kcal/mol")
RATE_U = ("1/s", "1/min", "1/h")

REFS_HT = ("Incropera et al., Fundamentals of Heat and Mass Transfer, ch. 3 & 11",)
REFS_FM = ("McCabe, Smith & Harriott, Unit Operations of Chemical Engineering, ch. 5", "Colebrook (1939)")
REFS_RX = ("Fogler, Elements of Chemical Reaction Engineering, ch. 2–5",)
REFS_SEP = ("Seader, Henley & Roper, Separation Process Principles, ch. 7 & 9",)


def _regime(re_: float) -> str:
    return "laminar" if re_ < 2300 else ("transitional" if re_ < 4000 else "turbulent")


# --------------------------------------------------------------------------- fluid mechanics


def _reynolds(v: dict, c: Calc) -> None:
    re_ = v["rho"] * v["velocity"] * v["diameter"] / v["mu"]
    c.step("Reynolds number from density, velocity, diameter and viscosity", rf"Re = \frac{{\rho v D}}{{\mu}} = {fmt(re_)}")
    c.out("re", "Reynolds number", re_, "", primary=True)
    c.out("regime", "Flow regime (pipe flow)", _regime(re_))
    if 2300 <= re_ < 4000:
        c.warn("Transitional flow: friction and heat-transfer correlations are unreliable in this range.")


def colebrook(re_: float, rel_rough: float) -> float:
    """Darcy friction factor from the Colebrook–White equation (fixed-point iteration)."""
    f = 0.25 / math.log10(rel_rough / 3.7 + 5.74 / re_**0.9) ** 2  # Swamee–Jain start
    for _ in range(100):
        new = (-2.0 * math.log10(rel_rough / 3.7 + 2.51 / (re_ * math.sqrt(f)))) ** -2
        if abs(new - f) < 1e-12:
            return new
        f = new
    return f


def _pressure_drop(v: dict, c: Calc) -> None:
    d, q = v["diameter"], v["flow"]
    area = math.pi * d**2 / 4
    vel = q / area
    re_ = v["rho"] * vel * d / v["mu"]
    rr = v["roughness"] / d
    c.step("Mean velocity", rf"v = \frac{{Q}}{{\pi D^2/4}} = {fmt(vel)}\ \mathrm{{m/s}}")
    c.step("Reynolds number", rf"Re = \frac{{\rho v D}}{{\mu}} = {fmt(re_)}")
    if re_ < 2300:
        f = 64 / re_
        c.step("Laminar flow: Hagen–Poiseuille friction factor", rf"f_D = 64/Re = {fmt(f)}")
    else:
        f = colebrook(re_, rr)
        c.step(
            "Turbulent flow: Colebrook–White, solved iteratively",
            rf"\frac{{1}}{{\sqrt{{f_D}}}} = -2\log_{{10}}\left(\frac{{\varepsilon/D}}{{3.7}} + \frac{{2.51}}{{Re\sqrt{{f_D}}}}\right) \Rightarrow f_D = {fmt(f)}",
        )
        if re_ < 4000:
            c.warn("Transitional regime (2300 ≤ Re < 4000): the friction factor is uncertain.")
    dyn = v["rho"] * vel**2 / 2
    dp_f = f * v["length"] / d * dyn
    dp_m = v["k_minor"] * dyn
    dp = dp_f + dp_m
    c.step("Frictional loss (Darcy–Weisbach)", rf"\Delta P_f = f_D \frac{{L}}{{D}} \frac{{\rho v^2}}{{2}} = {fmt(dp_f)}\ \mathrm{{Pa}}")
    if dp_m:
        c.step("Minor losses from fittings", rf"\Delta P_m = \Sigma K \frac{{\rho v^2}}{{2}} = {fmt(dp_m)}\ \mathrm{{Pa}}")
    c.out("dp", "Total pressure drop", dp / 1000, "kPa", primary=True)
    c.out("dp_friction", "Frictional pressure drop", dp_f / 1000, "kPa")
    c.out("head_loss", "Head loss", dp / (v["rho"] * G), "m")
    c.out("velocity", "Mean velocity", vel, "m/s")
    c.out("re", "Reynolds number", re_, "")
    c.out("f", "Darcy friction factor", f, "")
    c.out("regime", "Flow regime", _regime(re_))
    if vel > 3 and v["rho"] > 500:
        c.warn("Liquid velocity above ~3 m/s: check erosion and typical line-sizing guidelines.")


def _pump_power(v: dict, c: Calc) -> None:
    ph = v["rho"] * G * v["flow"] * v["head"]
    ps = ph / v["efficiency"]
    c.step("Hydraulic (fluid) power", rf"P_h = \rho g Q H = {fmt(ph)}\ \mathrm{{W}}")
    c.step("Shaft (brake) power", rf"P_s = \frac{{P_h}}{{\eta}} = {fmt(ps)}\ \mathrm{{W}}")
    c.out("shaft_power", "Shaft power", ps / 1000, "kW", primary=True)
    c.out("hydraulic_power", "Hydraulic power", ph / 1000, "kW")
    c.out("dp", "Equivalent pressure rise", v["rho"] * G * v["head"] / 1000, "kPa")
    if v["efficiency"] > 0.9:
        c.warn("Pump efficiency above 90% is unusual for centrifugal pumps.")


# --------------------------------------------------------------------------- heat transfer


def lmtd_value(dt1: float, dt2: float) -> float:
    if abs(dt1 - dt2) < 1e-9 * max(dt1, dt2):
        return dt1
    return (dt1 - dt2) / math.log(dt1 / dt2)


def _lmtd(v: dict, c: Calc) -> None:
    thi, tho, tci, tco = v["th_in"], v["th_out"], v["tc_in"], v["tc_out"]
    if tho >= thi:
        raise CalculationError("Hot outlet must be colder than hot inlet.", "th_out")
    if tco <= tci:
        raise CalculationError("Cold outlet must be hotter than cold inlet.", "tc_out")
    if v["arrangement"] == "counter":
        dt1, dt2 = thi - tco, tho - tci
        c.step("Counter-current terminal differences", rf"\Delta T_1 = T_{{h,in}}-T_{{c,out}} = {fmt(dt1)},\ \Delta T_2 = T_{{h,out}}-T_{{c,in}} = {fmt(dt2)}\ \mathrm{{K}}")
    else:
        dt1, dt2 = thi - tci, tho - tco
        c.step("Co-current terminal differences", rf"\Delta T_1 = T_{{h,in}}-T_{{c,in}} = {fmt(dt1)},\ \Delta T_2 = T_{{h,out}}-T_{{c,out}} = {fmt(dt2)}\ \mathrm{{K}}")
    if dt1 <= 0 or dt2 <= 0:
        raise CalculationError(
            "Temperature cross: a terminal temperature difference is ≤ 0, so this arrangement cannot achieve these temperatures."
        )
    lm = lmtd_value(dt1, dt2)
    c.step("Log-mean temperature difference", rf"\Delta T_{{lm}} = \frac{{\Delta T_1-\Delta T_2}}{{\ln(\Delta T_1/\Delta T_2)}} = {fmt(lm)}\ \mathrm{{K}}")
    c.out("lmtd", "LMTD", lm, "K", primary=True)
    c.out("lmtd_corrected", "Corrected mean ΔT (F·LMTD)", v["f_factor"] * lm, "K")
    c.out("dt1", "ΔT₁", dt1, "K")
    c.out("dt2", "ΔT₂", dt2, "K")
    if v["f_factor"] < 0.75:
        c.warn("F < 0.75: the exchanger configuration is thermally inefficient; consider more shell passes.")
    if min(dt1, dt2) < 5:
        c.warn("Approach temperature below 5 K: this usually needs a very large area.")


def _hx_duty_area(v: dict, c: Calc) -> None:
    dt = abs(v["t_out"] - v["t_in"])
    q = v["mdot"] * v["cp"] * dt
    c.step("Sensible heat duty of the stream", rf"Q = \dot m\, c_p\, |T_{{out}}-T_{{in}}| = {fmt(q)}\ \mathrm{{W}}")
    area = q / (v["u"] * v["f_factor"] * v["lmtd"])
    c.step("Required area", rf"A = \frac{{Q}}{{U F \Delta T_{{lm}}}} = {fmt(area)}\ \mathrm{{m^2}}")
    c.out("duty", "Heat duty", q / 1000, "kW", primary=True)
    c.out("area", "Required heat-transfer area", area, "m²", primary=True)
    c.out("ua", "UA", v["u"] * area / 1000, "kW/K")


def ntu_effectiveness(ntu: float, cr: float, arrangement: str) -> float:
    if cr < 1e-9:
        return 1 - math.exp(-ntu)
    if arrangement == "parallel":
        return (1 - math.exp(-ntu * (1 + cr))) / (1 + cr)
    if arrangement == "shell_1_2":
        s = math.sqrt(1 + cr**2)
        e = math.exp(-ntu * s)
        return 2 / (1 + cr + s * (1 + e) / (1 - e))
    if abs(1 - cr) < 1e-9:
        return ntu / (1 + ntu)
    e = math.exp(-ntu * (1 - cr))
    return (1 - e) / (1 - cr * e)


def _eff_ntu(v: dict, c: Calc) -> None:
    ch, cc = v["m_h"] * v["cp_h"], v["m_c"] * v["cp_c"]
    cmin, cmax = min(ch, cc), max(ch, cc)
    cr = cmin / cmax
    ntu = v["u"] * v["area"] / cmin
    dtmax = v["th_in"] - v["tc_in"]
    if dtmax <= 0:
        raise CalculationError("Hot inlet must be hotter than cold inlet.", "th_in")
    eps = ntu_effectiveness(ntu, cr, v["arrangement"])
    q = eps * cmin * dtmax
    c.step("Heat-capacity rates", rf"C_h = {fmt(ch)},\ C_c = {fmt(cc)}\ \mathrm{{W/K}},\ C_r = C_{{min}}/C_{{max}} = {fmt(cr)}")
    c.step("Number of transfer units", rf"NTU = \frac{{UA}}{{C_{{min}}}} = {fmt(ntu)}")
    c.step("Effectiveness for the selected arrangement", rf"\varepsilon = {fmt(eps)}")
    c.step("Heat duty", rf"Q = \varepsilon C_{{min}} (T_{{h,in}}-T_{{c,in}}) = {fmt(q)}\ \mathrm{{W}}")
    tho, tco = v["th_in"] - q / ch, v["tc_in"] + q / cc
    c.out("duty", "Heat duty", q / 1000, "kW", primary=True)
    c.out("effectiveness", "Effectiveness ε", eps, "", primary=True)
    c.out("ntu", "NTU", ntu, "")
    c.out("cr", "Capacity ratio Cr", cr, "")
    c.out("th_out", "Hot outlet temperature", tho - 273.15, "°C")
    c.out("tc_out", "Cold outlet temperature", tco - 273.15, "°C")


def _overall_u(v: dict, c: Calc) -> None:
    wall = v["thickness"] / v["k_wall"]
    r_clean = 1 / v["h_i"] + wall + 1 / v["h_o"]
    r_fouled = r_clean + v["rf_i"] + v["rf_o"]
    c.step(
        "Series thermal resistances per unit area (thin plane wall)",
        r"\frac{1}{U} = \frac{1}{h_i} + R_{f,i} + \frac{t}{k_w} + R_{f,o} + \frac{1}{h_o}",
    )
    c.step("Clean coefficient", rf"U_{{clean}} = 1/{fmt(r_clean)} = {fmt(1 / r_clean)}\ \mathrm{{W/m^2K}}")
    c.step("Fouled (service) coefficient", rf"U_{{f}} = 1/{fmt(r_fouled)} = {fmt(1 / r_fouled)}\ \mathrm{{W/m^2K}}")
    c.out("u_fouled", "Overall U (fouled)", 1 / r_fouled, "W/(m²·K)", primary=True)
    c.out("u_clean", "Overall U (clean)", 1 / r_clean, "W/(m²·K)")
    c.out("cleanliness", "Cleanliness factor U_f/U_clean", r_clean / r_fouled, "")
    c.out("overdesign", "Area margin needed for fouling", (r_fouled / r_clean - 1) * 100, "%")
    if r_clean / r_fouled < 0.7:
        c.warn("Fouling reduces U by more than 30%: review the fouling allowance and cleaning strategy.")


def _conduction(v: dict, c: Calc) -> None:
    dt = v["t_hot"] - v["t_cold"]
    r_th = v["thickness"] / (v["k"] * v["area"])
    q = dt / r_th
    c.step("Fourier's law across a plane wall", rf"Q = \frac{{k A (T_1 - T_2)}}{{L}} = {fmt(q)}\ \mathrm{{W}}")
    c.out("q", "Heat-transfer rate", q, "W", primary=True)
    c.out("flux", "Heat flux", q / v["area"], "W/m²")
    c.out("r_th", "Thermal resistance", r_th, "K/W")
    if dt < 0:
        c.warn("T₁ < T₂: heat flows from side 2 to side 1 (negative Q).")


# --------------------------------------------------------------------------- thermodynamics


def _gas_density(v: dict, c: Calc) -> None:
    rho = v["pressure"] * v["mw"] / (v["z"] * R * v["temperature"])
    vm = v["z"] * R * v["temperature"] / v["pressure"]
    c.step("Real-gas equation of state with a compressibility factor", rf"PV = ZnRT \Rightarrow \rho = \frac{{P M}}{{Z R T}} = {fmt(rho)}\ \mathrm{{kg/m^3}}")
    c.out("rho", "Gas density", rho, "kg/m³", primary=True)
    c.out("vm", "Molar volume", vm * 1000, "L/mol")
    c.out("conc", "Molar concentration", 1 / vm, "mol/m³")
    if v["z"] == 1 and v["pressure"] > 1e6:
        c.warn("Ideal gas (Z = 1) above 10 bar can be inaccurate; estimate Z from an EOS or generalized chart.")


def _raoult(v: dict, c: Calc) -> None:
    x1 = v["x1"]
    p = x1 * v["p1sat"] + (1 - x1) * v["p2sat"]
    y1 = x1 * v["p1sat"] / p
    c.step("Bubble pressure for an ideal binary (Raoult's law)", rf"P = x_1 P_1^{{sat}} + x_2 P_2^{{sat}} = {fmt(p / 1000)}\ \mathrm{{kPa}}")
    c.step("Vapor composition", rf"y_1 = \frac{{x_1 P_1^{{sat}}}}{{P}} = {fmt(y1)}")
    c.out("p_bubble", "Bubble pressure", p / 1000, "kPa", primary=True)
    c.out("y1", "Vapor mole fraction y₁", y1, "", primary=True)
    c.out("alpha", "Relative volatility α₁₂", v["p1sat"] / v["p2sat"], "")


# --------------------------------------------------------------------------- reaction engineering


def _arrhenius(v: dict, c: Calc) -> None:
    k1 = v["a"] * math.exp(-v["ea"] / (R * v["t1"]))
    k2 = v["a"] * math.exp(-v["ea"] / (R * v["t2"]))
    c.step("Rate constant at T₁", rf"k = A\,e^{{-E_a/RT}} = {fmt(k1)}\ \mathrm{{s^{{-1}}}}")
    c.step("Rate constant at T₂", rf"k_2 = {fmt(k2)}\ \mathrm{{s^{{-1}}}},\ \frac{{k_2}}{{k_1}} = \exp\!\left[\frac{{E_a}}{{R}}\left(\frac{{1}}{{T_1}}-\frac{{1}}{{T_2}}\right)\right] = {fmt(k2 / k1)}")
    c.out("k1", "k at T₁", k1, "1/s", primary=True)
    c.out("k2", "k at T₂", k2, "1/s")
    c.out("ratio", "k₂/k₁", k2 / k1, "")
    c.out("half_life", "First-order half-life at T₁", math.log(2) / k1, "s")


def _first_order_reactors(v: dict, c: Calc) -> None:
    k, x, v0 = v["k"], v["conversion"], v["v0"]
    tau_cstr = x / (k * (1 - x))
    tau_pfr = -math.log(1 - x) / k
    c.step("CSTR design equation (first order, constant density)", rf"\tau_{{CSTR}} = \frac{{X}}{{k(1-X)}} = {fmt(tau_cstr)}\ \mathrm{{s}}")
    c.step("PFR design equation (same as ideal batch time)", rf"\tau_{{PFR}} = \frac{{-\ln(1-X)}}{{k}} = {fmt(tau_pfr)}\ \mathrm{{s}}")
    c.step("Volumes", r"V = \upsilon_0 \tau")
    c.out("v_cstr", "CSTR volume", v0 * tau_cstr, "m³", primary=True)
    c.out("v_pfr", "PFR volume", v0 * tau_pfr, "m³", primary=True)
    c.out("tau_cstr", "CSTR space time", tau_cstr / 60, "min")
    c.out("tau_pfr", "PFR space time / batch time", tau_pfr / 60, "min")
    c.out("ratio", "V_CSTR / V_PFR", tau_cstr / tau_pfr, "")
    if x > 0.99:
        c.warn("Conversion above 99%: CSTR volume grows very quickly; consider CSTRs in series or a PFR.")


def _conv_sel_yield(v: dict, c: Calc) -> None:
    na0, na, nd, nu, stoich = v["na0"], v["na"], v["nd"], v["nu"], v["stoich"]
    if na > na0:
        raise CalculationError("Unreacted A cannot exceed A fed.", "na")
    consumed = na0 - na
    x = consumed / na0
    y = stoich * nd / na0
    c.step("Conversion of A", rf"X_A = \frac{{N_{{A0}}-N_A}}{{N_{{A0}}}} = {fmt(x)}")
    c.step("Yield of D (based on A fed)", rf"Y_D = \frac{{\nu N_D}}{{N_{{A0}}}} = {fmt(y)}")
    c.out("x", "Conversion X_A", x, "", primary=True)
    c.out("yield", "Yield Y_D", y, "", primary=True)
    if consumed > 0:
        sf = stoich * nd / consumed
        c.step("Fractional selectivity (A converted to D)", rf"S_D = \frac{{\nu N_D}}{{N_{{A0}}-N_A}} = {fmt(sf)}")
        c.out("sel_frac", "Fractional selectivity", sf, "")
        if sf > 1 + 1e-9:
            c.warn("More D than the consumed A allows: check the stoichiometry or the measurements (material balance does not close).")
    if nu > 0:
        c.out("sel_du", "Instantaneous/overall selectivity S_D/U", nd / nu, "mol/mol")


# --------------------------------------------------------------------------- mass transfer & separations


def _fick(v: dict, c: Calc) -> None:
    j = v["d"] * (v["c1"] - v["c2"]) / v["length"]
    c.step("Fick's first law, steady 1-D diffusion through a stagnant film", rf"J_A = D_{{AB}}\frac{{C_{{A1}}-C_{{A2}}}}{{L}} = {fmt(j)}\ \mathrm{{mol/(m^2 s)}}")
    c.out("flux", "Molar flux J_A", j, "mol/(m²·s)", primary=True)
    c.out("k_c", "Equivalent mass-transfer coefficient D/L", v["d"] / v["length"], "m/s")


def _underwood_theta(alpha: float, xf: float, q: float) -> float:
    def g(th: float) -> float:
        return alpha * xf / (alpha - th) + (1 - xf) / (1 - th) - (1 - q)

    lo, hi = 1 + 1e-12, alpha - 1e-12
    for _ in range(200):
        mid = (lo + hi) / 2
        if g(lo) * g(mid) <= 0:
            hi = mid
        else:
            lo = mid
    return (lo + hi) / 2


def _distillation_shortcut(v: dict, c: Calc) -> None:
    xf, xd, xb, a, q = v["xf"], v["xd"], v["xb"], v["alpha"], v["q"]
    if not xb < xf < xd:
        raise CalculationError("Compositions must satisfy x_B < x_F < x_D (light key mole fractions).")
    if a <= 1:
        raise CalculationError("Relative volatility must be greater than 1.", "alpha")
    nmin = math.log((xd / (1 - xd)) * ((1 - xb) / xb)) / math.log(a)
    c.step("Fenske minimum stages (total reflux)", rf"N_{{min}} = \frac{{\ln\left[\frac{{x_D}}{{1-x_D}}\frac{{1-x_B}}{{x_B}}\right]}}{{\ln\alpha}} = {fmt(nmin)}")
    theta = _underwood_theta(a, xf, q)
    rmin = a * xd / (a - theta) + (1 - xd) / (1 - theta) - 1
    c.step("Underwood root θ (1 < θ < α)", rf"\frac{{\alpha x_F}}{{\alpha-\theta}} + \frac{{1-x_F}}{{1-\theta}} = 1-q \Rightarrow \theta = {fmt(theta)}")
    c.step("Minimum reflux ratio", rf"R_{{min}} + 1 = \frac{{\alpha x_D}}{{\alpha-\theta}} + \frac{{1-x_D}}{{1-\theta}} \Rightarrow R_{{min}} = {fmt(rmin)}")
    r = v["r_factor"] * rmin
    xg = (r - rmin) / (r + 1)
    yg = 0.75 * (1 - xg**0.5668)
    n = (yg + nmin) / (1 - yg)
    c.step("Gilliland correlation (Eduljee form)", rf"X = \frac{{R-R_{{min}}}}{{R+1}} = {fmt(xg)},\ Y = 0.75(1-X^{{0.5668}}) = {fmt(yg)},\ N = \frac{{Y+N_{{min}}}}{{1-Y}} = {fmt(n)}")
    d_over_f = (xf - xb) / (xd - xb)
    c.out("n_stages", "Theoretical stages N (incl. reboiler)", n, "", primary=True)
    c.out("nmin", "Minimum stages N_min", nmin, "")
    c.out("rmin", "Minimum reflux R_min", rmin, "", primary=True)
    c.out("r", "Operating reflux R", r, "")
    c.out("d_over_f", "Distillate/feed ratio D/F", d_over_f, "")
    if rmin <= 0:
        c.warn("R_min ≤ 0: the separation is trivial for this α; check the inputs.")
    if a < 1.2:
        c.warn("α < 1.2: shortcut methods are unreliable and the column will be very large; consider extractive or azeotropic options.")


# --------------------------------------------------------------------------- process calculations


def _mixing(v: dict, c: Calc) -> None:
    c1, c2 = v["m1"] * v["cp1"], v["m2"] * v["cp2"]
    tmix = (c1 * v["t1"] + c2 * v["t2"]) / (c1 + c2)
    m = v["m1"] + v["m2"]
    w = (v["m1"] * v["w1"] + v["m2"] * v["w2"]) / m
    c.step("Mass balance", rf"\dot m_3 = \dot m_1 + \dot m_2 = {fmt(m)}\ \mathrm{{kg/s}}")
    c.step("Component balance", rf"w_3 = \frac{{\dot m_1 w_1 + \dot m_2 w_2}}{{\dot m_3}} = {fmt(w)}")
    c.step("Adiabatic energy balance (constant c_p, no phase change or heat of mixing)", rf"T_3 = \frac{{\dot m_1 c_{{p1}} T_1 + \dot m_2 c_{{p2}} T_2}}{{\dot m_1 c_{{p1}} + \dot m_2 c_{{p2}}}} = {fmt(tmix - 273.15)}\ ^\circ\mathrm{{C}}")
    c.out("t_mix", "Mixed-stream temperature", tmix - 273.15, "°C", primary=True)
    c.out("m_mix", "Mixed mass flow", m, "kg/s")
    c.out("w_mix", "Component mass fraction in the mix", w, "")


# --------------------------------------------------------------------------- registry

ARRANGEMENT = InputField(
    "arrangement", "Flow arrangement", kind="select", default="counter",
    options=(("counter", "Counter-current"), ("parallel", "Co-current (parallel)")),
)

CALCULATORS: tuple[Calculator, ...] = (
    Calculator(
        "reynolds", "Reynolds Number", "Fluid Mechanics",
        "Reynolds number and flow regime for internal pipe flow.",
        (
            InputField("rho", "Density ρ", "kg/m^3", RHO_U, 998.2, 0, exclusive_min=True),
            InputField("velocity", "Mean velocity v", "m/s", ("m/s", "ft/s"), 1.5, 0, exclusive_min=True),
            InputField("diameter", "Inside diameter D", "m", L_U, 0.0525, 0, exclusive_min=True),
            InputField("mu", "Dynamic viscosity μ", "Pa*s", MU_U, 1.002, 0, exclusive_min=True),
        ),
        (r"Re = \rho v D / \mu",),
        ("Fully developed flow in a circular pipe", "Regime thresholds: laminar < 2300, turbulent > 4000"),
        _reynolds, references=REFS_FM, tags=("pipe", "flow"),
    ),
    Calculator(
        "pipe_pressure_drop", "Pipe Pressure Drop (Darcy–Weisbach)", "Fluid Mechanics",
        "Frictional and minor pressure losses for single-phase incompressible flow in a straight pipe.",
        (
            InputField("flow", "Volumetric flow Q", "m^3/s", QV_U, 20, 0, exclusive_min=True),
            InputField("diameter", "Inside diameter D", "m", L_U, 0.0779, 0, exclusive_min=True),
            InputField("length", "Pipe length L", "m", L_U, 100, 0),
            InputField("roughness", "Absolute roughness ε", "m", ("mm", "m", "inch"), 0.045, 0, help="Commercial steel ≈ 0.045 mm; drawn tubing ≈ 0.0015 mm"),
            InputField("rho", "Density ρ", "kg/m^3", RHO_U, 998.2, 0, exclusive_min=True),
            InputField("mu", "Dynamic viscosity μ", "Pa*s", MU_U, 1.002, 0, exclusive_min=True),
            InputField("k_minor", "Sum of fitting K values ΣK", "", (), 0, 0),
        ),
        (r"\Delta P = \left(f_D \frac{L}{D} + \Sigma K\right)\frac{\rho v^2}{2}", r"\frac{1}{\sqrt{f_D}} = -2\log_{10}\left(\frac{\varepsilon/D}{3.7} + \frac{2.51}{Re\sqrt{f_D}}\right)"),
        ("Single-phase, incompressible, isothermal flow", "Fully developed flow; no elevation change", "Laminar: f = 64/Re; turbulent: Colebrook–White"),
        _pressure_drop, references=REFS_FM, tags=("pipe", "hydraulics"),
    ),
    Calculator(
        "pump_power", "Pump Power", "Fluid Mechanics",
        "Hydraulic and shaft power of a pump from flow, total head and efficiency.",
        (
            InputField("flow", "Volumetric flow Q", "m^3/s", QV_U, 36, 0, exclusive_min=True),
            InputField("head", "Total dynamic head H", "m", ("m", "ft"), 30, 0, exclusive_min=True),
            InputField("rho", "Liquid density ρ", "kg/m^3", RHO_U, 998.2, 0, exclusive_min=True),
            InputField("efficiency", "Pump efficiency η", "", (), 0.7, 0, 1, exclusive_min=True, help="Fraction (0–1)"),
        ),
        (r"P_h = \rho g Q H", r"P_s = P_h / \eta"),
        ("Incompressible liquid", "Motor/drive losses not included"),
        _pump_power, references=REFS_FM, tags=("pump", "rotating equipment"),
    ),
    Calculator(
        "lmtd", "Log-Mean Temperature Difference", "Heat Transfer",
        "LMTD for counter-current or co-current exchangers, with an optional F correction factor.",
        (
            InputField("th_in", "Hot inlet T_h,in", "K", T_U, 150),
            InputField("th_out", "Hot outlet T_h,out", "K", T_U, 90),
            InputField("tc_in", "Cold inlet T_c,in", "K", T_U, 30),
            InputField("tc_out", "Cold outlet T_c,out", "K", T_U, 70),
            ARRANGEMENT,
            InputField("f_factor", "Correction factor F", "", (), 1.0, 0, 1, exclusive_min=True, help="1 for pure counter/co-current"),
        ),
        (r"\Delta T_{lm} = \frac{\Delta T_1 - \Delta T_2}{\ln(\Delta T_1/\Delta T_2)}",),
        ("Steady state; constant specific heats and U", "No phase change within the exchanger", "Negligible heat loss to the surroundings"),
        _lmtd, references=REFS_HT, tags=("heat exchanger",),
    ),
    Calculator(
        "hx_duty_area", "Heat Exchanger Duty & Area", "Heat Transfer",
        "Sensible duty of one stream and the required area for a given U and mean temperature difference.",
        (
            InputField("mdot", "Mass flow ṁ", "kg/s", MD_U, 2.0, 0, exclusive_min=True),
            InputField("cp", "Specific heat c_p", "J/(kg*K)", CP_U, 4.18, 0, exclusive_min=True),
            InputField("t_in", "Inlet temperature", "K", T_U, 30),
            InputField("t_out", "Outlet temperature", "K", T_U, 70),
            InputField("u", "Overall coefficient U", "W/(m^2*K)", H_U, 500, 0, exclusive_min=True),
            InputField("lmtd", "Mean temperature difference ΔT_lm", "K", ("K",), 69.52, 0, exclusive_min=True, help="Use the LMTD calculator"),
            InputField("f_factor", "Correction factor F", "", (), 1.0, 0, 1, exclusive_min=True),
        ),
        (r"Q = \dot m c_p \Delta T", r"A = \frac{Q}{U F \Delta T_{lm}}"),
        ("Sensible heat only (no phase change)", "Constant c_p and U"),
        _hx_duty_area, references=REFS_HT, tags=("heat exchanger", "sizing"),
    ),
    Calculator(
        "effectiveness_ntu", "Effectiveness–NTU", "Heat Transfer",
        "Rating calculation: duty and outlet temperatures of an existing exchanger from UA and the inlet conditions.",
        (
            InputField("u", "Overall coefficient U", "W/(m^2*K)", H_U, 500, 0, exclusive_min=True),
            InputField("area", "Area A", "m^2", A_U, 10, 0, exclusive_min=True),
            InputField("m_h", "Hot mass flow", "kg/s", MD_U, 1.5, 0, exclusive_min=True),
            InputField("cp_h", "Hot c_p", "J/(kg*K)", CP_U, 2.3, 0, exclusive_min=True),
            InputField("m_c", "Cold mass flow", "kg/s", MD_U, 2.0, 0, exclusive_min=True),
            InputField("cp_c", "Cold c_p", "J/(kg*K)", CP_U, 4.18, 0, exclusive_min=True),
            InputField("th_in", "Hot inlet temperature", "K", T_U, 150),
            InputField("tc_in", "Cold inlet temperature", "K", T_U, 30),
            InputField(
                "arrangement", "Flow arrangement", kind="select", default="counter",
                options=(("counter", "Counter-current"), ("parallel", "Co-current"), ("shell_1_2", "1 shell pass, 2/4/… tube passes")),
            ),
        ),
        (r"NTU = UA/C_{min}", r"\varepsilon_{counter} = \frac{1-e^{-NTU(1-C_r)}}{1-C_r e^{-NTU(1-C_r)}}", r"Q = \varepsilon C_{min}(T_{h,in}-T_{c,in})"),
        ("Steady state; constant properties and U", "No phase change (C_r = 0 is handled as a condensing/boiling limit)"),
        _eff_ntu, references=REFS_HT, tags=("heat exchanger", "rating"),
    ),
    Calculator(
        "overall_u", "Overall U with Fouling", "Heat Transfer",
        "Clean and fouled overall heat-transfer coefficients from film coefficients, wall and fouling resistances.",
        (
            InputField("h_i", "Inside film coefficient h_i", "W/(m^2*K)", H_U, 1000, 0, exclusive_min=True),
            InputField("h_o", "Outside film coefficient h_o", "W/(m^2*K)", H_U, 2000, 0, exclusive_min=True),
            InputField("rf_i", "Inside fouling R_f,i", "m^2*K/W", RF_U, 0.0002, 0, help="e.g. crude oil 0.0003–0.0009; cooling water 0.0002–0.0004"),
            InputField("rf_o", "Outside fouling R_f,o", "m^2*K/W", RF_U, 0.0002, 0),
            InputField("k_wall", "Wall conductivity k_w", "W/(m*K)", K_U, 50, 0, exclusive_min=True, help="Carbon steel ≈ 50; SS 316 ≈ 16"),
            InputField("thickness", "Wall thickness t", "m", ("mm", "m", "inch"), 2, 0),
        ),
        (r"\frac{1}{U} = \frac{1}{h_i} + R_{f,i} + \frac{t}{k_w} + R_{f,o} + \frac{1}{h_o}",),
        ("Thin plane wall: inside/outside area ratio taken as 1", "For thick tubes, refer resistances to one area (multiply by D_o/D_i)"),
        _overall_u, references=(*REFS_HT, "TEMA Standards (fouling resistances)"), tags=("fouling", "heat exchanger"),
    ),
    Calculator(
        "plane_wall_conduction", "Plane Wall Conduction", "Heat Transfer",
        "Steady one-dimensional conduction through a plane wall (Fourier's law).",
        (
            InputField("k", "Thermal conductivity k", "W/(m*K)", K_U, 0.8, 0, exclusive_min=True),
            InputField("area", "Area A", "m^2", A_U, 10, 0, exclusive_min=True),
            InputField("thickness", "Thickness L", "m", L_U, 0.2, 0, exclusive_min=True),
            InputField("t_hot", "Surface temperature T₁", "K", T_U, 40),
            InputField("t_cold", "Surface temperature T₂", "K", T_U, 20),
        ),
        (r"Q = \frac{kA(T_1-T_2)}{L}",),
        ("Steady state, 1-D conduction", "Constant k, no internal heat generation"),
        _conduction, references=REFS_HT, tags=("conduction", "insulation"),
    ),
    Calculator(
        "gas_density", "Gas Density (Ideal / Real with Z)", "Thermodynamics",
        "Gas density and molar volume from P, T and molar mass, with an optional compressibility factor.",
        (
            InputField("pressure", "Pressure P (absolute)", "Pa", P_U, 101.325, 0, exclusive_min=True),
            InputField("temperature", "Temperature T", "K", T_U, 25),
            InputField("mw", "Molar mass M", "kg/mol", ("g/mol", "kg/mol"), 28.97, 0, exclusive_min=True),
            InputField("z", "Compressibility factor Z", "", (), 1.0, 0, 3, exclusive_min=True, help="1 for ideal gas"),
        ),
        (r"\rho = \frac{PM}{ZRT}", r"V_m = \frac{ZRT}{P}"),
        ("Z is supplied by the user (1 = ideal gas)", "Single-phase gas"),
        _gas_density, references=("Smith, Van Ness & Abbott, Introduction to Chemical Engineering Thermodynamics, ch. 3",), tags=("gas", "EOS"),
    ),
    Calculator(
        "raoult_binary", "Raoult's Law Bubble Point (Binary)", "Thermodynamics",
        "Bubble pressure and vapor composition of an ideal binary liquid from pure-component vapor pressures.",
        (
            InputField("x1", "Liquid mole fraction x₁", "", (), 0.4, 0, 1),
            InputField("p1sat", "Vapor pressure P₁ˢᵃᵗ", "Pa", P_U, 100, 0, exclusive_min=True),
            InputField("p2sat", "Vapor pressure P₂ˢᵃᵗ", "Pa", P_U, 40, 0, exclusive_min=True),
        ),
        (r"P = x_1P_1^{sat} + x_2P_2^{sat}", r"y_1 = x_1P_1^{sat}/P"),
        ("Ideal liquid (activity coefficients = 1) and ideal vapor", "Low to moderate pressure; vapor pressures at the system temperature"),
        _raoult, references=("Smith, Van Ness & Abbott, ch. 10",), tags=("VLE",),
    ),
    Calculator(
        "arrhenius", "Arrhenius Rate Constant", "Reaction Engineering",
        "Temperature dependence of a first-order rate constant.",
        (
            InputField("a", "Pre-exponential factor A", "1/s", RATE_U, 1e13, 0, exclusive_min=True),
            InputField("ea", "Activation energy E_a", "J/mol", EA_U, 100, 0),
            InputField("t1", "Temperature T₁", "K", T_U, 226.85),
            InputField("t2", "Temperature T₂", "K", T_U, 236.85),
        ),
        (r"k = A\exp\left(-\frac{E_a}{RT}\right)",),
        ("Constant A and E_a over the temperature range", "Units of k equal the units of A (first order shown)"),
        _arrhenius, references=REFS_RX, tags=("kinetics",),
    ),
    Calculator(
        "first_order_reactors", "CSTR vs PFR Sizing (First Order)", "Reaction Engineering",
        "Reactor volume for an irreversible first-order liquid-phase reaction in an ideal CSTR and PFR.",
        (
            InputField("k", "Rate constant k", "1/s", RATE_U, 0.23, 0, exclusive_min=True),
            InputField("conversion", "Target conversion X", "", (), 0.9, 0, 0.999999, exclusive_min=True),
            InputField("v0", "Volumetric feed flow υ₀", "m^3/s", ("L/min", "m^3/h", "m^3/s", "L/s"), 10, 0, exclusive_min=True),
        ),
        (r"V_{CSTR} = \frac{\upsilon_0 X}{k(1-X)}", r"V_{PFR} = \frac{\upsilon_0}{k}\ln\frac{1}{1-X}"),
        ("Irreversible first-order reaction A → products", "Isothermal, constant density (liquid phase)", "Ideal mixing (CSTR) and ideal plug flow (PFR)"),
        _first_order_reactors, references=REFS_RX, tags=("reactor", "design"),
    ),
    Calculator(
        "conversion_selectivity_yield", "Conversion, Selectivity & Yield", "Reaction Engineering",
        "Reaction performance metrics from inlet and outlet amounts (any consistent basis: mol or mol/s).",
        (
            InputField("na0", "A fed N_A0", "", (), 100, 0, exclusive_min=True),
            InputField("na", "A unreacted N_A", "", (), 20, 0),
            InputField("nd", "Desired product formed N_D", "", (), 60, 0),
            InputField("nu", "Undesired product formed N_U", "", (), 10, 0),
            InputField("stoich", "Moles A consumed per mole D (ν)", "", (), 1, 0, exclusive_min=True),
        ),
        (r"X_A = \frac{N_{A0}-N_A}{N_{A0}}", r"Y_D = \frac{\nu N_D}{N_{A0}}", r"S_{D/U} = \frac{N_D}{N_U}"),
        ("All amounts on the same basis (mol or mol/s)", "Steady state or batch end point"),
        _conv_sel_yield, references=REFS_RX, tags=("kinetics", "performance"),
    ),
    Calculator(
        "fick_diffusion", "Steady Diffusion (Fick's Law)", "Mass Transfer",
        "Steady one-dimensional molecular diffusion flux across a film.",
        (
            InputField("d", "Diffusivity D_AB", "m^2/s", ("m^2/s", "cm^2/s"), 1e-9, 0, exclusive_min=True),
            InputField("c1", "Concentration C_A1", "mol/m^3", ("mol/m^3", "mol/L", "kmol/m^3"), 100, 0),
            InputField("c2", "Concentration C_A2", "mol/m^3", ("mol/m^3", "mol/L", "kmol/m^3"), 0, 0),
            InputField("length", "Film thickness L", "m", ("mm", "m", "cm"), 1, 0, exclusive_min=True),
        ),
        (r"J_A = D_{AB}\frac{C_{A1}-C_{A2}}{L}",),
        ("Equimolar counter-diffusion or dilute A (bulk flow neglected)", "Steady state, constant D_AB"),
        _fick, references=("Bird, Stewart & Lightfoot, Transport Phenomena, ch. 17–18",), tags=("diffusion",),
    ),
    Calculator(
        "distillation_shortcut", "Binary Distillation Shortcut (FUG)", "Mass Transfer",
        "Fenske–Underwood–Gilliland estimate of minimum stages, minimum reflux and theoretical stages.",
        (
            InputField("xf", "Feed light-key mole fraction x_F", "", (), 0.5, 0, 1, exclusive_min=True),
            InputField("xd", "Distillate light-key mole fraction x_D", "", (), 0.95, 0, 0.999999, exclusive_min=True),
            InputField("xb", "Bottoms light-key mole fraction x_B", "", (), 0.05, 0, 1, exclusive_min=True),
            InputField("alpha", "Relative volatility α", "", (), 2.5, 1, exclusive_min=True),
            InputField("q", "Feed thermal condition q", "", (), 1.0, -5, 5, help="1 = saturated liquid, 0 = saturated vapor"),
            InputField("r_factor", "R / R_min", "", (), 1.3, 1, 10, exclusive_min=True),
        ),
        (r"N_{min} = \frac{\ln[(x_D/(1-x_D))((1-x_B)/x_B)]}{\ln\alpha}", r"\sum \frac{\alpha_i z_i}{\alpha_i-\theta} = 1-q", r"Y = 0.75(1-X^{0.5668})"),
        ("Constant relative volatility and constant molar overflow", "Ideal binary (no azeotrope); total condenser", "Gilliland correlation is accurate to roughly ±30% in N"),
        _distillation_shortcut, level="screening", references=REFS_SEP, tags=("distillation", "column", "McCabe-Thiele"),
    ),
    Calculator(
        "stream_mixing", "Stream Mixing (Mass & Energy Balance)", "Process Calculations",
        "Adiabatic mixing of two liquid streams: total flow, composition and mixed temperature.",
        (
            InputField("m1", "Stream 1 mass flow", "kg/s", MD_U, 1, 0, exclusive_min=True),
            InputField("t1", "Stream 1 temperature", "K", T_U, 80),
            InputField("cp1", "Stream 1 c_p", "J/(kg*K)", CP_U, 4.18, 0, exclusive_min=True),
            InputField("w1", "Stream 1 component mass fraction", "", (), 0.1, 0, 1),
            InputField("m2", "Stream 2 mass flow", "kg/s", MD_U, 2, 0, exclusive_min=True),
            InputField("t2", "Stream 2 temperature", "K", T_U, 20),
            InputField("cp2", "Stream 2 c_p", "J/(kg*K)", CP_U, 4.18, 0, exclusive_min=True),
            InputField("w2", "Stream 2 component mass fraction", "", (), 0.0, 0, 1),
        ),
        (r"\dot m_3 = \dot m_1 + \dot m_2", r"T_3 = \frac{\sum \dot m_i c_{p,i} T_i}{\sum \dot m_i c_{p,i}}"),
        ("Steady state, adiabatic", "Constant c_p, no phase change, no heat of mixing or reaction"),
        _mixing, references=("Felder & Rousseau, Elementary Principles of Chemical Processes, ch. 4 & 8",), tags=("material balance", "energy balance"),
    ),
)

REGISTRY: dict[str, Calculator] = {c.id: c for c in CALCULATORS}
