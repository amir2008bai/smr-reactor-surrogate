"""Intraparticle diffusion: effectiveness factor from a Thiele modulus.

The pellet is treated as an equivalent sphere of radius d_p/2 with a
pseudo-first-order reaction, which is the standard engineering approximation.
It is not a full multicomponent dusty-gas model; its job is to stop the reactor
model from using intrinsic rates that a 5 mm pellet could never deliver.

Molecular diffusion: Fuller-Schettler-Giddings correlation.
Knudsen diffusion: D_K = r_pore * sqrt(8 R T / (pi M)).
Combined by Bosanquet: 1/D = 1/D_mol + 1/D_Kn, then D_eff = (eps_p/tau) * D.
"""

from __future__ import annotations

import numpy as np

R_SI = 8.314462618  # J/(mol*K)
P_ATM = 101325.0    # Pa

# Fuller diffusion volumes
_V = {"CH4": 24.42, "H2O": 12.7, "CO": 18.9, "CO2": 26.9, "H2": 7.07, "N2": 17.9}
_M = {"CH4": 0.016, "H2O": 0.018, "CO": 0.028, "CO2": 0.044, "H2": 0.002, "N2": 0.028}


def molecular_diffusivity(T: float, P_Pa: float, a: str = "CH4", b: str = "H2O") -> float:
    """Binary gas diffusivity [m2/s] by the Fuller correlation."""
    va, vb = _V[a] ** (1 / 3), _V[b] ** (1 / 3)
    ma, mb = _M[a], _M[b]
    num = 1.0e-7 * T**1.75 * np.sqrt(1.0 / ma + 1.0 / mb)
    den = (P_Pa / P_ATM) * (va + vb) ** 2
    return num / den


def knudsen_diffusivity(T: float, r_pore: float, M: float) -> float:
    """Knudsen diffusivity [m2/s] in a pore of radius r_pore [m]."""
    return r_pore * np.sqrt(8.0 * R_SI * T / (np.pi * M))


def effective_diffusivity(
    T: float, P_Pa: float, eps_p: float, tau: float, r_pore: float, M: float
) -> float:
    """Bosanquet combination divided by the pellet tortuosity."""
    d_mol = molecular_diffusivity(T, P_Pa)
    d_kn = knudsen_diffusivity(T, r_pore, M)
    d_bosanquet = 1.0 / (1.0 / d_mol + 1.0 / d_kn)
    return eps_p / tau * d_bosanquet


def effectiveness_factor(phi: float) -> float:
    """Sphere effectiveness factor eta(phi), exact for a first-order reaction."""
    if phi < 1e-6:
        return 1.0
    t = 3.0 * phi
    return (1.0 / phi) * (1.0 / np.tanh(t) - 1.0 / t)


def thiele_modulus(rate: float, c_key: float, d_eff: float, rho_bed: float, d_p: float) -> float:
    """phi = (d_p/6) * sqrt(rho_bed * |rate| / (D_eff * c_key)).

    rate  : kmol/(kg_cat*s)
    c_key : kmol/m3 of the key (driving) species
    """
    c_key = max(float(c_key), 1e-12)
    if rate <= 0 or d_eff <= 0:
        return 0.0
    return (d_p / 6.0) * np.sqrt(rho_bed * rate / (d_eff * c_key))
