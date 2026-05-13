"""Processes internal gains data from production equipment for demand response scenarios.

This module handles the extraction, aggregation, and processing of internal gains
data from EnergyPlus simulation outputs, making it available for DR strategy decisions.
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



class InternalGainsProcessor:
    """Processes and extracts internal gains from production equipment.

    This class reads EnergyPlus simulation output files and extracts internal gains
    data from specified production equipment, providing time-series data for use
    in demand response strategies.

    Attributes:
        idf_name (str): Name of the IDF file (without extension).
        production_equipment (list): List of equipment dictionaries with 'description', 'type', 'zone'.
        internal_gains_df (pd.DataFrame): DataFrame containing processed internal gains data.
    """

    def __init__(self, idf_name: str, production_equipment: list):
        """Initialize the InternalGainsProcessor.

        Args:
            idf_name (str): Name of the IDF file (without extension).
            production_equipment (list): List of equipment dictionaries defining production zones.
        """
        self.idf_name = idf_name
        self.production_equipment = production_equipment
        self.internal_gains_df = None

    def load_and_process_base_simulation(self) -> pd.DataFrame:
        """Load and process internal gains from base simulation eplusout.csv.

        Returns:
            pd.DataFrame: DataFrame with columns ['Date/Time', 'Total_Production_Internal_Gains [kWh]'].

        Raises:
            FileNotFoundError: If the eplusout.csv file is not found.
            ValueError: If required columns are missing or no matching equipment found.
        """
        base_eplusout_file = os.path.join(
            "../models/single_building_scenario_storage/eplus_output_files",
            self.idf_name,
            "eplusout.csv",
        )

        if not os.path.exists(base_eplusout_file):
            raise FileNotFoundError(
                f"[ERROR] The internal gains file was not found at: {base_eplusout_file}"
            )

        # Load CSV and validate its structure
        base_eplusout_df = pd.read_csv(base_eplusout_file)

        if "Date/Time" not in base_eplusout_df.columns:
            raise ValueError(
                "[ERROR] Missing required 'Date/Time' column in the internal gains file."
            )

        # Build list of relevant column names based on production equipment
        relevant_columns = [
            f"{equipment['description']}:{equipment['type']} Total Heating Energy [J](Hourly)"
            for equipment in self.production_equipment
        ]

        # Filter for relevant columns present in the DataFrame
        internal_gains_columns = [
            col for col in base_eplusout_df.columns if col in relevant_columns
        ]

        if not internal_gains_columns:
            raise ValueError(
                "[ERROR] No matching columns for specified production equipment found in eplusout.csv"
            )

        # Sum up the specified columns and add a new column for total internal gains
        base_eplusout_df["Total_Production_Internal_Gains [J](Hourly)"] = (
            base_eplusout_df[internal_gains_columns].sum(axis=1)
        )

        # Convert to kWh for easier processing
        base_eplusout_df["Total_Production_Internal_Gains [kWh]"] = (
            base_eplusout_df["Total_Production_Internal_Gains [J](Hourly)"] / 3.6e6
        )

        # Extract relevant data for setpoint modification
        self.internal_gains_df = base_eplusout_df[
            ["Date/Time", "Total_Production_Internal_Gains [kWh]"]
        ]

        return self.internal_gains_df

    def save_internal_gains_summary(self) -> str:
        """Save internal gains summary to CSV file.

        Returns:
            str: Path to the saved CSV file.

        Raises:
            ValueError: If internal gains data has not been loaded yet.
        """
        if self.internal_gains_df is None:
            raise ValueError(
                "[ERROR] Internal gains data not loaded. Call load_and_process_base_simulation() first."
            )

        # Define the output path for the CSV file
        output_path = f"../models/single_building_scenario_storage/internal_gains/{self.idf_name}_internal_gains_production_summary.csv"

        # Ensure directory exists
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)

        # Save the extracted DataFrame to a CSV file
        self.internal_gains_df.to_csv(output_path, index=False)
        logger.info(f" Internal gains production summary saved to {output_path}")

        return output_path

    def get_gains_at_timestep(self, timestep: int) -> float:
        """Get internal gains value at a specific timestep.

        Args:
            timestep (int): Timestep index (0-based).

        Returns:
            float: Internal gains in kWh at the specified timestep.

        Raises:
            ValueError: If internal gains data has not been loaded yet.
            IndexError: If timestep is out of range.
        """
        if self.internal_gains_df is None:
            raise ValueError(
                "[ERROR] Internal gains data not loaded. Call load_and_process_base_simulation() first."
            )

        return self.internal_gains_df.iloc[timestep]["Total_Production_Internal_Gains [kWh]"]

    def get_production_zones(self) -> list:
        """Extract unique production zone names from equipment list.

        Returns:
            list: List of unique zone names.
        """
        zones = [equipment['zone'] for equipment in self.production_equipment]
        return list(dict.fromkeys(zones))  # Deduplicate while preserving order

