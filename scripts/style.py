"""Shared matplotlib theme for the report figures.

The palette is the one used by the published web report (docs/index.html):
deep navy surfaces, hairlines in a lighter navy and a five-colour species set.
Keeping both surfaces on the same tokens is what makes the PNGs and the page
read as one product.

Only matplotlib is required.
"""

from __future__ import annotations

import matplotlib as mpl

# Surfaces
BG = "#0b1120"
AXES_BG = "#0e1626"
GRID = "#1b2740"
SPINE = "#24314d"

# Type
TEXT = "#e6edf8"
MUTED = "#7c8db5"

# Data
SPECIES_COLOR = {
    "CH4": "#fb7185",
    "H2O": "#38bdf8",
    "CO": "#a78bfa",
    "CO2": "#fbbf24",
    "H2": "#34d399",
    "N2": "#64748b",
}
TEMP_COLOR = "#fb7185"
PRESSURE_COLOR = "#60a5fa"


def apply() -> None:
    """Install the dark theme globally via rcParams."""
    mpl.rcParams.update(
        {
            "figure.facecolor": BG,
            "figure.edgecolor": BG,
            "savefig.facecolor": BG,
            "savefig.edgecolor": BG,
            "savefig.dpi": 200,
            "savefig.pad_inches": 0.0,
            "figure.dpi": 100,
            "axes.facecolor": AXES_BG,
            "axes.edgecolor": SPINE,
            "axes.linewidth": 0.8,
            "axes.labelcolor": TEXT,
            "axes.labelsize": 9.0,
            "axes.labelpad": 4.0,
            "axes.titlecolor": TEXT,
            "axes.titlesize": 10.0,
            "axes.titleweight": "bold",
            "axes.titlelocation": "left",
            "axes.titlepad": 7.0,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "axes.axisbelow": True,
            "grid.color": GRID,
            "grid.linewidth": 0.55,
            "grid.alpha": 1.0,
            "xtick.color": MUTED,
            "ytick.color": MUTED,
            "xtick.labelcolor": MUTED,
            "ytick.labelcolor": MUTED,
            "xtick.labelsize": 8.0,
            "ytick.labelsize": 8.0,
            "xtick.major.size": 3.0,
            "ytick.major.size": 3.0,
            "xtick.major.width": 0.8,
            "ytick.major.width": 0.8,
            "xtick.minor.visible": False,
            "ytick.minor.visible": False,
            "font.family": "sans-serif",
            "font.sans-serif": ["DejaVu Sans"],
            "font.size": 9.0,
            "text.color": TEXT,
            "legend.frameon": False,
            "legend.fontsize": 8.0,
            "legend.labelcolor": TEXT,
            "legend.handlelength": 1.6,
            "legend.handletextpad": 0.5,
            "legend.labelspacing": 0.35,
            "legend.borderaxespad": 0.2,
            "lines.linewidth": 1.6,
            "lines.solid_capstyle": "round",
        }
    )


def style_axes(ax, *, tick_size: float | None = None, grid: bool = True,
               right_spine: bool = False) -> None:
    """Apply the surface, spines, ticks and grid to one axes."""
    ax.set_facecolor(AXES_BG)
    for name, spine in ax.spines.items():
        spine.set_visible(name in ("left", "bottom") or (right_spine and name == "right"))
        spine.set_color(SPINE)
        spine.set_linewidth(0.8)
    size = mpl.rcParams["axes.labelsize"] - 1.0 if tick_size is None else tick_size
    ax.tick_params(
        axis="both",
        colors=MUTED,
        labelcolor=MUTED,
        labelsize=size,
        length=3.0,
        width=0.8,
        pad=3.0,
    )
    if grid:
        ax.grid(True, color=GRID, linewidth=0.55, alpha=1.0)
    else:
        ax.grid(False)
    ax.set_axisbelow(True)


def figure_heading(fig, title: str, subtitle: str | None = None, *, x: float = 0.055,
                   y: float = 0.945, title_size: float = 13.5,
                   subtitle_size: float = 8.6) -> None:
    """Left-aligned bold title with a thin KPI line underneath."""
    fig.text(x, y, title, color=TEXT, fontsize=title_size, fontweight="bold",
             ha="left", va="top")
    if subtitle:
        dy = title_size * 1.45 / 72.0 / fig.get_figheight()
        fig.text(x, y - dy, subtitle, color=MUTED, fontsize=subtitle_size,
                 ha="left", va="top")


def end_labels(ax, items, x_text: float, *, fontsize: float = 8.0,
               min_gap: float = 9.0, arrow_alpha: float = 0.55) -> None:
    """Label curves at their right-hand end, pushed apart to avoid collisions.

    `items` holds ``(x_end, y_end, label, colour)`` tuples. Labels are placed
    at ``x_text``; when two curves end too close together their labels are
    spread vertically and joined back to the curve with a hairline leader.
    """
    items = list(items)
    if not items:
        return

    fig = ax.figure
    trans = ax.transData
    inv = trans.inverted()
    px_per_pt = fig.dpi / 72.0
    gap = min_gap * px_per_pt

    marks = sorted(
        ((trans.transform((x, y))[1], (x, y, label, color))
         for x, y, label, color in items),
        key=lambda row: row[0],
    )
    ys = [row[0] for row in marks]
    for i in range(1, len(ys)):
        ys[i] = max(ys[i], ys[i - 1] + gap)

    top = trans.transform((0, ax.get_ylim()[1]))[1] - 0.5 * gap
    bottom = trans.transform((0, ax.get_ylim()[0]))[1] + 0.5 * gap
    if ys[-1] > top:
        ys = [y - min(ys[-1] - top, ys[0] - bottom) for y in ys]
    if ys[0] < bottom:
        ys = [y + (bottom - ys[0]) for y in ys]

    for y_px, (_, (x_end, y_end, label, color)) in zip(ys, marks):
        y_text = inv.transform((0, y_px))[1]
        ax.annotate(
            label,
            xy=(x_end, y_end),
            xytext=(x_text, y_text),
            textcoords="data",
            ha="left",
            va="center",
            color=color,
            fontsize=fontsize,
            annotation_clip=False,
            arrowprops=dict(
                arrowstyle="-",
                color=color,
                lw=0.7,
                alpha=arrow_alpha,
                shrinkA=1.0,
                shrinkB=2.0,
            ),
        )
        ax.plot([x_end], [y_end], "o", ms=2.4, color=color, mec="none",
                zorder=5, clip_on=False)
