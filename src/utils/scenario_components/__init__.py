"""Scenario components for modular demand response analysis.

This package contains reusable components for building energy scenario analysis:
- SetpointManager: Handles loading, modification, and saving of setpoints
- InternalGainsProcessor: Processes internal gains data from production equipment
- WasteHeatProcessor: Processes waste heat data for heating/cooling scenarios
- Strategy classes: Implements different DR strategies
- Peak calculator: Utilities for weekly peak demand identification
"""

from .setpoint_manager import SetpointManager
from .internal_gains_processor import InternalGainsProcessor
from .waste_heat_processor import WasteHeatProcessor
from .peak_calculator import calculate_weekly_peak_mask, estimate_load_coefficient, save_peak_analysis

__all__ = [
    'SetpointManager',
    'InternalGainsProcessor',
    'WasteHeatProcessor',
    'calculate_weekly_peak_mask',
    'estimate_load_coefficient',
    'save_peak_analysis',
]

