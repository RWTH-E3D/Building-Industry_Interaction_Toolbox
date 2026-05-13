"""Internal Gains KPI calculations.

This module provides functions for calculating KPIs specific to
internal gains demand response scenarios.
"""

import pandas as pd
from src.utils.eplus_simulation._read_html_eplusout import _read_html_eplusout
from src.utils.data_handling._unit_converter import _convert_gj_to_kwh, _convert_j_to_kwh


__author__ = "Sonja Herzogenrath"
__contact__ = "herzogenrath@e3d.rwth-aachen.de"
__copyright__ = "(c)2024-2025, E3D - RWTH Aachen University"
__version__ = "0.2"
__ai_assistance__ = "Developed with assistance from GitHub Copilot (AI model: Claude Sonnet 4.5) for code refactoring, modularization, documentation, and best practices implementation"


def calculate_internal_gains_kpis(
    scenario_htm: str,
    scenario_eplusout: str
) -> dict:
    """Calculate internal gains KPIs from EnergyPlus outputs.

    Args:
        scenario_htm: Path to the EnergyPlus output HTML report.
        scenario_eplusout: Path to the EnergyPlus output CSV file.

    Returns:
        Dictionary with internal gains KPIs containing:
        - total_energy_consumption: Total energy consumption in kWh
        - total_heating_energy: Total heating energy in kWh
        - total_cooling_energy: Total cooling energy in kWh
        - time_not_comfortable: Time not comfortable in hours
        - peak_heating_demand: Peak heating demand in kW
        - peak_cooling_demand: Peak cooling demand in kW
        - surface_heat_storage_energy: Surface heat storage energy in kWh
    """
    # Read HTML tables
    end_uses_table = _convert_gj_to_kwh(
        _read_html_eplusout(scenario_htm, 3, "end_uses")
    )
    site_and_source_energy_table = _convert_gj_to_kwh(
        _read_html_eplusout(scenario_htm, 0, "site_and_source_energy")
    )
    comfort_and_setpoint_not_met_summary_table = _read_html_eplusout(
        scenario_htm, 12, "comfort_and_setpoint_not_met_summary"
    )

    peak_demand_table = _read_html_eplusout(
        scenario_htm, 20, "peak_demand_end_uses"
    )

    # Read CSV output for timeseries data
    eplusout_df = pd.read_csv(scenario_eplusout, header=0)

    # Calculate surface heat storage
    surface_heat_storage_columns = [
        col for col in eplusout_df.columns
        if "Surface Heat Storage Energy" in col
    ]

    surface_heat_storage_energy = 0.0
    if surface_heat_storage_columns:
        surface_heat_storage_j = eplusout_df[surface_heat_storage_columns].sum(axis=1)
        surface_heat_storage_kwh = _convert_j_to_kwh(
            pd.DataFrame(surface_heat_storage_j, columns=["Total"])
        ).iloc[:, 0]
        surface_heat_storage_energy = surface_heat_storage_kwh.sum()

    return {
        "total_energy_consumption": site_and_source_energy_table.iloc[0, 1],
        "total_heating_energy": end_uses_table.iloc[-1, 12],
        "total_cooling_energy": end_uses_table.iloc[-1, 11],
        "time_not_comfortable": comfort_and_setpoint_not_met_summary_table.iloc[-1, 1],
        "peak_heating_demand": peak_demand_table.iloc[-1, 12]/1000, # kW
        "peak_cooling_demand": peak_demand_table.iloc[-1, 11]/1000, # kW
        "surface_heat_storage_energy": surface_heat_storage_energy,
    }


def create_internal_gains_scenario_row(
    scenario_name: str,
    ig_kpis: dict
) -> dict:
    """Create a scenario row dictionary for internal gains results.

    Args:
        scenario_name: Name of the scenario.
        ig_kpis: Dictionary of internal gains KPIs.

    Returns:
        Dictionary formatted as a scenario row for DataFrame.
    """
    return {
        "Scenario": scenario_name,
        "Total energy consumption [kWh]": ig_kpis["total_energy_consumption"],
        "Total heating energy [kWh]": ig_kpis["total_heating_energy"],
        "Total cooling energy [kWh]": ig_kpis["total_cooling_energy"],
        "Time Not Comfortable [h]": ig_kpis["time_not_comfortable"],
        "Peak Heating Demand [kW]": ig_kpis["peak_heating_demand"],
        "Peak Cooling Demand [kW]": ig_kpis["peak_cooling_demand"],
        "Surface Heat Storage Energy [kWh]": ig_kpis["surface_heat_storage_energy"],
    }

