"""Processes waste heat data for demand response scenarios.

This module handles the extraction and processing of waste heat data from CSV files,
making it available for DR strategy decisions.
"""

import os
import pandas as pd

__author__ = "Sonja Herzogenrath"
__contact___ = "herzogenrath@e3d.rwth.aachen.de"
__copyright__ = "(c)2024-2025, E3D - Institute of Energy Efficiency and Sustainable Building, RWTH Aachen University"
__version__ = "0.2"
__ai_assistance__ = "Developed with assistance from GitHub Copilot (AI model: Claude Sonnet 4.5) for code refactoring, modularization, documentation, and best practices implementation"

import logging

logger = logging.getLogger(__name__)



class WasteHeatProcessor:
    """Processes waste heat data for demand response scenarios.

    This class reads waste heat data from CSV files and provides methods to access
    waste heat availability at specific timesteps.

    Attributes:
        idf_name (str): Name of the IDF file (without extension).
        waste_heat_heating_csv (str): Path to heating waste heat CSV file.
        waste_heat_cooling_csv (str): Path to cooling waste heat CSV file.
        waste_heat_heating_df (pd.DataFrame): DataFrame containing heating waste heat data.
        waste_heat_cooling_df (pd.DataFrame): DataFrame containing cooling waste heat data.
    """

    def __init__(self, idf_name: str, waste_heat_heating_csv: str = None,
                 waste_heat_cooling_csv: str = None, auto_load: bool = True):
        """Initialize the WasteHeatProcessor.

        Args:
            idf_name (str): Name of the IDF file (without extension).
            waste_heat_heating_csv (str, optional): Path to heating waste heat CSV.
            waste_heat_cooling_csv (str, optional): Path to cooling waste heat CSV.
            auto_load (bool): Automatically load data on initialization (default: True).
        """
        self.idf_name = idf_name
        self.waste_heat_heating_csv = waste_heat_heating_csv
        self.waste_heat_cooling_csv = waste_heat_cooling_csv
        self.waste_heat_heating_df = None
        self.waste_heat_cooling_df = None

        # Auto-load data if paths are provided
        if auto_load:
            if waste_heat_heating_csv:
                try:
                    self.load_waste_heat_data('heating')
                except Exception as e:
                    logger.warning(f" Failed to auto-load heating waste heat data: {e}")

            if waste_heat_cooling_csv:
                try:
                    self.load_waste_heat_data('cooling')
                except Exception as e:
                    logger.warning(f" Failed to auto-load cooling waste heat data: {e}")

    def load_waste_heat_data(self, heat_type: str) -> pd.DataFrame:
        """Load waste heat data from CSV file.

        Args:
            heat_type (str): Either 'heating' or 'cooling'.

        Returns:
            pd.DataFrame: DataFrame containing waste heat data.

        Raises:
            ValueError: If heat_type is invalid or CSV path not provided.
            FileNotFoundError: If the waste heat CSV file is not found.
        """
        if heat_type == 'heating':
            csv_path = self.waste_heat_heating_csv
        elif heat_type == 'cooling':
            csv_path = self.waste_heat_cooling_csv
        else:
            raise ValueError(f"Invalid heat_type: {heat_type}. Must be 'heating' or 'cooling'.")

        if csv_path is None:
            raise ValueError(f"No {heat_type} waste heat CSV path provided.")

        if not os.path.exists(csv_path):
            raise FileNotFoundError(
                f"[ERROR] The {heat_type} waste heat file was not found at: {csv_path}"
            )

        df = pd.read_csv(csv_path)

        # Validate required columns - be flexible with column names
        # Accept "Waste Heat [kWh]" or any column with "Waste Heat" in it
        waste_heat_cols = [col for col in df.columns if 'Waste Heat' in col and 'kWh' in col]

        if not waste_heat_cols:
            # Try without kWh
            waste_heat_cols = [col for col in df.columns if 'Waste Heat' in col or 'waste heat' in col.lower()]

        if not waste_heat_cols:
            raise ValueError(
                f"[ERROR] No 'Waste Heat' column found in {csv_path}. "
                f"Available columns: {list(df.columns)}"
            )

        # Use the first matching column
        waste_heat_col = waste_heat_cols[0]

        # Rename to standardized name if needed
        if waste_heat_col != "Waste Heat [kWh]":
            df = df.rename(columns={waste_heat_col: "Waste Heat [kWh]"})
            logger.info(f" Renamed column '{waste_heat_col}' to 'Waste Heat [kWh]'")

        # Add Hour column if not present (needed for timestep lookup)
        if 'Hour' not in df.columns:
            df['Hour'] = range(1, len(df) + 1)

        # Store in appropriate attribute
        if heat_type == 'heating':
            self.waste_heat_heating_df = df
        else:
            self.waste_heat_cooling_df = df

        logger.info(f" {heat_type.capitalize()} waste heat data loaded from {csv_path} ({len(df)} rows)")
        return df

    def get_waste_heat_at_timestep(self, timestep: int, heat_type: str) -> float:
        """Get waste heat value at a specific timestep.

        Args:
            timestep (int): Timestep index (0-based).
            heat_type (str): Either 'heating' or 'cooling'.

        Returns:
            float: Waste heat in kWh at the specified timestep.

        Raises:
            ValueError: If waste heat data has not been loaded yet.
            IndexError: If timestep is out of range.
        """
        if heat_type == 'heating':
            df = self.waste_heat_heating_df
        elif heat_type == 'cooling':
            df = self.waste_heat_cooling_df
        else:
            raise ValueError(f"Invalid heat_type: {heat_type}")

        if df is None:
            raise ValueError(
                f"[ERROR] {heat_type.capitalize()} waste heat data not loaded. "
                f"Call load_waste_heat_data('{heat_type}') first."
            )

        return df.iloc[timestep]["Waste Heat [kWh]"]

    def has_heating_data(self) -> bool:
        """Check if heating waste heat data is loaded."""
        return self.waste_heat_heating_df is not None

    def has_cooling_data(self) -> bool:
        """Check if cooling waste heat data is loaded."""
        return self.waste_heat_cooling_df is not None

