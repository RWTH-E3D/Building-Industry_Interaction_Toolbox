"""
Plotting utilities for building analysis visualizations.

This package contains modules for creating various plots:
- plot_timeseries_single_building: Timeseries plots for waste heat and internal gains
- plot_peakshaving_single_building: Peakshaving analysis plots
- plot_tes_operation_single_building: TES operation plots
- plot_bar_charts_single_building: Bar chart visualizations
- plot_kpi_results: KPI result plots
- plotting: General plotting utilities
- visualize_results: Result visualization with diagrams
"""

from .visualize_results import Diagram, TimeseriesDiagram, save_figure
from .plot_timeseries_single_building import (
    create_wh_plot,
    create_ig_plot,
    create_wh_storage_plot,
    create_ig_storage_plot,
    process_wh_file,
    process_ig_file,
)
from .create_comprehensive_legend import (
    create_comprehensive_legend_ig,
    create_comprehensive_legend_wh,
)

__all__ = [
    "Diagram",
    "TimeseriesDiagram",
    "save_figure",
    "create_wh_plot",
    "create_ig_plot",
    "create_wh_storage_plot",
    "create_ig_storage_plot",
    "process_wh_file",
    "process_ig_file",
    "create_comprehensive_legend_ig",
    "create_comprehensive_legend_wh",
]

