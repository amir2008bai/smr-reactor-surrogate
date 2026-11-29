"""Equilibrium of the SMR network by reaction extents.

Independent check for the kinetic model: at long residence time and with no
heat removal the kinetic solution must approach this equilibrium. Solving it
separately also gives the thermodynamic ceiling used in the validation report.

Species order: CH4, H2O, CO, CO2, H2, N2.
"""

from __future__ import annotations

import numpy as np
from scipy.optimize import root

from .kinetics import equilibrium_constants


def _extent_solution(
    T: float, P_bar: float, steam_to_carbon: float, inert_per_ch4: float = 0.0
) -> tuple[np.ndarray, np.ndarray]:
    """Return (molar amounts, extents) per 1 kmol of CH4 fed."""
    n_ch4 = 1.0
    n_h2o = steam_to_carbon
    n_n2 = inert_per_ch4
    K1, K2, K3 = equilibrium_constants(T)
    P = float(P_bar)

    def amounts(x: np.ndarray) -> np.ndarray:
        xi1, xi2, xi3 = x
        return np.array(
            [
                n_ch4 - xi1 - xi3,
                n_h2o - xi1 - xi2 - 2 * xi3,
                xi1 - xi2,
                xi2 + xi3,
                3 * xi1 + xi2 + 4 * xi3,
                n_n2,
            ]
        )

    def residual(x: np.ndarray) -> np.ndarray:
        n = amounts(x)
        n_tot = n.sum()
        if n_tot <= 0 or (n < -1e-12).any():
            return np.full(3, 1e6)
        p = np.maximum(P * n / n_tot, 1e-30)
        p_ch4, p_h2o, p_co, p_co2, p_h2 = p[0], p[1], p[2], p[3], p[4]
        return np.array(
            [
                p_ch4 * p_h2o - p_h2**3 * p_co / K1,
                p_co * p_h2o - p_h2 * p_co2 / K2,
                p_ch4 * p_h2o**2 - p_h2**4 * p_co2 / K3,
            ]
        )

    sol = root(residual, np.array([0.3, 0.05, 0.05]), method="hybr", tol=1e-12)
    return amounts(sol.x), sol.x


def equilibrium_fractions(
    T: float, P_bar: float, steam_to_carbon: float, inert_per_ch4: float = 0.0
) -> np.ndarray:
    """Equilibrium mole fractions at T [K], P [bar], given H2O/CH4 ratio."""
    n, _ = _extent_solution(T, P_bar, steam_to_carbon, inert_per_ch4)
    return n / n.sum()


def equilibrium_conversion(
    T: float, P_bar: float, steam_to_carbon: float, inert_per_ch4: float = 0.0
) -> float:
    """Equilibrium methane conversion: fraction of fed CH4 that has reacted."""
    _, (xi1, _, xi3) = _extent_solution(T, P_bar, steam_to_carbon, inert_per_ch4)
    return float(xi1 + xi3)
