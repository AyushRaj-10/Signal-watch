"""
SignalWatch — Chart generation.

Produces visualizations of the risk scoring results:
  1. Bar chart: Top 10 riskiest companies by score
  2. Histogram: Risk score distribution across all companies
"""

import os
from typing import List, Optional

import matplotlib
matplotlib.use("Agg")  # Non-interactive backend for server/CI use
import matplotlib.pyplot as plt
import pandas as pd

from src.utils.config import get_setting, project_root
from src.utils.logger import get_logger

logger = get_logger(__name__)

# Color palette
PRIMARY_COLOR = "#1a73e8"
SECONDARY_COLOR = "#e8710a"
BACKGROUND_COLOR = "#fafafa"
GRID_COLOR = "#e0e0e0"


def generate_all_charts(
    scored_df: pd.DataFrame,
    output_dir: Optional[str] = None,
) -> List[str]:
    """
    Generate all charts from the scored company DataFrame.

    Args:
        scored_df: DataFrame with risk_score and company_name_normalized columns.
        output_dir: Directory to save charts (default: from config).

    Returns:
        List of paths to generated chart files.
    """
    if output_dir is None:
        output_dir = os.path.join(
            project_root(),
            get_setting("outputs", "charts_dir", default="outputs/charts"),
        )
    os.makedirs(output_dir, exist_ok=True)

    paths = []
    paths.append(generate_top_companies_chart(scored_df, output_dir))
    paths.append(generate_score_distribution_chart(scored_df, output_dir))

    logger.info("Generated %d charts in %s", len(paths), output_dir)
    return paths


def generate_top_companies_chart(
    df: pd.DataFrame,
    output_dir: str,
    top_n: int = 10,
) -> str:
    """Generate a horizontal bar chart of the top N riskiest companies."""
    top = df.nlargest(top_n, "risk_score")

    fig, ax = plt.subplots(figsize=(10, 6))
    fig.patch.set_facecolor(BACKGROUND_COLOR)
    ax.set_facecolor(BACKGROUND_COLOR)

    bars = ax.barh(
        range(len(top)),
        top["risk_score"],
        color=PRIMARY_COLOR,
        edgecolor="white",
        linewidth=0.5,
    )

    # Add score labels on bars
    for bar, score in zip(bars, top["risk_score"]):
        ax.text(
            bar.get_width() - 2, bar.get_y() + bar.get_height() / 2,
            f"{score:.1f}",
            ha="right", va="center",
            color="white", fontweight="bold", fontsize=10,
        )

    company_labels = top["company_name_normalized"].tolist()
    ax.set_yticks(range(len(top)))
    ax.set_yticklabels(company_labels, fontsize=10)
    ax.invert_yaxis()

    ax.set_xlabel("Risk Score", fontsize=12, fontweight="bold")
    ax.set_title(
        f"Top {top_n} Highest-Risk Companies",
        fontsize=14, fontweight="bold", pad=15,
    )
    ax.set_xlim(0, 105)
    ax.grid(axis="x", color=GRID_COLOR, linewidth=0.5)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    plt.tight_layout()
    path = os.path.join(output_dir, "top_companies_risk_score.png")
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)

    logger.info("  Chart saved: %s", path)
    return path


def generate_score_distribution_chart(
    df: pd.DataFrame,
    output_dir: str,
) -> str:
    """Generate a histogram of risk score distribution across all companies."""
    fig, ax = plt.subplots(figsize=(10, 6))
    fig.patch.set_facecolor(BACKGROUND_COLOR)
    ax.set_facecolor(BACKGROUND_COLOR)

    n, bins, patches = ax.hist(
        df["risk_score"],
        bins=10,
        range=(0, 100),
        color=PRIMARY_COLOR,
        edgecolor="white",
        linewidth=1,
        alpha=0.85,
    )

    # Add count labels on top of bars
    for count, patch in zip(n, patches):
        if count > 0:
            ax.text(
                patch.get_x() + patch.get_width() / 2,
                patch.get_height() + 0.2,
                str(int(count)),
                ha="center", va="bottom",
                fontsize=10, fontweight="bold", color="#333",
            )

    # Add mean/median lines
    mean_score = df["risk_score"].mean()
    median_score = df["risk_score"].median()

    ax.axvline(mean_score, color=SECONDARY_COLOR, linestyle="--", linewidth=2,
               label=f"Mean: {mean_score:.1f}")
    ax.axvline(median_score, color="#34a853", linestyle="-.", linewidth=2,
               label=f"Median: {median_score:.1f}")

    ax.set_xlabel("Risk Score", fontsize=12, fontweight="bold")
    ax.set_ylabel("Number of Companies", fontsize=12, fontweight="bold")
    ax.set_title(
        "Risk Score Distribution Across Companies",
        fontsize=14, fontweight="bold", pad=15,
    )
    ax.legend(fontsize=10, loc="upper right")
    ax.grid(axis="y", color=GRID_COLOR, linewidth=0.5)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    plt.tight_layout()
    path = os.path.join(output_dir, "risk_score_distribution.png")
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)

    logger.info("  Chart saved: %s", path)
    return path
