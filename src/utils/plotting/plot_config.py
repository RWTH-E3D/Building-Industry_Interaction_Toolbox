"""
Central configuration for all plotting functions.
Global plot settings can be defined here.
"""
import logging

__author__ = "Sonja Herzogenrath"
__contact__ = "herzogenrath@e3d.rwth-aachen.de"
__copyright__ = "(c)2024-2025, E3D - RWTH Aachen University"
__version__ = "0.2"
__ai_assistance__ = "Developed with assistance from GitHub Copilot (AI model: Claude Sonnet 4.5) for code refactoring, modularization, documentation, and best practices implementation"


logger = logging.getLogger(__name__)

# =====================================
# Global Plot Configuration
# =====================================

# Legend Display
# True = Legends are shown (default)
# False = Legends are hidden (for papers/publications)
SHOW_LEGENDS = True

# Plot Title Display
# True = Titles are shown
# False = Titles are hidden (default for papers)
SHOW_TITLES = True

# Output Format for Plots
# HTML output only (interactive, zoom, hover)
OUTPUT_FORMAT = 'HTML'

# Font Configuration
FONT_FAMILY = "CMU Serif, Computer Modern, serif"
FONT_SIZE_TITLE = 24
FONT_SIZE_AXIS_TITLE = 20
FONT_SIZE_TICK_LABEL = 20
FONT_SIZE_LEGEND = 20

# Axis Labels
X_AXIS_LABEL = "Time"  # Default X-axis label for all plots
Y_AXIS_LABEL = None    # Y-axis label is set plot-specifically


# =====================================
# Plot Type Activation Flags
# =====================================
# To disable a plot type, set "enabled": False
# To enable a plot type, set "enabled": True

PLOT_TYPES = [
    # ===== Timeseries Plots =====
    {
        "name": "timeseries_wh_full_year",
        "category": "timeseries",
        "description": "Waste heat timeseries - Full year plots",
        "enabled": False
    },
    {
        "name": "timeseries_wh_winter_week",
        "category": "timeseries",
        "description": "Waste heat timeseries - Winter week plots",
        "enabled": False
    },
    {
        "name": "timeseries_wh_summer_week",
        "category": "timeseries",
        "description": "Waste heat timeseries - Summer week plots",
        "enabled": False
    },
    {
        "name": "timeseries_wh_storage_winter",
        "category": "timeseries",
        "description": "Waste heat storage plots - Winter week",
        "enabled": True
    },
    {
        "name": "timeseries_wh_storage_summer",
        "category": "timeseries",
        "description": "Waste heat storage plots - Summer week",
        "enabled": True
    },
    {
        "name": "timeseries_wh_summary",
        "category": "timeseries",
        "description": "Waste heat summary plots (all scenarios)",
        "enabled": True
    },
    {
        "name": "timeseries_ig_full_year",
        "category": "timeseries",
        "description": "Internal gains timeseries - Full year plots",
        "enabled": False
    },
    {
        "name": "timeseries_ig_winter_week",
        "category": "timeseries",
        "description": "Internal gains timeseries - Winter week plots",
        "enabled": True
    },
    {
        "name": "timeseries_ig_summer_week",
        "category": "timeseries",
        "description": "Internal gains timeseries - Summer week plots",
        "enabled": True
    },
    {
        "name": "timeseries_ig_storage_winter",
        "category": "timeseries",
        "description": "Internal gains storage plots - Winter week",
        "enabled": True
    },
    {
        "name": "timeseries_ig_storage_summer",
        "category": "timeseries",
        "description": "Internal gains storage plots - Summer week",
        "enabled": True
    },
    {
        "name": "timeseries_ig_summary",
        "category": "timeseries",
        "description": "Internal gains summary plots (all scenarios)",
        "enabled": True
    },

    # ===== TES Operation Plots =====
    {
        "name": "tes_full_year",
        "category": "tes",
        "description": "TES operation plots - Full year",
        "enabled": True
    },
    {
        "name": "tes_winter_week",
        "category": "tes",
        "description": "TES operation plots - Winter week",
        "enabled": True
    },
    {
        "name": "tes_summer_week",
        "category": "tes",
        "description": "TES operation plots - Summer week",
        "enabled": False
    },

    # ===== Peakshaving Plots =====
    {
        "name": "peakshaving_wh_full_year",
        "category": "peakshaving",
        "description": "Waste heat peakshaving plots - Full year",
        "enabled": False
    },
    {
        "name": "peakshaving_wh_winter_week",
        "category": "peakshaving",
        "description": "Waste heat peakshaving plots - Winter week",
        "enabled": True
    },
    {
        "name": "peakshaving_wh_summer_week",
        "category": "peakshaving",
        "description": "Waste heat peakshaving plots - Summer week",
        "enabled": False
    },
    {
        "name": "peakshaving_wh_3day",
        "category": "peakshaving",
        "description": "Waste heat peakshaving plots - 3-day detail",
        "enabled": True
    },
    {
        "name": "peakshaving_cool_full_year",
        "category": "peakshaving",
        "description": "Cooling peakshaving plots - Full year",
        "enabled": False
    },
    {
        "name": "peakshaving_cool_winter_week",
        "category": "peakshaving",
        "description": "Cooling peakshaving plots - Winter week",
        "enabled": False
    },
    {
        "name": "peakshaving_cool_summer_week",
        "category": "peakshaving",
        "description": "Cooling peakshaving plots - Summer week",
        "enabled": False
    },

    # ===== KPI Plots =====
    {
        "name": "kpi_bars",
        "category": "kpi",
        "description": "KPI bar charts",
        "enabled": False
    },

    # ===== Bar Charts =====
    {
        "name": "bar_charts_all",
        "category": "bar_charts",
        "description": "General bar charts from CSV data",
        "enabled": False
    },
]


# =====================================
# Farben, Linienbreiten und Linienstile
# =====================================

# Extended color palette for all plots
COLORS = {
    # Main metrics
    "demand": "#af4d98",                    # Heating Demand (Purple/Pink)
    "district_heating": "#af4d98",          # Alias for Heating Demand
    "district_cooling": "#003554",          # Cooling Demand (Dark Blue)
    "surface_heat_storage": "#00a9d2",      # Total Surface Heat Storage Energy (Cyan)
    "aux": "#2ca02c",                       # Auxiliary Energy Demand (Green)

    # Base Case variants (lighter versions)
    "base_demand": "#cb8bbc",               # Base Case Heating Demand
    "base_district_cooling": "#597c90",     # Base Case Cooling Demand
    "base_surface_heat_storage": "#59c7e2", # Base Case Surface Heat Storage
    "base_aux": "#2ca02c",                  # Base Case Auxiliary Energy (Green)

    # Setpoints
    "heating_setpoint": "#d62728",          # Heating Setpoint (Red)
    "base_heating_setpoint": "#e47373",     # Base Case Heating Setpoint
    "cooling_setpoint": "#16a085",          # Cooling Setpoint (Dark Teal/Petrol)
    "base_cooling_setpoint": "#45b39d",     # Base Case Cooling Setpoint (Light Teal/Petrol)

    # Other metrics
    "internal_gains": "#b6ce44",            # Total Production Internal Gains (Yellow-Green)
    "outdoor_temp": "#1f77b4",              # Outdoor Temperature (Blue)
    "waste_heat": "#7a6c5d",                # Waste Heat (Brown)
    "zone_temp": "#9467bd",                 # Zone Air Temperature (Purple)
    "storage_flow": "#000000",              # Storage Flow (Black) - maximum distinguishability
    "storage_state": "#ff7f0e",             # Storage State (Orange)
    "peak_time": "#ff0000",                 # Peak Time (Red)
    "weekly_clip": "#8c564b",               # Weekly Clip Level (Brown)
    "peak_marker": "#ff0000",               # Red for peak markers

    # TES specific colors
    "use_direct": "#f1c40f",                # Yellow - Direct use
    "charge": "#1f77b4",                    # Blue - Charging
    "discharge": "#ff7f0e",                 # Orange - Discharging
    "standing_loss": "#8c564b",             # Brown - Standing loss
}

# Line widths for all plots
LINE_WIDTHS = {
    # Main metrics - thicker lines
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

    # Base Case - thinner lines
    "base_demand": 2,
    "base_district_cooling": 2,
    "base_surface_heat_storage": 2,
    "base_aux": 2,
    "base_heating_setpoint": 2,
    "base_cooling_setpoint": 2,

    # Setpoints and temperatures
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

# Line styles for all plots
LINE_STYLES = {
    # Solid lines (solid = None)
    "demand": None,
    "district_heating": None,
    "district_cooling": None,
    "surface_heat_storage": None,
    "aux": None,
    "internal_gains": None,
    "waste_heat": None,
    "storage_flow": None,
    "storage_state": None,
    "use_direct": None,
    "charge": None,
    "discharge": None,
    "standing_loss": None,

    # Dashed lines (dash)
    "base_demand": "dash",
    "base_district_cooling": "dash",
    "base_surface_heat_storage": "dash",
    "base_aux": "dash",
    "outdoor_temp": "dash",
    "weekly_clip": "dash",

    # Dash-dot lines (dashdot)
    "heating_setpoint": "dashdot",
    "base_heating_setpoint": "dashdot",
    "cooling_setpoint": "dashdot",
    "base_cooling_setpoint": "dashdot",

    # Dotted lines (dot)
    "zone_temp": "dot",
}

# Color palette for scenario comparisons (well distinguishable)
SCENARIO_COLORS = [
    "#af4d98",  # Purple/Pink
    "#003554",  # Dark Blue
    "#00a9d2",  # Cyan
    "#ff0000",  # Red
    "#d62728",  # Red
    "#ff7f0e",  # Orange
    "#9467bd",  # Purple
    "#8c564b",  # Brown
    "#e377c2",  # Pink
    "#7f7f7f",  # Gray
]


# =====================================
# Configuration Functions
# =====================================


def get_legend_config():
    """
    Returns the legend configuration.

    Returns:
        bool: True if legends should be displayed, False otherwise
    """
    return SHOW_LEGENDS


def get_title_config():
    """
    Returns the title configuration.

    Returns:
        bool: True if titles should be displayed, False otherwise
    """
    return SHOW_TITLES


def get_output_format():
    """
    Returns the output format for plots.

    Returns:
        str: 'html' for HTML output (interactive)
    """
    return 'html'  # HTML format only


def is_plot_enabled(plot_name: str) -> bool:
    """
    Checks if a specific plot type is enabled.

    Args:
        plot_name: Name of the plot type (e.g., "timeseries_wh_full_year")

    Returns:
        bool: True if the plot is enabled, False otherwise
    """
    for plot_type in PLOT_TYPES:
        if plot_type["name"] == plot_name:
            return plot_type.get("enabled", True)
    # If the plot type is not found, it is enabled by default
    return True


def get_enabled_plots(category: str = None) -> list:
    """
    Returns a list of all enabled plot types.

    Args:
        category: Optional - Filter by category (e.g., "timeseries", "tes", "peakshaving")

    Returns:
        list: List of enabled plot types
    """
    enabled = [p for p in PLOT_TYPES if p.get("enabled", True)]

    if category:
        enabled = [p for p in enabled if p.get("category") == category]

    return enabled


def get_disabled_plots(category: str = None) -> list:
    """
    Returns a list of all disabled plot types.

    Args:
        category: Optional - Filter by category

    Returns:
        list: List of disabled plot types
    """
    disabled = [p for p in PLOT_TYPES if not p.get("enabled", True)]

    if category:
        disabled = [p for p in disabled if p.get("category") == category]

    return disabled


def print_plot_status():
    """
    Prints an overview of the status of all plot types.
    """
    logger.info("\n" + "="*80)
    logger.info("PLOT CONFIGURATION STATUS")
    logger.info("="*80)

    categories = set(p.get("category", "other") for p in PLOT_TYPES)

    for cat in sorted(categories):
        plots = [p for p in PLOT_TYPES if p.get("category") == cat]
        enabled = [p for p in plots if p.get("enabled", True)]
        disabled = [p for p in plots if not p.get("enabled", True)]

        logger.info(f"\n{cat.upper()}:")
        logger.info(f"  Total: {len(plots)} | Enabled: {len(enabled)} | Disabled: {len(disabled)}")

        if disabled:
            disabled_names = [p["name"] for p in disabled]
            logger.info(f"  Disabled plots: {', '.join(disabled_names)}")

    logger.info("\n" + "="*80)


def set_legend_visibility(show: bool):
    """
    Sets the global legend visibility.

    Args:
        show: True to show legends, False to hide them
    """
    global SHOW_LEGENDS
    SHOW_LEGENDS = show
    logger.info(f"[CONFIG] Legend display: {'ON' if show else 'OFF'}")


def set_title_visibility(show: bool):
    """
    Sets the global title visibility.

    Args:
        show: True to show titles, False to hide them
    """
    global SHOW_TITLES
    SHOW_TITLES = show
    logger.info(f"[CONFIG] Title display: {'ON' if show else 'OFF'}")


def set_output_format(format: str):
    """
    Sets the output format for plots.

    Args:
        format: 'html', 'pdf', or 'svg' for the output format
    """
    global OUTPUT_FORMAT
    if format.lower() not in ['html', 'pdf', 'svg']:
        raise ValueError("Format must be 'html', 'pdf', or 'svg'")
    OUTPUT_FORMAT = format.lower()
    logger.info(f"[CONFIG] Output format: {OUTPUT_FORMAT.upper()}")


# Helper function for easy usage
def configure_plots(show_legends: bool = True, show_titles: bool = False, output_format: str = None, print_status: bool = False):
    """
    Configures global plot settings.

    Args:
        show_legends: True to show legends, False to hide them
        show_titles: True to show titles, False to hide them
        output_format: 'html', 'pdf', or 'svg' for the output format
        print_status: True to display a status overview of plot types

    Example:
        # Hide legends for papers, PDF output
        configure_plots(show_legends=False, output_format='pdf')

        # Show legends and titles, SVG output
        configure_plots(show_legends=True, show_titles=True, output_format='svg')

        # With status overview
        configure_plots(show_legends=False, output_format='pdf', print_status=True)
    """
    set_legend_visibility(show_legends)
    set_title_visibility(show_titles)
    if output_format is not None:
        set_output_format(output_format)

    if print_status:
        print_plot_status()

