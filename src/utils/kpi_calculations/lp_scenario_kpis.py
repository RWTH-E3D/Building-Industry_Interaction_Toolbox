"""LP (Linear Programming) scenario KPI calculations.

This module provides functions for calculating KPIs from
LP optimization scenarios with thermal energy storage.

IMPORTANT: The LP optimization (_lp_heating_scenario / _lp_cooling_scenario)
must be run BEFORE calling these functions. These functions only load
the pre-calculated LP results and compute KPIs from them.
"""

import pandas as pd
import os


__author__ = "Sonja Herzogenrath"
__contact__ = "herzogenrath@e3d.rwth-aachen.de"
__copyright__ = "(c)2024-2025, E3D - RWTH Aachen University"
__version__ = "0.2"
__ai_assistance__ = "Developed with assistance from GitHub Copilot (AI model: Claude Sonnet 4.5) for code refactoring, modularization, documentation, and best practices implementation"

import logging

logger = logging.getLogger(__name__)


def calculate_lp_heating_scenario(
    scenario_name: str,
    waste_heat_heating_df: pd.DataFrame,
    idf_name: str,
    timeseries_base_building_load_df: pd.DataFrame,
    storage_loss_frac_per_h: float,
    storage_capacity_kWh: float,
    charge_power_max: float,
    discharge_power_max: float,
    delta_T_K: float,
    total_energy_consumption: float,
    total_heating_energy: float,
    total_cooling_energy: float,
    total_waste_heat_heating: float,
    time_not_comfortable: float
) -> dict:
    """Calculate LP heating scenario KPIs from pre-computed LP results.

    IMPORTANT: This function expects that _lp_heating_scenario() has already
    been run and saved the dispatch CSV file. It will load that file and
    calculate KPIs from it.

    Args:
        scenario_name: Base scenario name.
        waste_heat_heating_df: Waste heat heating DataFrame.
        idf_name: IDF model name.
        timeseries_base_building_load_df: Timeseries building load DataFrame.
        storage_loss_frac_per_h: Storage loss fraction per hour.
        storage_capacity_kWh: Storage capacity in kWh.
        charge_power_max: Maximum charge power.
        discharge_power_max: Maximum discharge power.
        delta_T_K: Temperature difference in Kelvin.
        total_energy_consumption: Total energy consumption in kWh.
        total_heating_energy: Total heating energy in kWh.
        total_cooling_energy: Total cooling energy in kWh.
        total_waste_heat_heating: Total waste heat available for heating in kWh.
        time_not_comfortable: Time not comfortable in hours.

    Returns:
        Dictionary with LP heating scenario row data.
    """
    # Load pre-computed LP results
    results_dir = os.path.abspath(os.path.join(os.getcwd(), "..", "results/single_building_results"))
    dispatch_csv_path = os.path.join(results_dir, f"{idf_name}_WH3_heat_dispatch.csv")

    if not os.path.exists(dispatch_csv_path):
        logger.warning(f" LP dispatch file not found: {dispatch_csv_path}")
        logger.warning(f" Returning placeholder KPIs for {scenario_name}_WH3_heat")
        logger.warning(f" Make sure to run run_lp_optimization() before kpi_table_setup()")

        # Return placeholder row with zeros/NaN
        return {
            "Scenario": f"{scenario_name}_WH3_heat",
            "Total energy consumption [kWh]": "N/A",
            "Total heating energy [kWh]": "N/A",
            "Total cooling energy [kWh]": total_cooling_energy,
            "Total Waste heat used [kWh]": "N/A",
            "Total waste heat unused [kWh]": "N/A",
            "Percentage of waste heat in facility total energy mix [%]": "N/A",
            "Percentage of waste heat in facility energy need for heating [%]": "N/A",
            "Percentage of waste heat in facility energy need for cooling [%]": 0,
            "Percentage of waste heat unused [%]": "N/A",
            "Percentage of waste heat used [%]": "N/A",
            "Time Not Comfortable Based on Simple ASHRAE 55-2004 [h]": time_not_comfortable,
        }

    logger.info(f" Loading LP results from: {dispatch_csv_path}")

    try:
        lp_heating_scenario_df = pd.read_csv(dispatch_csv_path)

        heating_series = timeseries_base_building_load_df["DistrictHeatingWater:Facility [kWh](Hourly)"]
        heating_aux_lp = float(lp_heating_scenario_df["aux"].sum())
        waste_heat_used_lp = heating_series.sum() - heating_aux_lp
        waste_heat_used_lp = min(waste_heat_used_lp, total_waste_heat_heating)
        waste_heat_unused_lp = total_waste_heat_heating - waste_heat_used_lp
        total_energy_with_lp = (
            total_energy_consumption - total_heating_energy + heating_aux_lp
        )

        return {
            "Scenario": f"{scenario_name}_WH3_heat",
            "Total energy consumption [kWh]": total_energy_with_lp,
            "Total heating energy [kWh]": heating_aux_lp,
            "Total cooling energy [kWh]": total_cooling_energy,
            "Total Waste heat used [kWh]": waste_heat_used_lp,
            "Total waste heat unused [kWh]": waste_heat_unused_lp,
            "Percentage of waste heat in facility total energy mix [%]": (
                (waste_heat_used_lp / total_energy_consumption * 100)
                if total_energy_consumption else 0
            ),
            "Percentage of waste heat in facility energy need for heating [%]": (
                (waste_heat_used_lp / total_heating_energy * 100)
                if total_heating_energy else 0
            ),
            "Percentage of waste heat in facility energy need for cooling [%]": 0,
            "Percentage of waste heat unused [%]": (
                (waste_heat_unused_lp / total_waste_heat_heating * 100)
                if total_waste_heat_heating else 0
            ),
            "Percentage of waste heat used [%]": (
                (waste_heat_used_lp / total_waste_heat_heating * 100)
                if total_waste_heat_heating else 0
            ),
            "Time Not Comfortable Based on Simple ASHRAE 55-2004 [h]": time_not_comfortable,
        }
    except Exception as e:
        logger.error(f" Error loading LP results: {e}")
        logger.error(f" Returning placeholder KPIs for {scenario_name}_WH3_heat")

        return {
            "Scenario": f"{scenario_name}_WH3_heat",
            "Total energy consumption [kWh]": "ERROR",
            "Total heating energy [kWh]": "ERROR",
            "Total cooling energy [kWh]": total_cooling_energy,
            "Total Waste heat used [kWh]": "ERROR",
            "Total waste heat unused [kWh]": "ERROR",
            "Percentage of waste heat in facility total energy mix [%]": "ERROR",
            "Percentage of waste heat in facility energy need for heating [%]": "ERROR",
            "Percentage of waste heat in facility energy need for cooling [%]": 0,
            "Percentage of waste heat unused [%]": "ERROR",
            "Percentage of waste heat used [%]": "ERROR",
            "Time Not Comfortable Based on Simple ASHRAE 55-2004 [h]": time_not_comfortable,
        }


def calculate_lp_cooling_scenario(
    scenario_name: str,
    waste_heat_cooling_df: pd.DataFrame,
    idf_name: str,
    timeseries_base_building_load_df: pd.DataFrame,
    storage_loss_frac_per_h: float,
    storage_capacity_kWh: float,
    alpha_th_to_cool: float,
    charge_power_max: float,
    discharge_power_max: float,
    total_energy_consumption: float,
    total_heating_energy: float,
    total_cooling_energy: float,
    total_waste_heat_cooling: float,
    time_not_comfortable: float
) -> dict:
    """Calculate LP cooling scenario KPIs from pre-computed LP results.

    IMPORTANT: This function expects that _lp_cooling_scenario() has already
    been run and saved the dispatch CSV file. It will load that file and
    calculate KPIs from it.

    Args:
        scenario_name: Base scenario name.
        waste_heat_cooling_df: Waste heat cooling DataFrame.
        idf_name: IDF model name.
        timeseries_base_building_load_df: Timeseries building load DataFrame.
        storage_loss_frac_per_h: Storage loss fraction per hour.
        storage_capacity_kWh: Storage capacity in kWh.
        alpha_th_to_cool: Thermal to cooling conversion factor.
        charge_power_max: Maximum charge power.
        discharge_power_max: Maximum discharge power.
        total_energy_consumption: Total energy consumption in kWh.
        total_heating_energy: Total heating energy in kWh.
        total_cooling_energy: Total cooling energy in kWh.
        total_waste_heat_cooling: Total waste heat available for cooling in kWh.
        time_not_comfortable: Time not comfortable in hours.

    Returns:
        Dictionary with LP cooling scenario row data.
    """
    # Load pre-computed LP results
    results_dir = os.path.abspath(os.path.join(os.getcwd(), "..", "results/single_building_results"))
    dispatch_csv_path = os.path.join(results_dir, f"{idf_name}_WH3_cool_dispatch.csv")

    if not os.path.exists(dispatch_csv_path):
        logger.warning(f" LP dispatch file not found: {dispatch_csv_path}")
        logger.warning(f" Returning placeholder KPIs for {scenario_name}_WH3_cool")
        logger.warning(f" Make sure to run run_lp_optimization() before kpi_table_setup()")

        return {
            "Scenario": f"{scenario_name}_WH3_cool",
            "Total energy consumption [kWh]": "N/A",
            "Total heating energy [kWh]": total_heating_energy,
            "Total cooling energy [kWh]": "N/A",
            "Total Waste heat used [kWh]": "N/A",
            "Total waste heat unused [kWh]": "N/A",
            "Percentage of waste heat in facility total energy mix [%]": "N/A",
            "Percentage of waste heat in facility energy need for heating [%]": 0,
            "Percentage of waste heat in facility energy need for cooling [%]": "N/A",
            "Percentage of waste heat unused [%]": "N/A",
            "Percentage of waste heat used [%]": "N/A",
            "Time Not Comfortable Based on Simple ASHRAE 55-2004 [h]": time_not_comfortable,
        }

    logger.info(f" Loading LP cooling results from: {dispatch_csv_path}")

    try:
        lp_df_cool = pd.read_csv(dispatch_csv_path)

        cooling_aux_lp = float(lp_df_cool["aux_cool"].sum())
        waste_heat_used_lp_th = float(lp_df_cool["waste_heat_used_th"].sum())
        waste_heat_used_lp_th = min(waste_heat_used_lp_th, total_waste_heat_cooling)
        waste_heat_unused_lp_th = max(total_waste_heat_cooling - waste_heat_used_lp_th, 0.0)
        total_energy_with_lp_cooling = (
            total_energy_consumption - total_cooling_energy + cooling_aux_lp
        )

        return {
            "Scenario": f"{scenario_name}_WH3_cool",
            "Total energy consumption [kWh]": total_energy_with_lp_cooling,
            "Total heating energy [kWh]": total_heating_energy,
            "Total cooling energy [kWh]": cooling_aux_lp,
            "Total Waste heat used [kWh]": waste_heat_used_lp_th,
            "Total waste heat unused [kWh]": waste_heat_unused_lp_th,
            "Percentage of waste heat in facility total energy mix [%]": (
                (waste_heat_used_lp_th / total_energy_consumption * 100)
                if total_energy_consumption else 0
            ),
            "Percentage of waste heat in facility energy need for heating [%]": 0,
            "Percentage of waste heat in facility energy need for cooling [%]": (
                (waste_heat_used_lp_th / total_cooling_energy * 100)
                if total_cooling_energy else 0
            ),
            "Percentage of waste heat unused [%]": (
                (waste_heat_unused_lp_th / total_waste_heat_cooling * 100)
                if total_waste_heat_cooling else 0
            ),
            "Percentage of waste heat used [%]": (
                (waste_heat_used_lp_th / total_waste_heat_cooling * 100)
                if total_waste_heat_cooling else 0
            ),
            "Time Not Comfortable Based on Simple ASHRAE 55-2004 [h]": time_not_comfortable,
        }
    except Exception as e:
        logger.error(f" Error loading LP cooling results: {e}")
        logger.error(f" Returning placeholder KPIs for {scenario_name}_WH3_cool")

        return {
            "Scenario": f"{scenario_name}_WH3_cool",
            "Total energy consumption [kWh]": "ERROR",
            "Total heating energy [kWh]": total_heating_energy,
            "Total cooling energy [kWh]": "ERROR",
            "Total Waste heat used [kWh]": "ERROR",
            "Total waste heat unused [kWh]": "ERROR",
            "Percentage of waste heat in facility total energy mix [%]": "ERROR",
            "Percentage of waste heat in facility energy need for heating [%]": 0,
            "Percentage of waste heat in facility energy need for cooling [%]": "ERROR",
            "Percentage of waste heat unused [%]": "ERROR",
            "Percentage of waste heat used [%]": "ERROR",
            "Time Not Comfortable Based on Simple ASHRAE 55-2004 [h]": time_not_comfortable,
        }

