"""
Central legend function for all plot types (Timeseries, Peakshaving, TES)
Creates a comprehensive legend with all possible line types
"""

import logging
import plotly.graph_objects as go
from pathlib import Path

logger = logging.getLogger(__name__)

__author__ = "Sonja Herzogenrath"
__contact__ = "herzogenrath@e3d.rwth-aachen.de"
__copyright__ = "(c)2024-2025, E3D - RWTH Aachen University"
__version__ = "0.2"
__ai_assistance__ = "Developed with assistance from GitHub Copilot (AI model: Claude Sonnet 4.5) for code refactoring, modularization, documentation, and best practices implementation"


__all__ = [

    'create_comprehensive_legend_ig',
    'create_comprehensive_legend_wh',
]


# Complete color palette for all plot types
LEGEND_COLORS = {
    # Main metrics - Energy Flows
    "demand": "#af4d98",
    "district_heating": "#af4d98",
    "district_cooling": "#003554",
    "surface_heat_storage": "#00a9d2",
    "aux": "#2ca02c",
    "internal_gains": "#b6ce44",
    "waste_heat": "#7a6c5d",

    # Base Case variants
    "base_demand": "#cb8bbc",
    "base_district_cooling": "#597c90",
    "base_surface_heat_storage": "#59c7e2",
    "base_aux": "#2ca02c",

    # Temperatures and Setpoints
    "outdoor_temp": "#1f77b4",
    "zone_temp": "#9467bd",
    "heating_setpoint": "#d62728",
    "base_heating_setpoint": "#e47373",
    "cooling_setpoint": "#17becf",
    "base_cooling_setpoint": "#68d5e0",

    # Storage and Peakshaving
    "storage_flow": "#000000",
    "storage_state": "#ff7f0e",
    "weekly_clip": "#8c564b",
    "peak_time": "#ff0000",

    # TES specific
    "use_direct": "#f1c40f",
    "charge": "#1f77b4",
    "discharge": "#ff7f0e",
    "standing_loss": "#8c564b",
}

LEGEND_LINE_WIDTHS = {
    # Main metrics
    "demand": 3,
    "district_heating": 3,
    "district_cooling": 3,
    "surface_heat_storage": 3,
    "aux": 3,
    "internal_gains": 3,
    "waste_heat": 3,
    "storage_flow": 3,
    "storage_state": 3,
    "weekly_clip": 3,
    "peak_time": 3,

    # Base Case
    "base_demand": 2,
    "base_district_cooling": 2,
    "base_surface_heat_storage": 2,
    "base_aux": 2,
    "base_heating_setpoint": 2,
    "base_cooling_setpoint": 2,

    # Setpoints & Temperatures
    "heating_setpoint": 2.5,
    "cooling_setpoint": 2.5,
    "outdoor_temp": 2,
    "zone_temp": 2,

    # TES specific
    "use_direct": 3,
    "charge": 3,
    "discharge": 3,
    "standing_loss": 3,
}

LEGEND_LINE_STYLES = {
    # Solid lines
    "demand": "solid",
    "district_heating": "solid",
    "district_cooling": "solid",
    "surface_heat_storage": "solid",
    "aux": "solid",
    "internal_gains": "solid",
    "waste_heat": "solid",
    "storage_flow": "solid",
    "storage_state": "solid",
    "use_direct": "solid",
    "charge": "solid",
    "discharge": "solid",
    "standing_loss": "solid",

    # Dashed lines
    "base_demand": "dash",
    "base_district_cooling": "dash",
    "base_surface_heat_storage": "dash",
    "base_aux": "dash",
    "outdoor_temp": "dash",
    "weekly_clip": "dash",

    # Dash-dot lines
    "heating_setpoint": "dashdot",
    "base_heating_setpoint": "dashdot",
    "cooling_setpoint": "dashdot",
    "base_cooling_setpoint": "dashdot",

    # Dotted lines
    "zone_temp": "dot",
}

# Specific legend entries for Waste Heat - with specific order
LEGEND_ITEMS_WH = [
    # 1
    ("demand", "Heating demand in kWh"),
    # 2
    ("surface_heat_storage", "Total surface heat storage energy in kWh"),
    # 3
    ("outdoor_temp", "Outdoor temperature in °C"),
    # 4
    ("base_demand", "Base case heating demand in kWh"),
    # 5
    ("base_surface_heat_storage", "Base case total surface heat storage energy in kWh"),
    # 6
    ("heating_setpoint", "Heating setpoint (TZ Production) in °C"),
    # 7
    ("aux", "Auxiliary energy demand in kWh"),
    # 8
    ("storage_flow", "Storage flow in kWh"),
    # 9
    ("base_heating_setpoint", "Base case heating setpoint (TZ Production) in °C"),
    # 10
    ("base_aux", "Base case auxiliary energy demand in kWh"),
    # 11
    ("storage_state", "Storage state in kWh"),
    # 12
    ("weekly_clip", "Weekly clip level in kWh"),
    # 13
    ("waste_heat", "Waste heat in kWh"),
    # 14
    # ("zone_temp", "Zone air temperature (TZ Production) in °C"),
    ("", ""),  # Placeholder for position 14
    # 15
    ("peak_time", "Peak time"),
    # 16
    ("use_direct", "Direct use in kWh"),
]

# Internal Gains specific colors and items
LEGEND_COLORS_IG = {
    # Energy Flows
    "demand": "#af4d98",
    "district_heating": "#af4d98",
    "district_cooling": "#003554",
    "internal_gains": "#b6ce44",
    "surface_heat_storage": "#00a9d2",

    # Base Case
    "base_demand": "#cb8bbc",
    "base_district_cooling": "#597c90",
    "base_surface_heat_storage": "#59c7e2",

    # Temperatures
    "outdoor_temp": "#1f77b4",
    "zone_temp": "#9467bd",

    # Setpoints
    "heating_setpoint": "#d62728",
    "base_heating_setpoint": "#e47373",
    "cooling_setpoint": "#17becf",
    "base_cooling_setpoint": "#68d5e0",
}

# Specific legend entries for Timeseries - reorganized by desired order
LEGEND_ITEMS_IG = [
        # 1
        ("demand", "Heating demand in kWh"),
        # 2
        ("surface_heat_storage", "Total surface heat storage energy in kWh"),
        # 3
        ("cooling_setpoint", "Cooling setpoint (TZ Production) in °C"),
        # 4
        ("base_demand", "Base case heating demand in kWh"),
        # 5
        ("base_surface_heat_storage", "Base case total surface heat storage energy in kWh"),
        # 6
        ("base_cooling_setpoint", "Base case cooling setpoint (TZ Production) in °C"),
        # 7
        ("district_cooling", "Cooling demand in kWh"),
        # 8
        ("outdoor_temp", "Outdoor temperature in °C"),
        # 9
        ("heating_setpoint", "Heating setpoint (TZ Production) in °C"),
        # 10
        ("base_district_cooling", "Base case cooling demand in kWh"),
        # 11
        ("", ""),
        # 12
        ("internal_gains", "Total production internal gains in kWh"),
        # 13
        ("base_heating_setpoint", "Base case heating setpoint (TZ Production) in °C"),

    ]


def create_comprehensive_legend_ig(output_path: Path, width: int = 1600, height: int = 600):
    """
    Creates a comprehensive legend for Internal Gains (IG) plot types

    Args:
        output_path: Path to save the HTML file
        width: Width of the legend in pixels
        height: Height of the legend in pixels
    """
    fig = go.Figure()

    # Add invisible traces for each legend entry
    for key, label in LEGEND_ITEMS_IG:
        if key in LEGEND_COLORS_IG and key in LEGEND_LINE_WIDTHS:
            fig.add_trace(
                go.Scatter(
                    x=[None],
                    y=[None],
                    mode='lines',
                    name=label,
                    line=dict(
                        color=LEGEND_COLORS_IG[key],
                        width=LEGEND_LINE_WIDTHS[key],
                        dash=LEGEND_LINE_STYLES.get(key, None)
                    ),
                    showlegend=True
                )
            )

    # Configure layout - horizontal with column grouping
    fig.update_layout(
        showlegend=True,
        legend=dict(
            orientation="h",  # Horizontal for 3-column layout
            yanchor="top",
            y=0.98,
            xanchor="left",
            x=0.02,
            font=dict(size=16, family="CMU Serif, Computer Modern, serif", color="black"),
            itemsizing='constant',
            itemwidth=60,  # Extended for clearer dashes and dots
            bgcolor="rgba(255,255,255,0.95)",  # Slightly transparent white background for readability
            bordercolor="rgba(0,0,0,0)",     # No black border
            borderwidth=0,
            tracegroupgap=5,
            valign="top",  # Align items at top
        ),
        xaxis=dict(visible=False, range=[0, 1]),
        yaxis=dict(visible=False, range=[0, 1]),
        width=width,
        height=height,
        margin=dict(l=10, r=10, t=10, b=10),
        template="plotly_white",
        font=dict(family="CMU Serif, Computer Modern, serif", size=16, color="black"),
        paper_bgcolor='rgba(0,0,0,0)',  # Transparent background for entire plot
    )

    # Save
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.write_html(str(output_path), include_plotlyjs="cdn")
    logger.info(f" Comprehensive IG legend saved to {output_path}")


def create_comprehensive_legend_wh(output_path: Path, width: int = 1600, height: int = 400):
    """
    Creates a comprehensive legend for Waste Heat (WH) plot types.

    Args:
        output_path: Path to save the HTML file
        width: Width of the legend in pixels
        height: Height of the legend in pixels
    """
    fig = go.Figure()

    # Add invisible traces for each legend entry
    for key, label in LEGEND_ITEMS_WH:
        # Special handling for peak_time (as filled area)
        if key == "peak_time":
            fig.add_trace(
                go.Scatter(
                    x=[None],
                    y=[None],
                    mode='lines',
                    name=label,
                    fill='toself',
                    fillcolor='rgba(255, 0, 0, 0.15)',
                    line=dict(width=0),
                    showlegend=True
                )
            )

        elif key in LEGEND_COLORS and key in LEGEND_LINE_WIDTHS:
            fig.add_trace(
                go.Scatter(
                    x=[None],
                    y=[None],
                    mode='lines',
                    name=label,
                    line=dict(
                        color=LEGEND_COLORS[key],
                        width=LEGEND_LINE_WIDTHS[key],
                        dash=LEGEND_LINE_STYLES.get(key, None)
                    ),
                    showlegend=True
                )
            )

    # Configure layout - horizontal with column grouping
    fig.update_layout(
        showlegend=True,
        legend=dict(
            orientation="h",  # Horizontal for 3-column layout
            yanchor="top",
            y=0.98,
            xanchor="left",
            x=0.02,
            font=dict(size=16, family="CMU Serif, Computer Modern, serif", color="black"),
            itemsizing='constant',
            itemwidth=60,  # Extended for clearer dashes and dots
            bgcolor="rgba(255,255,255,0.95)",  # Slightly transparent white background for readability
            bordercolor="rgba(0,0,0,0)",     # No black border
            borderwidth=0,
            tracegroupgap=5,
            valign="top",  # Align items at top
        ),
        xaxis=dict(visible=False, range=[0, 1]),
        yaxis=dict(visible=False, range=[0, 1]),
        width=width,
        height=height,
        margin=dict(l=10, r=10, t=10, b=10),
        template="plotly_white",
        font=dict(family="CMU Serif, Computer Modern, serif", size=16, color="black"),
        paper_bgcolor='rgba(0,0,0,0)',  # Transparent background for entire plot
    )

    # Save
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.write_html(str(output_path), include_plotlyjs="cdn")
    logger.info(f" Comprehensive WH legend saved to {output_path}")


if __name__ == "__main__":
    # Example usage
    from pathlib import Path
    output_dir = Path("results/single_building_results/legends")

    # Waste Heat Legend (WH-specific)
    create_comprehensive_legend_wh(output_dir / "comprehensive_legend_wh.html")

    # Internal Gains Legend
    create_comprehensive_legend_ig(output_dir / "comprehensive_legend_ig.html")

