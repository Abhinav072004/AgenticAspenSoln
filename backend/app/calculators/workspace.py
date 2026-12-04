"""Engineering Workspace calculators (Phase 3). Every function works in SI units internally.

References for the equations:
- Peng & Robinson (1976), Ind. Eng. Chem. Fundam. 15, 59; Smith, Van Ness & Abbott, Introduction to Chemical
  Engineering Thermodynamics (cubic EOS, residual properties, Antoine, van 't Hoff).
- Poling, Prausnitz & O'Connell, The Properties of Gases and Liquids, 5th ed., Appendix A (critical constants).
- Seader, Henley & Roper, Separation Process Principles (Rachford–Rice flash, McCabe–Thiele, Kremser, HTU/NTU).
- Incropera et al., Fundamentals of Heat and Mass Transfer (Dittus–Boelter, Gnielinski, radiation exchange).
- Bowman, Mueller & Nagle (1940) / Kern, Process Heat Transfer (LMTD correction factor for 1–2 exchangers).
- ISO 5167 (orifice flow equation form); ISA-75.01 (liquid valve sizing, non-choked).
- Turton et al., Analysis, Synthesis and Design of Chemical Processes (cost scaling, NPV).
- Fogler, Elements of Chemical Reaction Engineering (CSTRs in series, adiabatic temperature rise).
"""

import math

import numpy as np

from .core import Calc, CalculationError, Calculator, G, InputField, R, fmt

T_U = ("degC", "K", "degF")
P_U = ("bar", "kPa", "Pa", "atm", "psi", "MPa")
L_U = ("m", "mm", "cm", "inch", "ft")
RHO_U = ("kg/m^3", "g/cm^3", "lb/ft^3")
MU_U = ("cP", "Pa*s", "mPa*s")
MD_U = ("kg/s", "kg/h", "lb/h")
CP_U = ("kJ/(kg*K)", "J/(kg*K)")
K_U = ("W/(m*K)",)
E_U = ("kJ/mol", "J/mol", "kcal/mol")
SIGMA = 5.670374419e-8  # W/(m²·K⁴)

REFS_THERMO = ("Peng & Robinson (1976)", "Smith, Van Ness & Abbott, Introduction to Chemical Engineering Thermodynamics, ch. 3, 6, 13")
REFS_SEP = ("Seader, Henley & Roper, Separation Process Principles, ch. 4–7",)
REFS_HT = ("Incropera et al., Fundamentals of Heat and Mass Transfer, ch. 8, 11, 13",)
REFS_ECON = ("Turton et al., Analysis, Synthesis and Design of Chemical Processes, ch. 7 & 10",)
REFS_RX = ("Fogler, Elements of Chemical Reaction Engineering, ch. 4 & 11",)

# Critical constants: Poling, Prausnitz & O'Connell, 5th ed., Appendix A. (Tc K, Pc bar, ω, M g/mol)
COMPONENTS: dict[str, tuple[str, float, float, float, float]] = {
    "methane": ("Methane", 190.56, 45.99, 0.011, 16.043),
    "ethane": ("Ethane", 305.32, 48.72, 0.099, 30.070),
    "propane": ("Propane", 369.83, 42.48, 0.152, 44.097),
    "n_butane": ("n-Butane", 425.12, 37.96, 0.200, 58.123),
    "co2": ("Carbon dioxide", 304.21, 73.83, 0.224, 44.010),
    "nitrogen": ("Nitrogen", 126.20, 33.98, 0.037, 28.014),
    "hydrogen": ("Hydrogen", 33.19, 13.13, -0.216, 2.016),
    "water": ("Water", 647.14, 220.64, 0.344, 18.015),
    "ammonia": ("Ammonia", 405.65, 112.80, 0.253, 17.031),
}

# --------------------------------------------------------------------------- thermodynamics


def pr_params(t: float, tc: float, pc: float, omega: float) -> tuple[float, float, float, float]:
    """Returns (a·α, b, κ, a_c) for Peng–Robinson in SI (Pa·m⁶/mol², m³/mol)."""
    ac = 0.45724 * R**2 * tc**2 / pc
    b = 0.07780 * R * tc / pc
    kappa = 0.37464 + 1.54226 * omega - 0.26992 * omega**2
    alpha = (1 + kappa * (1 - math.sqrt(t / tc))) ** 2
    return ac * alpha, b, kappa, ac


def pr_roots(t: float, p: float, tc: float, pc: float, omega: float) -> tuple[list[float], float, float]:
    a, b, _, _ = pr_params(t, tc, pc, omega)
    A = a * p / (R * t) ** 2
    B = b * p / (R * t)
    coeffs = [1.0, -(1 - B), A - 3 * B**2 - 2 * B, -(A * B - B**2 - B**3)]
    roots = sorted(float(r.real) for r in np.roots(coeffs) if abs(r.imag) < 1e-9 and r.real > B)
    return roots, A, B


def pr_ln_phi(z: float, A: float, B: float) -> float:
    s2 = math.sqrt(2)
    return z - 1 - math.log(z - B) - A / (2 * s2 * B) * math.log((z + (1 + s2) * B) / (z + (1 - s2) * B))


def _pr(v: dict, c: Calc) -> None:
    comp = v["component"]
    if comp == "custom":
        tc, pc, omega, mw = v["tc"], v["pc"], v["omega"], v["mw"]
        name = "custom component"
    else:
        name, tc, pc_bar, omega, mw_g = COMPONENTS[comp]
        pc, mw = pc_bar * 1e5, mw_g / 1000
        c.step(f"{name}: critical constants from Poling et al. (5th ed.)", rf"T_c = {fmt(tc)}\ \mathrm{{K}},\ P_c = {fmt(pc_bar)}\ \mathrm{{bar}},\ \omega = {fmt(omega)}")
    t, p = v["t"], v["p"]
    a, b, kappa, ac = pr_params(t, tc, pc, omega)
    c.step("Peng–Robinson parameters", rf"a = 0.45724\frac{{R^2T_c^2}}{{P_c}}\alpha(T) = {fmt(a)},\ b = 0.07780\frac{{RT_c}}{{P_c}} = {fmt(b)}\ \mathrm{{m^3/mol}}")
    roots, A, B = pr_roots(t, p, tc, pc, omega)
    if not roots:
        raise CalculationError("No physical root of the cubic was found for these conditions.")
    c.step("Cubic in Z solved", rf"Z^3-(1-B)Z^2+(A-3B^2-2B)Z-(AB-B^2-B^3)=0,\ A={fmt(A)},\ B={fmt(B)}")
    phis = {z: pr_ln_phi(z, A, B) for z in (roots[0], roots[-1])}
    if len(roots) >= 2 and roots[0] != roots[-1]:
        z = min(phis, key=phis.get)
        phase = "liquid-like" if z == roots[0] else "vapor-like"
        c.step("Three real roots: the stable phase has the lower fugacity", rf"Z_L = {fmt(roots[0])},\ Z_V = {fmt(roots[-1])}")
        c.out("z_liquid", "Z (liquid root)", roots[0], "")
        c.out("z_vapor", "Z (vapor root)", roots[-1], "")
        if abs(phis[roots[0]] - phis[roots[-1]]) < 0.02:
            c.warn("Liquid and vapor fugacities are nearly equal: the state is close to saturation.")
    else:
        z = roots[0]
        phase = "supercritical" if t > tc and p > pc else ("vapor-like" if z > 0.3 else "liquid-like")
    ln_phi = phis.get(z, pr_ln_phi(z, A, B))
    vm = z * R * t / p
    s2 = math.sqrt(2)
    dadt = -ac * kappa * math.sqrt(a / ac) / math.sqrt(t * tc)
    h_dep = R * t * (z - 1) + (t * dadt - a) / (2 * s2 * b) * math.log((z + (1 + s2) * B) / (z + (1 - s2) * B))
    c.step("Fugacity coefficient", rf"\ln\phi = Z-1-\ln(Z-B)-\frac{{A}}{{2\sqrt2 B}}\ln\frac{{Z+(1+\sqrt2)B}}{{Z+(1-\sqrt2)B}} = {fmt(ln_phi)}")
    c.out("z", "Compressibility factor Z", z, "", primary=True)
    c.out("phase", "Phase (stable root)", phase)
    c.out("density", "Density", mw / vm, "kg/m³", primary=True)
    c.out("vm", "Molar volume", vm * 1e6, "cm³/mol")
    c.out("phi", "Fugacity coefficient φ", math.exp(ln_phi), "")
    c.out("fugacity", "Fugacity f", math.exp(ln_phi) * p / 1e5, "bar")
    c.out("h_dep", "Residual enthalpy H − H^ig", h_dep / 1000, "kJ/mol")
    if t / tc < 0.5:
        c.warn("T/Tc < 0.5: Peng–Robinson liquid densities can be off by 10–20%; use a dedicated liquid-density correlation.")
    if comp in ("water", "ammonia", "hydrogen"):
        c.warn(f"{name}: a cubic EOS is approximate for polar or quantum fluids; use reference tables (e.g. IAPWS for water) for design.")


def _antoine(v: dict, c: Calc) -> None:
    a, b, cc = v["a"], v["b"], v["c"]
    t_c = v["t"] - 273.15
    if cc + t_c <= 0:
        raise CalculationError("C + T must be positive for the Antoine equation.", "c")
    log_p = a - b / (cc + t_c)
    p_mmhg = 10**log_p
    c.step("Antoine equation (P in mmHg, T in °C)", rf"\log_{{10}}P^{{sat}} = A - \frac{{B}}{{C+T}} = {fmt(log_p)}")
    c.out("psat", "Vapor pressure", p_mmhg * 133.322368 / 1000, "kPa", primary=True)
    c.out("psat_mmhg", "Vapor pressure", p_mmhg, "mmHg")
    if v["p_target"] > 0:
        pt = v["p_target"] / 133.322368
        tsat = b / (a - math.log10(pt)) - cc
        c.step("Saturation temperature at the target pressure", rf"T^{{sat}} = \frac{{B}}{{A-\log_{{10}}P}} - C = {fmt(tsat)}\ ^\circ\mathrm{{C}}")
        c.out("tsat", "Saturation temperature at target P", tsat, "°C", primary=True)
    c.warn("Use Antoine constants only within the temperature range they were fitted for.")


def _rachford_rice(v: dict, c: Calc) -> None:
    z = [v[f"z{i}"] for i in range(1, 6)]
    k = [v[f"k{i}"] for i in range(1, 6)]
    comps = [(i, zi, ki) for i, (zi, ki) in enumerate(zip(z, k, strict=True), 1) if zi > 0]
    if len(comps) < 2:
        raise CalculationError("Enter at least two components with z > 0.", "z1")
    if any(ki <= 0 for _, _, ki in comps):
        raise CalculationError("Every component with z > 0 needs K > 0.", "k1")
    total = sum(zi for _, zi, _ in comps)
    if abs(total - 1) > 1e-3:
        c.warn(f"Feed mole fractions summed to {fmt(total)}; they were normalized to 1.")
    comps = [(i, zi / total, ki) for i, zi, ki in comps]

    def f(beta: float) -> float:
        return sum(zi * (ki - 1) / (1 + beta * (ki - 1)) for _, zi, ki in comps)

    if f(0) <= 0:
        beta, state = 0.0, "subcooled liquid (at or below bubble point)"
    elif f(1) >= 0:
        beta, state = 1.0, "superheated vapor (at or above dew point)"
    else:
        lo, hi = 0.0, 1.0
        for _ in range(200):
            mid = (lo + hi) / 2
            if f(mid) > 0:
                lo = mid
            else:
                hi = mid
        beta, state = (lo + hi) / 2, "two-phase"
    c.step("Rachford–Rice equation solved for the vapor fraction", rf"\sum_i \frac{{z_i(K_i-1)}}{{1+\beta(K_i-1)}} = 0 \Rightarrow \beta = V/F = {fmt(beta)}")
    c.out("beta", "Vapor fraction V/F", beta, "", primary=True)
    c.out("state", "Feed state", state)
    for i, zi, ki in comps:
        x = zi / (1 + beta * (ki - 1))
        c.out(f"x{i}", f"x{i} (liquid)", x, "")
        c.out(f"y{i}", f"y{i} (vapor)", ki * x, "")
    c.step("Phase compositions", r"x_i = \frac{z_i}{1+\beta(K_i-1)},\quad y_i = K_i x_i")


# --------------------------------------------------------------------------- separations


def _eq_y(x: float, a: float) -> float:
    return a * x / (1 + (a - 1) * x)


def _eq_x(y: float, a: float) -> float:
    return y / (a - (a - 1) * y)


def _qline_pinch(zf: float, q: float, a: float) -> tuple[float, float]:
    """Intersection of the q-line with the equilibrium curve."""
    if abs(q - 1) < 1e-9:
        return zf, _eq_y(zf, a)
    if abs(q) < 1e-9:
        return _eq_x(zf, a), zf

    def g(x: float) -> float:
        return _eq_y(x, a) - (q / (q - 1) * x - zf / (q - 1))

    lo, hi = 1e-12, 1 - 1e-12
    xs = np.linspace(lo, hi, 2001)
    gs = [g(x) for x in xs]
    for i in range(len(xs) - 1):
        if gs[i] == 0 or gs[i] * gs[i + 1] < 0:
            lo, hi = xs[i], xs[i + 1]
            break
    for _ in range(100):
        mid = (lo + hi) / 2
        if g(lo) * g(mid) <= 0:
            hi = mid
        else:
            lo = mid
    x = (lo + hi) / 2
    return x, _eq_y(x, a)


def mccabe_thiele(xd: float, xb: float, zf: float, q: float, r: float, a: float, max_stages: int = 200) -> dict:
    """Steps stages from the top. Returns stages (fractional last stage), feed stage and the staircase."""
    if abs(q - 1) < 1e-9:
        x_int = zf
    else:
        # rectifying line ∩ q-line
        x_int = (zf / (q - 1) + xd / (r + 1)) / (q / (q - 1) - r / (r + 1))
    y_int = r / (r + 1) * x_int + xd / (r + 1)
    slope_s = (y_int - xb) / (x_int - xb)

    def op(x: float, rect: bool) -> float:
        return r / (r + 1) * x + xd / (r + 1) if rect else xb + slope_s * (x - xb)

    pts = [[xd, xd]]
    x_prev, y = xd, xd
    rect, n, feed = True, 0, None
    while n < max_stages:
        x = _eq_x(y, a)
        n += 1
        pts.append([x, y])
        if x <= xb:
            frac = (x_prev - xb) / (x_prev - x) if x_prev != x else 1.0
            return {"stages": n - 1 + frac, "whole": n, "feed": feed or n, "points": pts, "x_int": x_int, "y_int": y_int}
        if rect and x < x_int:
            rect, feed = False, n
        y = op(x, rect)
        pts.append([x, y])
        x_prev = x
    raise CalculationError(f"More than {max_stages} stages: the reflux ratio is too close to the minimum.")


def _mccabe(v: dict, c: Calc) -> None:
    xd, xb, zf, q, a = v["xd"], v["xb"], v["zf"], v["q"], v["alpha"]
    if not xb < zf < xd:
        raise CalculationError("Compositions must satisfy x_B < z_F < x_D.", "zf")
    xp, yp = _qline_pinch(zf, q, a)
    rmin = (xd - yp) / (yp - xp)
    if rmin <= 0:
        raise CalculationError("Minimum reflux is not positive for these inputs; check q and compositions.")
    r = v["r_factor"] * rmin
    c.step("Pinch point: q-line meets the equilibrium curve", rf"(x^*, y^*) = ({fmt(xp)}, {fmt(yp)})")
    c.step("Minimum reflux ratio", rf"R_{{min}} = \frac{{x_D-y^*}}{{y^*-x^*}} = {fmt(rmin)};\ R = {fmt(v['r_factor'])}R_{{min}} = {fmt(r)}")
    res = mccabe_thiele(xd, xb, zf, q, r, a)
    nmin = math.log((xd / (1 - xd)) * ((1 - xb) / xb)) / math.log(a)
    c.step("Stages stepped off from the top with the equilibrium curve and operating lines", rf"N = {fmt(res['stages'], 4)}\ \text{{theoretical stages (incl. reboiler)}}")
    c.out("stages", "Theoretical stages (incl. reboiler)", res["stages"], "", primary=True)
    c.out("feed_stage", "Optimal feed stage (from top)", res["feed"], "")
    c.out("rmin", "Minimum reflux R_min", rmin, "")
    c.out("r", "Reflux ratio R", r, "", primary=True)
    c.out("nmin", "Minimum stages (Fenske, total reflux)", nmin, "")
    xs = [i / 100 for i in range(101)]
    c.chart(
        "McCabe–Thiele diagram", "x (light key, liquid)", "y (light key, vapor)",
        [
            {"name": "Equilibrium", "kind": "line", "points": [[x, _eq_y(x, a)] for x in xs]},
            {"name": "Stages", "kind": "step", "points": res["points"]},
            {"name": "Rectifying line", "kind": "line", "points": [[res["x_int"], res["y_int"]], [xd, xd]]},
            {"name": "Stripping line", "kind": "line", "points": [[xb, xb], [res["x_int"], res["y_int"]]]},
            {"name": "q-line", "kind": "line", "points": [[zf, zf], [res["x_int"], res["y_int"]]]},
            {"name": "y = x", "kind": "reference", "points": [[0, 0], [1, 1]]},
        ],
        square=True,
    )
    if v["r_factor"] < 1.1:
        c.warn("R/R_min below 1.1 gives a very tall column; 1.2–1.5 is typical.")
    if res["whole"] > 60:
        c.warn("More than 60 stages: check whether the separation is economical.")


def kremser_stages(a_factor: float, ratio: float) -> float:
    """ratio = (y_in − m·x_in)/(y_out − m·x_in)."""
    if abs(a_factor - 1) < 1e-9:
        return ratio - 1
    return math.log(ratio * (1 - 1 / a_factor) + 1 / a_factor) / math.log(a_factor)


def _kremser(v: dict, c: Calc) -> None:
    a_f = v["l_over_v"] / v["m"]
    yin, yout, xin, m = v["y_in"], v["y_out"], v["x_in"], v["m"]
    if yout >= yin:
        raise CalculationError("Outlet gas mole fraction must be below the inlet.", "y_out")
    if yout <= m * xin:
        raise CalculationError("y_out must exceed m·x_in (the gas leaving cannot be leaner than equilibrium with the entering solvent).", "y_out")
    ratio = (yin - m * xin) / (yout - m * xin)
    c.step("Absorption factor", rf"A = \frac{{L/V}}{{m}} = {fmt(a_f)}")
    max_rec = a_f if a_f < 1 else 1.0
    rec = (yin - yout) / (yin - m * xin)
    if a_f < 1 and rec >= a_f:
        raise CalculationError(f"With A = {fmt(a_f)} < 1 the maximum fractional absorption is {fmt(max_rec)}; increase L/V.", "l_over_v")
    n = kremser_stages(a_f, ratio)
    c.step("Kremser equation", rf"N = \frac{{\ln\left[\frac{{y_{{in}}-mx_{{in}}}}{{y_{{out}}-mx_{{in}}}}\left(1-\frac1A\right)+\frac1A\right]}}{{\ln A}} = {fmt(n)}")
    c.out("stages", "Theoretical stages N", n, "", primary=True)
    c.out("a_factor", "Absorption factor A", a_f, "")
    c.out("recovery", "Fraction of solute absorbed", rec * 100, "%")
    nog = math.log(ratio * (1 - 1 / a_f) + 1 / a_f) / (1 - 1 / a_f) if abs(a_f - 1) > 1e-9 else ratio - 1
    c.step("Packed-column transfer units (Colburn, dilute)", rf"N_{{OG}} = \frac{{\ln\left[\frac{{y_{{in}}-mx_{{in}}}}{{y_{{out}}-mx_{{in}}}}\left(1-\frac1A\right)+\frac1A\right]}}{{1-1/A}} = {fmt(nog)}")
    c.out("nog", "Transfer units N_OG", nog, "")
    if v["hog"] > 0:
        c.out("height", "Packed height Z = H_OG·N_OG", v["hog"] * nog, "m", primary=True)
    if a_f < 1.2:
        c.warn("A < 1.2: the column needs many stages; an absorption factor of about 1.4 is a common design choice.")


# --------------------------------------------------------------------------- heat transfer


def _tube_htc(v: dict, c: Calc) -> None:
    rho, mu, cp, k, d, vel = v["rho"], v["mu"], v["cp"], v["k"], v["d"], v["velocity"]
    re_ = rho * vel * d / mu
    pr = cp * mu / k
    c.step("Reynolds and Prandtl numbers", rf"Re = \frac{{\rho v D}}{{\mu}} = {fmt(re_)},\ Pr = \frac{{c_p\mu}}{{k}} = {fmt(pr)}")
    n_exp = 0.4 if v["mode"] == "heating" else 0.3
    if re_ < 2300:
        nu, corr = 3.66, "laminar, fully developed, constant wall temperature (Nu = 3.66)"
        c.warn("Laminar flow: entrance effects can raise h substantially for short tubes.")
    else:
        f = (0.790 * math.log(re_) - 1.64) ** -2
        nu_g = (f / 8) * (re_ - 1000) * pr / (1 + 12.7 * math.sqrt(f / 8) * (pr ** (2 / 3) - 1))
        nu_db = 0.023 * re_**0.8 * pr**n_exp
        c.step("Gnielinski correlation (3000 < Re < 5·10⁶)", rf"Nu = \frac{{(f/8)(Re-1000)Pr}}{{1+12.7\sqrt{{f/8}}(Pr^{{2/3}}-1)}} = {fmt(nu_g)},\ f = (0.790\ln Re-1.64)^{{-2}}")
        c.step("Dittus–Boelter for comparison", rf"Nu = 0.023 Re^{{0.8}} Pr^{{{n_exp}}} = {fmt(nu_db)}")
        c.out("nu_db", "Nu (Dittus–Boelter)", nu_db, "")
        c.out("h_db", "h (Dittus–Boelter)", nu_db * k / d, "W/(m²·K)")
        nu, corr = nu_g, "Gnielinski"
        if re_ < 3000:
            c.warn("Transitional flow (2300 < Re < 3000): correlations are uncertain here.")
    h = nu * k / d
    c.out("h", "Heat-transfer coefficient h", h, "W/(m²·K)", primary=True)
    c.out("nu", "Nusselt number", nu, "")
    c.out("re", "Reynolds number", re_, "")
    c.out("pr", "Prandtl number", pr, "")
    c.out("correlation", "Correlation used", corr)
    if not 0.6 <= pr <= 2000:
        c.warn("Pr outside 0.6–2000: outside the validity range of these correlations.")


def f_factor_1_2(r: float, p: float) -> float:
    """LMTD correction for one shell pass and an even number of tube passes."""
    if abs(r - 1) < 1e-6:
        s2 = math.sqrt(2)
        num = s2 * p / (1 - p)
        den = math.log((2 - p * (2 - s2)) / (2 - p * (2 + s2)))
        return num / den
    s = math.sqrt(r * r + 1)
    num = s * math.log((1 - p) / (1 - p * r)) / (r - 1)
    arg = (2 - p * (r + 1 - s)) / (2 - p * (r + 1 + s))
    if arg <= 0:
        raise CalculationError("These temperatures are not feasible in a single 1–2 shell (temperature cross); use more shell passes.")
    return num / math.log(arg)


def _f_factor(v: dict, c: Calc) -> None:
    thi, tho, tci, tco = v["th_in"], v["th_out"], v["tc_in"], v["tc_out"]
    if tho >= thi or tco <= tci:
        raise CalculationError("The hot stream must cool and the cold stream must heat up.", "th_out")
    if thi <= tci:
        raise CalculationError("Hot inlet must be hotter than cold inlet.", "th_in")
    r = (thi - tho) / (tco - tci)
    p = (tco - tci) / (thi - tci)
    c.step("Dimensionless ratios", rf"R = \frac{{T_{{h,in}}-T_{{h,out}}}}{{T_{{c,out}}-T_{{c,in}}}} = {fmt(r)},\ P = \frac{{T_{{c,out}}-T_{{c,in}}}}{{T_{{h,in}}-T_{{c,in}}}} = {fmt(p)}")
    pmax = 2 / (r + 1 + math.sqrt(r * r + 1))
    if p >= pmax:
        raise CalculationError(f"P = {fmt(p)} exceeds the 1–2 limit {fmt(pmax)} for R = {fmt(r)}: use two or more shells in series.", "tc_out")
    f = f_factor_1_2(r, p)
    dt1, dt2 = thi - tco, tho - tci
    lm = dt1 if abs(dt1 - dt2) < 1e-9 else (dt1 - dt2) / math.log(dt1 / dt2)
    c.step("Bowman–Mueller–Nagle correction for a 1–2 exchanger", rf"F = \frac{{\sqrt{{R^2+1}}\ln\frac{{1-P}}{{1-PR}}}}{{(R-1)\ln\frac{{2-P(R+1-\sqrt{{R^2+1}})}}{{2-P(R+1+\sqrt{{R^2+1}})}}}} = {fmt(f)}")
    c.out("f", "Correction factor F", f, "", primary=True)
    c.out("lmtd", "Counter-current LMTD", lm, "K")
    c.out("dtm", "Mean temperature difference F·LMTD", f * lm, "K", primary=True)
    c.out("r", "R", r, "")
    c.out("p", "P", p, "")
    if f < 0.8:
        c.warn("F < 0.8: the design is sensitive to small temperature changes; add shell passes.")


def _radiation(v: dict, c: Calc) -> None:
    t1, t2, e1, e2, a = v["t1"], v["t2"], v["e1"], v["e2"], v["area"]
    if v["geometry"] == "plates":
        denom = 1 / e1 + 1 / e2 - 1
        c.step("Two large parallel gray plates", r"q = \frac{\sigma A (T_1^4-T_2^4)}{1/\varepsilon_1+1/\varepsilon_2-1}")
    else:
        denom = 1 / e1
        c.step("Small gray body in a large enclosure", r"q = \varepsilon_1 \sigma A (T_1^4-T_2^4)")
    q = SIGMA * a * (t1**4 - t2**4) / denom
    c.out("q", "Net radiative heat transfer", q / 1000, "kW", primary=True)
    c.out("flux", "Heat flux", q / a, "W/m²")
    h_rad = q / (a * (t1 - t2)) if t1 != t2 else 0.0
    c.out("h_rad", "Equivalent radiation coefficient", h_rad, "W/(m²·K)")


# --------------------------------------------------------------------------- fluids


def _orifice(v: dict, c: Calc) -> None:
    d, big_d, cd, dp, rho = v["d"], v["pipe_d"], v["cd"], v["dp"], v["rho"]
    beta = d / big_d
    if not 0.1 <= beta <= 0.75:
        c.warn("β outside 0.1–0.75: outside the usual ISO 5167 range.")
    if beta >= 1:
        raise CalculationError("Orifice bore must be smaller than the pipe diameter.", "d")
    a2 = math.pi * d * d / 4
    q = cd * a2 / math.sqrt(1 - beta**4) * math.sqrt(2 * dp / rho)
    c.step("Orifice equation", rf"Q = \frac{{C_d A_o}}{{\sqrt{{1-\beta^4}}}}\sqrt{{\frac{{2\Delta P}}{{\rho}}}},\ \beta = d/D = {fmt(beta)}")
    c.out("q", "Volumetric flow", q * 3600, "m³/h", primary=True)
    c.out("m", "Mass flow", q * rho * 3600, "kg/h")
    c.out("beta", "β ratio", beta, "")
    c.out("v_bore", "Velocity in the bore", q / a2, "m/s")
    c.warn("Cd depends on β, Re and tap location; use ISO 5167's Reader-Harris/Gallagher equation for metering accuracy.")


def _cv(v: dict, c: Calc) -> None:
    q_gpm = v["q"] / 6.30901964e-5
    dp_psi = v["dp"] / 6894.757
    sg = v["sg"]
    cv = q_gpm * math.sqrt(sg / dp_psi)
    c.step("Liquid valve sizing, non-choked flow (US units)", rf"C_v = Q_{{gpm}}\sqrt{{\frac{{SG}}{{\Delta P_{{psi}}}}}} = {fmt(q_gpm)}\sqrt{{\frac{{{fmt(sg)}}}{{{fmt(dp_psi)}}}}} = {fmt(cv)}")
    c.out("cv", "Required Cv", cv, "gpm/psi^0.5", primary=True)
    c.out("kv", "Equivalent Kv", cv / 1.156, "m³/h/bar^0.5")
    c.out("cv_selected", "Suggested rated Cv (operating at ~70% open)", cv / 0.7, "")
    c.warn("Check for choked flow and cavitation (needs P_vap and F_L) before selecting a valve.")


def _npsh(v: dict, c: Calc) -> None:
    rho = v["rho"]
    head_p = (v["p_surface"] - v["p_vap"]) / (rho * G)
    npsha = head_p + v["z"] - v["hf"]
    c.step("Net positive suction head available", rf"NPSH_a = \frac{{P_s - P_{{vap}}}}{{\rho g}} + z - h_f = {fmt(head_p)} + {fmt(v['z'])} - {fmt(v['hf'])} = {fmt(npsha)}\ \mathrm{{m}}")
    c.out("npsha", "NPSH available", npsha, "m", primary=True)
    margin = npsha - v["npshr"]
    c.out("margin", "Margin over NPSH required", margin, "m", primary=True)
    if v["npshr"] > 0:
        ratio = npsha / v["npshr"]
        c.out("ratio", "NPSHa / NPSHr", ratio, "")
        if margin < 1 or ratio < 1.1:
            c.warn("Margin below ~1 m or NPSHa/NPSHr below 1.1: cavitation risk. Raise the suction level, cool the liquid or reduce suction losses.")


# --------------------------------------------------------------------------- reactions


def _adiabatic_rise(v: dict, c: Calc) -> None:
    dt = (-v["dh"]) * v["x"] * v["ca0"] / (v["rho"] * v["cp"])
    c.step("Energy balance on an adiabatic reactor (liquid phase)", rf"\Delta T_{{ad}} = \frac{{(-\Delta H_r) X C_{{A0}}}}{{\rho c_p}} = {fmt(dt)}\ \mathrm{{K}}")
    c.out("dt", "Adiabatic temperature rise", dt, "K", primary=True)
    c.out("t_out", "Outlet temperature", v["t_in"] + dt - 273.15, "°C", primary=True)
    if dt > 100:
        c.warn("ΔT_ad > 100 K: assess runaway risk (inter-stage cooling, dilution, or a cooled reactor).")


def _equilibrium(v: dict, c: Calc) -> None:
    t0 = 298.15
    dg, dh, t = v["dg"], v["dh"], v["t"]
    k298 = math.exp(-dg / (R * t0))
    ln_kt = -dg / (R * t0) - dh / R * (1 / t - 1 / t0)
    c.step("Equilibrium constant at 298.15 K", rf"K_{{298}} = \exp\left(-\frac{{\Delta G^\circ_{{298}}}}{{RT_0}}\right) = {fmt(k298)}")
    c.step("van 't Hoff (constant ΔH°)", rf"\ln\frac{{K_T}}{{K_{{298}}}} = -\frac{{\Delta H^\circ}}{{R}}\left(\frac1T-\frac1{{T_0}}\right) \Rightarrow K_T = {fmt(math.exp(ln_kt))}")
    c.out("k_t", "Equilibrium constant K(T)", math.exp(ln_kt), "", primary=True)
    c.out("k298", "K at 298.15 K", k298, "")
    c.out("dg_t", "ΔG°(T) = −RT ln K", -R * t * ln_kt / 1000, "kJ/mol")
    if abs(t - t0) > 300:
        c.warn("Large temperature extrapolation with constant ΔH°: include heat-capacity terms for accuracy.")


def _cstr_series(v: dict, c: Calc) -> None:
    k, tau, n = v["k"], v["tau"], int(round(v["n"]))
    if n < 1:
        raise CalculationError("Number of reactors must be at least 1.", "n")
    da = k * tau
    x = 1 - 1 / (1 + da / n) ** n
    x_pfr = 1 - math.exp(-da)
    c.step("First-order reaction in N equal CSTRs (total residence time τ)", rf"X = 1-\left(1+\frac{{k\tau}}{{N}}\right)^{{-N}} = {fmt(x)}")
    c.out("x", f"Conversion with {n} CSTR(s)", x * 100, "%", primary=True)
    c.out("x_pfr", "Conversion in a PFR (N → ∞)", x_pfr * 100, "%")
    c.out("da", "Damköhler number kτ", da, "")
    pts = [[i, (1 - 1 / (1 + da / i) ** i) * 100] for i in range(1, max(10, n) + 1)]
    c.chart("Conversion vs number of tanks", "Number of CSTRs", "Conversion (%)", [
        {"name": "N CSTRs", "kind": "line", "points": pts},
        {"name": "PFR limit", "kind": "line", "points": [[1, x_pfr * 100], [max(10, n), x_pfr * 100]]},
    ])


# --------------------------------------------------------------------------- compressors


def _compressor(v: dict, c: Calc) -> None:
    m, t1, p1, p2, k, mw, eta, n = v["m"], v["t1"], v["p1"], v["p2"], v["k_ratio"], v["mw"], v["eta"], int(round(v["stages"]))
    if p2 <= p1:
        raise CalculationError("Discharge pressure must exceed suction pressure.", "p2")
    if n < 1:
        raise CalculationError("At least one stage is needed.", "stages")
    cp = k * R / (mw * (k - 1))
    r_stage = (p2 / p1) ** (1 / n)
    t2s = t1 * r_stage ** ((k - 1) / k)
    t2 = t1 + (t2s - t1) / eta
    w_stage = m * cp * (t2 - t1)
    total = n * w_stage
    c.step("Ideal-gas heat capacity", rf"c_p = \frac{{kR}}{{M(k-1)}} = {fmt(cp)}\ \mathrm{{J/(kg\,K)}}")
    c.step("Equal pressure ratio per stage with intercooling to T₁", rf"r = (P_2/P_1)^{{1/N}} = {fmt(r_stage)}")
    c.step("Isentropic and actual discharge temperature per stage", rf"T_{{2s}} = T_1 r^{{(k-1)/k}} = {fmt(t2s)}\ \mathrm{{K}},\ T_2 = T_1 + \frac{{T_{{2s}}-T_1}}{{\eta_s}} = {fmt(t2)}\ \mathrm{{K}}")
    c.out("power", "Total shaft power", total / 1000, "kW", primary=True)
    c.out("t2", "Discharge temperature per stage", t2 - 273.15, "°C", primary=True)
    c.out("ratio", "Pressure ratio per stage", r_stage, "")
    c.out("q_intercool", "Intercooler duty per cooler", w_stage / 1000 if n > 1 else 0.0, "kW")
    if n > 1:
        single = m * cp * (t1 * (p2 / p1) ** ((k - 1) / k) - t1) / eta
        c.out("saving", "Power saved vs. one stage", (1 - total / single) * 100, "%")
    if t2 > 450:
        c.warn("Discharge above ~177 °C: check lube-oil and seal limits; consider more stages.")
    if r_stage > 4:
        c.warn("Stage pressure ratio above 4: high for a single centrifugal or reciprocating stage.")


# --------------------------------------------------------------------------- economics


def _cost_scaling(v: dict, c: Calc) -> None:
    c2 = v["c1"] * (v["s2"] / v["s1"]) ** v["n"] * (v["i2"] / v["i1"])
    c.step("Capacity scaling and cost-index escalation", rf"C_2 = C_1\left(\frac{{S_2}}{{S_1}}\right)^n\frac{{I_2}}{{I_1}} = {fmt(c2)}")
    c.out("c2", "Estimated cost", c2, "same currency as C₁", primary=True)
    c.out("scale_factor", "Capacity factor (S₂/S₁)^n", (v["s2"] / v["s1"]) ** v["n"], "")
    c.out("index_factor", "Escalation factor I₂/I₁", v["i2"] / v["i1"], "")
    ratio = v["s2"] / v["s1"]
    if ratio > 10 or ratio < 0.1:
        c.warn("Scaling beyond a factor of 10 is unreliable.")
    c.warn("Order-of-magnitude (Class 5) estimate, typically −30% to +50%.")


def npv(rate: float, capex: float, cf: float, years: int, salvage: float = 0.0) -> float:
    return -capex + sum(cf / (1 + rate) ** t for t in range(1, years + 1)) + salvage / (1 + rate) ** years


def _npv(v: dict, c: Calc) -> None:
    capex, cf, rate, years, salvage = v["capex"], v["cash_flow"], v["rate"], int(round(v["years"])), v["salvage"]
    if years < 1:
        raise CalculationError("Project life must be at least one year.", "years")
    val = npv(rate, capex, cf, years, salvage)
    c.step("Net present value", rf"NPV = -C_0 + \sum_{{t=1}}^{{n}}\frac{{CF}}{{(1+i)^t}} + \frac{{S}}{{(1+i)^n}} = {fmt(val)}")
    c.out("npv", "Net present value", val, "currency", primary=True)
    if cf > 0:
        c.out("payback", "Simple payback period", capex / cf, "years")
    else:
        c.out("payback", "Simple payback period", "never (cash flow is not positive)")
    irr = None
    if npv(0.0, capex, cf, years, salvage) > 0:
        lo, hi = 0.0, 10.0
        if npv(hi, capex, cf, years, salvage) < 0:
            for _ in range(200):
                mid = (lo + hi) / 2
                if npv(mid, capex, cf, years, salvage) > 0:
                    lo = mid
                else:
                    hi = mid
            irr = (lo + hi) / 2
    if irr is not None:
        c.step("Internal rate of return (NPV = 0, bisection)", rf"IRR = {fmt(irr * 100)}\%")
        c.out("irr", "Internal rate of return", irr * 100, "%", primary=True)
    else:
        c.out("irr", "Internal rate of return", "not defined (undiscounted cash flows do not recover the investment)")
    pts = [[r_ / 2, npv(r_ / 200, capex, cf, years, salvage)] for r_ in range(0, 81, 2)]
    c.chart("NPV vs discount rate", "Discount rate (%)", "NPV", [{"name": "NPV", "kind": "line", "points": pts}])
    if cf <= 0:
        c.warn("Annual cash flow must be positive for payback and IRR to be meaningful.")


# --------------------------------------------------------------------------- registry

COMPONENT_FIELD = InputField(
    "component", "Component", kind="select", default="methane",
    options=tuple((k, v[0]) for k, v in COMPONENTS.items()) + (("custom", "Custom (enter constants)"),),
)

WORKSPACE_CALCULATORS: tuple[Calculator, ...] = (
    Calculator(
        "peng_robinson", "Peng–Robinson EOS (pure component)", "Thermodynamics",
        "Compressibility, density, fugacity and residual enthalpy of a pure gas or liquid with the Peng–Robinson equation of state.",
        (
            COMPONENT_FIELD,
            InputField("t", "Temperature T", "K", T_U, 25),
            InputField("p", "Pressure P", "Pa", P_U, 50, 0, exclusive_min=True),
            InputField("tc", "Critical temperature T_c (custom)", "K", ("K", "degC"), 190.56, 0, exclusive_min=True, help="Used only for Custom"),
            InputField("pc", "Critical pressure P_c (custom)", "Pa", P_U, 45.99, 0, exclusive_min=True, help="Used only for Custom"),
            InputField("omega", "Acentric factor ω (custom)", "", (), 0.011, -0.5, 1.5, help="Used only for Custom"),
            InputField("mw", "Molar mass M (custom)", "kg/mol", ("g/mol", "kg/mol"), 16.043, 0, exclusive_min=True, help="Used only for Custom"),
        ),
        (
            r"P = \frac{RT}{V-b} - \frac{a\alpha(T)}{V^2+2bV-b^2}",
            r"\alpha = \left[1+\kappa\left(1-\sqrt{T/T_c}\right)\right]^2,\ \kappa = 0.37464+1.54226\omega-0.26992\omega^2",
        ),
        ("Pure component, no binary interaction", "Classic 1976 κ(ω) correlation", "Residual enthalpy relative to the ideal gas at the same T"),
        _pr, level="screening", references=REFS_THERMO + ("Poling, Prausnitz & O'Connell, The Properties of Gases and Liquids, 5th ed., App. A",),
        tags=("EOS", "VLE", "density", "fugacity", "real gas"),
    ),
    Calculator(
        "antoine", "Vapor Pressure (Antoine)", "Thermodynamics",
        "Vapor pressure from Antoine constants, and the saturation temperature at a target pressure.",
        (
            InputField("a", "Antoine A", "", (), 8.07131, help="log10(P/mmHg) = A − B/(C + T/°C). Defaults: water, 1–100 °C"),
            InputField("b", "Antoine B", "", (), 1730.63),
            InputField("c", "Antoine C", "", (), 233.426),
            InputField("t", "Temperature T", "K", T_U, 100),
            InputField("p_target", "Target pressure for T_sat (optional)", "Pa", ("kPa", "bar", "mmHg", "atm"), 0, 0, help="0 to skip"),
        ),
        (r"\log_{10} P^{sat}[\mathrm{mmHg}] = A - \frac{B}{C + T[^\circ\mathrm{C}]}",),
        ("Constants valid only within their fitted temperature range", "Pure component"),
        _antoine, references=REFS_THERMO, tags=("vapor pressure", "VLE", "boiling point"),
    ),
    Calculator(
        "flash_rr", "Isothermal Flash (Rachford–Rice)", "Thermodynamics",
        "Vapor fraction and phase compositions of a multicomponent feed for given K-values (up to 5 components).",
        tuple(
            f
            for i, (z, k) in enumerate(((0.3, 3.0), (0.4, 1.2), (0.3, 0.25), (0.0, 1.0), (0.0, 1.0)), 1)
            for f in (InputField(f"z{i}", f"z{i} feed mole fraction", "", (), z, 0, 1), InputField(f"k{i}", f"K{i} = y/x", "", (), k, 0))
        ),
        (r"\sum_i \frac{z_i (K_i-1)}{1+\beta(K_i-1)} = 0", r"x_i = \frac{z_i}{1+\beta(K_i-1)},\ y_i = K_i x_i"),
        ("K-values independent of composition (ideal or given at the flash T and P)", "Components with z = 0 are ignored"),
        _rachford_rice, references=REFS_SEP, tags=("flash", "VLE", "separator"),
    ),
    Calculator(
        "mccabe_thiele", "Binary Distillation (McCabe–Thiele)", "Separations",
        "Graphical stage-by-stage design of a binary column at constant relative volatility, with the diagram.",
        (
            InputField("zf", "Feed light-key mole fraction z_F", "", (), 0.5, 0, 1, exclusive_min=True),
            InputField("xd", "Distillate x_D", "", (), 0.95, 0, 0.9999, exclusive_min=True),
            InputField("xb", "Bottoms x_B", "", (), 0.05, 0.0001, 1),
            InputField("alpha", "Relative volatility α", "", (), 2.5, 1, exclusive_min=True),
            InputField("q", "Feed quality q", "", (), 1.0, -2, 3, help="1 = saturated liquid, 0 = saturated vapor"),
            InputField("r_factor", "R / R_min", "", (), 1.3, 1, 20, exclusive_min=True),
        ),
        (r"y = \frac{\alpha x}{1+(\alpha-1)x}", r"y_{n+1} = \frac{R}{R+1}x_n + \frac{x_D}{R+1}", r"y = \frac{q}{q-1}x - \frac{z_F}{q-1}"),
        ("Constant molar overflow and constant α", "Total condenser; partial reboiler counted as a stage", "Optimal feed location"),
        _mccabe, references=REFS_SEP, tags=("distillation", "column", "stages"),
    ),
    Calculator(
        "kremser", "Absorber Stages & Packed Height (Kremser / NTU)", "Separations",
        "Theoretical stages for a dilute absorber (Kremser) and the packed height from transfer units.",
        (
            InputField("y_in", "Inlet gas solute mole fraction y_in", "", (), 0.02, 0, 1, exclusive_min=True),
            InputField("y_out", "Outlet gas solute mole fraction y_out", "", (), 0.002, 0, 1, exclusive_min=True),
            InputField("x_in", "Inlet solvent solute mole fraction x_in", "", (), 0.0, 0, 1),
            InputField("m", "Equilibrium slope m (y = m·x)", "", (), 1.0, 0, exclusive_min=True),
            InputField("l_over_v", "Molar liquid/gas ratio L/V", "", (), 1.4, 0, exclusive_min=True),
            InputField("hog", "Height of a transfer unit H_OG (optional)", "m", ("m", "ft"), 0.6, 0, help="0 to skip the packed height"),
        ),
        (r"N = \frac{\ln\left[\frac{y_{in}-mx_{in}}{y_{out}-mx_{in}}(1-1/A)+1/A\right]}{\ln A},\ A = \frac{L}{mV}",),
        ("Dilute solute; constant L/V and linear equilibrium", "Isothermal operation"),
        _kremser, references=REFS_SEP, tags=("absorption", "stripping", "packed column"),
    ),
    Calculator(
        "tube_htc", "Tube-side Heat-Transfer Coefficient", "Heat Transfer",
        "Convective coefficient inside a tube from the Gnielinski (and Dittus–Boelter) correlation.",
        (
            InputField("velocity", "Mean velocity v", "m/s", ("m/s", "ft/s"), 1.5, 0, exclusive_min=True),
            InputField("d", "Tube inside diameter D", "m", ("mm", "m", "inch"), 20, 0, exclusive_min=True),
            InputField("rho", "Density ρ", "kg/m^3", RHO_U, 995, 0, exclusive_min=True),
            InputField("mu", "Viscosity μ", "Pa*s", MU_U, 0.8, 0, exclusive_min=True),
            InputField("cp", "Specific heat c_p", "J/(kg*K)", CP_U, 4.18, 0, exclusive_min=True),
            InputField("k", "Thermal conductivity k", "W/(m*K)", K_U, 0.62, 0, exclusive_min=True),
            InputField("mode", "Fluid is being", kind="select", default="heating", options=(("heating", "Heated"), ("cooling", "Cooled"))),
        ),
        (r"Nu = \frac{(f/8)(Re-1000)Pr}{1+12.7\sqrt{f/8}(Pr^{2/3}-1)}", r"Nu = 0.023Re^{0.8}Pr^n", r"h = Nu\,k/D"),
        ("Fully developed turbulent flow in a smooth tube", "Properties at the bulk mean temperature; no viscosity correction"),
        _tube_htc, references=REFS_HT, tags=("heat exchanger", "convection", "shell and tube"),
    ),
    Calculator(
        "lmtd_f_factor", "LMTD Correction Factor (1–2 Shell & Tube)", "Heat Transfer",
        "F factor for one shell pass and an even number of tube passes, with the corrected mean temperature difference.",
        (
            InputField("th_in", "Hot inlet", "K", T_U, 150),
            InputField("th_out", "Hot outlet", "K", T_U, 90),
            InputField("tc_in", "Cold inlet", "K", T_U, 30),
            InputField("tc_out", "Cold outlet", "K", T_U, 70),
        ),
        (r"R = \frac{T_{h,in}-T_{h,out}}{T_{c,out}-T_{c,in}},\ P = \frac{T_{c,out}-T_{c,in}}{T_{h,in}-T_{c,in}}", r"\Delta T_m = F\,\Delta T_{lm,cf}"),
        ("Constant U and c_p", "Equal area per pass; well-mixed shell fluid in each cross-section"),
        _f_factor, references=("Kern, Process Heat Transfer", "Bowman, Mueller & Nagle (1940)"), tags=("heat exchanger", "LMTD", "shell and tube"),
    ),
    Calculator(
        "radiation", "Radiation Heat Exchange", "Heat Transfer",
        "Net radiation between gray surfaces: parallel plates, or a small body in a large enclosure.",
        (
            InputField("geometry", "Geometry", kind="select", default="enclosure", options=(("enclosure", "Small body in a large enclosure"), ("plates", "Large parallel plates"))),
            InputField("t1", "Hot surface T₁", "K", T_U, 500),
            InputField("t2", "Cold surface / surroundings T₂", "K", T_U, 25),
            InputField("e1", "Emissivity ε₁", "", (), 0.8, 0, 1, exclusive_min=True),
            InputField("e2", "Emissivity ε₂ (plates only)", "", (), 0.8, 0, 1, exclusive_min=True),
            InputField("area", "Area A", "m^2", ("m^2", "ft^2"), 1, 0, exclusive_min=True),
        ),
        (r"q = \frac{\sigma A (T_1^4 - T_2^4)}{1/\varepsilon_1 + 1/\varepsilon_2 - 1}", r"q = \varepsilon_1\sigma A(T_1^4-T_2^4)"),
        ("Diffuse gray surfaces", "Non-participating medium"),
        _radiation, references=REFS_HT, tags=("radiation", "furnace", "insulation"),
    ),
    Calculator(
        "orifice", "Orifice Flow Meter", "Fluid Mechanics",
        "Flow through a sharp-edged orifice plate from the measured differential pressure.",
        (
            InputField("d", "Orifice bore d", "m", ("mm", "m", "inch"), 50, 0, exclusive_min=True),
            InputField("pipe_d", "Pipe inside diameter D", "m", ("mm", "m", "inch"), 100, 0, exclusive_min=True),
            InputField("dp", "Differential pressure ΔP", "Pa", ("kPa", "Pa", "bar", "psi"), 25, 0, exclusive_min=True),
            InputField("rho", "Fluid density ρ", "kg/m^3", RHO_U, 998, 0, exclusive_min=True),
            InputField("cd", "Discharge coefficient C_d", "", (), 0.61, 0.3, 1),
        ),
        (r"Q = \frac{C_d A_o}{\sqrt{1-\beta^4}}\sqrt{\frac{2\Delta P}{\rho}}",),
        ("Incompressible flow (liquids, or gases with ΔP/P < 2%)", "Fully developed upstream profile"),
        _orifice, references=("ISO 5167-2", "McCabe, Smith & Harriott, ch. 8"), tags=("flow measurement", "instrumentation"),
    ),
    Calculator(
        "control_valve_cv", "Control Valve Cv (Liquid)", "Fluid Mechanics",
        "Required flow coefficient for a liquid control valve in non-choked service.",
        (
            InputField("q", "Volumetric flow Q", "m^3/s", ("m^3/h", "gallon/minute", "L/s", "m^3/s"), 22.7, 0, exclusive_min=True),
            InputField("dp", "Pressure drop across the valve ΔP", "Pa", ("bar", "kPa", "psi"), 1.72, 0, exclusive_min=True),
            InputField("sg", "Specific gravity SG", "", (), 1.0, 0, exclusive_min=True),
        ),
        (r"C_v = Q_{gpm}\sqrt{SG/\Delta P_{psi}}", r"K_v = C_v/1.156"),
        ("Turbulent, non-choked, non-cavitating flow", "No piping geometry factor (F_P = 1)"),
        _cv, references=("ISA-75.01.01",), tags=("control valve", "instrumentation", "hydraulics"),
    ),
    Calculator(
        "npsh_available", "Pump NPSH Available", "Fluid Mechanics",
        "Net positive suction head available and the margin over the pump's NPSH required.",
        (
            InputField("p_surface", "Pressure on the liquid surface", "Pa", ("kPa", "bar", "atm", "psi"), 101.325, 0),
            InputField("p_vap", "Vapor pressure at pumping temperature", "Pa", ("kPa", "bar", "psi"), 3.17, 0),
            InputField("rho", "Liquid density ρ", "kg/m^3", RHO_U, 997, 0, exclusive_min=True),
            InputField("z", "Static head: liquid level above impeller (negative if below)", "m", ("m", "ft"), 2),
            InputField("hf", "Suction line friction loss", "m", ("m", "ft"), 0.5, 0),
            InputField("npshr", "Pump NPSH required (from datasheet)", "m", ("m", "ft"), 3, 0),
        ),
        (r"NPSH_a = \frac{P_s - P_{vap}}{\rho g} + z - h_f",),
        ("Velocity head at the liquid surface neglected",),
        _npsh, references=("Hydraulic Institute ANSI/HI 9.6.1",), tags=("pump", "cavitation"),
    ),
    Calculator(
        "adiabatic_rise", "Adiabatic Temperature Rise", "Reaction Engineering",
        "Temperature rise of an adiabatic liquid-phase reactor for a given conversion and heat of reaction.",
        (
            InputField("dh", "Heat of reaction ΔH_r", "J/mol", E_U, -100, help="Negative for exothermic"),
            InputField("ca0", "Feed concentration C_A0", "mol/m^3", ("mol/L", "mol/m^3", "kmol/m^3"), 2, 0, exclusive_min=True),
            InputField("x", "Conversion X", "", (), 0.9, 0, 1),
            InputField("rho", "Mixture density ρ", "kg/m^3", RHO_U, 1000, 0, exclusive_min=True),
            InputField("cp", "Mixture c_p", "J/(kg*K)", CP_U, 4.0, 0, exclusive_min=True),
            InputField("t_in", "Feed temperature", "K", T_U, 25),
        ),
        (r"\Delta T_{ad} = \frac{(-\Delta H_r) X C_{A0}}{\rho c_p}",),
        ("Adiabatic, constant ρ and c_p", "ΔH_r independent of temperature"),
        _adiabatic_rise, references=REFS_RX, tags=("reactor", "safety", "energy balance"),
    ),
    Calculator(
        "equilibrium_constant", "Equilibrium Constant (van 't Hoff)", "Reaction Engineering",
        "Equilibrium constant at temperature T from standard Gibbs energy and enthalpy of reaction at 298 K.",
        (
            InputField("dg", "ΔG°₂₉₈ of reaction", "J/mol", E_U, -28.6, help="Default: water-gas shift CO + H₂O ⇌ CO₂ + H₂"),
            InputField("dh", "ΔH°₂₉₈ of reaction", "J/mol", E_U, -41.2),
            InputField("t", "Temperature T", "K", T_U, 400),
        ),
        (r"K_{298} = e^{-\Delta G^\circ/RT_0}", r"\ln\frac{K_T}{K_{298}} = -\frac{\Delta H^\circ}{R}\left(\frac1T-\frac1{T_0}\right)"),
        ("ΔH° constant over the temperature range (no Δc_p terms)", "Standard state 1 bar"),
        _equilibrium, level="screening", references=REFS_THERMO, tags=("equilibrium", "thermodynamics", "reactor"),
    ),
    Calculator(
        "cstr_series", "CSTRs in Series (First Order)", "Reaction Engineering",
        "Conversion of a first-order reaction in N equal CSTRs compared with a PFR of the same total volume.",
        (
            InputField("k", "Rate constant k", "1/s", ("1/min", "1/s", "1/h"), 0.1, 0, exclusive_min=True),
            InputField("tau", "Total residence time τ", "s", ("min", "s", "h"), 20, 0, exclusive_min=True),
            InputField("n", "Number of tanks N", "", (), 3, 1, 100),
        ),
        (r"X_N = 1 - (1 + k\tau/N)^{-N}", r"X_{PFR} = 1 - e^{-k\tau}"),
        ("Isothermal, constant density, first-order irreversible reaction", "Equal tank volumes"),
        _cstr_series, references=REFS_RX, tags=("reactor", "CSTR", "PFR"),
    ),
    Calculator(
        "compressor", "Gas Compressor (Multistage)", "Fluid Mechanics",
        "Shaft power and discharge temperature for ideal-gas compression with intercooling.",
        (
            InputField("m", "Mass flow", "kg/s", MD_U, 1, 0, exclusive_min=True),
            InputField("t1", "Suction temperature T₁", "K", T_U, 27),
            InputField("p1", "Suction pressure P₁", "Pa", P_U, 1, 0, exclusive_min=True),
            InputField("p2", "Discharge pressure P₂", "Pa", P_U, 4, 0, exclusive_min=True),
            InputField("k_ratio", "Heat-capacity ratio k = c_p/c_v", "", (), 1.4, 1, 1.7, exclusive_min=True),
            InputField("mw", "Molar mass M", "kg/mol", ("g/mol", "kg/mol"), 28.97, 0, exclusive_min=True),
            InputField("eta", "Isentropic efficiency η_s", "", (), 0.75, 0, 1, exclusive_min=True),
            InputField("stages", "Number of stages", "", (), 1, 1, 10),
        ),
        (r"T_{2s} = T_1 (P_2/P_1)^{(k-1)/(kN)}", r"W = N\dot m c_p (T_2 - T_1),\ T_2 = T_1 + \frac{T_{2s}-T_1}{\eta_s}"),
        ("Ideal gas with constant k", "Equal ratio per stage, intercooling to T₁, no pressure loss in coolers", "Mechanical and driver losses excluded"),
        _compressor, level="screening", references=("Perry's Chemical Engineers' Handbook, sec. 10", "Smith, Van Ness & Abbott, ch. 7"), tags=("compressor", "rotating equipment", "gas"),
    ),
    Calculator(
        "cost_scaling", "Equipment Cost Scaling (Six-Tenths Rule)", "Process Economics",
        "Scale a known equipment cost to a new capacity and escalate it with a cost index (e.g. CEPCI).",
        (
            InputField("c1", "Known cost C₁", "", (), 100000, 0, exclusive_min=True),
            InputField("s1", "Known capacity S₁", "", (), 100, 0, exclusive_min=True),
            InputField("s2", "New capacity S₂", "", (), 200, 0, exclusive_min=True),
            InputField("n", "Cost exponent n", "", (), 0.6, 0.2, 1.2, help="0.6 typical; use equipment-specific values when known"),
            InputField("i1", "Cost index in the base year I₁", "", (), 500, 0, exclusive_min=True, help="Enter the published CEPCI values"),
            InputField("i2", "Cost index now I₂", "", (), 800, 0, exclusive_min=True),
        ),
        (r"C_2 = C_1 (S_2/S_1)^n (I_2/I_1)",),
        ("Same equipment type, material and pressure rating", "Capacities in the same units"),
        _cost_scaling, level="screening", references=REFS_ECON, tags=("CAPEX", "economics", "CEPCI"),
    ),
    Calculator(
        "npv_irr", "NPV, IRR & Payback", "Process Economics",
        "Net present value, internal rate of return and simple payback for a uniform annual cash flow.",
        (
            InputField("capex", "Initial investment C₀", "", (), 1000000, 0, exclusive_min=True),
            InputField("cash_flow", "Annual net cash flow", "", (), 300000),
            InputField("rate", "Discount rate i", "", (), 0.10, 0, 1, help="Fraction, e.g. 0.10 = 10%"),
            InputField("years", "Project life n (years)", "", (), 5, 1, 60),
            InputField("salvage", "Salvage value at year n", "", (), 0, 0),
        ),
        (r"NPV = -C_0 + \sum_{t=1}^{n} \frac{CF}{(1+i)^t} + \frac{S}{(1+i)^n}", r"NPV(IRR) = 0"),
        ("End-of-year cash flows; constant annual cash flow", "No taxes or depreciation modelled"),
        _npv, references=REFS_ECON, tags=("economics", "NPV", "IRR"),
    ),
)
