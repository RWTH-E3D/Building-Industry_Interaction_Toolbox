"""Base KPI calculations for building energy scenarios.

This module provides functions for calculating basic energy KPIs
from EnergyPlus simulation outputs.
"""

import pandas as pd
from src.utils.eplus_simulation._read_html_eplusout import _read_html_eplusout
from src.utils.data_handling._unit_converter import _convert_gj_to_kwh


__author__ = "Sonja Herzogenrath"
__contact__ = "herzogenrath@e3d.rwth-aachen.de"
__copyright__ = "(c)2024-2025, E3D - RWTH Aachen University"
__version__ = "0.2"
__ai_assistance__ = "Developed with assistance from GitHub Copilot (AI model: Claude Sonnet 4.5) for code refactoring, modularization, documentation, and best practices implementation"


def calculate_base_energy_kpis(
    scenario_htm: str,
    waste_heat_heating_df: pd.DataFrame | None = None,
    waste_heat_cooling_df: pd.DataFrame | None = None
) -> dict:
    """Calculate base energy KPIs from EnergyPlus HTML output.

    Args:
        scenario_htm: Path to the EnergyPlus output HTML report.
        waste_heat_heating_df: DataFrame with waste heat heating data (optional).
        waste_heat_cooling_df: DataFrame with waste heat cooling data (optional).

    Returns:
        Dictionary with base energy KPIs containing:
        - total_energy_consumption: Total energy consumption in kWh
        - total_heating_energy: Total heating energy in kWh
        - total_cooling_energy: Total cooling energy in kWh
        - time_not_comfortable: Time not comfortable in hours
        - total_waste_heat_heating: Total available waste heat for heating in kWh
        - total_waste_heat_cooling: Total available waste heat for cooling in kWh
    """
    end_uses_table = _convert_gj_to_kwh(
        _read_html_eplusout(scenario_htm, 3, "end_uses")
    )
    site_and_source_energy_table = _convert_gj_to_kwh(
        _read_html_eplusout(scenario_htm, 0, "site_and_source_energy")
    )
    comfort_and_setpoint_not_met_summary_table = _read_html_eplusout(
        scenario_htm, 12, "comfort_and_setpoint_not_met_summary"
    )

    total_waste_heat_heating = (
        waste_heat_heating_df.iloc[:, 1].sum()
        if waste_heat_heating_df is not None else 0
    )
    total_waste_heat_cooling = (
        waste_heat_cooling_df.iloc[:, 1].sum()
        if waste_heat_cooling_df is not None else 0
    )

    return {
        "total_energy_consumption": site_and_source_energy_table.iloc[0, 1],
        "total_heating_energy": end_uses_table.iloc[-1, 12],
        "total_cooling_energy": end_uses_table.iloc[-1, 11],
        "time_not_comfortable": comfort_and_setpoint_not_met_summary_table.iloc[-1, 1],
        "total_waste_heat_heating": total_waste_heat_heating,
        "total_waste_heat_cooling": total_waste_heat_cooling,
    }

