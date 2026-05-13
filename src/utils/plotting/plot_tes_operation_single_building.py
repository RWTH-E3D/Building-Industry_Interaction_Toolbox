"""
Script to create storage operation plots based on heat dispatch and storage summary CSV files.
Uses Plotly for visualization (similar to plot_analysis_single_building.py).
All labels are in English.
Creates one combined plot per period with two subplots: Energy Flows and Storage State.
"""

import logging

__author__ = "Sonja Herzogenrath"
__contact__ = "herzogenrath@e3d.rwth-aachen.de"
__copyright__ = "(c)2024-2025, E3D - RWTH Aachen University"
__version__ = "0.2"
__ai_assistance__ = "Developed with assistance from GitHub Copilot (AI model: Claude Sonnet 4.5) for code refactoring, modularization, documentation, and best practices implementation"


logger = logging.getLogger(__name__)

from pathlib import Path
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

# Import global plot configuration
from src.utils.plotting.plot_config import (
    get_legend_config,
    get_title_config,
    get_output_format,
    COLORS,
    LINE_WIDTHS,
    LINE_STYLES,
    X_AXIS_LABEL,
    FONT_SIZE_AXIS_TITLE,
    FONT_SIZE_TICK_LABEL
)


# =====================================
# Configuration
# =====================================

# Helper function for saving plots
def save_plot(fig, output_path: Path):
    """
    Saves a plot as an interactive HTML file.

    Args:
        fig: Plotly Figure object
        output_path: Path to output file (extension will be changed to .html)
    """
    output_path = output_path.with_suffix('.html')
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.write_html(str(output_path), include_plotlyjs="cdn")
    logger.info(f" HTML saved: {output_path}")


# Helper function for legend configuration
def apply_legend_config(legend_dict: dict) -> dict:
    """
    Applies the global legend configuration to a legend dictionary.

    Args:
        legend_dict: Dictionary with legend settings

    Returns:
        Dictionary with adjusted settings based on global config
    """
    # Copy the dictionary to avoid modifying the original
    result = legend_dict.copy()

    # Visibility is controlled via showlegend in the layout, not here
    # Therefore, we simply return the unchanged configuration
    return result


def get_showlegend():
    """
    Returns whether legends should be displayed.

    Returns:
        bool: True if legends should be displayed
    """
    return get_legend_config()


# Get absolute paths based on the script location
SCRIPT_DIR = Path(__file__).resolve().parent  # src/utils/plotting
PROJECT_ROOT = SCRIPT_DIR.parent.parent.parent  # Go up three levels: src/utils/plotting -> src/utils -> src -> project root
RESULTS_DIR = PROJECT_ROOT / "results" / "single_building_results"
OUTPUT_DIR = RESULTS_DIR / "tes_plots"



# =====================================
# Helper Functions
# =====================================

def parse_datetime(df: pd.DataFrame) -> pd.DataFrame:
    """Parse the Date/Time column and set as index."""
    if "Date/Time" not in df.columns:
        logger.warning(" No 'Date/Time' column found. Using integer index.")
        return df

    time_col = "Date/Time"

    # Handle 24:00:00 timestamps by replacing them with next day 00:00:00
    def fix_24_hour(time_str):
        """Convert '24:00:00' to next day '00:00:00'"""
        if pd.isna(time_str):
            return time_str

        time_str = str(time_str).strip()

        if ' 24:00:00' in time_str:
            parts = time_str.split(' ')
            if len(parts) == 2:
                date_part, time_part = parts
                month, day = date_part.split('/')
                month = int(month)
                day = int(day)

                days_in_month = {1: 31, 2: 29, 3: 31, 4: 30, 5: 31, 6: 30,
                                 7: 31, 8: 31, 9: 30, 10: 31, 11: 30, 12: 31}

                day += 1
                if day > days_in_month.get(month, 31):
                    day = 1
                    month += 1
                    if month > 12:
                        month = 1

                return f"{month:02d}/{day:02d} 00:00:00"

        return time_str

    df[time_col] = df[time_col].apply(fix_24_hour)

    try:
        # Parse with year 2000 internally but format will not show year
        parsed = pd.to_datetime('2000/' + df[time_col].astype(str),
                               format="%Y/%m/%d %H:%M:%S", errors="coerce")
        df.index = parsed
        df = df.drop(columns=[time_col])
    except Exception as e:
        logger.warning(f" Failed to parse datetime: {e}")

    return df


def select_winter_week(df: pd.DataFrame) -> pd.DataFrame:
    """
    Select winter week using iloc indices.
    Week from February 6 to February 12 (inclusive).
    Rows 864 to 1031 (168 timesteps = 7 days).
    """
    if df.empty:
        return df

    try:
        winter_data = df.iloc[863:935]
        #winter_data = df.iloc[864:1032]

        if not winter_data.empty:
            return winter_data
    except (IndexError, KeyError):
        pass

    return df


def select_summer_week(df: pd.DataFrame) -> pd.DataFrame:
    """
    Select summer week using iloc indices.
    Week from August 7 to August 13 (inclusive).
    Rows 5232 to 5399 (168 timesteps = 7 days).
    """
    if df.empty:
        return df

    try:
        # Select rows 5232 to 5400 (5400 is exclusive, so we get 5232-5399 inclusive)
        #summer_data = df.iloc[5232:5400]
        summer_data = df.iloc[5231:5303]
        if not summer_data.empty:
            return summer_data
    except (IndexError, KeyError):
        pass

    return df


def print_storage_summary(summary_df: pd.DataFrame):
    """Print storage summary information in a formatted way."""
    logger.info("\n" + "="*80)
    logger.info("STORAGE SUMMARY")
    logger.info("="*80)

    for col in summary_df.columns:
        value = summary_df[col].iloc[0]
        logger.info(f"{col:45s}: {value}")

    logger.info("="*80 + "\n")


# =====================================
# Plotting Functions
# =====================================

def create_combined_storage_plot(df: pd.DataFrame, title: str, output_path: Path, is_weekly: bool = False):
    """
    Create single combined plot with secondary y-axis:
    - Left y-axis: Energy Flows (demand, waste heat available, direct use, auxiliary energy, storage flow)
    - Right y-axis: Storage State

    Args:
        df: DataFrame with energy data
        title: Plot title
        output_path: Path to save the HTML file
        is_weekly: If True, adjust x-axis formatting for weekly view
    """
    # Create figure with secondary y-axis
    fig = make_subplots(specs=[[{"secondary_y": True}]])

    x_data = df.index if isinstance(df.index, pd.DatetimeIndex) else range(len(df))

    # Calculate storage flow (positive for charge, negative for discharge)
    storage_flow = df["charge"] - df["discharge"] if "charge" in df.columns and "discharge" in df.columns else None

    # ========== LEFT Y-AXIS: Energy Flows ==========

    # Demand
    if "demand" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df["demand"],
                name="Heating demand in kWh",
                mode="lines",
                line=dict(color=COLORS["demand"], width=LINE_WIDTHS["demand"], dash=LINE_STYLES["demand"])
            ),
            secondary_y=False
        )

    # Waste Heat Available
    if "waste_heat_available" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df["waste_heat_available"],
                name="Waste heat in kWh",
                mode="lines",
                line=dict(color=COLORS["waste_heat"], width=LINE_WIDTHS["waste_heat"], dash=LINE_STYLES["waste_heat"])
            ),
            secondary_y=False
        )

    # Direct Use
    if "use_direct" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df["use_direct"],
                name="Direct use in kWh",
                mode="lines",
                line=dict(color=COLORS["use_direct"], width=LINE_WIDTHS["use_direct"], dash=LINE_STYLES["use_direct"])
            ),
            secondary_y=False
        )

    # Auxiliary Energy
    if "aux" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df["aux"],
                name="Auxiliary energy demand in kWh",
                mode="lines",
                line=dict(color=COLORS["aux"], width=LINE_WIDTHS["aux"], dash=LINE_STYLES["aux"])
            ),
            secondary_y=False
        )

    # Storage Flow (charge - discharge)
    if storage_flow is not None:
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=storage_flow,
                name="Storage flow in kWh",
                mode="lines",
                line=dict(color=COLORS["storage_flow"], width=LINE_WIDTHS["storage_flow"], dash=LINE_STYLES["storage_flow"])
            ),
            secondary_y=False
        )

    # ========== RIGHT Y-AXIS: Storage State ==========

    if "storage_state" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df["storage_state"],
                name="Storage state in kWh",
                mode="lines",
                line=dict(color=COLORS["storage_state"], width=LINE_WIDTHS["storage_state"], dash=LINE_STYLES["storage_state"]),
                fill='tozeroy',
                fillcolor='rgba(255, 127, 14, 0.3)'
            ),
            secondary_y=True
        )

    # Configure x-axis based on time period
    if is_weekly:
        xaxis_config = dict(
            tickformat="%d.%m %H:%M",
            dtick=4*3600000,  # 1 hour in milliseconds
            tickangle=-45,
            showticklabels=True,
            tickfont=dict(size=FONT_SIZE_TICK_LABEL),
            showgrid=True,
            gridcolor="#BEBEBE",
            gridwidth=1.5,
            title=X_AXIS_LABEL,
            title_font=dict(size=FONT_SIZE_AXIS_TITLE)
        )
    else:
        xaxis_config = dict(
            tickformat="%d.%m",
            tickfont=dict(size=FONT_SIZE_TICK_LABEL),
            showgrid=True,
            gridcolor="#BEBEBE",
            gridwidth=1.5,
            title=X_AXIS_LABEL,
            title_font=dict(size=FONT_SIZE_AXIS_TITLE)
        )

    # Update layout
    fig.update_layout(
        # title=title,
        template="plotly_white",
        hovermode="x unified",
        legend=apply_legend_config(dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="left",
            x=0.0
        )),
        margin=dict(l=60, r=60, t=180, b=60),
        width=1600,
        height=600,
        font=dict(family="CMU Serif, Computer Modern, serif", size=24, color="black"),
        xaxis=xaxis_config
    )

    # Calculate y-axis range for primary axis to ensure proper tick coverage
    if "demand" in df.columns or "aux" in df.columns:
        # Get max value from all energy flow columns
        max_vals = []
        for col in ["demand", "waste_heat_available", "use_direct", "aux"]:
            if col in df.columns:
                max_vals.append(df[col].max())
        if storage_flow is not None:
            max_vals.append(storage_flow.max())

        if max_vals:
            y_max = max(max_vals)
            # Round up to next 10 to ensure clean tick spacing
            y_max_rounded = ((int(y_max) // 10) + 1) * 10
        else:
            y_max_rounded = None
    else:
        y_max_rounded = None

    # Update y-axes
    fig.update_yaxes(
        title_text="Energy flows in kWh",
        secondary_y=False,
        showgrid=True,
        gridcolor="#BEBEBE",
        gridwidth=1.5,
        zeroline=True,
        zerolinewidth=1,
        zerolinecolor='gray',
        title_font=dict(size=FONT_SIZE_AXIS_TITLE),
        dtick=10,  # Feste Tick-Schritte von 10 kWh
        range=[None, y_max_rounded] if y_max_rounded else None  # Explizite Range bis aufgerundet
    )
    fig.update_yaxes(
        title_text="Storage state in kWh",
        secondary_y=True,
        showgrid=False,
        zeroline=False,
        title_font=dict(size=FONT_SIZE_AXIS_TITLE)
    )

    # Save plot (HTML or PDF based on config)
    save_plot(fig, output_path)
    logger.info(f" Combined storage plot saved to {output_path}")


# =====================================
# Main Function
# =====================================

def create_plots_for_period(df: pd.DataFrame, period_name: str, is_weekly: bool = False):
    """
    Create combined plot for a specific time period.

    Args:
        df: DataFrame with energy data for the period
        period_name: Name of the period (e.g., "yearly", "winter_week", "summer_week")
        is_weekly: If True, adjust formatting for weekly view
    """
    logger.info(f"\n Creating combined plot for {period_name}...")

    # Create subdirectory for this period
    period_dir = OUTPUT_DIR / period_name
    period_dir.mkdir(parents=True, exist_ok=True)

    # Create single combined plot
    create_combined_storage_plot(
        df,
        f"TES Operation: {period_name.replace('_', ' ').title()}",
        period_dir / "tes_operation.html",
        is_weekly=is_weekly
    )

    logger.info(f"[SUCCESS] Plot for {period_name} saved to {period_dir}")


def main():
    """
    Main function to create all storage operation plots.
    Reads WH3_heat_dispatch.csv and _WH3_heat_storage_summary.csv.
    Creates combined plots for three time periods: yearly, winter week, and summer week.
    """

    dispatch_csv = next(RESULTS_DIR.glob("*_WH3_heat_dispatch.csv"), None)
    storage_summary_csv = next(RESULTS_DIR.glob("*_WH3_heat_storage_summary.csv"), None)

    if dispatch_csv is None:
        logger.error(f" Dispatch CSV not found in `RESULTS_DIR`")
    else:
        df_original = pd.read_csv(dispatch_csv)

    # Check if files exist
    if not dispatch_csv.exists():
        logger.error(f" Dispatch CSV not found: {dispatch_csv}")
        logger.info(f" Please run the optimization first to generate the CSV files.")
        return

    if not storage_summary_csv.exists():
        logger.warning(f" Storage summary CSV not found: {storage_summary_csv}")
    else:
        # Read and print storage summary
        summary_df = pd.read_csv(storage_summary_csv)
        print_storage_summary(summary_df)

    # Read dispatch data
    logger.info(f" Reading dispatch data from {dispatch_csv}")
    df_original = pd.read_csv(dispatch_csv)
    logger.info(f" Loaded {len(df_original)} timesteps")
    logger.info(f" Columns: {list(df_original.columns)}")

    # Parse datetime if available
    df = parse_datetime(df_original.copy())

    # Create output directory
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    logger.info("\n" + "="*80)
    logger.info("CREATING COMBINED PLOTS FOR THREE TIME PERIODS")
    logger.info("="*80)

    # ===== 1. YEARLY PLOT =====
    create_plots_for_period(df, "yearly", is_weekly=False)

    # ===== 2. WINTER WEEK PLOT =====
    df_winter = select_winter_week(df)
    if len(df_winter) > 0:
        create_plots_for_period(df_winter, "winter_week", is_weekly=True)
    else:
        logger.warning(" Could not extract winter week data")

    # ===== 3. SUMMER WEEK PLOT =====
    df_summer = select_summer_week(df)
    if len(df_summer) > 0:
        create_plots_for_period(df_summer, "summer_week", is_weekly=True)
    else:
        logger.warning(" Could not extract summer week data")

    logger.info("\n" + "="*80)
    logger.info(f"ALL PLOTS COMPLETED - Saved to {OUTPUT_DIR}")
    logger.info("="*80)

    # Calculate and print statistics for the full year
    logger.info("\n" + "="*80)
    logger.info("ENERGY STATISTICS (YEARLY)")
    logger.info("="*80)

    total_demand = df["demand"].sum() if "demand" in df.columns else 0
    total_waste_heat = df["waste_heat_available"].sum() if "waste_heat_available" in df.columns else 0
    total_direct_use = df["use_direct"].sum() if "use_direct" in df.columns else 0
    total_charge = df["charge"].sum() if "charge" in df.columns else 0
    total_discharge = df["discharge"].sum() if "discharge" in df.columns else 0
    total_aux = df["aux"].sum() if "aux" in df.columns else 0
    max_storage = df["storage_state"].max() if "storage_state" in df.columns else 0

    logger.info(f"Total Heating Demand:           {total_demand:>12.2f} kWh")
    logger.info(f"Total Waste Heat Available:     {total_waste_heat:>12.2f} kWh")
    logger.info(f"Total Direct Waste Heat Use:    {total_direct_use:>12.2f} kWh")
    logger.info(f"Total Storage Charge:           {total_charge:>12.2f} kWh")
    logger.info(f"Total Storage Discharge:        {total_discharge:>12.2f} kWh")
    logger.info(f"Total Auxiliary Energy:         {total_aux:>12.2f} kWh")
    logger.info(f"Maximum Storage State:          {max_storage:>12.2f} kWh")

    if total_demand > 0:
        waste_heat_coverage = (total_direct_use + total_discharge) / total_demand * 100
        aux_fraction = total_aux / total_demand * 100
        logger.info(f"\nWaste Heat Coverage:            {waste_heat_coverage:>12.2f} %")
        logger.info(f"Auxiliary Energy Fraction:      {aux_fraction:>12.2f} %")

    if total_waste_heat > 0:
        utilization_rate = (total_direct_use + total_charge) / total_waste_heat * 100
        logger.info(f"Waste Heat Utilization Rate:    {utilization_rate:>12.2f} %")

    logger.info("="*80 + "\n")


if __name__ == "__main__":
    main()

