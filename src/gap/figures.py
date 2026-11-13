"""Report figures."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

GREY, RED, BLUE = "#c4c4b8", "#e8a8a8", "#2a7ad6"


def waterfall(wf: pd.DataFrame, path: Path) -> None:
    """Figure 2: trade chances left as each cost is added."""
    fig, ax = plt.subplots(figsize=(8, 4))
    labels, start = [], int(wf["chances"].iloc[0])
    ax.bar(0, start, color=GREY)
    ax.text(0, start, f"{start}", ha="center", va="bottom", fontweight="bold")
    labels.append(f"{wf['label'].iloc[0]}\n${wf['profit_usd'].iloc[0]:,.0f}")
    level = start
    for i, row in enumerate(wf.iloc[1:].itertuples(), start=1):
        removed = int(row.removed or 0)
        ax.bar(i, max(removed, start * 0.005), bottom=level - removed, color=RED)
        note = "no change" if removed == 0 else f"−{removed}"
        ax.text(i, level, f"{note}, {row.chances} left", ha="center", va="bottom", fontweight="bold")
        labels.append(f"{row.label}\n${row.profit_usd:,.0f}")
        level -= removed
    last = len(wf)
    ax.bar(last, level, color=GREY)
    ax.text(last, level, f"{level}", ha="center", va="bottom", fontweight="bold")
    labels.append(f"Left after all costs\n${wf['profit_usd'].iloc[-1]:,.0f}")
    ax.set_xticks(range(len(labels)), labels)
    ax.set_yticks([])
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.set_title("Trade chances left as each cost is added", loc="left")
    fig.tight_layout()
    fig.savefig(path, dpi=200)
    plt.close(fig)

