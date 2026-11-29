"""Run one case, print the KPIs, write JSON and a profile figure."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import FormatStrFormatter, MultipleLocator  # noqa: E402

from smr import load_case, simulate  # noqa: E402
from smr.equilibrium import equilibrium_conversion  # noqa: E402
from smr.kinetics import SPECIES  # noqa: E402
from style import (  # noqa: E402
    PRESSURE_COLOR,
    SPECIES_COLOR,
    TEMP_COLOR,
    apply,
    end_labels,
    figure_heading,
    style_axes,
)

LABEL_X = 10.45
X_MAX = 12.8


def draw_profile(res) -> plt.Figure:
    x = res.mole_fractions()

    fig = plt.figure(figsize=(7.5, 2.8))
    gs = fig.add_gridspec(1, 2, left=0.075, right=0.885, bottom=0.175,
                          top=0.685, wspace=0.34)

    ax_c = fig.add_subplot(gs[0, 0])
    style_axes(ax_c)
    ax_c.set_title("Composition along the bed")
    labels = []
    for i, name in enumerate(SPECIES):
        if name == "N2" and x[:, i].max() < 1e-9:
            continue
        ax_c.plot(res.z, 100 * x[:, i], color=SPECIES_COLOR[name], label=name)
        labels.append((float(res.z[-1]), 100 * float(x[-1, i]), name,
                       SPECIES_COLOR[name]))
    ax_c.set_xlim(0.0, X_MAX)
    ax_c.set_ylim(0.0, 76.0)
    ax_c.xaxis.set_major_locator(MultipleLocator(2.0))
    ax_c.yaxis.set_major_locator(MultipleLocator(10.0))
    end_labels(ax_c, labels, LABEL_X, fontsize=8.2, min_gap=8.5)
    ax_c.set_xlabel("axial position z, m")
    ax_c.set_ylabel("mole fraction, %")

    ax_t = fig.add_subplot(gs[0, 1])
    style_axes(ax_t)
    ax_t.set_title("Temperature and pressure")
    ax_t.plot(res.z, res.T, color=TEMP_COLOR)
    ax_t.set_xlim(0.0, X_MAX)
    ax_t.set_ylim(790.0, 1165.0)
    ax_t.xaxis.set_major_locator(MultipleLocator(2.0))
    ax_t.yaxis.set_major_locator(MultipleLocator(100.0))
    ax_t.set_xlabel("axial position z, m")
    ax_t.set_ylabel("temperature, K", color=TEMP_COLOR)
    ax_t.tick_params(axis="y", labelcolor=TEMP_COLOR)
    ax_t.annotate(f"{res.T[-1]:.0f} K", xy=(float(res.z[-1]), float(res.T[-1])),
                  xytext=(LABEL_X, float(res.T[-1])), textcoords="data",
                  ha="left", va="center", color=TEMP_COLOR, fontsize=8.2,
                  annotation_clip=False)

    ax_p = ax_t.twinx()
    style_axes(ax_p, grid=False, right_spine=True)
    ax_p.patch.set_visible(False)
    ax_p.plot(res.z, res.P, color=PRESSURE_COLOR)
    ax_p.set_ylim(float(res.P[-1]) - 0.012, float(res.P[0]) + 0.012)
    ax_p.yaxis.set_major_locator(MultipleLocator(0.05))
    ax_p.yaxis.set_major_formatter(FormatStrFormatter("%.2f"))
    ax_p.set_ylabel("pressure, bar", color=PRESSURE_COLOR)
    ax_p.tick_params(axis="y", labelcolor=PRESSURE_COLOR)
    ax_p.annotate(f"{res.P[-1]:.2f} bar", xy=(float(res.z[-1]), float(res.P[-1])),
                  xytext=(LABEL_X, float(res.P[-1])), textcoords="data",
                  ha="left", va="center", color=PRESSURE_COLOR, fontsize=8.2,
                  annotation_clip=False)

    figure_heading(
        fig,
        "Steam methane reforming \u2014 base case",
        f"CH\u2084 conversion {res.x_ch4:.3f}   \u00b7   H\u2082 yield {res.y_h2:.2f}"
        f"   \u00b7   outlet {res.T[-1]:.0f} K   \u00b7   \u0394p {res.dp_bar:.3f} bar"
        f"   \u00b7   \u03b7 {res.eta_mean:.2f}",
    )
    return fig


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", default="cases/smr_1d.yaml")
    parser.add_argument("--out", default="artifacts")
    args = parser.parse_args()

    case = load_case(args.case)
    t0 = time.perf_counter()
    res = simulate(case)
    elapsed = time.perf_counter() - t0

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    summary = res.summary()
    summary["elapsed_s"] = round(elapsed, 4)
    summary["element_balance"] = {k: f"{v:.2e}" for k, v in res.element_balance.items()}
    summary["x_ch4_equilibrium"] = round(
        equilibrium_conversion(float(res.T[-1]), float(res.P[-1]), case.feed.steam_to_carbon),
        4,
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False))

    (out / f"{case.name}.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    apply()
    fig = draw_profile(res)
    figdir = Path("docs/figures")
    figdir.mkdir(parents=True, exist_ok=True)
    path = figdir / f"{case.name}_profile.png"
    fig.savefig(path, dpi=200)
    plt.close(fig)
    print(f"figure: {path}")
    return 0 if res.success else 1


if __name__ == "__main__":
    raise SystemExit(main())
