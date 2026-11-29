# Model card: SMR plug-flow reactor (steady state + warm-up transient)

## Identity

- Version: 0.2.0
- Case: `cases/smr_1d_base`, fingerprint printed by every run (current: `331752a1ccc7`)
- Artifact: `smr/` package, one steady profile per run plus an optional
  transient time series
- Solvers: steady-state ODE integration along catalyst mass (`scipy` BDF) and an
  independent spatial finite-volume transient solver

## What it estimates

Steady and transient profiles of composition, temperature and pressure in one
reformer tube, plus outlet KPIs: methane conversion, hydrogen yield, pressure
drop, and the mean pellet effectiveness factor.

## Typical results on the base case

| Quantity | Value |
|---|---|
| CH4 conversion | 0.877 |
| H2 yield, mol/mol CH4 fed | 3.116 |
| Outlet temperature | 1149.9 K |
| Pressure drop | 0.166 bar |
| Mean pellet effectiveness factor | 0.555 |
| Atom balance residual | < 1e-15 (C, H, O) |
| Equilibrium conversion at outlet | 0.887 (bed is within 0.01 of it) |
| Steady run cost | 0.15 s, ~1400 function evaluations |
| Transient run cost (41 nodes, 3000 s) | ~9 s, ~2200 evaluations |

## Data it was built on

This model is **literature kinetics plus physical assumptions**, not a dataset
whose errors are unknown. The rate expressions and equilibrium constants come
from Xu & Froment (1989); diffusion coefficients from Fuller et al. and the
Bosanquet combination; the pressure drop from Ergun (1952); the pellet
effectiveness factor from Thiele (1939). Each is cited in the README.

## Validation (21 tests, `make test`)

- Equilibrium solver reproduces published conversions: 0.997 at 800 °C/1 atm,
  0.731 at 20 bar, 0.917 at 900 °C/20 bar.
- Atom balances close to 1e-9 relative in every case tested.
- The effluent is within 0.12 of equilibrium at its own outlet temperature.
- Pellet effectiveness agrees with the analytic slab/sphere limit.
- Refining solver tolerances and the output grid moves conversion by < 2e-4.
- The transient solver, run to 3000 s, agrees with the steady solver:
  outlet Δy < 0.005, ΔT < 5 K; downstream (z ≥ 3 m) Δy < 0.03, ΔT < 40 K.

## Known errors and where they matter

1. Pseudo-first-order pellet model per reaction; no dusty-gas, no film layer.
   Affects absolute rates at the few-percent level near the inlet.
2. Constant heat capacities around 1000 K → a few kJ/mol per reaction over
   700–1200 K.
3. Prescribed wall temperature with a film coefficient; no firebox model, so
   tube-wall gradients are not predicted.
4. Feed contains 5 mol% H2 because the rate law is singular in p_H2; the rate
   uses a 1 mbar floor.
5. Transient grid is coarse (21–41 nodes): first-order upwind diffusion smears
   the inlet front over ~0.3 m. Outlet KPIs are grid-converged; inlet profiles
   are not.

## Intended use

Reference simulator for training and, above all, **auditing** an ML surrogate:
generating the design-of-experiments dataset, bounding the surrogate's error,
and re-verifying any optimum the surrogate proposes. Not intended for detailed
furnace design, mechanical integrity, or safety calculations.

## Not verified

No cross-check against Cantera, IDAES or plant data has been performed. The
Xu & Froment kinetics were transcribed, not fitted here.
