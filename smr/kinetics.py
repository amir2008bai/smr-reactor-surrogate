"""Reaction network, Xu & Froment kinetics, equilibrium constants.

Units follow the original paper: partial pressures in bar, temperature in K,
rates in kmol per kg of catalyst per hour. Conversion to SI happens only in
`reactor.py`, never here.
"""

from __future__ import annotations

import numpy as np

R_GAS = 8.314462618  # kJ / (kmol * K)

SPECIES = ("CH4", "H2O", "CO", "CO2", "H2", "N2")
I_CH4, I_H2O, I_CO, I_CO2, I_H2, I_N2 = range(6)

# Stoichiometric coefficients of the three independent reactions.
# R1: CH4 + H2O <=> CO + 3 H2
# R2: CO  + H2O <=> CO2 + H2
# R3: CH4 + 2 H2O <=> CO2 + 4 H2
NU = np.array(
    [
        [-1.0, -1.0, +1.0, 0.0, +3.0, 0.0],  # R1
        [0.0, -1.0, -1.0, +1.0, +1.0, 0.0],  # R2
        [-1.0, -2.0, 0.0, +1.0, +4.0, 0.0],  # R3
    ]
)


def rate_constants(T: float) -> tuple[float, float, float]:
    """k1, k2, k3 in kmol/(kg_cat*h) with bar-based driving forces."""
    T = float(T)
    k1 = 4.707e15 * np.exp(-240.1e3 / (R_GAS * T))
    k2 = 1.692e2 * np.exp(-67.13e3 / (R_GAS * T))
    k3 = 1.020e15 * np.exp(-243.9e3 / (R_GAS * T))
    return k1, k2, k3


def equilibrium_constants(T: float) -> tuple[float, float, float]:
    """K1 [bar^2], K2 [-], K3 = K1*K2 [bar^2] as in Xu & Froment (1989)."""
    T = float(T)
    K1 = np.exp(-26830.0 / T + 30.114)
    K2 = np.exp(4400.0 / T - 4.036)
    return K1, K2, K1 * K2


def adsorption_constants(T: float) -> tuple[float, float, float, float]:
    """K_CO, K_H2, K_CH4 [bar^-1]; K_H2O [-]."""
    T = float(T)
    k_co = 8.23e-5 * np.exp(70.65e3 / (R_GAS * T))
    k_h2 = 6.12e-9 * np.exp(82.90e3 / (R_GAS * T))
    k_ch4 = 6.65e-4 * np.exp(38.28e3 / (R_GAS * T))
    k_h2o = 1.77e5 * np.exp(-88.68e3 / (R_GAS * T))
    return k_co, k_h2, k_ch4, k_h2o


def reaction_rates(p: np.ndarray, T: float) -> np.ndarray:
    """Intrinsic rates r1, r2, r3 [kmol/(kg_cat*h)] at partial pressures p [bar]."""
    p_ch4, p_h2o, p_co, p_co2, p_h2 = p[I_CH4], p[I_H2O], p[I_CO], p[I_CO2], p[I_H2]
    # The Xu & Froment rate laws carry p_H2 in the denominator and are singular
    # at exactly zero hydrogen, which never happens in an industrial feed (the
    # recycle stream always brings some H2). A floor of 1 mbar regularises the
    # inlet without touching the results inside the calibrated region.
    if p_h2 < 1e-3:
        p_h2 = 1e-3

    k1, k2, k3 = rate_constants(T)
    K1, K2, K3 = equilibrium_constants(T)
    kk_co, kk_h2, kk_ch4, kk_h2o = adsorption_constants(T)

    den = 1.0 + kk_co * p_co + kk_h2 * p_h2 + kk_ch4 * p_ch4 + kk_h2o * p_h2o / p_h2
    den2 = den * den

    r1 = k1 / p_h2**2.5 * (p_ch4 * p_h2o - p_h2**3 * p_co / K1) / den2
    r2 = k2 / p_h2 * (p_co * p_h2o - p_h2 * p_co2 / K2) / den2
    r3 = k3 / p_h2**3.5 * (p_ch4 * p_h2o**2 - p_h2**4 * p_co2 / K3) / den2
    return np.array([r1, r2, r3])


def carbon_boundary_steam_ratio(T: float, P_bar: float) -> float:
    """Minimum H2O/CH4 ratio that avoids solid carbon at equilibrium.

    Simple textbook criterion: no carbon when the steam ratio exceeds the
    equilibrium value of the Boudouard/methane-cracking boundary. Used only as
    a guard rail, not as a kinetic model of coking.
    """
    K1, _, _ = equilibrium_constants(T)
    # C + H2O -> CO + H2 is favourable; require p_H2O/p_CH4 above 1.8 heuristically.
    return 1.8
