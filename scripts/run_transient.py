"""Transient run: time series at the outlet plus a profile comparison."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.ticker import FormatStrFormatter, MultipleLocator  # noqa: E402

from smr import load_case, simulate  # noqa: E402
from smr.kinetics import I_CH4, I_H2, SPECIES  # noqa: E402
from smr.transient import simulate_transient  # noqa: E402
from style import (  # noqa: E402
    MUTED,
    SPECIES_COLOR,
    TEMP_COLOR,
    apply,
    end_labels,
    figure_heading,
    style_axes,
)


def draw_transient(tr, steady) -> plt.Figure:
    y_out = tr.Y[:, -1, :]           # (nt, 6) outlet composition over time
    t_out = tr.T[:, -1]

    fig = plt.figure(figsize=(7.5, 2.3))
    gs = fig.add_gridspec(1, 3, left=0.075, right=0.955, bottom=0.195,
                          top=0.665, wspace=0.46)

    # Outlet composition during warm-up
    ax_y = fig.add_subplot(gs[0, 0])
    style_axes(ax_y)
    ax_y.set_title("Outlet composition")
    order = ("CH4", "CO", "CO2", "H2")
    labels = []
    for name in order:
        i = SPECIES.index(name)
        ax_y.plot(tr.t, y_out[:, i], color=SPECIES_COLOR[name])
        labels.append((float(tr.t[-1]), float(y_out[-1, i]), name,
                       SPECIES_COLOR[name]))
    ax_y.set_xlim(0.0, float(tr.t[-1]) * 1.24)
    ax_y.set_ylim(0.0, 0.575)
    end_labels(ax_y, labels, float(tr.t[-1]) * 1.045, fontsize=7.6, min_gap=8.0)
    ax_y.xaxis.set_major_locator(MultipleLocator(1000.0))
    ax_y.yaxis.set_major_locator(MultipleLocator(0.1))
    ax_y.yaxis.set_major_formatter(FormatStrFormatter("%.1f"))
    ax_y.set_xlabel("time, s")
    ax_y.set_ylabel("outlet mole fraction, -")

    # Outlet temperature
    ax_t = fig.add_subplot(gs[0, 1])
    style_axes(ax_t)
    ax_t.set_title("Outlet temperature")
    ax_t.plot(tr.t, t_out, color=TEMP_COLOR)
    ax_t.set_xlim(0.0, float(tr.t[-1]))
    ax_t.set_ylim(790.0, 1170.0)
    ax_t.xaxis.set_major_locator(MultipleLocator(1000.0))
    ax_t.yaxis.set_major_locator(MultipleLocator(100.0))
    ax_t.set_xlabel("time, s")
    ax_t.set_ylabel("temperature, K", color=TEMP_COLOR)
    ax_t.tick_params(axis="y", labelcolor=TEMP_COLOR)
    ax_t.text(0.96, 0.09, f"final {t_out[-1]:.0f} K", transform=ax_t.transAxes,
              ha="right", va="bottom", color=TEMP_COLOR, fontsize=7.6)

    # Final transient profile against the steady state
    ax_p = fig.add_subplot(gs[0, 2])
    style_axes(ax_p)
    ax_p.set_title("Transient vs steady")
    y_st = steady.mole_fractions()
    z = tr.z
    y_st_i = np.stack([np.interp(z, steady.z, y_st[:, k]) for k in range(6)], axis=1)
    for i in (I_CH4, I_H2):
        name = SPECIES[i]
        ax_p.plot(z, y_st_i[:, i], color=SPECIES_COLOR[name], lw=1.0,
                  ls=(0, (4, 2)), alpha=0.85)
        ax_p.plot(z, tr.Y[-1, :, i], color=SPECIES_COLOR[name])
    ax_p.set_xlim(0.0, 12.8)
    ax_p.set_ylim(0.0, 0.58)
    ax_p.xaxis.set_major_locator(MultipleLocator(2.0))
    ax_p.yaxis.set_major_locator(MultipleLocator(0.1))
    ax_p.yaxis.set_major_formatter(FormatStrFormatter("%.1f"))
    end_labels(
        ax_p,
        [(float(z[-1]), float(tr.Y[-1, -1, I_CH4]), "CH4", SPECIES_COLOR["CH4"]),
         (float(z[-1]), float(tr.Y[-1, -1, I_H2]), "H2", SPECIES_COLOR["H2"])],
        10.45,
        fontsize=7.6,
        min_gap=8.0,
    )
    ax_p.set_xlabel("axial position z, m")
    ax_p.set_ylabel("mole fraction, -")
    ax_p.text(0.97, 0.25, "dashed = steady", transform=ax_p.transAxes,
              ha="right", va="center", color=MUTED, fontsize=6.8)

    figure_heading(
        fig,
        "Warm-up transient \u2014 outlet response",
        f"0\u2013{tr.t[-1]:.0f} s   \u00b7   {tr.z.size} axial nodes"
        f"   \u00b7   outlet {t_out[-1]:.0f} K   \u00b7   CH\u2084 slip {100 * y_out[-1, I_CH4]:.1f} %",
    )
    return fig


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
    y_st = steady.mole_fractions()

    apply()
    fig = draw_transient(tr, steady)
    out = Path("docs/figures")
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{case.name}_transient.png"
    fig.savefig(path, dpi=200)
    plt.close(fig)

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
