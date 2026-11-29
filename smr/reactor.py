"""Steady-state 1D plug-flow reactor: mass, energy and pressure balances.

The independent variable is catalyst mass W [kg] rather than axial position z,
because the kinetics are defined per kg of catalyst: dW = rho_bed * A * dz.

Sign conventions: molar flows F in kmol/h, temperature K, pressure bar,
reaction rates kmol/(kg_cat*h), reaction enthalpies kJ/kmol.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.integrate import solve_ivp

from .config import Case
from .kinetics import I_CH4, I_CO, I_H2, I_H2O, NU, reaction_rates
from .pellet import effectiveness_factor, effective_diffusivity, thiele_modulus
from .thermo import mix_cp, reaction_enthalpies

R_J = 8.314462618          # J/(mol*K)
R_BAR = 0.08314462618      # bar*m3/(kmol*K)
MU_GAS = 2.5e-5            # Pa*s, mixture viscosity, order-of-magnitude constant
M_BAR = 0.022              # kg/mol, mean molar mass of the reacting mixture


@dataclass
class ReactorResult:
    case: Case
    z: np.ndarray          # m
    W: np.ndarray          # kg catalyst
    F: np.ndarray          # (n, 6) kmol/h
    T: np.ndarray          # K
    P: np.ndarray          # bar
    success: bool
    message: str
    nfev: int
    x_ch4: float
    y_h2: float
    x_h2o: float
    t_max: float
    dp_bar: float
    eta_mean: float
    element_balance: dict[str, float]

    def mole_fractions(self) -> np.ndarray:
        return self.F / self.F.sum(axis=1, keepdims=True)

    def summary(self) -> dict[str, float | str | bool]:
        return {
            "name": self.case.name,
            "fingerprint": self.case.fingerprint(),
            "success": self.success,
            "x_ch4": round(self.x_ch4, 6),
            "y_h2": round(self.y_h2, 6),
            "x_h2o": round(self.x_h2o, 6),
            "t_out": round(float(self.T[-1]), 2),
            "t_max": round(self.t_max, 2),
            "dp_bar": round(self.dp_bar, 5),
            "eta_mean": round(self.eta_mean, 3),
            "catalyst_kg": round(self.case.geometry.catalyst_mass, 3),
            "nfev": self.nfev,
            "message": self.message,
        }


def _pack(case: Case) -> np.ndarray:
    feed = case.feed
    y0 = np.zeros(8)
    for i, f in enumerate(feed.flows().values()):
        y0[i] = f
    y0[6] = feed.t_in
    y0[7] = feed.p_in
    return y0


def pellet_effectiveness(p: np.ndarray, T: float, r: np.ndarray, case: Case) -> np.ndarray:
    """Effectiveness factor for each reaction, from its own local rate.

    Key species per reaction: CH4 for SMR and reverse-SMR, CO for the shift.
    Rates are converted to kmol/(kg*s) because the Thiele modulus needs SI.
    """
    pellet, geo = case.pellet, case.geometry
    if not pellet.enabled:
        return np.ones(3)

    p_pa = float(p.sum()) * 1e5
    d_eff = effective_diffusivity(
        T, p_pa, pellet.eps_p, pellet.tau, pellet.r_pore, M_BAR
    )
    keys = (I_CH4, I_CO, I_CH4)
    etas = np.ones(3)
    for i, key in enumerate(keys):
        c_key = max(float(p[key]) / (R_BAR * T), 1e-12)  # kmol/m3
        phi = thiele_modulus(
            abs(float(r[i])) / 3600.0, c_key, d_eff, geo.rho_bed, geo.dp
        )
        etas[i] = effectiveness_factor(phi)
    return np.clip(etas, 0.0, 1.0)


def _rhs(W: float, y: np.ndarray, case: Case) -> np.ndarray:
    geo, heat = case.geometry, case.heating
    F = y[:6]
    T = y[6]
    P = y[7]

    F_tot = float(F.sum())
    if F_tot <= 1e-12:
        return np.zeros(8)

    p = P * F / F_tot  # bar
    r = reaction_rates(p, T)  # kmol/(kg*h)
    r = r * pellet_effectiveness(p, T, r, case)

    dF = NU.T @ r

    q_wall = heat.wall_heat_per_m(T, geo.d_tube) / (geo.rho_bed * geo.area)  # W/kg
    q_rxn = -(reaction_enthalpies(T) @ r) * (1000.0 / 3600.0)  # W/kg
    cp_flow = mix_cp(F) * (1000.0 / 3600.0)  # W/K
    dT = (q_wall + q_rxn) / max(cp_flow, 1e-9)

    n_dot = F_tot * 1000.0 / 3600.0  # mol/s
    P_pa = P * 1e5
    u = n_dot * R_J * T / (P_pa * geo.area)  # m/s
    rho_g = P_pa * M_BAR / (R_J * T)  # kg/m3
    eps, dp = geo.eps, geo.dp
    dpdz = (
        150.0 * MU_GAS * (1 - eps) ** 2 / (eps**3 * dp**2) * u
        + 1.75 * rho_g * (1 - eps) / (eps**3 * dp) * u**2
    )
    dP = -dpdz / (geo.rho_bed * geo.area) * 1e-5  # bar per kg

    return np.array([dF[0], dF[1], dF[2], dF[3], dF[4], dF[5], dT, dP])


def _negative_flow(W: float, y: np.ndarray) -> float:
    # Only species that are consumed can drive the mass balance to failure;
    # products start at zero and would otherwise look like a root at W = 0.
    return float(min(y[I_CH4], y[I_H2O], y[I_H2]))


_negative_flow.terminal = True
_negative_flow.direction = -1


def simulate(case: Case) -> ReactorResult:
    """Integrate the steady-state balances along the catalyst bed."""
    geo, num = case.geometry, case.numerics
    W_end = geo.catalyst_mass
    W_eval = np.linspace(0.0, W_end, num.n_sections)

    etas: list[float] = []

    def rhs(W: float, y: np.ndarray) -> np.ndarray:
        out = _rhs(W, y, case)
        if len(etas) < 20:
            F, T = y[:6], y[6]
            p = y[7] * F / max(F.sum(), 1e-12)
            r = reaction_rates(p, T)
            etas.append(float(np.mean(pellet_effectiveness(p, T, r, case))))
        return out

    sol = solve_ivp(
        fun=rhs,
        t_span=(0.0, W_end),
        y0=_pack(case),
        method=num.method,
        rtol=num.rtol,
        atol=num.atol,
        t_eval=W_eval,
        events=_negative_flow,
        max_step=W_end / 50.0,
    )

    W = sol.t
    F = sol.y[:6].T
    T = sol.y[6]
    P = sol.y[7]
    z = W / (geo.rho_bed * geo.area)

    feed = case.feed
    x_ch4 = 1.0 - F[-1, I_CH4] / feed.f_ch4
    y_h2 = F[-1, I_H2] / feed.f_ch4
    x_h2o = 1.0 - F[-1, I_H2O] / max(feed.f_h2o, 1e-12)

    return ReactorResult(
        case=case,
        z=z,
        W=W,
        F=F,
        T=T,
        P=P,
        success=bool(sol.success),
        message=str(sol.message),
        nfev=int(sol.nfev),
        x_ch4=float(x_ch4),
        y_h2=float(y_h2),
        x_h2o=float(x_h2o),
        t_max=float(T.max()),
        dp_bar=float(P[0] - P[-1]),
        eta_mean=float(np.mean(etas)) if etas else 1.0,
        element_balance=element_balance(case, F),
    )


def element_balance(case: Case, F: np.ndarray) -> dict[str, float]:
    """Relative imbalance of C, H and O atoms between inlet and outlet, [-].

    A correct run keeps all three below 1e-9; anything larger means the
    integration or the stoichiometry is wrong, not that the chemistry is hard.
    """
    atoms = np.array(
        [
            # C  H   O
            [1, 4, 0],  # CH4
            [0, 2, 1],  # H2O
            [1, 0, 1],  # CO
            [1, 0, 2],  # CO2
            [0, 2, 0],  # H2
            [0, 0, 0],  # N2
        ],
        dtype=float,
    )
    F0 = np.array(list(case.feed.flows().values()))
    inlet = F0 @ atoms
    outlet = F[-1] @ atoms
    return {
        "C": float(abs(outlet[0] - inlet[0]) / max(inlet[0], 1e-12)),
        "H": float(abs(outlet[1] - inlet[1]) / max(inlet[1], 1e-12)),
        "O": float(abs(outlet[2] - inlet[2]) / max(inlet[2], 1e-12)),
    }
