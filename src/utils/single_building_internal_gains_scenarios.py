"""Defines a class for analyzing internal gains in Demand Response scenarios.

This class processes internal gains from production as extracted from an EnergyPlus simulation.
It adjusts heating setpoints based on the presence of internal gains across different Demand Response scenarios
and calculates the resulting changes in energy consumption.
"""

import os
import logging

import pandas as pd
from eppy.modeleditor import IDF
from pathlib import Path

from src.utils import (
    _add_output_idf,
    _find_eplus_files,
    convert_relative_paths_in_csv,
)

# Use the new standalone heating scenario as base class
from src.utils.single_building_waste_heat_heating_scenarios import WasteHeatHeatingScenario

from src.utils.scenario_components import SetpointManager, InternalGainsProcessor
from src.utils.scenario_components.strategies.ig_strategies import get_strategy_instance
from src.utils.kpi_calculations import (
    calculate_internal_gains_kpis,
    create_internal_gains_scenario_row
)

logger = logging.getLogger(__name__)

__author__ = "Sonja Herzogenrath"
__contact___ = "herzogenrath@e3d.rwth.aachen.de"
__copyright__ = "(c)2024-2025, E3D - Institute of Energy Efficiency and Sustainable Building, RWTH Aachen University"
__version__ = "0.2"
__ai_assistance__ = "Developed with assistance from GitHub Copilot (AI model: Claude Sonnet 4.5) for code refactoring, modularization, documentation, and best practices implementation"


class InternalGainsScenarios(WasteHeatHeatingScenario):
    def __init__(
            self,
            idf_path: str,
            epw_path: str,
            idd_path: str,
            assignment_csv: str,
            production_equipment_dict: list,
    ) -> None:
        """Initializes an InternalGainsScenarios instance.

        Args:
            idf_path (str): Path to the EnergyPlus IDF file.
            epw_path (str): Path to the weather file (EPW format).
            idd_path (str): Path to the EnergyPlus data dictionary (IDD).
            assignment_csv (str): Path to the CSV file defining zone assignments.
            production_equipment_dict (list): List containing internal gains data
                                              for production equipment.

        Raises:
            FileNotFoundError: If any provided file path does not exist.
        """
        super().__init__(
            idf_path=idf_path,
            epw_path=epw_path,
            idd_path=idd_path,
            assignment_csv=assignment_csv,
            waste_heat_heating_csv=None,  # <- Internal Gains does not use waste heat
            target_zone=None,
            tes_heating_params=None,
            lp_heating_enabled=False
        )

        # Store assignment CSV path
        self.assignment_csv = assignment_csv

        # Store production equipment data as instance variable
        self.production_equipment = production_equipment_dict

        # Load and convert assignment CSV
        if assignment_csv:
            convert_relative_paths_in_csv(assignment_csv, assignment_csv)
            assignment_data = pd.read_csv(assignment_csv)
        else:
            assignment_data = None

        # Initialize modular components
        self.ig_processor = InternalGainsProcessor(self.idf_name, production_equipment_dict)
        self.setpoint_manager = SetpointManager(
            idf_name=self.idf_name,
            idf_path=str(Path(idf_path).parent),
            assignment_csv=assignment_data
        )

    def modify_strategy_intgains_analysis(self, strategy_type: str) -> str:
        """Modifies heating or cooling setpoints based on the specified strategy and internal gains data.

        Args:
            strategy_type (str): Specifies the demand response strategy.
                Accepted values:
                - 'IG1': Increase heating setpoints by 2°C if internal gains production > 0.
                - 'IG2': Increase cooling setpoints by 2°C if internal gains production > 0.
                - 'IG3': Decrease heating setpoints by 2°C if internal gains production > 0.

        Returns:
            str: Path to the modified IDF file.

        Raises:
            ValueError: If an invalid strategy type is provided.
            FileNotFoundError: If required files (eplusout.csv, assignment.csv) are missing.
        """
        logger.info(f" Executing Internal Gains Strategy: {strategy_type}")

        # Setup IDF model
        IDF.setiddname(self.idd_path)
        idf_model = IDF(self.idf_path, self.epw_path)
        _add_output_idf(idf_model)

        # Load and process internal gains data
        self.ig_processor.load_and_process_base_simulation()
        self.ig_processor.save_internal_gains_summary()

        # Get strategy instance
        strategy = get_strategy_instance(strategy_type, self.ig_processor)

        # Validate assignment CSV exists
        if not self.assignment_csv:
            raise ValueError(
                "[ERROR] No path to assignment.csv provided. Please specify a valid path."
            )
        if not os.path.exists(self.assignment_csv):
            raise FileNotFoundError(
                f"[ERROR] The assignment.csv file was not found: {self.assignment_csv}"
            )

        # Load setpoints (assignment_data is already set in __init__)
        schedule_type = strategy.get_schedule_type()
        self.setpoint_manager.load_setpoints(schedule_type)

        # Modify setpoints using strategy
        modified_setpoints = self.setpoint_manager.modify_setpoints(
            lambda zone, data, timestep: strategy.calculate_delta_t(zone, data, timestep)
        )

        # Save modified setpoints
        new_setpoint_files = self.setpoint_manager.save_modified_setpoints(
            modified_setpoints, strategy_type, schedule_type
        )

        # Assign schedules to IDF model
        self.setpoint_manager.assign_schedules_to_idf(
            idf_model, new_setpoint_files, strategy_type, schedule_type
        )

        # Save the modified IDF model
        new_idf_name = f"{self.idf_name}_{strategy_type}.idf"
        modified_idf_path = f"../models/single_building_scenario_storage/idf_scenarios/{new_idf_name}"
        idf_model.saveas(modified_idf_path)
        logger.info(f" Modified model saved at {modified_idf_path}.")

        return modified_idf_path

    def _kpi_calculate_internal_gains(
        self, scenario_name: str, scenario_htm: str, scenario_eplusout: str
    ) -> pd.DataFrame:
        """Calculate KPIs for a given internal gains scenario using modular functions.

        Args:
            scenario_name: Name of the scenario being analyzed.
            scenario_htm: Path to the EnergyPlus HTML output report.
            scenario_eplusout: Path to the EnergyPlus CSV output file.

        Returns:
            pd.DataFrame: A DataFrame row containing the KPIs for the scenario.
        """
        logger.info(f" Calculating KPIs for scenario: {scenario_name}")

        # Use modular KPI calculation function
        ig_kpis = calculate_internal_gains_kpis(scenario_htm, scenario_eplusout)

        # Create scenario row using modular function
        scenario_row = create_internal_gains_scenario_row(
            scenario_name if scenario_name != self.idf_name else f"{scenario_name}_Baseline",
            ig_kpis
        )

        # Save timeseries data for qualitative analysis
        self._save_timeseries_data_ig(scenario_name, scenario_eplusout, ig_kpis)

        return pd.DataFrame([scenario_row])

    def _save_timeseries_data_ig(
        self, scenario_name: str, scenario_eplusout: str, ig_kpis: dict
    ) -> None:
        """Save timeseries data for internal gains qualitative analysis.

        Creates comprehensive timeseries CSV including:
        - Energy flows (heating, cooling)
        - Total surface heat storage energy
        - Total production internal gains
        - Zone temperatures and setpoints
        - Outdoor temperature

        Args:
            scenario_name: Name of the scenario.
            scenario_eplusout: Path to the EnergyPlus CSV output.
            ig_kpis: Dictionary with KPIs (used for context).
        """
        # Read EnergyPlus output
        internal_gains_df = pd.read_csv(scenario_eplusout, header=0)

        # Convert J to kWh ONLY for columns that contain "[J]" in their name
        # This prevents converting temperature columns which don't need conversion
        conversion_factor = 1 / 3.6e6  # 1 kWh = 3.6 million J

        j_columns = [col for col in internal_gains_df.columns if "[J]" in col]
        logger.info(f" Converting {len(j_columns)} energy columns from J to kWh")

        for col in j_columns:
            # Convert the column values
            internal_gains_df[col] = internal_gains_df[col] * conversion_factor
            # Rename the column from [J] to [kWh]
            new_col_name = col.replace("[J]", "[kWh]")
            internal_gains_df.rename(columns={col: new_col_name}, inplace=True)

        # ===== Calculate Total Surface Heat Storage Energy =====
        surface_heat_storage_columns = [
            col for col in internal_gains_df.columns
            if "Surface Heat Storage Energy" in col and "[kWh]" in col
        ]

        if surface_heat_storage_columns:
            internal_gains_df["Total_Surface_Heat_Storage_Energy [kWh]"] = (
                internal_gains_df[surface_heat_storage_columns].sum(axis=1)
            )
            logger.info(f" Calculated Total Surface Heat Storage Energy from {len(surface_heat_storage_columns)} columns")
        else:
            internal_gains_df["Total_Surface_Heat_Storage_Energy [kWh]"] = 0.0
            logger.warning(" No Surface Heat Storage Energy columns found - using 0")

        # ===== Calculate Total Production Internal Gains =====
        relevant_columns = [
            f"{equipment['description']}:{equipment['type']} Total Heating Energy [kWh](Hourly)"
            for equipment in self.production_equipment
        ]

        internal_gains_columns = [
            col for col in internal_gains_df.columns if col in relevant_columns
        ]

        if internal_gains_columns:
            internal_gains_df["Total_Production_Internal_Gains [kWh]"] = (
                internal_gains_df[internal_gains_columns].sum(axis=1)
            )
            logger.info(f" Calculated Total Production Internal Gains from {len(internal_gains_columns)} columns")
        else:
            internal_gains_df["Total_Production_Internal_Gains [kWh]"] = 0.0
            logger.warning(" No production internal gains columns found - using 0")

        # ===== Base columns for qualitative analysis =====
        qualitative_analysis_columns = [
            "Date/Time",
            "Total_Surface_Heat_Storage_Energy [kWh]",
            "DistrictCooling:Facility [kWh](Hourly)",
            "DistrictHeatingWater:Facility [kWh](Hourly)",
            "Total_Production_Internal_Gains [kWh]",
        ]

        # Get production zones
        production_zones = [
            f"{equipment['zone']}" for equipment in self.production_equipment
        ]
        production_zones = list(dict.fromkeys(production_zones))
        logger.info(f" {len(production_zones)} unique production zone(s) identified: {production_zones}")

        # Collect zone-specific columns
        zone_cols = []
        for z in production_zones:
            candidates = [
                f"{z}:Zone Air Temperature [C](Hourly)",
                f"{z}:Zone Thermostat Heating Setpoint Temperature [C](Hourly)",
                f"{z}:Zone Thermostat Cooling Setpoint Temperature [C](Hourly)",
            ]
            zone_cols.extend([c for c in candidates if c in internal_gains_df.columns])

        # Find outdoor temperature
        ext_candidates = [
            "Environment:Site Outdoor Air Drybulb Temperature [C](Hourly)",
            "Environment:Site Outdoor Air Drybulb Temperature [C]",
        ]
        ext_col = next((c for c in ext_candidates if c in internal_gains_df.columns), None)

        # Build export columns
        cols_to_export = qualitative_analysis_columns + zone_cols + ([ext_col] if ext_col else [])

        # Filter for existing columns only
        cols_to_export = [col for col in cols_to_export if col in internal_gains_df.columns]

        internal_gains_qualitative_df = internal_gains_df[cols_to_export].copy()

        # Clean Date/Time column
        internal_gains_qualitative_df["Date/Time"] = (
            internal_gains_qualitative_df["Date/Time"]
            .str.strip()
            .str.replace("  ", " ")
        )

        # Save to CSV
        results_dir = os.path.abspath(
            os.path.join(os.getcwd(), "..", "results/single_building_results")
        )
        os.makedirs(results_dir, exist_ok=True)
        csv_path = os.path.join(results_dir, f"{scenario_name}_ig_analysis_data.csv")
        internal_gains_qualitative_df.to_csv(csv_path, index=False)
        logger.info(f" Timeseries data saved to {csv_path} with {len(cols_to_export)} columns")

    def kpi_table_setup_internal_gains(self) -> str:
        """Create an internal gains KPI table, iterating over recognized scenarios.

        Returns:
            pd.DataFrame: A DataFrame containing KPI results for multiple scenarios.

        Raises:
            Exception: If there is an error in retrieving EnergyPlus output files or processing scenarios.
        """
        # Define columns for the results DataFrame
        columns = [
            "Scenario",
            "Total energy consumption [kWh]",
            "Total heating energy [kWh]",
            "Total cooling energy [kWh]",
            "Time Not Comfortable [h]",
            "Peak Heating Demand [kW]",
            "Peak Cooling Demand [kW]",
            "Surface Heat Storage Energy [kWh]",
        ]
        # Initialize an empty DataFrame with explicit column names and dtypes
        df_results = pd.DataFrame(columns=columns)
        try:
            # Retrieve the list of EnergyPlus output files
            dict_eplusouts = _find_eplus_files()
            # Remove scenarios that contain "1" or "2" as they are not including the internal gains analysis
            # Retrieve the list of EnergyPlus output files and directly filter out
            # Scenarios whose names contain digits 1 or 2 (not relevant for IG analysis)
            dict_eplusouts = {
                key: value
                for key, value in _find_eplus_files().items()
                if (key == self.idf_name) or key.endswith("IG1") or key.endswith("IG2") or key.endswith("IG3") or key in ("IG1", "IG2", "IG3")
            }

            for scenario, (csv_path, htm_path, eplusout_path) in dict_eplusouts.items():
                # Process only scenarios that include "IG" or match the base idf_name"
                if scenario == self.idf_name or "IG" in scenario:
                    try:
                        logger.info(f" Processing internal gains scenario: {scenario}")
                        # Calculate KPI data for the scenario
                        scenario_row = self._kpi_calculate_internal_gains(
                            scenario, htm_path, eplusout_path
                        )
                        # Ensure `scenario_row` is a DataFrame
                        if isinstance(scenario_row, pd.Series):
                            scenario_row = (
                                scenario_row.to_frame().T
                            )  # Convert Series to DataFrame
                        # Ensure `scenario_row` has the correct columns
                        scenario_row = scenario_row.reindex(columns=columns)
                        # If `df_results` is still empty, ensure correct dtypes
                        if df_results.empty:
                            df_results = pd.DataFrame(columns=columns).astype(
                                scenario_row.dtypes.to_dict()
                            )
                        # Concatenate while ensuring data types match
                        df_results = pd.concat(
                            [df_results, scenario_row.astype(df_results.dtypes)],
                            ignore_index=True,
                        )
                    except Exception as e:
                        logger.error(f" Error processing scenario '{scenario}': {e}")
            # Save the results to a CSV file
            output_path = f"../results/single_building_results/{self.idf_name}_internal_gains_results.csv"
            df_results.to_csv(output_path, index=False)
            logger.info(f" Internal gains KPI results saved to {output_path}")
            return output_path
        except Exception as e:
            logger.error(f" Critical error in `kpi_table_setup_internal_gains`: {e}")
            return f"[ERROR] Critical error in `kpi_table_setup_internal_gains`: {e}"  # Return None if a fatal error occurs


    def generate_all_ig_plots(self) -> None:
        """Generate all visualization plots for waste heat analysis scenarios.

        This method creates five types of plots:
        1. Interactive KPI bar plots (HTML) with energy metrics and coverage percentage
        2. Bar charts for KPI results (PDF)
        3. Timeseries plots for annual and weekly data
        4. Peak shaving plots for WH4/WH5 scenarios
        5. Storage operation plots for WH3 scenarios

        All plots are saved in the results/single_building_results directory.
        """
        logger.info("\n" + "="*80)
        logger.info("STARTING PLOT GENERATION FOR ALL SCENARIOS")
        logger.info("="*80 + "\n")

        results_dir = Path("../results/single_building_results")

        # Import plotting modules
        try:
            from src.utils.plotting.plot_config import (
                is_plot_enabled,
                get_enabled_plots,
                print_plot_status
            )
            from src.utils.plotting.plot_bar_charts_single_building import process_file as create_bar_charts
            from src.utils.plotting.plot_timeseries_single_building import main as create_timeseries
        except ImportError as e:
            logger.error(f" Failed to import plotting modules: {e}")
            return

        # Print plot configuration status
        print_plot_status()

        # 1. Generate bar charts for KPI results (PDF)
        if is_plot_enabled("bar_charts_all"):
            logger.info("\n Step 1/2: Generating bar charts for KPI results (PDF)...")
            try:
                kpi_results_csv = results_dir / f"{self.idf_name}_internal_gains_results.csv"
                kpi_changes_csv = results_dir / f"{self.idf_name}_internal_gains_results_changes.csv"

                bar_plots_dir = results_dir / "bar_plots"
                bar_plots_dir.mkdir(parents=True, exist_ok=True)

                if kpi_results_csv.exists():
                    create_bar_charts(str(kpi_results_csv), str(bar_plots_dir), "pdf")
                    logger.info(f"[SUCCESS] Bar charts created in {bar_plots_dir}")

                if kpi_changes_csv.exists():
                    create_bar_charts(str(kpi_changes_csv), str(bar_plots_dir), "pdf")
                    logger.info(f"[SUCCESS] Bar charts for changes created in {bar_plots_dir}")
            except Exception as e:
                logger.error(f" Failed to create bar charts: {e}")
        else:
            logger.info("\n Step 1/2: Skipping bar charts (disabled in plot_config)")

        # 2. Generate timeseries plots
        if get_enabled_plots(category="timeseries"):
            logger.info("\n Step 2/2: Generating timeseries plots...")
            try:
                create_timeseries()
                logger.info("[SUCCESS] Timeseries plots created")
            except Exception as e:
                logger.error(f" Failed to create timeseries plots: {e}")
        else:
            logger.info("\n Step 2/2: Skipping timeseries plots (all disabled in plot_config)")

        logger.info("\n" + "="*80)
        logger.info("PLOT GENERATION COMPLETED")
        logger.info("="*80 + "\n")