"""Scenario row creation for waste heat scenarios.

This module provides functions for creating scenario result rows
with calculated KPIs and percentages.
"""

__author__ = "Sonja Herzogenrath"
__contact__ = "herzogenrath@e3d.rwth-aachen.de"
__copyright__ = "(c)2024-2025, E3D - RWTH Aachen University"
__ai_assistance__ = "Developed with assistance from GitHub Copilot (AI model: Claude Sonnet 4.5) for code refactoring, modularization, documentation, and best practices implementation"


def create_whref_heat_scenario_row(
    scenario_name: str,
    wh_heating_kpis: dict,
    total_cooling_energy: float,
    total_energy_consumption: float,
    total_heating_energy: float,
    total_waste_heat_heating: float,
    time_not_comfortable: float
) -> dict:
    """Create scenario row for waste heat heating scenario.

    Args:
        scenario_name: Base scenario name.
        wh_heating_kpis: Waste heat heating KPIs dictionary.
        total_cooling_energy: Total cooling energy in kWh.
        total_energy_consumption: Total energy consumption in kWh.
        total_heating_energy: Total heating energy in kWh.
        total_waste_heat_heating: Total waste heat available for heating in kWh.
        time_not_comfortable: Time not comfortable in hours.

    Returns:
        Dictionary with scenario row data.
    """
    return {
        "Scenario": f"{scenario_name}_WH_R_heat",
        "Total energy consumption [kWh]": wh_heating_kpis["total_energy_with_waste_heat"],
        "Total heating energy [kWh]": wh_heating_kpis["total_heating_with_waste_heat"],
        "Total cooling energy [kWh]": total_cooling_energy,
        "Total Waste heat used [kWh]": wh_heating_kpis["total_waste_heat_used"],
        "Total waste heat unused [kWh]": wh_heating_kpis["total_waste_heat_unused"],
        "Percentage of waste heat in facility total energy mix [%]": (
            wh_heating_kpis["total_waste_heat_used"] / total_energy_consumption
        ) * 100,
        "Percentage of waste heat in facility energy need for heating [%]": (
            wh_heating_kpis["total_waste_heat_used"] / total_heating_energy
        ) * 100,
        "Percentage of waste heat in facility energy need for cooling [%]": 0,
        "Percentage of waste heat unused [%]": (
            wh_heating_kpis["total_waste_heat_unused"] / total_waste_heat_heating
        ) * 100,
        "Percentage of waste heat used [%]": (
            1 - (wh_heating_kpis["total_waste_heat_unused"] / total_waste_heat_heating)
        ) * 100,
        "Time Not Comfortable Based on Simple ASHRAE 55-2004 [h]": time_not_comfortable,
    }


def create_whref_cool_scenario_row(
    scenario_name: str,
    wh_cooling_kpis: dict,
    total_heating_energy: float,
    total_energy_consumption: float,
    total_cooling_energy: float,
    total_waste_heat_cooling: float,
    time_not_comfortable: float
) -> dict:
    """Create scenario row for waste heat cooling scenario.

    Args:
        scenario_name: Base scenario name.
        wh_cooling_kpis: Waste heat cooling KPIs dictionary.
        total_heating_energy: Total heating energy in kWh.
        total_energy_consumption: Total energy consumption in kWh.
        total_cooling_energy: Total cooling energy in kWh.
        total_waste_heat_cooling: Total waste heat available for cooling in kWh.
        time_not_comfortable: Time not comfortable in hours.

    Returns:
        Dictionary with scenario row data.
    """
    return {
        "Scenario": f"{scenario_name}_WH_R_cool",
        "Total energy consumption [kWh]": wh_cooling_kpis["total_energy_with_waste_heat"],
        "Total heating energy [kWh]": total_heating_energy,
        "Total cooling energy [kWh]": wh_cooling_kpis["total_cooling_with_waste_heat"],
        "Total Waste heat used [kWh]": wh_cooling_kpis["total_waste_heat_used"],
        "Total waste heat unused [kWh]": wh_cooling_kpis["total_waste_heat_unused"],
        "Percentage of waste heat in facility total energy mix [%]": (
            wh_cooling_kpis["total_waste_heat_used"] / total_energy_consumption
        ) * 100,
        "Percentage of waste heat in facility energy need for heating [%]": 0,
        "Percentage of waste heat in facility energy need for cooling [%]": (
            wh_cooling_kpis["total_waste_heat_used"] / total_cooling_energy
        ) * 100,
        "Percentage of waste heat unused [%]": (
            wh_cooling_kpis["total_waste_heat_unused"] / total_waste_heat_cooling
        ) * 100,
        "Percentage of waste heat used [%]": (
            1 - (wh_cooling_kpis["total_waste_heat_unused"] / total_waste_heat_cooling)
        ) * 100,
        "Time Not Comfortable Based on Simple ASHRAE 55-2004 [h]": time_not_comfortable,
    }

