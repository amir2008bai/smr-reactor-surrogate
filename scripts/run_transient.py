"""Transient run: time series at the outlet plus a profile comparison."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from smr import load_case, simulate  # noqa: E402
from smr.kinetics import SPECIES  # noqa: E402
from smr.transient import simulate_transient  # noqa: E402


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--case", default="cases/smr_1d.yaml")
    p.add_argument("--t-end", type=float, default=3000.0)
    p.add_argument("--nz", type=int, default=41)
    p.add_argument("--save", type=int, default=61)
    args = p.parse_args()

    case = load_case(args.case)
    steady = simulate(case)
    tr = simulate_transient(case, t_end=args.t_end, nz=args.nz, n_save=args.save)

    y_out = tr.Y[:, -1, :]           # (nt, 6) outlet composition over time
    t_out = tr.T[:, -1]

    fig, ax = plt.subplots(1, 3, figsize=(15, 4.2))

    ax[0].plot(tr.t, y_out[:, 0], label="CH4")
    ax[0].plot(tr.t, y_out[:, 4], label="H2")
    ax[0].plot(tr.t, y_out[:, 2], label="CO")
    ax[0].plot(tr.t, y_out[:, 3], label="CO2")
    ax[0].set_xlabel("time, s")
    ax[0].set_ylabel("outlet mole fraction, -")
    ax[0].set_title("Outlet composition during warm-up")
    ax[0].legend()
    ax[0].grid(alpha=0.3)

    ax[1].plot(tr.t, t_out, color="crimson")
    ax[1].set_xlabel("time, s")
    ax[1].set_ylabel("outlet temperature, K", color="crimson")
    ax[1].set_title(f"Outlet temperature  (final {t_out[-1]:.0f} K)")
    ax[1].grid(alpha=0.3)

    y_st = steady.mole_fractions()
    z = tr.z
    y_st_i = np.stack([np.interp(z, steady.z, y_st[:, k]) for k in range(6)], axis=1)
    ax[2].plot(z, y_st_i[:, 0], "k--", lw=1, label="steady CH4")
    ax[2].plot(z, tr.Y[-1, :, 0], "C0", label="transient CH4")
    ax[2].plot(z, y_st_i[:, 4], "k:", lw=1, label="steady H2")
    ax[2].plot(z, tr.Y[-1, :, 4], "C1", label="transient H2")
    ax[2].set_xlabel("axial position z, m")
    ax[2].set_ylabel("mole fraction, -")
    ax[2].set_title(f"Final profile vs steady state (t = {tr.t[-1]:.0f} s)")
    ax[2].legend(fontsize=8)
    ax[2].grid(alpha=0.3)

    fig.tight_layout()
    out = Path("docs/figures")
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{case.name}_transient.png"
    fig.savefig(path, dpi=140)

    report = {
        "transient_s": round(tr.elapsed_s, 2),
        "nfev": tr.nfev,
        "t_end": tr.t[-1],
        "nz": args.nz,
        "final_outlet_T": round(float(t_out[-1]), 1),
        "final_outlet_y_ch4": round(float(y_out[-1, 0]), 4),
        "steady_outlet_T": round(float(steady.T[-1]), 1),
        "steady_outlet_y_ch4": round(float(y_st[-1, 0]), 4),
        "figure": str(path),
    }
    print(json.dumps(report, indent=2))
    return 0 if tr.success else 1


if __name__ == "__main__":
    raise SystemExit(main())
