"""Manages loading, modifying, and saving of temperature setpoints for demand response scenarios.

This module provides a centralized interface for handling setpoint schedules used in
EnergyPlus simulations, reducing code duplication across different scenario types.
"""

import os
import pandas as pd

__author__ = "Sonja Herzogenrath"
__contact__ = "herzogenrath@e3d.rwth-aachen.de"
__copyright__ = "(c)2024-2025, E3D - RWTH Aachen University"
__version__ = "0.2"
__ai_assistance__ = "Developed with assistance from GitHub Copilot (AI model: Claude Sonnet 4.5) for code refactoring, modularization, documentation, and best practices implementation"


import logging

logger = logging.getLogger(__name__)



class SetpointManager:
    """Manages setpoint modifications for different DR strategies.

    This class handles the loading of existing setpoint schedules from CSV files,
    applies modification functions based on strategy requirements, and saves the
    modified schedules for use in EnergyPlus simulations.

    Attributes:
        idf_name (str): Name of the IDF file (without extension).
        idf_path (str): Path to the IDF file directory.
        assignment_csv (pd.DataFrame): DataFrame containing zone-to-setpoint mappings.
        setpoint_data (dict): Dictionary mapping zone names to setpoint DataFrames.
    """

    def __init__(self, idf_name: str, idf_path: str, assignment_csv: pd.DataFrame = None):
        """Initialize the SetpointManager.

        Args:
            idf_name (str): Name of the IDF file (without extension).
            idf_path (str): Path to the IDF file directory.
            assignment_csv (pd.DataFrame, optional): DataFrame containing zone assignments.
        """
        self.idf_name = idf_name
        self.idf_path = idf_path
        self.assignment_csv = assignment_csv
        self.setpoint_data = {}

    def load_setpoints(self, schedule_type: str) -> dict:
        """Load heating or cooling setpoint CSVs for all zones.

        Args:
            schedule_type (str): Either 'Heating' or 'Cooling'.

        Returns:
            dict: Dictionary mapping zone names to setpoint DataFrames.

        Raises:
            ValueError: If assignment_csv is not set or schedule_type is invalid.
        """
        if self.assignment_csv is None:
            raise ValueError("[ERROR] Assignment data must be set before loading setpoints.")

        if schedule_type not in ["Heating", "Cooling"]:
            raise ValueError(f"[ERROR] Invalid schedule_type: {schedule_type}. Must be 'Heating' or 'Cooling'.")

        self.setpoint_data = {}
        column_name = f"{schedule_type}_Setpoint_CSV"

        for _, row in self.assignment_csv.iterrows():
            zone_name = row["Zone"]
            setpoint_file = row[column_name]
            setpoint_file_path = os.path.join(self.idf_path, setpoint_file)

            if os.path.exists(setpoint_file_path):
                # Load and convert to float to avoid dtype incompatibility warnings
                df = pd.read_csv(setpoint_file_path, header=None)
                df[0] = df[0].astype(float)
                self.setpoint_data[zone_name] = df
                logger.info(f" Setpoint CSV for Zone '{zone_name}' loaded from {setpoint_file}.")
            else:
                logger.warning(f" Setpoint file for Zone '{zone_name}' not found: {setpoint_file}")

        return self.setpoint_data

    def modify_setpoints(self, modifier_func, *args, **kwargs) -> dict:
        """Apply modification function to all loaded setpoints.

        Args:
            modifier_func (callable): Function that takes (zone_name, data, timestep, *args, **kwargs)
                                     and returns the modified temperature delta.
            *args: Additional positional arguments passed to modifier_func.
            **kwargs: Additional keyword arguments passed to modifier_func.

        Returns:
            dict: Dictionary of modified setpoint DataFrames.
        """
        modified = {}

        for zone_name, data in self.setpoint_data.items():
            modified[zone_name] = data.copy()
            # Ensure data is float to avoid dtype incompatibility warnings
            modified[zone_name] = modified[zone_name].astype(float)

            for timestep in range(len(data)):
                delta_t = modifier_func(zone_name, data, timestep, *args, **kwargs)
                modified[zone_name].iloc[timestep, 0] += delta_t

        return modified

    def save_modified_setpoints(self, modified_data: dict, strategy_name: str,
                                schedule_type: str) -> dict:
        """Save modified setpoints to CSV files.

        Args:
            modified_data (dict): Dictionary of modified setpoint DataFrames.
            strategy_name (str): Name of the DR strategy (e.g., 'IG1', 'WH1_heat').
            schedule_type (str): Either 'Heating' or 'Cooling'.

        Returns:
            dict: Dictionary mapping zone names to absolute file paths of saved CSVs.
        """
        new_files = {}

        for zone_name, data in modified_data.items():
            # Create file path
            filename = f"{zone_name}_{schedule_type}_setpoint_{strategy_name}.csv"
            relative_path = f"../models/single_building_scenario_storage/setpoint_scenarios/{filename}"
            file_path = os.path.abspath(relative_path)

            # Ensure directory exists
            os.makedirs(os.path.dirname(file_path), exist_ok=True)

            # Save CSV
            data.to_csv(file_path, header=None, index=False)
            logger.info(f" Modified {schedule_type.lower()} setpoint CSV for Zone '{zone_name}' saved at {file_path}.")

            new_files[zone_name] = file_path

        return new_files

    def assign_schedules_to_idf(self, idf_model, new_setpoint_files: dict,
                               strategy_name: str, schedule_type: str) -> None:
        """Assign new schedule files to the IDF model.

        Args:
            idf_model: EnergyPlus IDF model object.
            new_setpoint_files (dict): Dictionary mapping zone names to setpoint file paths.
            strategy_name (str): Name of the DR strategy.
            schedule_type (str): Either 'Heating' or 'Cooling'.
        """
        for zone_name, setpoint_file_path in new_setpoint_files.items():
            schedule_name = f"{zone_name}_{schedule_type}_Setpoint_Schedule_{strategy_name}"

            # Create new Schedule:File object
            schedule = idf_model.newidfobject("SCHEDULE:FILE")
            schedule.Name = schedule_name
            schedule.Schedule_Type_Limits_Name = "Temperature"
            schedule.File_Name = setpoint_file_path
            schedule.Column_Number = 1
            schedule.Rows_to_Skip_at_Top = 0
            schedule.Number_of_Hours_of_Data = 8760
            schedule.Minutes_per_Item = 60

            # Find matching ZoneControl:Thermostat
            control_1_name = None
            for zone_control in idf_model.idfobjects["ZONECONTROL:THERMOSTAT"]:
                if zone_control.Zone_or_ZoneList_Name == zone_name:
                    control_1_name = zone_control.Control_1_Name
                    break

            if not control_1_name:
                logger.warning(f" No ZoneControl:Thermostat found for Zone '{zone_name}'.")
                continue

            # Assign new schedule to ThermostatSetpoint:DualSetpoint
            setpoint_attr = (
                "Cooling_Setpoint_Temperature_Schedule_Name"
                if schedule_type == "Cooling"
                else "Heating_Setpoint_Temperature_Schedule_Name"
            )

            for setpoint in idf_model.idfobjects["THERMOSTATSETPOINT:DUALSETPOINT"]:
                if setpoint.Name == control_1_name:
                    setattr(setpoint, setpoint_attr, schedule_name)
                    logger.info(f" {schedule_type} setpoint schedule assigned for Zone '{zone_name}'.")
                    break
            else:
                logger.warning(f" No ThermostatSetpoint:DualSetpoint found for control '{control_1_name}'.")

