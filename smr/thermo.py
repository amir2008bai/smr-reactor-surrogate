"""Thermodynamic data for the SMR species.

Constant heat capacities evaluated near 1000 K and standard reaction enthalpies
at 298 K. The temperature dependence of each reaction enthalpy is carried by a
constant delta-Cp per reaction, which is the first-order correction and is
accurate to a few kJ/mol over 700-1200 K.

Replacing these with NASA-7 polynomials or Cantera is a roadmap item; until
then every temperature profile carries this documented approximation.
"""

from __future__ import annotations

import numpy as np

from .kinetics import NU

# kJ / (kmol * K)
CP = np.array(
    [
        55.0,   # CH4
        42.0,   # H2O
        31.0,   # CO
        51.0,   # CO2
        29.5,   # H2
        31.0,   # N2
    ]
)

T_REF = 298.15

# kJ/mol at 298 K: R1 +206.1, R2 -41.2, R3 +164.9 (R3 = R1 + R2)
DH0_KMOL = np.array([206.1e3, -41.2e3, 164.9e3])

# delta-Cp per reaction [kJ/(kmol*K)], from stoichiometry and CP above
DCP = NU @ CP


def reaction_enthalpies(T: float) -> np.ndarray:
    """Reaction enthalpies at T [kJ/kmol]; exothermic reactions are negative."""
    return DH0_KMOL + DCP * (float(T) - T_REF)


def mix_cp(F: np.ndarray) -> float:
    """Heat capacity flow [kJ/(h*K)] of the stream with molar flows F [kmol/h]."""
    return float(F @ CP)
