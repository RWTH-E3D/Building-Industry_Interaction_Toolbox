# python
import os
import re
import glob
import logging
from typing import List, Optional

import pandas as pd
import plotly.graph_objects as go

# Import global plot configuration
from src.utils.plotting.plot_config import (
    get_title_config,
    get_output_format
)

__author__ = "Sonja Herzogenrath"
__contact__ = "herzogenrath@e3d.rwth-aachen.de"
__copyright__ = "(c)2024-2025, E3D - RWTH Aachen University"
__version__ = "0.2"
__ai_assistance__ = "Developed with assistance from GitHub Copilot (AI model: Claude Sonnet 4.5) for code refactoring, modularization, documentation, and best practices implementation"


logger = logging.getLogger(__name__)

# --- Hardcoded paths ---
INPUT_DIR = r"/results/single_building_results"
OUT_DIR = r"/results/single_building_results/bar_plots"


def sanitize_filename(name: str) -> str:
    name = name.strip()
    name = re.sub(r"\s+", "_", name)
    name = re.sub(r"[^\w\-.]+", "_", name)
    return name[:200]


def is_percent_column(col: str) -> bool:
    c = str(col)
    return ("[%]" in c) or ("Percentage" in c) or ("change [%]" in c)


def extract_unit(col: str) -> Optional[str]:
    m = re.search(r"\[(.*?)\]", str(col))
    return m.group(1) if m else None


def coerce_numeric(series: pd.Series) -> pd.Series:
    # Direct attempt
    num = pd.to_numeric(series, errors="coerce")
    if num.notna().sum() > 0:
        return num
    # Fallback: extract first number from strings (e.g., "heating: 313052, cooling: 0")
    def _extract_first_number(x):
        if pd.isna(x):
            return None
        m = re.search(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", str(x))
        return float(m.group(0)) if m else None
    return series.apply(_extract_first_number)


def palette() -> List[str]:
    return [
        "gray", "#00a9d2", "#b6ce44", "#f49080", "#af4d98",
        "#d66ba0", "#003554", "#3f6634", "#7a6c5d", "#345511",
    ]


def save_plot(fig: go.Figure, out_path_no_ext: str) -> str:
    """
    Saves a plot as an interactive HTML file.

    Args:
        fig: Plotly Figure object
        out_path_no_ext: Path to output file without file extension

    Returns:
        str: Path to the saved HTML file
    """
    out_path = f"{out_path_no_ext}.html"
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    fig.write_html(out_path, include_plotlyjs="cdn")
    logger.info(f" HTML saved: {out_path}")
    return out_path


def bar_for_column(df: pd.DataFrame, column: str, out_dir: str, base_name: str) -> Optional[str]:
    if "Scenario" not in df.columns:
        return None

    y_vals = coerce_numeric(df[column])
    if y_vals.notna().sum() == 0:
        return None

    # Each bar its own color (cycling through palette)
    pal = palette()
    bar_colors = [pal[i % len(pal)] for i in range(len(y_vals))]

    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=df["Scenario"].astype(str),
            y=y_vals,
            marker_color=bar_colors,
            text=[
                (f"{v:.1f}%" if is_percent_column(column) else f"{v:.0f}")
                if pd.notna(v) else ""
                for v in y_vals
            ],
            textposition="outside",
            cliponaxis=False,
        )
    )

    unit = extract_unit(column)
    y_title = f"{unit}" if unit else ''

    # Title based on global configuration
    title_text = str(column) if get_title_config() else None

    fig.update_layout(
        title=title_text,
        xaxis_title="Scenario",
        yaxis_title=y_title,
        width=1200,
        height=800,
        bargap=0.2,
        bargroupgap=0.1,
        showlegend=False,
        font=dict(family="CMU Serif, Computer Modern, serif", size=26, color="black"),
        margin=dict(t=80, r=40, b=80, l=80),
        uniformtext_minsize=12,
        uniformtext_mode="hide",
    )

    safe_col = sanitize_filename(str(column).split(" [")[0])
    out_path_no_ext = os.path.join(out_dir, f"{base_name}_{safe_col}")
    return save_plot(fig, out_path_no_ext)


def process_file(csv_path: str, out_dir: str, out_fmt: str = "html") -> List[str]:
    """Process a CSV file and create bar charts.

    Note: out_fmt parameter is deprecated - use plot_config.OUTPUT_FORMAT instead.
    """
    os.makedirs(out_dir, exist_ok=True)
    try:
        df = pd.read_csv(csv_path)
    except FileNotFoundError:
        return []
    if df.empty:
        return []

    created: List[str] = []
    base = sanitize_filename(os.path.splitext(os.path.basename(csv_path))[0])

    for col in df.columns:
        if col == "Scenario":
            continue
        out = bar_for_column(df, col, out_dir, base)
        if out:
            created.append(out)
    return created


def find_target_files(input_dir: str) -> List[str]:
    patterns = [
        "*_internal_gains_results.csv",
        "*_internal_gains_results_changes.csv",
        "*_waste_heat_results.csv",
        "*_waste_heat_results_changes.csv",
    ]
    files: List[str] = []
    for pat in patterns:
        files.extend(glob.glob(os.path.join(input_dir, pat)))
    return sorted(set(files))


def main():
    files = find_target_files(INPUT_DIR)
    if not files:
        logger.warning(f" No matching files found in '{INPUT_DIR}'.")
        return

    logger.info(f" Files: {len(files)}")
    total = 0
    for f in files:
        created = process_file(f, OUT_DIR)
        total += len(created)

    logger.info(f" Done. Total created: {total} plots in '{OUT_DIR}'.")


if __name__ == "__main__":
    main()