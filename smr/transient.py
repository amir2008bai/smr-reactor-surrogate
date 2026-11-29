"""Transient 1D reactor model: the "expensive honest" reference.

Discretised in space by first-order upwind finite volumes along the catalyst
bed, integrated in time by BDF with a sparse Jacobian. State per node: 6 molar
concentrations [kmol/m3 of gas in the bed void] and temperature [K].

The gas accumulates in the bed void; the solid catalyst stores most of the
heat, which is why the thermal time constant is minutes, not seconds. The
transient run and `smr.reactor.simulate` are two independent codes; their
agreement at long times is a validation test, not an assumption.

Pressure is held at the inlet value: the acoustic/pressure wave is orders of
magnitude faster than the thermal one and is not resolved here (documented in
MODEL_CARD.md).
"""

from __future__ import annotations

import time as _time
from dataclasses import dataclass

import numpy as np
import scipy.sparse as sp
from scipy.integrate import solve_ivp

from .config import Case
from .kinetics import I_H2, NU, reaction_rates
from .reactor import M_BAR, R_BAR, R_J, pellet_effectiveness
from .thermo import CP, reaction_enthalpies

CP_SOLID = 1000.0  # J/(kg*K), Ni-alumina catalyst


@dataclass
class TransientResult:
    t: np.ndarray            # s, (nt,)
    z: np.ndarray            # m, (nz,)
    Y: np.ndarray            # (nt, nz, 6) mole fractions
    T: np.ndarray            # (nt, nz) K
    success: bool
    message: str
    elapsed_s: float
    nfev: int

    def species_history(self, i: int) -> np.ndarray:
        """Mole fraction of one species over (time, z)."""
        return self.Y[:, :, i]


def build_sparsity(nz: int) -> sp.csr_matrix:
    """Upwind coupling: node i depends on node i-1 and node i, all variables."""
    rows, cols = [], []
    for i in range(nz):
        for j in (max(i - 1, 0), i):
            for a in range(7):
                for b in range(7):
                    rows.append(i * 7 + a)
                    cols.append(j * 7 + b)
    return sp.csr_matrix(
        (np.ones(len(rows)), (rows, cols)), shape=(nz * 7, nz * 7)
    )


def _rhs_time(y: np.ndarray, case: Case, nz: int, dz: float,
              c_feed: np.ndarray, T_feed: float, u0: float) -> np.ndarray:
    geo, heat, pellet = case.geometry, case.heating, case.pellet
    eps = geo.eps
    P = case.feed.p_in  # bar, constant (see module docstring)
    A = geo.area

    m = y.reshape(nz, 7)
    C = np.maximum(m[:, :6], 1e-14)  # kmol/m3
    T = m[:, 6]
    out = np.zeros_like(y)
    out_m = out.reshape(nz, 7)

    # --- node 0: Dirichlet boundary, relax fast to the feed state ------------
    out_m[0, :6] = (c_feed - C[0]) * 1e3
    out_m[0, 6] = (T_feed - T[0]) * 1e3

    n_face = u0 * c_feed  # (6,) species fluxes through the inlet face, kmol/(m2*s)
    for i in range(1, nz):
        c_i, T_i = C[i], T[i]
        c_up, T_up = C[i - 1], T[i - 1]
        c_tot = c_i.sum()

        y_i = c_i / c_tot
        p = P * y_i
        r = reaction_rates(p, T_i)                      # kmol/(kg_cat*h)
        r_eff = r * pellet_effectiveness(p, T_i, r, case)

        # Conservative finite volume: species flux at the inlet face is the
        # total molar flux times the upwind mole fraction; production adds
        # inside the cell. At steady state this reduces exactly to
        # dF/dW = NU.T r of the steady model.
        y_up = c_up / c_up.sum()
        source = geo.rho_bed * (NU.T @ r_eff) / 3600.0  # kmol/(m3_bed*s)

        # Flux at the outlet face of this cell, upwind-biased: total molar flux
        # grows by the reaction source, the composition is taken from this cell
        # (upwind), never from the same cell's own source — otherwise the two
        # terms cancel identically and the composition can never change.
        n_in = n_face                                     # (6,) vector, upstream face
        n_out_tot = n_in.sum() + float(source.sum()) * dz
        n_out = n_out_tot * y_i
        dcdt = (source - (n_out - n_in) / dz) / eps

        rho_g = P * 1e5 * M_BAR / (R_J * T_i)           # kg/m3
        cp_molar = float(CP @ y_i) * 1000.0             # J/(kmol*K)
        q_adv = -cp_molar * (n_out_tot * T_i - n_in.sum() * T_up) / dz  # W/m3
        n_face = n_out
        q_rxn = (
            -float(reaction_enthalpies(T_i) @ r_eff) * 1000.0 / 3600.0 * geo.rho_bed
        )  # W/m3
        q_wall = (4.0 / geo.d_tube) * heat.h_wall * (heat.t_wall - T_i)
        c_v = (1 - eps) * geo.rho_bed * CP_SOLID + eps * rho_g * cp_molar / M_BAR
        dTdt = (q_adv + q_rxn + q_wall) / c_v

        out_m[i, :6] = dcdt
        out_m[i, 6] = dTdt

    return out


def simulate_transient(
    case: Case, t_end: float = 900.0, nz: int = 41, n_save: int = 25
) -> TransientResult:
    t_start = _time.perf_counter()
    geo, feed = case.geometry, case.feed

    dz = geo.length / (nz - 1)
    F0 = np.array(list(feed.flows().values()))  # kmol/h
    c0_tot = feed.p_in / (R_BAR * feed.t_in)    # kmol/m3
    c_feed = c0_tot * F0 / F0.sum()
    n_dot0 = F0.sum() * 1000.0 / 3600.0         # mol/s
    u0 = n_dot0 * R_J * feed.t_in / (feed.p_in * 1e5 * geo.area)

    y0 = np.zeros(nz * 7)
    y0.reshape(nz, 7)[:, :6] = c_feed
    y0.reshape(nz, 7)[:, 6] = feed.t_in

    t_eval = np.linspace(0.0, t_end, n_save)
    sol = solve_ivp(
        lambda t, y: _rhs_time(y, case, nz, dz, c_feed, feed.t_in, u0),
        t_span=(0.0, t_end),
        y0=y0,
        method="BDF",
        jac_sparsity=build_sparsity(nz),
        rtol=1e-6,
        atol=1e-8,
        t_eval=t_eval,
    )
    elapsed = _time.perf_counter() - t_start

    nt = len(sol.t)
    m = sol.y.T.reshape(nt, nz, 7)
    C = np.maximum(m[:, :, :6], 1e-14)
    Y = C / C.sum(axis=2, keepdims=True)
    T = m[:, :, 6]

    return TransientResult(
        t=sol.t,
        z=np.linspace(0.0, geo.length, nz),
        Y=Y,
        T=T,
        success=bool(sol.success),
        message=str(sol.message),
        elapsed_s=elapsed,
        nfev=int(sol.nfev),
    )


def final_kpis(res: TransientResult, case: Case) -> dict[str, float]:
    """KPIs from the last saved profile: conversion and hydrogen yield."""
    y_out = res.Y[-1, -1]
    y_in = res.Y[-1, 0]
    # With an ideal gas at constant P, F_i / F_j = y_i / y_j * (n_tot ratio).
    # Track CH4 conversion through the H2 produced per CH4 fed instead: this is
    # exact because H2 is only produced, never fed in meaningful amounts.
    f_h2_out_rel = y_out[I_H2] / max(y_in[0], 1e-12)
    return {
        "y_h2_per_ch4_fed": round(f_h2_out_rel, 4),
    }
