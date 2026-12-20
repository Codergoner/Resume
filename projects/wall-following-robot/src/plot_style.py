"""Shared Matplotlib styling so every figure in the project looks the same."""

import matplotlib

SURFACE = "#fcfcfb"
TEXT = "#0b0b0b"
TEXT_SECONDARY = "#52514e"
GRID = "#e4e3df"
NEUTRAL = "#8a8983"

# One fixed colour per class, used in every figure (colour follows the class).
CLASS_COLORS = {
    "Move-Forward": "#2a78d6",        # blue
    "Slight-Right-Turn": "#eb6834",   # orange
    "Sharp-Right-Turn": "#1baf7a",    # aqua
    "Slight-Left-Turn": "#eda100",    # yellow
}
SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300"]
SEQUENTIAL = ["#fcfcfb", "#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"]


def apply_style():
    matplotlib.rcParams.update({
        "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
        "font.size": 10, "axes.titlesize": 11, "axes.titleweight": "bold", "axes.titlelocation": "left",
        "axes.labelcolor": TEXT_SECONDARY, "axes.edgecolor": GRID, "axes.linewidth": 0.8,
        "axes.spines.top": False, "axes.spines.right": False,
        "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True,
        "xtick.color": TEXT_SECONDARY, "ytick.color": TEXT_SECONDARY,
        "xtick.major.size": 0, "ytick.major.size": 0,
        "text.color": TEXT, "legend.frameon": False, "lines.linewidth": 2.0,
        "savefig.dpi": 200, "savefig.bbox": "tight",
    })


def sequential_cmap():
    from matplotlib.colors import LinearSegmentedColormap
    return LinearSegmentedColormap.from_list("blue_seq", SEQUENTIAL)
