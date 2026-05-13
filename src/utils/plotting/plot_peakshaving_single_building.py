# python
import logging

__author__ = "Sonja Herzogenrath"
__contact__ = "herzogenrath@e3d.rwth-aachen.de"
__copyright__ = "(c)2024-2025, E3D - RWTH Aachen University"
__version__ = "0.2"
__ai_assistance__ = "Developed with assistance from GitHub Copilot (AI model: Claude Sonnet 4.5) for code refactoring, modularization, documentation, and best practices implementation"


logger = logging.getLogger(__name__)

from plotly.subplots import make_subplots
import plotly.graph_objects as go
import pandas as pd
import plotly.io as pio
from pathlib import Path
import numpy as np

# Import centralized legend function
from src.utils.plotting.create_comprehensive_legend import create_comprehensive_legend_wh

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



# =====================================
# Helper Functions for WH4/WH5 Plots
# =====================================

def find_zone_column(df: pd.DataFrame, pattern: str) -> tuple:
    """
    Find the first column matching the pattern and extract the zone name.

    Args:
        df: DataFrame to search
        pattern: Pattern to search for (e.g., "Zone Air Temperature")

    Returns:
        tuple: (column_name, zone_name) or (None, None) if not found
    """
    for col in df.columns:
        if pattern in col and ":Zone" in col:
            # Extract zone name (everything before :Zone)
            zone_name = col.split(":Zone")[0]
            return col, zone_name
    return None, None


def load_base_case_data(scenario_path: Path) -> pd.DataFrame:
    """
    Load base case analysis data for a given scenario.

    Args:
        scenario_path: Path to the scenario analysis file (e.g., *_WH4_heat_wh_analysis_data.csv)

    Returns:
        DataFrame with base case data or None if not found
    """
    from pathlib import Path

    # Determine the base case filename based on scenario type
    stem = scenario_path.stem

    # Extract the base IDF name by removing scenario suffix
    # Pattern: {idf_name}_WH4_heat_wh_analysis_data or {idf_name}_WH5_cool_wh_analysis_data
    base_name = stem.split("_")[0]


    # Look for the base case analysis file in the same directory
    parent_dir = scenario_path.parent

    # Try to find base case wh_analysis_data file (without WH4/WH5 suffix)
    base_case_patterns = [
        f"{base_name}_wh_analysis_data.csv",
        f"{base_name}_ig_analysis_data.csv",
    ]

    for pattern in base_case_patterns:
        base_case_path = parent_dir / pattern
        if base_case_path.exists():
            try:
                base_df = pd.read_csv(base_case_path)
                base_df = parse_datetime_with_peaks(base_df)
                logger.info(f"  Loaded base case data from: {base_case_path.name}")
                return base_df
            except Exception as e:
                logger.info(f"  Warning: Could not load base case data from {base_case_path.name}: {e}")

    logger.info(f"  Warning: No base case data found for {base_name}")
    return None


def parse_datetime_with_peaks(df: pd.DataFrame) -> pd.DataFrame:
    """Parse the Date/Time column and set as index. Keep all rows including peak columns."""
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

    # Replace column with parsed datetimes (NaT kept for invalid rows)
    df[time_col] = parsed

    # Set as index and sort - keep all rows, including those with NaT
    df = df.set_index(time_col)
    df = df.sort_index()

    return df


def select_winter_week(df: pd.DataFrame) -> pd.DataFrame:
    """Select winter week using iloc indices (rows 864 to 1031)."""
    if df.empty:
        return pd.DataFrame()
    try:
        winter_data = df.iloc[864:936]
        #winter_data = df.iloc[864:1032]
        if not winter_data.empty:
            return winter_data
    except (IndexError, KeyError):
        pass
    return pd.DataFrame()


def select_summer_week(df: pd.DataFrame) -> pd.DataFrame:
    """Select summer week using iloc indices (rows 5232 to 5399)."""
    if df.empty:
        return pd.DataFrame()
    try:
        #summer_data = df.iloc[5232:5400]
        summer_data = df.iloc[5232:5304]
        if not summer_data.empty:
            return summer_data
    except (IndexError, KeyError):
        pass
    return pd.DataFrame()


def expand_peak_segments(is_peak: pd.Series) -> pd.Series:
    """
    Expand peak periods by 1 timestep on each side.

    Args:
        is_peak: Boolean series indicating peak times

    Returns:
        Expanded boolean series with peaks extended by 1 timestep on each side
    """
    if not isinstance(is_peak, pd.Series):
        # If it's not a Series (e.g., a boolean), return as-is
        return is_peak

    if not is_peak.any():
        # No peaks to expand
        return is_peak

    expanded = is_peak.copy()

    # Find indices where peaks occur
    peak_indices = is_peak[is_peak].index

    for idx in peak_indices:
        # Get position in the series
        pos = is_peak.index.get_loc(idx)

        # Expand backwards (1 timestep earlier)
        if pos > 0:
            prev_idx = is_peak.index[pos - 1]
            expanded.loc[prev_idx] = True

        # Expand forwards (1 timestep later)
        if pos < len(is_peak) - 1:
            next_idx = is_peak.index[pos + 1]
            expanded.loc[next_idx] = True

    return expanded


# =====================================
# Plotting Functions for WH4/WH5 Plots
# =====================================

def create_wh_peakshaving_plot(df: pd.DataFrame, title: str, output_path: Path, is_weekly: bool = False, base_df: pd.DataFrame = None):
    """
    Create plot for waste heat WH4/WH5 heating scenarios.
    Shows: Base case aux energy, Weekly clip level, and marks peak times where base case aux demand exceeds clip threshold.

    Args:
        df: DataFrame with datetime index
        title: Plot title
        output_path: Path to save the plot
        is_weekly: If True, format x-axis for weekly view
        base_df: Optional DataFrame with base case analysis data for comparison
    """
    fig = make_subplots(specs=[[{"secondary_y": True}]])

    # Use datetime index directly
    x_data = df.index

    # Get peak mask based on Base Case Aux Energy exceeding Weekly Clip Level
    is_peak = pd.Series(False, index=df.index)
    if "Base Case Aux Energy [kWh]" in df.columns and "Weekly Clip Level [kWh]" in df.columns:
        is_peak = df["Base Case Aux Energy [kWh]"] > df["Weekly Clip Level [kWh]"]
        # Expand peaks by 1 timestep on each side
        is_peak = expand_peak_segments(is_peak)

    # Add shaded regions for peak times where base case aux demand exceeds clip threshold
    # Using fill method similar to visualize_single_building_results
    if is_peak.any():
        peak_shown_in_legend = False
        change_indices = []
        prev_status = is_peak.iloc[0]
        for i in range(1, len(is_peak)):
            curr_status = is_peak.iloc[i]
            if curr_status != prev_status:
                change_indices.append(i)
                prev_status = curr_status

        segment_boundaries = [0] + change_indices + [len(df)]

        # Determine y-axis range for shading
        y_max = df["Base Case Aux Energy [kWh]"].max() * 1.2 if "Base Case Aux Energy [kWh]" in df.columns else 100
        y_min = 0

        for i in range(len(segment_boundaries) - 1):
            start_idx = segment_boundaries[i]
            end_idx = segment_boundaries[i + 1]


            # Check if this segment represents a peak period
            if is_peak.iloc[start_idx]:
                segment = df.iloc[start_idx:end_idx]
                x_segment = segment.index.tolist()

                # Create filled area from bottom to top of plot
                x_fill = x_segment + x_segment[::-1]
                y_fill = [y_max] * len(x_segment) + [y_min] * len(x_segment)

                # Add filled scatter trace
                fig.add_trace(
                    go.Scatter(
                        x=x_fill,
                        y=y_fill,
                        fill="toself",
                        fillcolor="rgba(255, 0, 0, 0.15)",  # Light red with 15% opacity
                        mode="none",
                        line=dict(width=0),
                        name="Peak time",
                        showlegend=not peak_shown_in_legend,
                        hoverinfo="none"
                    ),
                    secondary_y=False
                )
                peak_shown_in_legend = True

    # Left y-axis: Energy [kWh]
    # 1. Base Case Heating Energy (from weekly_peaks CSV)
    base_heating_col = None
    for col in ["Heating Energy [kWh]"]:
        if col in df.columns:
            base_heating_col = col
            break

    if base_heating_col:
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df[base_heating_col],
                name="Base case heating demand in kWh",
                mode="lines",
                line=dict(color=COLORS["base_demand"], width=LINE_WIDTHS["base_demand"], dash=LINE_STYLES["base_demand"])
            ),
            secondary_y=False
        )

    # Add base case heating demand from analysis_data if available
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

    # 2. Base case aux energy
    if "Base Case Aux Energy [kWh]" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df["Base Case Aux Energy [kWh]"],
                name="Base case auxiliary energy demand in kWh",
                mode="lines",
                line=dict(color=COLORS["base_aux"], width=LINE_WIDTHS["base_aux"], dash=LINE_STYLES["base_aux"])
            ),
            secondary_y=False
        )

    # 3. Weekly clip level
    if "Weekly Clip Level [kWh]" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df["Weekly Clip Level [kWh]"],
                name="Weekly clip level in kWh",
                mode="lines",
                line=dict(color=COLORS["weekly_clip"], width=LINE_WIDTHS["weekly_clip"], dash=LINE_STYLES["weekly_clip"])
            ),
            secondary_y=False
        )

    # 4. District Heating Demand (current scenario)
    heating_col = None
    for col in ["DistrictHeatingWater:Facility [kWh](Hourly)"]:
        if col in df.columns:
            heating_col = col
            break

    if heating_col:
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df[heating_col],
                name="Heating demand in kWh",
                mode="lines",
                line=dict(color=COLORS["district_heating"], width=LINE_WIDTHS["district_heating"], dash=LINE_STYLES["district_heating"])
            ),
            secondary_y=False
        )

    # 5. Waste Heat
    waste_heat_col = None
    for col in ["Waste Heat Heating [kWh]", "Waste Heat [kWh]"]:
        if col in df.columns:
            waste_heat_col = col
            break

    if waste_heat_col:
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df[waste_heat_col],
                name="Waste heat in kWh",
                mode="lines",
                line=dict(color=COLORS["waste_heat"], width=LINE_WIDTHS["waste_heat"], dash=LINE_STYLES["waste_heat"])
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
    zone_temp_col, zone_name = find_zone_column(df, "Zone Air Temperature")
    if zone_temp_col:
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
    heating_setpoint_col, zone_name_setpoint = find_zone_column(df, "Zone Thermostat Heating Setpoint Temperature")
    if heating_setpoint_col:
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df[heating_setpoint_col],
                name=f"Heating setpoint (TZ Production) in °C",
                mode="lines",
                line=dict(color=COLORS["heating_setpoint"], width=LINE_WIDTHS["heating_setpoint"], dash=LINE_STYLES["heating_setpoint"])
            ),
            secondary_y=True
        )

    # Add base case heating setpoint from analysis_data if available
    if base_df is not None:
        base_setpoint_col, base_zone_name = find_zone_column(base_df, "Zone Thermostat Heating Setpoint Temperature")
        if base_setpoint_col:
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
    if is_weekly:
        # Add small padding to ensure first and last data points are visible
        if len(x_data) > 0:
            time_delta = pd.Timedelta(hours=0.5)  # 30 minutes padding
            x_range = [x_data[0] - time_delta, x_data[-1] + time_delta]
        else:
            x_range = None
            
        xaxis_config = dict(
            tickformat="%d.%m %H:%M",
            dtick=4*3600000,  # 4 hours in milliseconds
            tickmode='linear',  # Linear tick mode
            tickangle=-45,  # Rotate labels for better readability
            showticklabels=True,
            tickfont=dict(size=FONT_SIZE_TICK_LABEL),  # Slightly smaller font for more labels
            showgrid=True,
            gridcolor="#BEBEBE",
            gridwidth=1.5,
            title=X_AXIS_LABEL,
            title_font=dict(size=FONT_SIZE_AXIS_TITLE),
            range=x_range,  # Range with padding to show first and last points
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

    # Update layout - increased height and top margin to prevent title-legend overlap
    fig.update_layout(
        # title=dict(text=title, y=0.98, x=0.5, xanchor='center', yanchor='top'),
        template="plotly_white",
        hovermode="x unified",
        legend=apply_legend_config(dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0.0)),
        margin=dict(l=60, r=60, t=180, b=60),
        width=1600,
        height=800,
        font=dict(family="CMU Serif, Computer Modern, serif", size=24, color="black"),
        xaxis=xaxis_config
    )

    fig.update_yaxes(title_text="Energy in kWh", secondary_y=False, showgrid=True, gridcolor="#BEBEBE", gridwidth=1.5, zeroline=False, title_font=dict(size=FONT_SIZE_AXIS_TITLE))
    fig.update_yaxes(title_text="Temperature in °C", secondary_y=True, showgrid=False, zeroline=False, title_font=dict(size=FONT_SIZE_AXIS_TITLE))

    # Save plot (HTML or PDF based on config)
    save_plot(fig, output_path)
    logger.info(f" Peak shaving plot saved: {output_path}")


def create_cool_peakshaving_plot(df: pd.DataFrame, title: str, output_path: Path, is_weekly: bool = False, base_df: pd.DataFrame = None):
    """
    Create plot for cooling WH4/WH5 scenarios.
    Shows: Base case aux energy, Weekly clip level, and marks peak times where base case aux demand exceeds clip threshold.

    Args:
        df: DataFrame with datetime index
        title: Plot title
        output_path: Path to save the plot
        is_weekly: If True, format x-axis for weekly view
        base_df: Optional DataFrame with base case analysis data for comparison
    """
    fig = make_subplots(specs=[[{"secondary_y": True}]])

    # Use datetime index directly
    x_data = df.index

    # Get peak mask based on Base Case Aux Energy exceeding Weekly Clip Level
    is_peak = pd.Series(False, index=df.index)
    if "Base Case Aux Energy [kWh]" in df.columns and "Weekly Clip Level [kWh]" in df.columns:
        is_peak = df["Base Case Aux Energy [kWh]"] > df["Weekly Clip Level [kWh]"]
        # Expand peaks by 1 timestep on each side
        is_peak = expand_peak_segments(is_peak)

    # Add shaded regions for peak times where base case aux demand exceeds clip threshold
    # Using fill method similar to visualize_single_building_results
    if is_peak.any():
        peak_shown_in_legend = False
        change_indices = []
        prev_status = is_peak.iloc[0]
        for i in range(1, len(is_peak)):
            curr_status = is_peak.iloc[i]
            if curr_status != prev_status:
                change_indices.append(i)
                prev_status = curr_status

        segment_boundaries = [0] + change_indices + [len(df)]

        # Determine y-axis range for shading
        y_max = df["Base Case Aux Energy [kWh]"].max() * 1.2 if "Base Case Aux Energy [kWh]" in df.columns else 100
        y_min = 0

        for i in range(len(segment_boundaries) - 1):
            start_idx = segment_boundaries[i]
            end_idx = segment_boundaries[i + 1]


            # Check if this segment represents a peak period
            if is_peak.iloc[start_idx]:
                segment = df.iloc[start_idx:end_idx]
                x_segment = segment.index.tolist()

                # Create filled area from bottom to top of plot
                x_fill = x_segment + x_segment[::-1]
                y_fill = [y_max] * len(x_segment) + [y_min] * len(x_segment)

                # Add filled scatter trace
                fig.add_trace(
                    go.Scatter(
                        x=x_fill,
                        y=y_fill,
                        fill="toself",
                        fillcolor="rgba(255, 0, 0, 0.15)",  # Light red with 15% opacity
                        mode="none",
                        line=dict(width=0),
                        name="Peak time",
                        showlegend=not peak_shown_in_legend,
                        hoverinfo="none"
                    ),
                    secondary_y=False
                )
                peak_shown_in_legend = True

    # Left y-axis: Energy [kWh]
    # 1. Base Case Cooling Energy
    base_cooling_col = None
    for col in ["Cooling Energy [kWh]"]:
        if col in df.columns:
            base_cooling_col = col
            break

    if base_cooling_col:
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df[base_cooling_col],
                name="Base Case Cooling Energy in kWh",
                mode="lines",
                line=dict(color=COLORS["base_district_cooling"], width=LINE_WIDTHS["base_district_cooling"], dash=LINE_STYLES["base_district_cooling"])
            ),
            secondary_y=False
        )

    # 2. Base case aux energy
    if "Base Case Aux Energy [kWh]" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df["Base Case Aux Energy [kWh]"],
                name="Base case auxiliary energy demand in kWh",
                mode="lines",
                line=dict(color=COLORS["base_aux"], width=LINE_WIDTHS["base_aux"], dash=LINE_STYLES["base_aux"])
            ),
            secondary_y=False
        )

    # 3. Weekly clip level
    if "Weekly Clip Level [kWh]" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df["Weekly Clip Level [kWh]"],
                name="Weekly clip level in kWh",
                mode="lines",
                line=dict(color=COLORS["weekly_clip"], width=LINE_WIDTHS["weekly_clip"], dash=LINE_STYLES["weekly_clip"])
            ),
            secondary_y=False
        )

    # 4. District Cooling Demand (current scenario)
    cooling_col = None
    for col in ["DistrictCooling:Facility [kWh](Hourly)"]:
        if col in df.columns:
            cooling_col = col
            break

    if cooling_col:
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df[cooling_col],
                name="Cooling Demand in kWh",
                mode="lines",
                line=dict(color=COLORS["district_cooling"], width=LINE_WIDTHS["district_cooling"], dash=LINE_STYLES["district_cooling"])
            ),
            secondary_y=False
        )

    # Add base case cooling demand from analysis_data if available
    if base_df is not None:
        base_cool_col = None
        if "DistrictCooling:Facility [kWh](Hourly)" in base_df.columns:
            base_cool_col = "DistrictCooling:Facility [kWh](Hourly)"
        elif "DistrictCooling:Facility [kWh]" in base_df.columns:
            base_cool_col = "DistrictCooling:Facility [kWh]"

        if base_cool_col:
            base_demand = base_df[base_cool_col].reindex(x_data)
            fig.add_trace(
                go.Scatter(
                    x=x_data,
                    y=base_demand,
                    name="Base Case Cooling Demand in kWh",
                    mode="lines",
                    line=dict(color=COLORS["base_district_cooling"], width=LINE_WIDTHS["base_district_cooling"], dash=LINE_STYLES["base_district_cooling"])
                ),
                secondary_y=False
            )

    # 5. Waste Heat Cooling
    waste_heat_col = None
    for col in ["Waste Heat Cooling [kWh]", "Waste Heat [kWh]"]:
        if col in df.columns:
            waste_heat_col = col
            break

    if waste_heat_col:
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df[waste_heat_col],
                name="Waste heat in kWh",
                mode="lines",
                line=dict(color=COLORS["waste_heat"], width=LINE_WIDTHS["waste_heat"], dash=LINE_STYLES["waste_heat"])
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
    zone_temp_col, zone_name = find_zone_column(df, "Zone Air Temperature")
    if zone_temp_col:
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

    # Find cooling setpoint column dynamically
    cooling_setpoint_col, zone_name_setpoint = find_zone_column(df, "Zone Thermostat Cooling Setpoint Temperature")
    if cooling_setpoint_col:
        fig.add_trace(
            go.Scatter(
                x=x_data,
                y=df[cooling_setpoint_col],
                name=f"Cooling Setpoint (TZ Production) in °C",
                mode="lines",
                line=dict(color=COLORS["cooling_setpoint"], width=LINE_WIDTHS["cooling_setpoint"], dash=LINE_STYLES["cooling_setpoint"])
            ),
            secondary_y=True
        )

    # Add base case cooling setpoint from analysis_data if available
    if base_df is not None:
        base_setpoint_col, base_zone_name = find_zone_column(base_df, "Zone Thermostat Cooling Setpoint Temperature")
        if base_setpoint_col:
            base_setpoint = base_df[base_setpoint_col].reindex(x_data)
            fig.add_trace(
                go.Scatter(
                    x=x_data,
                    y=base_setpoint,
                    name=f"Base Case Cooling Setpoint (TZ Production) in °C",
                    mode="lines",
                    line=dict(color=COLORS["base_cooling_setpoint"], width=LINE_WIDTHS["base_cooling_setpoint"], dash=LINE_STYLES["base_cooling_setpoint"])
                ),
            secondary_y=True
        )

    # Configure x-axis based on plot type
    if is_weekly:
        # Add small padding to ensure first and last data points are visible
        if len(x_data) > 0:
            time_delta = pd.Timedelta(hours=0.5)  # 30 minutes padding
            x_range = [x_data[0] - time_delta, x_data[-1] + time_delta]
        else:
            x_range = None
            
        xaxis_config = dict(
            tickformat="%d.%m %H:%M",
            dtick=4*3600000,  # 4 hours in milliseconds
            tickmode='linear',  # Linear tick mode
            tickangle=-45,  # Rotate labels for better readability
            showticklabels=True,
            tickfont=dict(size=FONT_SIZE_TICK_LABEL),  # Slightly smaller font for more labels
            showgrid=True,
            gridcolor="#BEBEBE",
            gridwidth=1.5,
            title=X_AXIS_LABEL,
            title_font=dict(size=FONT_SIZE_AXIS_TITLE),
            range=x_range,  # Range with padding to show first and last points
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

    # Update layout - increased height and top margin to prevent title-legend overlap
    fig.update_layout(
        # title=dict(text=title, y=0.98, x=0.5, xanchor='center', yanchor='top'),
        template="plotly_white",
        hovermode="x unified",
        legend=apply_legend_config(dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0.0)),
        margin=dict(l=60, r=60, t=180, b=60),
        width=1600,
        height=800,
        font=dict(family="CMU Serif, Computer Modern, serif", size=24, color="black"),
        xaxis=xaxis_config
    )

    fig.update_yaxes(title_text="Energy in kWh", secondary_y=False, showgrid=True, gridcolor="#BEBEBE", gridwidth=1.5, zeroline=False, title_font=dict(size=FONT_SIZE_AXIS_TITLE))
    fig.update_yaxes(title_text="Temperature in °C", secondary_y=True, showgrid=False, zeroline=False, title_font=dict(size=FONT_SIZE_AXIS_TITLE))

    # Save plot (HTML or PDF based on config)
    save_plot(fig, output_path)
    logger.info(f" Peak shaving plot saved: {output_path}")


# =====================================
# Main Processing Function
# =====================================

def process_wh4_wh5_scenarios():
    """
    Process all WH4 and WH5 scenario CSV files and create peak shaving plots.
    Creates yearly plots, winter week plots, summer week plots, and 3-day plots.
    """
    import glob

    # Calculate project root from script location (src/utils/plotting -> project root)
    script_dir = Path(__file__).parent  # src/utils/plotting
    project_root = script_dir.parent.parent.parent  # Go up three levels to project root
    results_dir = project_root / "results" / "single_building_results"
    output_dir = results_dir / "peak_plots"
    output_dir.mkdir(parents=True, exist_ok=True)

    # Find all WH4 and WH5 analysis CSV files
    wh4_wh5_patterns = [
        "*WH4_heat_wh_analysis_data.csv",
        "*WH5_heat_wh_analysis_data.csv",
        "*WH4_cool_wh_analysis_data.csv",
        "*WH5_cool_wh_analysis_data.csv"
    ]

    csv_files = []
    for pattern in wh4_wh5_patterns:
        csv_files.extend(glob.glob(str(results_dir / pattern)))

    if not csv_files:
        logger.info(" No WH4/WH5 scenario CSV files found.")
        logger.debug(f" Searched in: {results_dir}")
        return

    logger.info(f" Found {len(csv_files)} WH4/WH5 scenario files to process.")

    for csv_path in csv_files:
        csv_path = Path(csv_path)
        scenario_name = csv_path.stem.replace("_wh_analysis_data", "")

        logger.info(f"\n Processing {scenario_name}...")
        logger.debug(f" Reading CSV: {csv_path}")

        # Determine if heating or cooling
        is_heating = "_heat" in scenario_name.lower()
        is_cooling = "_cool" in scenario_name.lower()

        # Read CSV
        df = pd.read_csv(csv_path)

        logger.debug(f" CSV columns: {list(df.columns)}")
        logger.debug(f" CSV rows: {len(df)}")

        # Check if required columns exist for peak shading
        has_required_cols = "Base Case Aux Energy [kWh]" in df.columns and "Weekly Clip Level [kWh]" in df.columns
        if not has_required_cols:
            logger.warning(f" Required columns (Base Case Aux Energy and Weekly Clip Level) not found in {csv_path.name}. Skipping...")
            continue

        # Parse datetime
        df = parse_datetime_with_peaks(df)

        if df.empty:
            logger.warning(f" DataFrame is empty after parsing for {scenario_name}. Skipping...")
            continue

        # Load base case data for comparison
        base_df = load_base_case_data(csv_path)

        # Create yearly plot
        if is_heating:
            yearly_output = output_dir / f"{scenario_name}_yearly.html"
            create_wh_peakshaving_plot(df, f"{scenario_name} - Yearly View", yearly_output, is_weekly=False, base_df=base_df)
        elif is_cooling:
            yearly_output = output_dir / f"{scenario_name}_yearly.html"
            create_cool_peakshaving_plot(df, f"{scenario_name} - Yearly View", yearly_output, is_weekly=False, base_df=base_df)

        # Create winter week plot
        winter_df = select_winter_week(df)
        if not winter_df.empty:
            if is_heating:
                winter_output = output_dir / f"{scenario_name}_winter_week.html"
                create_wh_peakshaving_plot(winter_df, f"{scenario_name} - Winter Week", winter_output, is_weekly=True, base_df=base_df)
            elif is_cooling:
                winter_output = output_dir / f"{scenario_name}_winter_week.html"
                create_cool_peakshaving_plot(winter_df, f"{scenario_name} - Winter Week", winter_output, is_weekly=True, base_df=base_df)

        # Create summer week plot
        summer_df = select_summer_week(df)
        if not summer_df.empty:
            if is_heating:
                summer_output = output_dir / f"{scenario_name}_summer_week.html"
                create_wh_peakshaving_plot(summer_df, f"{scenario_name} - Summer Week", summer_output, is_weekly=True, base_df=base_df)
            elif is_cooling:
                summer_output = output_dir / f"{scenario_name}_summer_week.html"
                create_cool_peakshaving_plot(summer_df, f"{scenario_name} - Summer Week", summer_output, is_weekly=True, base_df=base_df)

    logger.info(f"\n Peak shaving plots completed. Saved to: {output_dir}")

    # Create comprehensive legend in legends folder
    legends_dir = output_dir.parent / "legends"
    legends_dir.mkdir(parents=True, exist_ok=True)
    legend_output = legends_dir / "comprehensive_legend_wh.html"
    create_comprehensive_legend_wh(legend_output)


if __name__ == "__main__":
    process_wh4_wh5_scenarios()

