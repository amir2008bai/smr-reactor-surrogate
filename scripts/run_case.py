"""Run one case, print the KPIs, write JSON and a profile figure."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from smr import load_case, simulate  # noqa: E402
from smr.equilibrium import equilibrium_conversion  # noqa: E402
from smr.kinetics import SPECIES  # noqa: E402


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

    x = res.mole_fractions()
    fig, ax = plt.subplots(1, 2, figsize=(11, 4.2))
    for i, name in enumerate(SPECIES):
        if name == "N2" and x[:, i].max() < 1e-9:
            continue
        ax[0].plot(res.z, 100 * x[:, i], label=name)
    ax[0].set_xlabel("axial position z, m")
    ax[0].set_ylabel("mole fraction, %")
    ax[0].set_title("Composition profile")
    ax[0].legend(ncol=2, fontsize=8)
    ax[0].grid(alpha=0.3)

    ax2 = ax[1]
    ax2.plot(res.z, res.T, color="crimson", label="bed temperature")
    ax2.set_xlabel("axial position z, m")
    ax2.set_ylabel("temperature, K", color="crimson")
    ax2.tick_params(axis="y", labelcolor="crimson")
    ax2.grid(alpha=0.3)
    ax3 = ax2.twinx()
    ax3.plot(res.z, res.P, color="steelblue", label="pressure")
    ax3.set_ylabel("pressure, bar", color="steelblue")
    ax3.tick_params(axis="y", labelcolor="steelblue")
    ax2.set_title(
        f"T(z) and P(z)  |  X_CH4={res.x_ch4:.3f}, Y_H2={res.y_h2:.3f}"
    )
    fig.tight_layout()

    figdir = Path("docs/figures")
    figdir.mkdir(parents=True, exist_ok=True)
    fig.savefig(figdir / f"{case.name}_profile.png", dpi=140)
    print(f"figure: {figdir / (case.name + '_profile.png')}")
    return 0 if res.success else 1


if __name__ == "__main__":
    raise SystemExit(main())
