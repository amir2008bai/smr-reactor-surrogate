<div align="center">

<img src="docs/figures/banner.svg" alt="SMR reference reactor simulator — X(CH4) 0.877, Y(H2) 3.116, outlet 1150 K, pressure drop 0.166 bar, pellet effectiveness 0.555" width="100%">

<br>

[![ci](https://github.com/amir2008bai/smr-reactor-surrogate/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/amir2008bai/smr-reactor-surrogate/actions/workflows/ci.yml)
[![pages](https://github.com/amir2008bai/smr-reactor-surrogate/actions/workflows/pages.yml/badge.svg?branch=main)](https://github.com/amir2008bai/smr-reactor-surrogate/actions/workflows/pages.yml)
![python](https://img.shields.io/badge/python-3.11%20%7C%203.12-3776ab?logo=python&logoColor=white)

### [Open the interactive report &#8594;](https://amir2008bai.github.io/smr-reactor-surrogate/)

Scrub the warm-up, orbit the fired tube in 3-D, hover the profiles, read the validation claims — every number on the page is generated from the simulator, none is typed by hand.

</div>

Steady-state and transient model of an industrial steam methane reforming (SMR)
tube, written to be the **reference simulator** against which an ML surrogate can
be trained and, more importantly, *checked*.

Most "ML for reactors" projects skip the reference: they train a network on
simulated data and report R². This repository starts from the other end —
kinetics taken from the original paper, atom balances that must close to 1e-15,
an equilibrium solver that reproduces published conversions, a pellet
effectiveness factor from the Thiele modulus, and two independent solvers that
must agree — and only then a surrogate on top.

![Composition, temperature and pressure along the catalyst bed](docs/figures/smr_1d_base_profile.png)

![Warm-up transient: outlet composition and temperature over time, final profile vs steady state](docs/figures/smr_1d_base_transient.png)

## What is modelled

- 1D plug-flow reformer tube, 10 m of Ni catalyst, 0.1 m inner diameter.
- Three independent reactions: SMR, water-gas shift, reverse SMR/methanation.
- Intrinsic kinetics of Xu & Froment (1989), 6 species, adsorption-inhibited
  rate expressions with the equilibrium constants of the same paper.
- Pellet diffusion through a Thiele modulus for the steam-reforming rate on
  5 mm spheres; the computed effectiveness factor is kept as part of the result.
- Energy balance with wall heating (`T_wall`, film coefficient), pressure drop
  by Ergun, ideal-gas mixture.
- Independent equilibrium solver by reaction extents, used as the thermodynamic
  ceiling in the validation suite.
- Transient layer: the same balances discretised in space (upwind finite
  volumes) and integrated in time, so the start-up of the tube can be watched.

## Base case result

| Quantity | Value |
|---|---|
| Methane conversion X_CH4 | 0.877 |
| Hydrogen yield Y_H2 (mol H2 per mol CH4 fed) | 3.116 |
| Outlet temperature | 1150 K (wall-limited) |
| Pressure drop | 0.166 bar |
| Mean pellet effectiveness factor η | 0.555 |
| Atom balance residuals (C, H, O) | ~1e-15 |
| Wall-clock time, one steady profile | 0.15 s |
| Wall-clock time, warm-up transient to 3000 s (41 nodes) | ~9 s |

The steady case alone is cheap, so a surrogate is only worth training once the
expensive physics is present: the transient run is 30–60× the steady cost and is
what the surrogate will later replace.

## Quick start

```bash
python -m pip install numpy scipy pyyaml matplotlib   # already present in most setups
make test        # 21 validation tests
make run         # JSON summary + steady profile figure
make transient   # warm-up figure + transient JSON summary
make report      # rebuild docs/report/data.js for the interactive page
make repro       # wipe artifacts, test, regenerate everything
```

`make run` prints:

```json
{"x_ch4": 0.877, "y_h2": 3.116, "t_out": 1149.9, "dp_bar": 0.166, "eta_mean": 0.555, ...}
```

To read the report locally, open `docs/index.html` after `make report`; it needs
no server and no network.

## What the tests actually assert

| Test group | Claim |
|---|---|
| Equilibrium solver | 800 °C, 1 atm, S/C = 3 gives X ≈ 0.99; 20 bar gives 0.73 ± 0.06; pressure and steam ratio move conversion in the expected direction |
| Conservation | atoms of C, H, O close to 1e-9 relative |
| Kinetics vs thermodynamics | effluent is within 0.12 of equilibrium at its own outlet temperature |
| Pellet effectiveness | η from the Thiele modulus agrees with the analytic limit to a few percent |
| Numerics | refining rtol to 1e-10 and doubling the output grid moves X by < 2e-4 |
| Monotonicity | CH4 falls, H2 rises, pressure falls, T never exceeds the wall temperature |
| Two solvers agree | transient run at 3000 s reproduces the steady outlet (Δy < 0.005, ΔT < 5 K) and the downstream profile (Δy < 0.03, ΔT < 40 K) |

## Repository layout

```
smr/kinetics.py           reactions, Xu & Froment rates, equilibrium constants
smr/thermo.py             heat capacities and reaction enthalpies
smr/pellet.py             Thiele modulus and effectiveness factor
smr/reactor.py            steady-state balances, Ergun, atom balance check
smr/transient.py          finite-volume transient solver
smr/equilibrium.py        independent equilibrium solver
smr/config.py             case configuration with artifact fingerprint
cases/smr_1d.yaml         the base case, versioned by hash
scripts/run_case.py       CLI: simulate, print, plot
scripts/run_transient.py  CLI: warm-up run, time series, profile comparison
scripts/style.py          shared figure theme (same palette as the report)
scripts/build_report.py   packs profiles + KPIs into docs/report/data.js
docs/index.html           interactive report, published on GitHub Pages
docs/viewer3d.js          fired reformer tube in its firebox, rotatable (software 3-D on a 2-D canvas)
tests/                    21 validation tests, stdlib unittest
.github/workflows/        ci (tests) and pages (report deploy)
```

## Known limitations (honest list)

1. **Pellet model is pseudo-first-order per reaction**: each reaction gets its
   own Thiele modulus from its local rate and key species (CH4 for SMR and
   reverse SMR, CO for the shift), with an equivalent-sphere solution and a
   Bosanquet diffusion coefficient. There is no multicomponent dusty-gas
   solution and no external film resistance, so η is an engineering estimate
   (5 mm pellets, mean η ≈ 0.56 along the base-case bed) rather than an exact
   value.
2. **Constant heat capacities** evaluated near 1000 K. Worth a few kJ/mol per
   reaction over 700–1200 K; NASA-7 polynomials are the next step.
3. **No furnace model**: the wall is a prescribed temperature with a film
   coefficient, which is a boundary condition, not a firebox simulation.
4. **Hydrogen is not zero at the inlet**: the Xu & Froment rate law is singular
   in p_H2, so the feed carries 5 mol% H2 (as a real recycle stream would) and
   the rate uses a 1 mbar floor.
5. **The transient grid is coarse near the inlet**: with 21–41 axial nodes the
   upwind scheme adds first-order numerical diffusion, visible as a slightly
   smeared CH4/H2 front in the first metre. The outlet KPIs converge to the
   steady solution by ~2500 s, but inlet-profile accuracy needs a refined grid.

## Roadmap

1. ~~Pellet effectiveness factor (Thiele modulus, Weisz–Prater check).~~
2. ~~Transient 1D model with solid heat capacity.~~
3. Dataset generation (Sobol design), ML surrogate with conformal intervals and
   an out-of-domain refusal.
4. Optimiser with the optimum re-verified by this simulator.

## Кратко по-русски

Ядро симулятора паровой конверсии метана: физика из статьи Xu & Froment (1989),
фактор эффективности гранулы по числу Тиле, независимый решатель равновесия,
стационарная и переходная (прогрев) модели, 21 тест, атомные балансы закрываются
до 1e-15. Это эталон, на который дальше будет обучаться и проверяться ML-суррогат.
Интерактивный отчёт со всеми профилями — по ссылке выше.

## References

- Xu, J., Froment, G.F. *Methane steam reforming, methanation and water-gas
  shift: I. Intrinsic kinetics.* AIChE J. 35 (1989) 88–96.
  doi:10.1002/aic.690350109
- Ergun, S. *Fluid flow through packed columns.* Chem. Eng. Prog. 48 (1952) 89–94.
- Thiele, E.W. *Relation between catalytic activity and particle size.*
  Ind. Eng. Chem. 31 (1939) 916–920.
