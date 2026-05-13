"""
Script to create timeseries plots for building analysis data.
Generates plots for waste heat (wh) and internal gains (ig) scenarios.
"""

import logging

__author__ = "Sonja Herzogenrath"
__contact__ = "herzogenrath@e3d.rwth-aachen.de"
__copyright__ = "(c)2024-2025, E3D - RWTH Aachen University"
__version__ = "0.2"
__ai_assistance__ = "Developed with assistance from GitHub Copilot (AI model: Claude Sonnet 4.5) for code refactoring, modularization, documentation, and best practices implementation"


logger = logging.getLogger(__name__)

import sys
import glob
from pathlib import Path
from typing import Optional, Tuple, List
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import re

# Import centralized legend function
from src.utils.plotting.create_comprehensive_legend import create_comprehensive_legend_ig

# Import global plot configuration
from src.utils.plotting.plot_config import (
    get_legend_config,
    get_title_config,
    get_output_format,
    COLORS,
    LINE_WIDTHS,
    LINE_STYLES,
    SCENARIO_COLORS,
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
    logger.info(f"  Saved HTML: {output_path.name}")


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



# =====================================
# Path Configuration
# =====================================

RESULTS_DIR = "results/single_building_results"
TIMESERIES_PLOTS_DIR = "results/single_building_results/timeseries_plots"
SURFACE_HEAT_STORAGE_PLOTS_DIR = "results/single_building_results/surface_heat_storage_plots"

# =====================================
# Helper Functions
# =====================================

def find_zone_column(df: pd.DataFrame, pattern: str) -> Optional[str]:
    """
    Find the first column matching the pattern for zone data.
    Pattern should be the suffix after the zone name, e.g. ':Zone Air Temperature [C](Hourly)'

    Args:
        df: DataFrame to search in
        pattern: Pattern to match (e.g., ':Zone Air Temperature [C](Hourly)')

    Returns:
        Column name if found, None otherwise
    """
    for col in df.columns:
        if pattern in col:
            return col
    return None


def load_base_case_data(scenario_path: Path) -> Optional[pd.DataFrame]:
    """
    Load base case analysis data for a given scenario.

    Args:
        scenario_path: Path to the scenario analysis file (e.g., *_wh_analysis_data.csv or *_ig_analysis_data.csv)

    Returns:
        DataFrame with base case data or None if not found
    """
    # Determine the base case filename based on scenario type
    stem = scenario_path.stem
    parent_dir = scenario_path.parent
    base_path = None

    if "_wh_analysis" in stem.lower():
        # For WH scenarios: extract idf_name and look for {idf_name}_wh_analysis_data.csv
        # The base case should be in the same directory without scenario suffix
        # Extract base name up to the first "_wh"
        base_name = stem.split("_")[0]


        # Try to find the base case file
        potential_base = parent_dir / f"{base_name}_wh_analysis_data.csv"
        if potential_base.exists() and not potential_base.samefile(scenario_path):
            base_path = potential_base

    elif "_ig_analysis" in stem.lower():
        # For IG scenarios: extract id_name and look for {id_name}_ig_analysis_data.csv
        base_name = stem.split("_")[0]

        # Try to find the base case file
        potential_base = parent_dir / f"{base_name}_ig_analysis_data.csv"
        if potential_base.exists() and not potential_base.samefile(scenario_path):
            base_path = potential_base
    else:
        return None

    # Load and parse base case data
    if base_path is None:
        logger.info(f"  Warning: No base case data found for {scenario_path.name}")
        return None

    try:
        base_df = pd.read_csv(base_path)
        base_df = parse_datetime(base_df)
        logger.info(f"  Loaded base case data from: {base_path.name}")
        return base_df
    except Exception as e:
        logger.info(f"  Warning: Could not load base case data: {e}")
        return None


def find_csvs(root: Path) -> Tuple[List[Path], List[Path]]:
    """Find CSVs for waste-heat and internal-gains analysis."""
    wh_paths = [Path(p) for p in glob.glob(str(root / "**" / "*wh_analysis*.csv"), recursive=True)]
    ig_paths = [Path(p) for p in glob.glob(str(root / "**" / "*ig_analysis*.csv"), recursive=True)]
    return wh_paths, ig_paths


def parse_datetime(df: pd.DataFrame) -> pd.DataFrame:
    """Parse the Date/Time column and set as index. Keep all rows.

    Handles special case: 24:00:00 is converted to 00:00:00 of the next day.
    """
    time_col = df.columns[0]  # First column is always Date/Time

    # Handle 24:00:00 timestamps by replacing them with next day 00:00:00
    def fix_24_hour(time_str):
        """Convert '24:00:00' to next day '00:00:00'"""
        if pd.isna(time_str):
            return time_str

        time_str = str(time_str).strip()

        # Check if time ends with 24:00:00
        if ' 24:00:00' in time_str:
            # Split date and time
            parts = time_str.split(' ')
            if len(parts) == 2:
                date_part, time_part = parts
                # Parse the date to increment it
                month, day = date_part.split('/')
                month = int(month)
                day = int(day)

                # Increment day (simple logic for days in month)
                days_in_month = {1: 31, 2: 29, 3: 31, 4: 30, 5: 31, 6: 30,
                                 7: 31, 8: 31, 9: 30, 10: 31, 11: 30, 12: 31}

                day += 1
                if day > days_in_month.get(month, 31):
                    day = 1
                    month += 1
                    if month > 12:
                        month = 1

                # Return with 00:00:00
                return f"{month:02d}/{day:02d} 00:00:00"

        return time_str

    # Apply the fix to all time strings
    df[time_col] = df[time_col].apply(fix_24_hour)

    # Now parse with standard format: MM/DD HH:MM:SS
    # Use year 2000 (a leap year) to handle 02/29 correctly
    parsed = pd.to_datetime('2000/' + df[time_col].astype(str), format="%Y/%m/%d %H:%M:%S", errors="coerce")

    # Report rows that couldn't be parsed (exclude explicit empty/NA strings)
    bad_mask = parsed.isna() & df[time_col].notna()
    if bad_mask.any():
        bad_count = int(bad_mask.sum())
        logger.info(f"Warning: {bad_count} rows in column {time_col} could not be parsed with format %m/%d %H:%M:%S")
        # show up to 20 examples (index and original value)
        for idx, val in df.loc[bad_mask, time_col].head(20).items():
            logger.info(f" - row {idx}: {val}")

    # Replace column with parsed datetimes (NaT kept for invalid rows)
    df[time_col] = parsed

    # Set as index and sort - keep all rows, including those with NaT
    df = df.set_index(time_col)
    df = df.sort_index()

    return df


def get_scenario_name(path: Path, include_type: bool = True) -> str:
    """Extract scenario name from file path.

    Args:
        path: Path to the CSV file
        include_type: If True, include '_wh' or '_ig' suffix to distinguish scenario types
    """
    stem = path.stem

    # Determine scenario type
    is_wh = "_wh_analysis" in stem.lower()
    is_ig = "_ig_analysis" in stem.lower()

    # Remove the suffix patterns to get base name
    base_name = stem
    for suffix in ["_wh_analysis_data", "_ig_analysis_data", "_wh_analysis", "_ig_analysis"]:
        if suffix in stem.lower():
            base_name = stem[:stem.lower().find(suffix)]
            break

    # Add type suffix if requested
    if include_type:
        if is_wh:
            return f"{base_name}_wh"
        elif is_ig:
            return f"{base_name}_ig"

    return base_name


def select_winter_week(df: pd.DataFrame, demand_col: str) -> Optional[pd.DataFrame]:
    """
    Select winter week using iloc indices.
    Week from February 6 to February 12 (inclusive).
    Rows 864 to 1031 (167 timesteps = 7 days).
    """
    if df.empty:
        return None

    try:
        # Select rows 864 to 1032 (1032 is exclusive, so we get 864-1031 inclusive)
        #winter_data = df.iloc[864:1032]
        winter_data = df.iloc[864:936]
        if not winter_data.empty:
            return winter_data
    except (IndexError, KeyError):
        pass

    return None


def select_summer_week(df: pd.DataFrame, demand_col: str) -> Optional[pd.DataFrame]:
    """
    Select summer week using iloc indices.
    Week from August 7 to August 13 (inclusive).
    Rows 5232 to 5399 (168 timesteps = 7 days).
    """
    if df.empty:
        return None

    try:
        # Select rows 5232 to 5400 (5400 is exclusive, so we get 5232-5399 inclusive)
        #summer_data = df.iloc[5232:5400]
        summer_data = df.iloc[5232:5304]
        if not summer_data.empty:
            return summer_data
    except (IndexError, KeyError):
        pass

    return None



# =====================================
# Plotting Functions
# =====================================

def create_wh_plot(df: pd.DataFrame, title: str, output_path: Path, is_weekly: bool = False, base_df: Optional[pd.DataFrame] = None):
    """
    Create plot for waste heat analysis.
    Left y-axis: DistrictHeatingWater, Waste Heat Heating
    Right y-axis: Outdoor Temperature, Zone Temperature, Heating Setpoint

    Args:
        df: DataFrame with datetime index
        title: Plot title
        output_path: Path to save the plot
        is_weekly: If True, format x-axis for weekly view (%m/%d), else for yearly view (month only)
        base_df: Optional DataFrame with base case data for comparison
    """
    fig = make_subplots(specs=[[{"secondary_y": True}]])

    # Use datetime index directly
    x_data = df.index

    # Left y-axis: Energy [kWh]
    if "DistrictHeatingWater:Facility [kWh](Hourly)" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df["DistrictHeatingWater:Facility [kWh](Hourly)"],
                name="Heating demand in kWh",
                mode="lines",
                line=dict(color=COLORS["district_heating"], width=LINE_WIDTHS["district_heating"], dash=LINE_STYLES["district_heating"])
            ),
            secondary_y=False
        )

    if "Waste Heat Heating [kWh]" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df["Waste Heat Heating [kWh]"],
                name="Waste heat in kWh",
                mode="lines",
                line=dict(color=COLORS["waste_heat"], width=LINE_WIDTHS["waste_heat"], dash=LINE_STYLES["waste_heat"])
            ),
            secondary_y=False
        )

    # Add base case heating demand if available
    if base_df is not None and "DistrictHeatingWater:Facility [kWh](Hourly)" in base_df.columns:
        # Align base case data with scenario data index
        base_demand = base_df["DistrictHeatingWater:Facility [kWh](Hourly)"].reindex(x_data)
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=base_demand,
                name="Base case heating demand in kWh",
                mode="lines",
                line=dict(color=COLORS["base_demand"], width=LINE_WIDTHS["base_demand"], dash=LINE_STYLES["base_demand"])
            ),
            secondary_y=False
        )

    # Right y-axis: Temperature [°C]
    if "Environment:Site Outdoor Air Drybulb Temperature [C](Hourly)" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df["Environment:Site Outdoor Air Drybulb Temperature [C](Hourly)"],
                name="Outdoor temperature in °C",
                mode="lines",
                line=dict(color=COLORS["outdoor_temp"], width=LINE_WIDTHS["outdoor_temp"], dash=LINE_STYLES["outdoor_temp"])
            ),
            secondary_y=True
        )

    # Find zone air temperature column dynamically
    zone_temp_col = find_zone_column(df, ":Zone Air Temperature [C](Hourly)")
    if zone_temp_col:
        # Extract zone name from column name for display
        zone_name = zone_temp_col.split(":")[0]
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df[zone_temp_col],
                name=f"Zone air temperature (TZ Production) in °C",
                mode="lines",
                line=dict(color=COLORS["zone_temp"], width=LINE_WIDTHS["zone_temp"], dash=LINE_STYLES["zone_temp"])
            ),
            secondary_y=True
        )

    # Find heating setpoint column dynamically
    setpoint_col = find_zone_column(df, ":Zone Thermostat Heating Setpoint Temperature [C](Hourly)")
    if setpoint_col:
        # Extract zone name from column name for display
        zone_name = setpoint_col.split(":")[0]
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df[setpoint_col],
                name=f"Heating setpoint (TZ Production) in °C",
                mode="lines",
                line=dict(color=COLORS["heating_setpoint"], width=LINE_WIDTHS["heating_setpoint"], dash=LINE_STYLES["heating_setpoint"])
            ),
            secondary_y=True
        )

    # Add base case heating setpoint if available
    if base_df is not None:
        base_setpoint_col = find_zone_column(base_df, ":Zone Thermostat Heating Setpoint Temperature [C](Hourly)")
        if base_setpoint_col:
            # Extract zone name from column name for display
            zone_name = base_setpoint_col.split(":")[0]
            base_setpoint = base_df[base_setpoint_col].reindex(x_data)
            fig.add_trace(
                go.Scatter(
                    x=x_data,
                    y=base_setpoint,
                    name=f"Base case heating setpoint (TZ Production) in °C",
                    mode="lines",
                    line=dict(color=COLORS["base_heating_setpoint"], width=LINE_WIDTHS["base_heating_setpoint"], dash=LINE_STYLES["base_heating_setpoint"])
                ),
                secondary_y=True
            )

    # Configure x-axis based on plot type
    # Configure x-axis based on time period
    if is_weekly:
        xaxis_config = dict(
            tickformat="%d.%m %H:%M",
            dtick=4*3600000,
            tickangle=-45,
            showticklabels=True,
            tickfont=dict(size=FONT_SIZE_TICK_LABEL),
            showgrid=True,
            gridcolor="#BEBEBE",
            gridwidth=1.5,
            title=X_AXIS_LABEL,
            title_font=dict(size=FONT_SIZE_AXIS_TITLE),
            ticklabeloverflow='allow'  # Show all ticks even if they overlap
        )
    else:
        xaxis_config = dict(
            tickformat="%d.%m",
            tickfont=dict(size=FONT_SIZE_TICK_LABEL),
            showgrid=True,
            gridcolor="#BEBEBE",
            gridwidth=1.5,
            title=X_AXIS_LABEL,
            title_font=dict(size=FONT_SIZE_AXIS_TITLE),
            ticklabeloverflow='allow'  # Show all ticks even if they overlap
        )

    # Update layout
    fig.update_layout(
        # title=dict(text=title, y=0.5, xanchor='center', yanchor='top'),
        template="plotly_white",
        hovermode="x unified",
        showlegend=get_showlegend(),  # Global legend visibility control
        legend=apply_legend_config(dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0.0)),
        margin=dict(l=60, r=60, t=180, b=60),
        width=1600,
        height=700,
        font=dict(family="CMU Serif, Computer Modern, serif", size=20, color="black"),
        xaxis=xaxis_config
    )

    fig.update_yaxes(title_text="Energy in kWh", secondary_y=False, showgrid=True, gridcolor="#BEBEBE", gridwidth=1.5, zeroline=False, title_font=dict(size=FONT_SIZE_AXIS_TITLE))
    fig.update_yaxes(title_text="Temperature in °C", secondary_y=True, showgrid=False, zeroline=False, title_font=dict(size=FONT_SIZE_AXIS_TITLE))

    # Save plot (HTML or PDF based on config)
    save_plot(fig, output_path)



def create_ig_plot(df: pd.DataFrame, title: str, output_path: Path, is_weekly: bool = False, base_df: Optional[pd.DataFrame] = None):
    """
    Create plot for internal gains analysis.
    Left y-axis: DistrictHeatingWater, Total Production Internal Gains
    Right y-axis: Outdoor Temperature, Zone Temperature, Heating Setpoint

    Args:
        df: DataFrame with datetime index
        title: Plot title
        output_path: Path to save the plot
        is_weekly: If True, format x-axis for weekly view (%m/%d), else for yearly view (month only)
        base_df: Optional DataFrame with base case data for comparison
    """
    fig = make_subplots(specs=[[{"secondary_y": True}]])

    # Use datetime index directly
    x_data = df.index

    # Left y-axis: Energy [kWh]
    # Try both column name variants for DistrictHeating
    dh_col = None
    if "DistrictHeatingWater:Facility [kWh](Hourly)" in df.columns:
        dh_col = "DistrictHeatingWater:Facility [kWh](Hourly)"
    elif "DistrictHeatingWater:Facility [kWh]" in df.columns:
        dh_col = "DistrictHeatingWater:Facility [kWh]"

    if dh_col:
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df[dh_col],
                name="Heating demand in kWh",
                mode="lines",
                line=dict(color=COLORS["district_heating"], width=LINE_WIDTHS["district_heating"], dash=LINE_STYLES["district_heating"])
            ),
            secondary_y=False
        )

    if "Total_Production_Internal_Gains [kWh]" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df["Total_Production_Internal_Gains [kWh]"],
                name="Total production internal gains in kWh",
                mode="lines",
                line=dict(color=COLORS["internal_gains"], width=LINE_WIDTHS["internal_gains"], dash=LINE_STYLES["internal_gains"])
            ),
            secondary_y=False
        )

    # Add base case heating demand if available
    if base_df is not None:
        base_dh_col = None
        if "DistrictHeatingWater:Facility [kWh](Hourly)" in base_df.columns:
            base_dh_col = "DistrictHeatingWater:Facility [kWh](Hourly)"
        elif "DistrictHeatingWater:Facility [kWh]" in base_df.columns:
            base_dh_col = "DistrictHeatingWater:Facility [kWh]"

        if base_dh_col:
            base_demand = base_df[base_dh_col].reindex(x_data)
            fig.add_trace(
                go.Scatter(
                    x=x_data,
                    y=base_demand,
                    name="Base case heating demand in kWh",
                    mode="lines",
                    line=dict(color=COLORS["base_demand"], width=LINE_WIDTHS["base_demand"], dash=LINE_STYLES["base_demand"])
                ),
                secondary_y=False
            )

    # Right y-axis: Temperature [°C]
    if "Environment:Site Outdoor Air Drybulb Temperature [C](Hourly)" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df["Environment:Site Outdoor Air Drybulb Temperature [C](Hourly)"],
                name="Outdoor temperature in °C",
                mode="lines",
                line=dict(color=COLORS["outdoor_temp"], width=LINE_WIDTHS["outdoor_temp"], dash=LINE_STYLES["outdoor_temp"])
            ),
            secondary_y=True
        )

    # Find zone air temperature column dynamically
    zone_temp_col = find_zone_column(df, ":Zone Air Temperature [C](Hourly)")
    if zone_temp_col:
        # Extract zone name from column name for display
        zone_name = zone_temp_col.split(":")[0]
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df[zone_temp_col],
                name=f"Zone air temperature (TZ Production) in °C",
                mode="lines",
                line=dict(color=COLORS["zone_temp"], width=LINE_WIDTHS["zone_temp"], dash=LINE_STYLES["zone_temp"])
            ),
            secondary_y=True
        )

    # Find heating setpoint column dynamically
    setpoint_col = find_zone_column(df, ":Zone Thermostat Heating Setpoint Temperature [C](Hourly)")
    if setpoint_col:
        # Extract zone name from column name for display
        zone_name = setpoint_col.split(":")[0]
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df[setpoint_col],
                name=f"Heating setpoint (TZ Production) in °C",
                mode="lines",
                line=dict(color=COLORS["heating_setpoint"], width=LINE_WIDTHS["heating_setpoint"], dash=LINE_STYLES["heating_setpoint"])
            ),
            secondary_y=True
        )

    # Add base case heating setpoint if available
    if base_df is not None:
        base_setpoint_col = find_zone_column(base_df, ":Zone Thermostat Heating Setpoint Temperature [C](Hourly)")
        if base_setpoint_col:
            # Extract zone name from column name for display
            zone_name = base_setpoint_col.split(":")[0]
            base_setpoint = base_df[base_setpoint_col].reindex(x_data)
            fig.add_trace(
                go.Scatter(
                    x=x_data,
                    y=base_setpoint,
                    name=f"Base case heating setpoint (TZ Production) in °C",
                    mode="lines",
                    line=dict(color=COLORS["base_heating_setpoint"], width=LINE_WIDTHS["base_heating_setpoint"], dash=LINE_STYLES["base_heating_setpoint"])
                ),
                secondary_y=True
            )

    # Configure x-axis based on plot type
    # Configure x-axis based on time period
    if is_weekly:
        xaxis_config = dict(
            tickformat="%d.%m %H:%M",
            dtick=4*3600000,
            tickangle=-45,
            showticklabels=True,
            showgrid=True,
            gridcolor="#BEBEBE",
            gridwidth=1.5,
            title=X_AXIS_LABEL,
            title_font=dict(size=FONT_SIZE_AXIS_TITLE),
            ticklabeloverflow='allow'  # Show all ticks even if they overlap
        )
    else:
        xaxis_config = dict(
            tickformat="%d.%m",
            tickfont=dict(size=FONT_SIZE_TICK_LABEL),
            showgrid=True,
            gridcolor="#BEBEBE",
            gridwidth=1.5,
            title=X_AXIS_LABEL,
            title_font=dict(size=FONT_SIZE_AXIS_TITLE),
            ticklabeloverflow='allow'  # Show all ticks even if they overlap
        )

    # Update layout
    fig.update_layout(
        # title=dict(text=title, y=0.5, xanchor='center', yanchor='top'),
        template="plotly_white",
        hovermode="x unified",
        showlegend=get_showlegend(),  # Global legend visibility control
        legend=apply_legend_config(dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0.0)),
        margin=dict(l=60, r=60, t=180, b=60),
        width=1600,
        height=700,
        font=dict(family="CMU Serif, Computer Modern, serif", size=20, color="black"),
        xaxis=xaxis_config
    )

    fig.update_yaxes(title_text="Energy in kWh", secondary_y=False, showgrid=True, gridcolor="#BEBEBE", gridwidth=1.5, zeroline=False, title_font=dict(size=FONT_SIZE_AXIS_TITLE), tickfont=dict(size=FONT_SIZE_TICK_LABEL))
    fig.update_yaxes(title_text="Temperature in °C", secondary_y=True, showgrid=False, zeroline=False, title_font=dict(size=FONT_SIZE_AXIS_TITLE), tickfont=dict(size=FONT_SIZE_TICK_LABEL))

    # Save plot (HTML or PDF based on config)
    save_plot(fig, output_path)


def create_wh_storage_plot(df: pd.DataFrame, title: str, output_path: Path, base_df: Optional[pd.DataFrame] = None):
    """
    Create Surface Heat Storage plot for waste heat scenarios.
    Left y-axis: DistrictHeatingWater, Total_Surface_Heat_Storage_Energy, Waste Heat Heating
    Right y-axis: Zone Temperature, Heating Setpoint
    """

    fig = make_subplots(specs=[[{"secondary_y": True}]])

    # Use datetime index directly
    x_data = df.index

    # Left y-axis: Energy [kWh]
    if "DistrictHeatingWater:Facility [kWh](Hourly)" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df["DistrictHeatingWater:Facility [kWh](Hourly)"],
                name="Heating demand in kWh",
                mode="lines",
                line=dict(color=COLORS["district_heating"], width=LINE_WIDTHS["district_heating"], dash=LINE_STYLES["district_heating"])
            ),
            secondary_y=False
        )

    # Add base case heating demand if available
    if base_df is not None and "DistrictHeatingWater:Facility [kWh](Hourly)" in base_df.columns:
        # Align base case data with scenario data index
        base_demand = base_df["DistrictHeatingWater:Facility [kWh](Hourly)"].reindex(x_data)
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=base_demand,
                name="Base case heating demand in kWh",
                mode="lines",
                line=dict(color=COLORS["base_demand"], width=LINE_WIDTHS["base_demand"], dash=LINE_STYLES["base_demand"])
            ),
            secondary_y=False
        )

    if "Total_Surface_Heat_Storage_Energy [kWh]" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df["Total_Surface_Heat_Storage_Energy [kWh]"],
                name="Total surface heat storage energy in kWh",
                mode="lines",
                line=dict(color=COLORS["surface_heat_storage"], width=LINE_WIDTHS["surface_heat_storage"], dash=LINE_STYLES["surface_heat_storage"])
            ),
            secondary_y=False
        )

        # Add base case heating setpoint from analysis_data if available
    if base_df is not None:
        base_setpoint_col = find_zone_column(base_df, "Zone Thermostat Heating Setpoint Temperature [C](Hourly)")
        if base_setpoint_col:
            base_setpoint = base_df[base_setpoint_col].reindex(x_data)
            fig.add_trace(
                go.Scatter(
                    x=x_data,
                    y=base_setpoint,
                    name=f"Base case heating setpoint (TZ Production) in °C",
                    mode="lines",
                    line=dict(color=COLORS["base_heating_setpoint"], width=LINE_WIDTHS["base_heating_setpoint"],
                              dash=LINE_STYLES["base_heating_setpoint"])
                ),
                secondary_y=True
            )

    # Add base case surface heat storage if available
    if base_df is not None:
        base_surf_stor_col = None
        if "Total_Surface_Heat_Storage_Energy [kWh]" in base_df.columns:
            base_surf_stor_col = "Total_Surface_Heat_Storage_Energy [kWh]"

        if base_surf_stor_col:
            base_surf_stor = base_df[base_surf_stor_col].reindex(x_data)
            fig.add_trace(
                go.Scatter(
                    x=x_data,
                    y=base_surf_stor,
                    name="Base case total surface heat storage energy in kWh",
                    mode="lines",
                    line=dict(color=COLORS["base_surface_heat_storage"], width=LINE_WIDTHS["base_surface_heat_storage"], dash=LINE_STYLES["base_surface_heat_storage"])
                ),
                secondary_y=False
            )

    # Add Outdoor Temperature on secondary axis
    if "Environment:Site Outdoor Air Drybulb Temperature [C](Hourly)" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df["Environment:Site Outdoor Air Drybulb Temperature [C](Hourly)"],
                name="Outdoor temperature in °C",
                mode="lines",
                line=dict(color=COLORS["outdoor_temp"], width=LINE_WIDTHS["outdoor_temp"], dash=LINE_STYLES["outdoor_temp"])
            ),
            secondary_y=True
        )


    if "Waste Heat Heating [kWh]" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df["Waste Heat Heating [kWh]"],
                name="Waste heat in kWh",
                mode="lines",
                line=dict(color=COLORS["waste_heat"], width=LINE_WIDTHS["waste_heat"], dash=LINE_STYLES["waste_heat"])
            ),
            secondary_y=False
        )

    # Right y-axis: Temperature [°C]
    # Find zone air temperature column dynamically
    zone_temp_col = find_zone_column(df, ":Zone Air Temperature [C](Hourly)")
    if zone_temp_col:
        # Extract zone name from column name for display
        zone_name = zone_temp_col.split(":")[0]
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df[zone_temp_col],
                name=f"Zone air temperature (TZ Production) in °C",
                mode="lines",
                line=dict(color=COLORS["zone_temp"], width=LINE_WIDTHS["zone_temp"], dash=LINE_STYLES["zone_temp"])
            ),
            secondary_y=True
        )

    # Find heating setpoint column dynamically
    setpoint_col = find_zone_column(df, ":Zone Thermostat Heating Setpoint Temperature [C](Hourly)")
    if setpoint_col:
        # Extract zone name from column name for display
        zone_name = setpoint_col.split(":")[0]
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df[setpoint_col],
                name=f"Heating setpoint (TZ Production) in °C",
                mode="lines",
                line=dict(color=COLORS["heating_setpoint"], width=LINE_WIDTHS["heating_setpoint"], dash=LINE_STYLES["heating_setpoint"])
            ),
            secondary_y=True
        )

    # Configure x-axis for weekly view
    xaxis_config = dict(
        tickformat="%d.%m %H:%M",
        dtick=4*3600000,  # 1 hour in milliseconds (changed from 86400000)
        tickangle=-45,  # Rotate labels for better readability
        showticklabels=True,
        tickfont=dict(size=FONT_SIZE_TICK_LABEL),  # Slightly smaller font for more labels
            showgrid=True,
            gridcolor="#BEBEBE",
            gridwidth=1.5,
            title=X_AXIS_LABEL,
            title_font=dict(size=FONT_SIZE_AXIS_TITLE),
            ticklabeloverflow='allow'  # Show all ticks even if they overlap
    )

    # Update layout
    fig.update_layout(
        # title=dict(text=title, y=0.98, x=0.5, xanchor='center', yanchor='top'),
        template="plotly_white",
        hovermode="x unified",
        showlegend=get_showlegend(),  # Global legend visibility control
        legend=apply_legend_config(dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0.0)),
        margin=dict(l=60, r=60, t=180, b=60),
        width=1600,
        height=600,
        font=dict(family="CMU Serif, Computer Modern, serif", size=24, color="black"),
        xaxis=xaxis_config
    )

    fig.update_yaxes(title_text="Energy in kWh", secondary_y=False, showgrid=True, gridcolor="#BEBEBE", gridwidth=1.5, zeroline=False, title_font=dict(size=FONT_SIZE_AXIS_TITLE), tickfont=dict(size=FONT_SIZE_TICK_LABEL))
    fig.update_yaxes(title_text="Temperature in °C", secondary_y=True, showgrid=False, zeroline=False, title_font=dict(size=FONT_SIZE_AXIS_TITLE), tickfont=dict(size=FONT_SIZE_TICK_LABEL))

    # Save plot (HTML or PDF based on config)
    save_plot(fig, output_path)


def create_ig_storage_plot(df: pd.DataFrame, title: str, output_path: Path, base_df: Optional[pd.DataFrame] = None):
    """
    Create Surface Heat Storage plot for internal gains scenarios.
    Left y-axis: DistrictHeatingWater, Total_Surface_Heat_Storage_Energy, Total_Production_Internal_Gains
    Right y-axis: Zone Temperature, Heating Setpoint
    """

    fig = make_subplots(specs=[[{"secondary_y": True}]])

    # Use datetime index directly
    x_data = df.index

    # Left y-axis: Energy [kWh]
    # Try both column name variants for DistrictHeating
    dh_col = None
    if "DistrictHeatingWater:Facility [kWh](Hourly)" in df.columns:
        dh_col = "DistrictHeatingWater:Facility [kWh](Hourly)"
    elif "DistrictHeatingWater:Facility [kWh]" in df.columns:
        dh_col = "DistrictHeatingWater:Facility [kWh]"

    if dh_col:
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df[dh_col],
                name="Heating demand in kWh",
                mode="lines",
                line=dict(color=COLORS["district_heating"], width=LINE_WIDTHS["district_heating"], dash=LINE_STYLES["district_heating"])
            ),
            secondary_y=False
        )

    dc_col = None
    if "DistrictCooling:Facility [kWh](Hourly)" in df.columns:
        dc_col = "DistrictCooling:Facility [kWh](Hourly)"
    elif "DistrictCooling:Facility [kWh]" in df.columns:
        dc_col = "DistrictCooling:Facility [kWh]"

    if dc_col:
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df[dc_col],
                name="Cooling demand in kWh",
                mode="lines",
                line=dict(color=COLORS["district_cooling"], width=LINE_WIDTHS["district_cooling"], dash=LINE_STYLES["district_cooling"])
            ),
            secondary_y=False
        )

    if "Total_Surface_Heat_Storage_Energy [kWh]" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df["Total_Surface_Heat_Storage_Energy [kWh]"],
                name="Total surface heat storage energy in kWh",
                mode="lines",
                line=dict(color=COLORS["surface_heat_storage"], width=LINE_WIDTHS["surface_heat_storage"], dash=LINE_STYLES["surface_heat_storage"])
            ),
            secondary_y=False
        )

    # Add base case surface heat storage if available
    if base_df is not None:
        base_surf_stor_col = None
        if "Total_Surface_Heat_Storage_Energy [kWh]" in base_df.columns:
            base_surf_stor_col = "Total_Surface_Heat_Storage_Energy [kWh]"

        if base_surf_stor_col:
            base_surf_stor = base_df[base_surf_stor_col].reindex(x_data)
            fig.add_trace(
                go.Scatter(
                    x=x_data,
                    y=base_surf_stor,
                    name="Base case total surface heat storage energy in kWh",
                    mode="lines",
                    line=dict(color=COLORS["base_surface_heat_storage"], width=LINE_WIDTHS["base_surface_heat_storage"], dash=LINE_STYLES["base_surface_heat_storage"])
                ),
                secondary_y=False
            )

    # Add Outdoor Temperature on secondary axis
    if "Environment:Site Outdoor Air Drybulb Temperature [C](Hourly)" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df["Environment:Site Outdoor Air Drybulb Temperature [C](Hourly)"],
                name="Outdoor temperature in °C",
                mode="lines",
                line=dict(color=COLORS["outdoor_temp"], width=LINE_WIDTHS["outdoor_temp"], dash=LINE_STYLES["outdoor_temp"])
            ),
            secondary_y=True
        )

    if "Total_Production_Internal_Gains [kWh]" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df["Total_Production_Internal_Gains [kWh]"],
                name="Total production internal gains in kWh",
                mode="lines",
                line=dict(color=COLORS["internal_gains"], width=LINE_WIDTHS["internal_gains"], dash=LINE_STYLES["internal_gains"])
            ),
            secondary_y=False
        )

    # Right y-axis: Temperature [°C]
    # Find zone air temperature column dynamically
    # zone_temp_col = find_zone_column(df, ":Zone Air Temperature [C](Hourly)")
    # if zone_temp_col:
    #     # Extract zone name from column name for display
    #     zone_name = zone_temp_col.split(":")[0]
    #     fig.add_trace(
    #         go.Scatter(
    #             x=x_data,
    #             y=df[zone_temp_col],
    #             name=f"Zone air temperature (TZ Production) in °C",
    #             mode="lines",
    #             line=dict(color=COLORS["zone_temp"], width=LINE_WIDTHS["zone_temp"], dash=LINE_STYLES["zone_temp"])
    #         ),
    #         secondary_y=True
    #     )

    # Find heating setpoint column dynamically
    setpoint_col = find_zone_column(df, ":Zone Thermostat Heating Setpoint Temperature [C](Hourly)")
    if setpoint_col:
        # Extract zone name from column name for display
        zone_name = setpoint_col.split(":")[0]
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df[setpoint_col],
                name=f"Heating setpoint (TZ Production) in °C",
                mode="lines",
                line=dict(color=COLORS["heating_setpoint"], width=LINE_WIDTHS["heating_setpoint"], dash=LINE_STYLES["heating_setpoint"])
            ),
            secondary_y=True
        )

    # Find cooling setpoint column dynamically
    setpoint_col = find_zone_column(df, ":Zone Thermostat Cooling Setpoint Temperature [C](Hourly)")
    if setpoint_col:
        # Extract zone name from column name for display
        zone_name = setpoint_col.split(":")[0]
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df[setpoint_col],
                name=f"Cooling setpoint (TZ Production) in °C",
                mode="lines",
                line=dict(color=COLORS["cooling_setpoint"], width=LINE_WIDTHS["cooling_setpoint"], dash=LINE_STYLES["cooling_setpoint"])
            ),
            secondary_y=True
        )

    # Add base case heating setpoint if available
    if base_df is not None:
        base_setpoint_col = find_zone_column(base_df, ":Zone Thermostat Heating Setpoint Temperature [C](Hourly)")
        if base_setpoint_col:
            # Extract zone name from column name for display
            zone_name = base_setpoint_col.split(":")[0]
            base_setpoint = base_df[base_setpoint_col].reindex(x_data)
            fig.add_trace(
                go.Scatter(
                    x=x_data,
                    y=base_setpoint,
                    name=f"Base case heating setpoint (TZ Production) in °C",
                    mode="lines",
                    line=dict(color=COLORS["base_heating_setpoint"], width=LINE_WIDTHS["base_heating_setpoint"], dash=LINE_STYLES["base_heating_setpoint"])
                ),
                secondary_y=True
            )

    # Add base case cooling setpoint if available
    if base_df is not None:
        base_setpoint_col = find_zone_column(base_df, ":Zone Thermostat Cooling Setpoint Temperature [C](Hourly)")
        if base_setpoint_col:
            # Extract zone name from column name for display
            zone_name = base_setpoint_col.split(":")[0]
            base_setpoint = base_df[base_setpoint_col].reindex(x_data)
            fig.add_trace(
                go.Scatter(
                    x=x_data,
                    y=base_setpoint,
                    name=f"Base case cooling setpoint (TZ Production) in °C",
                    mode="lines",
                    line=dict(color=COLORS["base_cooling_setpoint"], width=LINE_WIDTHS["base_cooling_setpoint"], dash=LINE_STYLES["base_cooling_setpoint"])
                ),
                secondary_y=True
            )


    # Add base case heating demand if available
    if base_df is not None and "DistrictHeatingWater:Facility [kWh](Hourly)" in base_df.columns:
        # Align base case data with scenario data index
        base_demand = base_df["DistrictHeatingWater:Facility [kWh](Hourly)"].reindex(x_data)
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=base_demand,
                name="Base case heating demand in kWh",
                mode="lines",
                line=dict(color=COLORS["base_demand"], width=LINE_WIDTHS["base_demand"], dash=LINE_STYLES["base_demand"])
            ),
            secondary_y=False
        )

    # Add base case cooling demand if available
    if base_df is not None and "DistrictCooling:Facility [kWh](Hourly)" in base_df.columns:
        # Align base case data with scenario data index
        base_demand = base_df["DistrictCooling:Facility [kWh](Hourly)"].reindex(x_data)
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=base_demand,
                name="Base case cooling demand in kWh",
                mode="lines",
                line=dict(color=COLORS["base_district_cooling"], width=LINE_WIDTHS["base_district_cooling"], dash=LINE_STYLES["base_district_cooling"])
            ),
            secondary_y=False
        )



    # Configure x-axis for weekly view
    xaxis_config = dict(
        tickformat="%d.%m %H:%M",
        dtick=4*3600000,  # 1 hour in milliseconds (changed from 86400000)
        tickangle=-45,  # Rotate labels for better readability
        showticklabels=True,
        tickfont=dict(size=FONT_SIZE_TICK_LABEL),  # Slightly smaller font for more labels
            showgrid=True,
            gridcolor="#BEBEBE",
            gridwidth=1.5,
            title=X_AXIS_LABEL,
            title_font=dict(size=FONT_SIZE_AXIS_TITLE),
            ticklabeloverflow='allow'  # Show all ticks even if they overlap
    )

    # Update layout
    fig.update_layout(
        # title=dict(text=title, y=0.98, x=0.5, xanchor='center', yanchor='top'),
        template="plotly_white",
        hovermode="x unified",
        showlegend=get_showlegend(),  # Global legend visibility control
        legend=apply_legend_config(dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0.0)),
        margin=dict(l=60, r=60, t=180, b=60),
        width=1600,
        height=700,
        font=dict(family="CMU Serif, Computer Modern, serif", size=24, color="black"),
        xaxis=xaxis_config
    )

    fig.update_yaxes(title_text="Energy in kWh", secondary_y=False, showgrid=True, gridcolor="#BEBEBE", gridwidth=1.5, zeroline=False, title_font=dict(size=FONT_SIZE_AXIS_TITLE), tickfont=dict(size=FONT_SIZE_TICK_LABEL))
    fig.update_yaxes(title_text="Temperature in °C", secondary_y=True, showgrid=False, zeroline=False, title_font=dict(size=FONT_SIZE_AXIS_TITLE), tickfont=dict(size=FONT_SIZE_TICK_LABEL))

    # Save plot (HTML or PDF based on config)
    save_plot(fig, output_path)



# =====================================
# Processing Functions
# =====================================

def process_wh_file(path: Path, timeseries_dir: Path, storage_dir: Path):
    """Process a single waste heat analysis file - create 3 timeseries plots + 2 storage plots."""
    logger.info(f"Processing WH file: {path.name}")

    # Read and parse
    df = pd.read_csv(path)
    df = parse_datetime(df)

    # Load base case data for comparison
    base_df = load_base_case_data(path)

    scenario = get_scenario_name(path)
    demand_col = "DistrictHeatingWater:Facility [kWh](Hourly)"

    # 1. Year plot (monthly x-axis)
    out_year = timeseries_dir / f"{scenario}_year.html"
    create_wh_plot(df, f"{scenario} - Full Year", out_year, is_weekly=False, base_df=base_df)

    # 2. Winter week plot (daily x-axis)
    df_winter = select_winter_week(df, demand_col)
    if df_winter is not None and not df_winter.empty:
        base_df_winter = None
        if base_df is not None:
            base_df_winter = select_winter_week(base_df, demand_col)

        out_winter = timeseries_dir / f"{scenario}_winterweek.html"
        create_wh_plot(df_winter, f"{scenario} - Winter Week", out_winter, is_weekly=True, base_df=base_df_winter)

        # Surface heat storage winter week
        out_storage_winter = storage_dir / f"{scenario}_storage_winterweek.html"
        create_wh_storage_plot(df_winter, f"{scenario} - Surface Heat Storage Winter Week", out_storage_winter, base_df)

    # 3. Summer week plot (daily x-axis)
    df_summer = select_summer_week(df, demand_col)
    if df_summer is not None and not df_summer.empty:
        base_df_summer = None
        if base_df is not None:
            base_df_summer = select_summer_week(base_df, demand_col)

        out_summer = timeseries_dir / f"{scenario}_summerweek.html"
        create_wh_plot(df_summer, f"{scenario} - Summer Week", out_summer, is_weekly=True, base_df=base_df_summer)

        # Surface heat storage summer week
        out_storage_summer = storage_dir / f"{scenario}_storage_summerweek.html"
        create_wh_storage_plot(df_summer, f"{scenario} - Surface Heat Storage Summer Week", out_storage_summer, base_df)


def process_ig_file(path: Path, timeseries_dir: Path, storage_dir: Path):
    """Process a single internal gains analysis file - create 3 timeseries plots + 2 storage plots."""
    logger.info(f"Processing IG file: {path.name}")

    # Read and parse
    df = pd.read_csv(path)
    df = parse_datetime(df)

    # Load base case data for comparison
    base_df = load_base_case_data(path)

    scenario = get_scenario_name(path)
    # Try both column name variants
    demand_col = None
    if "DistrictHeatingWater:Facility [kWh](Hourly)" in df.columns:
        demand_col = "DistrictHeatingWater:Facility [kWh](Hourly)"
    elif "DistrictHeatingWater:Facility [kWh]" in df.columns:
        demand_col = "DistrictHeatingWater:Facility [kWh]"
    else:
        logger.info(f"Warning: No DistrictHeating column found in {path.name}")
        return

    # 1. Year plot (monthly x-axis)
    out_year = timeseries_dir / f"{scenario}_year.html"
    create_ig_plot(df, f"{scenario} - Full Year", out_year, is_weekly=False, base_df=base_df)

    # 2. Winter week plot (daily x-axis)
    df_winter = select_winter_week(df, demand_col)
    if df_winter is not None and not df_winter.empty:
        base_df_winter = None
        if base_df is not None:
            base_df_winter = select_winter_week(base_df, demand_col)

        out_winter = timeseries_dir / f"{scenario}_winterweek.html"
        create_ig_plot(df_winter, f"{scenario} - Winter Week", out_winter, is_weekly=True, base_df=base_df_winter)

        # Surface heat storage winter week
        out_storage_winter = storage_dir / f"{scenario}_storage_winterweek.html"
        create_ig_storage_plot(df_winter, f"{scenario} - Surface Heat Storage Winter Week", out_storage_winter, base_df)

    # 3. Summer week plot (daily x-axis)
    df_summer = select_summer_week(df, demand_col)
    if df_summer is not None and not df_summer.empty:
        base_df_summer = None
        if base_df is not None:
            base_df_summer = select_summer_week(base_df, demand_col)

        out_summer = timeseries_dir / f"{scenario}_summerweek.html"
        create_ig_plot(df_summer, f"{scenario} - Summer Week", out_summer, is_weekly=True, base_df=base_df_summer)

        # Surface heat storage summer week
        out_storage_summer = storage_dir / f"{scenario}_storage_summerweek.html"
        create_ig_storage_plot(df_summer, f"{scenario} - Surface Heat Storage Summer Week", out_storage_summer, base_df)


def create_wh_summary(wh_paths: List[Path], output_dir: Path):
    """
    Create summary CSV for all WH scenarios.
    Columns: Date/Time, Waste Heat Heating [kWh],
             DistrictHeatingWater per scenario,
             Environment Temperature
    """
    if not wh_paths:
        return

    logger.info(f"\nCreating WH summary from {len(wh_paths)} files...")

    # Start with first file as reference
    ref_df = pd.read_csv(wh_paths[0])
    ref_df = parse_datetime(ref_df)

    # Initialize summary with common columns
    summary = pd.DataFrame()
    summary.index = ref_df.index
    summary.index.name = "Date/Time"

    # Add Waste Heat (same for all scenarios)
    if "Waste Heat Heating [kWh]" in ref_df.columns:
        summary["Waste Heat Heating [kWh]"] = ref_df["Waste Heat Heating [kWh]"]

    # Add Outdoor Temperature (same for all scenarios)
    if "Environment:Site Outdoor Air Drybulb Temperature [C](Hourly)" in ref_df.columns:
        summary["Environment:Site Outdoor Air Drybulb Temperature [C](Hourly)"] = ref_df["Environment:Site Outdoor Air Drybulb Temperature [C](Hourly)"]

    # Add DistrictHeating for each scenario
    for path in wh_paths:
        scenario = get_scenario_name(path)
        df = pd.read_csv(path)
        df = parse_datetime(df)

        if "DistrictHeatingWater:Facility [kWh](Hourly)" in df.columns:
            col_name = f"DistrictHeatingWater [kWh] - {scenario}"
            summary[col_name] = df["DistrictHeatingWater:Facility [kWh](Hourly)"].reindex(summary.index)

    # Save CSV
    output_path = output_dir / "summary_wh_scenarios.csv"
    summary.to_csv(output_path)
    logger.info(f"Saved WH summary: {output_path}")

    # Create plots from summary
    timeseries_dir = output_dir / "timeseries_plots"
    create_summary_plots(summary, "WH Summary - All Scenarios", timeseries_dir, "wh_summary")

    # Create plots from summary
def create_summary_plot(df: pd.DataFrame, title: str, output_path: Path, is_weekly: bool = False):
    """
    Create comparison plot for summary data with all scenarios.
    Shows all DistrictHeatingWater columns in one plot.
    """
    fig = make_subplots(specs=[[{"secondary_y": True}]])

    x_data = df.index

    # Find all DistrictHeatingWater columns (one per scenario)
    dh_columns = [col for col in df.columns if col.startswith("DistrictHeatingWater [kWh]")]

    # Plot each scenario's DistrictHeatingWater with unique colors
    for idx, col in enumerate(dh_columns):
        scenario_name = col.replace("DistrictHeatingWater [kWh] - ", "")
        scenario_name = scenario_name.removesuffix('_heat_wh').removesuffix('_ig')
        scenario_name = scenario_name.removesuffix('_wh').removesuffix('_ig')

        mapping = {'WH2': 'WH1', 'WH3': 'WH2', 'WH5': 'WH3'}
        for old, new in mapping.items():
            scenario_name = scenario_name.replace(old, new)

        # Use scenario-specific colors (cycle through SCENARIO_COLORS)
        color = SCENARIO_COLORS[idx % len(SCENARIO_COLORS)]
        line_width = LINE_WIDTHS.get("district_heating", 2)
        line_dash = LINE_STYLES.get("district_heating", None)

        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df[col],
                mode="lines",
                name=f"Heating demand {scenario_name} in kWh",
                line=dict(color=color, width=line_width, dash=line_dash),
                showlegend=True
            ),
            secondary_y=False
        )

    # Add Waste Heat with configuration colors
    if "Waste Heat Heating [kWh]" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df["Waste Heat Heating [kWh]"],
                mode="lines",
                name="Waste heat in kWh",
                line=dict(
                    color=COLORS.get("waste_heat", "#7a6c5d"),
                    width=LINE_WIDTHS.get("waste_heat", 2),
                    dash=LINE_STYLES.get("waste_heat", None)
                ),
                showlegend=True
            ),
            secondary_y=False
        )

    # Add Internal Gains with configuration colors
    if "Total_Production_Internal_Gains [kWh]" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df["Total_Production_Internal_Gains [kWh]"],
                mode="lines",
                name="Internal Gains in kWh",
                line=dict(
                    color=COLORS.get("internal_gains", "#b6ce44"),
                    width=LINE_WIDTHS.get("internal_gains", 2),
                    dash=LINE_STYLES.get("internal_gains", None)
                ),
                showlegend=True
            ),
            secondary_y=False
        )

    # Add Outdoor Temperature with configuration colors
    if "Environment:Site Outdoor Air Drybulb Temperature [C](Hourly)" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df["Environment:Site Outdoor Air Drybulb Temperature [C](Hourly)"],
                mode="lines",
                name="Outdoor temperature in °C",
                line=dict(
                    color=COLORS.get("outdoor_temp", "#1f77b4"),
                    width=LINE_WIDTHS.get("outdoor_temp", 1.5),
                    dash=LINE_STYLES.get("outdoor_temp", "dash")
                ),
                showlegend=True
            ),
            secondary_y=True
        )

    # Configure x-axis
    if is_weekly:
        xaxis_config = dict(
            tickformat="%d.%m %H:%M",
            dtick=4*3600000,
            tickangle=-45,
            showticklabels=True,
            tickfont=dict(size=FONT_SIZE_TICK_LABEL),
            showgrid=True,
            gridcolor="#BEBEBE",
            gridwidth=1.5,
            title=X_AXIS_LABEL,
            title_font=dict(size=FONT_SIZE_AXIS_TITLE),
            ticklabeloverflow='allow'  # Show all ticks even if they overlap
        )
    else:
        xaxis_config = dict(
            tickformat="%d.%m",
            tickfont=dict(size=FONT_SIZE_TICK_LABEL),
            showgrid=True,
            gridcolor="#BEBEBE",
            gridwidth=1.5,
            title=X_AXIS_LABEL,
            title_font=dict(size=FONT_SIZE_AXIS_TITLE),
            ticklabeloverflow='allow'  # Show all ticks even if they overlap
        )

    fig.update_layout(
        # title=title,
        template="plotly_white",
        hovermode="x unified",
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="left",
            x=0.0,
            font=dict(size=18, family="CMU Serif, Computer Modern, serif")
        ),
        margin=dict(l=60, r=60, t=140, b=60),
        width=1600,
        height=700,
        font=dict(family="CMU Serif, Computer Modern, serif", size=24, color="black"),
        xaxis=xaxis_config
    )

    fig.update_yaxes(title_text="Energy in kWh", secondary_y=False, showgrid=True, gridcolor="#BEBEBE", gridwidth=1.5, zeroline=False, title_font=dict(size=FONT_SIZE_AXIS_TITLE))
    fig.update_yaxes(title_text="Temperature in °C", secondary_y=True, showgrid=False, zeroline=False, title_font=dict(size=FONT_SIZE_AXIS_TITLE))

    # Save plot (HTML or PDF based on config)
    save_plot(fig, output_path)


def create_summary_plots(summary_df: pd.DataFrame, title_prefix: str, output_dir: Path, file_prefix: str):
    """
    Create year, winter week, and summer week plots from summary DataFrame.

    Args:
        summary_df: DataFrame with all scenarios combined
        title_prefix: Prefix for plot titles (e.g., "WH Summary")
        output_dir: Directory to save plots
        file_prefix: Prefix for output filenames (e.g., "wh_summary")
    """
    if summary_df.empty:
        return

    logger.info(f"Creating summary plots for {title_prefix}...")

    # Find a demand column to use for week selection
    demand_col = None
    for col in summary_df.columns:
        if "DistrictHeatingWater [kWh]" in col:
            demand_col = col
            break

    if demand_col is None:
        logger.info(f"Warning: No demand column found for {title_prefix}")
        return

    # 1. Year plot (monthly x-axis)
    out_year = output_dir / f"{file_prefix}_year.html"
    create_summary_plot(summary_df, f"{title_prefix} - Full year", out_year, is_weekly=False)

    # 2. Winter week plot (daily x-axis)
    df_winter = select_winter_week(summary_df, demand_col)
    if df_winter is not None and not df_winter.empty:
        out_winter = output_dir / f"{file_prefix}_winterweek.html"
        create_summary_plot(df_winter, f"{title_prefix} - Winter week", out_winter, is_weekly=True)

    # 3. Summer week plot (daily x-axis)
    df_summer = select_summer_week(summary_df, demand_col)
    if df_summer is not None and not df_summer.empty:
        out_summer = output_dir / f"{file_prefix}_summerweek.html"
        create_summary_plot(df_summer, f"{title_prefix} - Summer eek", out_summer, is_weekly=True)

    logger.info(f"Saved summary plots: {file_prefix}_year.html, {file_prefix}_winterweek.html, {file_prefix}_summerweek.html")


def create_ig_summary(ig_paths: List[Path], output_dir: Path):
    """
    Create summary CSV for all IG scenarios.
    Columns: Date/Time, Total Production Internal Gains [kWh],
             DistrictHeatingWater per scenario,
             Environment Temperature
    """
    if not ig_paths:
        return

    logger.info(f"\nCreating IG summary from {len(ig_paths)} files...")

    # Start with first file as reference
    ref_df = pd.read_csv(ig_paths[0])
    ref_df = parse_datetime(ref_df)

    # Initialize summary with common columns
    summary = pd.DataFrame()
    summary.index = ref_df.index
    summary.index.name = "Date/Time"

    # Add Internal Gains (same for all scenarios)
    if "Total_Production_Internal_Gains [kWh]" in ref_df.columns:
        summary["Total_Production_Internal_Gains [kWh]"] = ref_df["Total_Production_Internal_Gains [kWh]"]

    # Add Outdoor Temperature (same for all scenarios)
    if "Environment:Site Outdoor Air Drybulb Temperature [C](Hourly)" in ref_df.columns:
        summary["Environment:Site Outdoor Air Drybulb Temperature [C](Hourly)"] = ref_df["Environment:Site Outdoor Air Drybulb Temperature [C](Hourly)"]

    # Add DistrictHeating for each scenario
    for path in ig_paths:
        scenario = get_scenario_name(path)
        df = pd.read_csv(path)
        df = parse_datetime(df)

        # Try both column name variants (with and without "(Hourly)")
        dh_col = None
        if "DistrictHeatingWater:Facility [kWh](Hourly)" in df.columns:
            dh_col = "DistrictHeatingWater:Facility [kWh](Hourly)"
        elif "DistrictHeatingWater:Facility [kWh]" in df.columns:
            dh_col = "DistrictHeatingWater:Facility [kWh]"

    # Save CSV
            col_name = f"DistrictHeatingWater [kWh] - {scenario}"
            summary[col_name] = df[dh_col].reindex(summary.index)


    # Create plots from summary
    timeseries_dir = output_dir / "timeseries_plots"
    create_summary_plots(summary, "IG Summary - All Scenarios", timeseries_dir, "ig_summary")
    # Save
    output_path = output_dir / "summary_ig_scenarios.csv"
    summary.to_csv(output_path)
    logger.info(f"Saved IG summary: {output_path}")


# =====================================
# Main Function
# =====================================

def main():
    """Main execution function."""
    # Get script directory and navigate to project root
    script_dir = Path(__file__).parent  # src/utils/plotting
    project_root = script_dir.parent.parent.parent  # Go up three levels from src/utils/plotting to project root

    search_root = project_root / RESULTS_DIR

    if not search_root.exists():
        logger.info(f"Error: Directory not found: {search_root}")
        logger.info(f"Script directory: {script_dir}")
        logger.info(f"Project root: {project_root}")
        sys.exit(1)

    wh_paths, ig_paths = find_csvs(search_root)

    logger.info(f"Found {len(wh_paths)} WH files and {len(ig_paths)} IG files")

    if not wh_paths and not ig_paths:
        logger.info(f"No CSV files found in {search_root}")
        sys.exit(1)

    # Setup output directories
    # Setup output directories
    timeseries_dir = project_root / TIMESERIES_PLOTS_DIR
    storage_plots_dir = project_root / SURFACE_HEAT_STORAGE_PLOTS_DIR
    summary_dir = project_root / RESULTS_DIR

    # Process WH files
    for path in wh_paths:
        process_wh_file(path, timeseries_dir, storage_plots_dir)

    # Process IG files
    for path in ig_paths:
        process_ig_file(path, timeseries_dir, storage_plots_dir)

    # Create summary CSVs
    create_wh_summary(wh_paths, summary_dir)
    create_ig_summary(ig_paths, summary_dir)

    # Create comprehensive legend for timeseries in legends folder
    legends_dir = project_root / RESULTS_DIR / "legends"
    legends_dir.mkdir(parents=True, exist_ok=True)
    legend_output = legends_dir / "comprehensive_legend_ig.html"
    create_comprehensive_legend_ig(legend_output)

    logger.info(f"\n[OK] Done! Plots saved to: {timeseries_dir}")
    logger.info(f"\n[OK] Surface heat storage plots saved to: {storage_plots_dir}")
    logger.info(f"\n[OK] Summary files saved to: {summary_dir}")
    logger.info(f"\n[OK] Legends saved to: {legends_dir}")



if __name__ == "__main__":
    main()

