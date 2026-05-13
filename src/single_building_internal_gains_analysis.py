"""Run multiple demand response strategies for production-related internal gains on an EnergyPlus model.

This script updates IDF file paths, configures DemandResponseScenarios,
executes several DR strategy modifications, and finally creates a KPI table and generates plots for KPI visualization.
"""

import os

import hydra
from omegaconf import DictConfig
import logging
import sys

from src.utils.single_building_internal_gains_scenarios import InternalGainsScenarios

logger = logging.getLogger(__name__)

__author__ = "Sonja Herzogenrath"
__contact___ = "herzogenrath@e3d.rwth.aachen.de"
__copyright__ = "(c)2024-2025, E3D - Institute of Energy Efficiency and Sustainable Building, RWTH Aachen University"
__version__ = "0.2"
__ai_assistance__ = "Developed with assistance from GitHub Copilot (AI model: Claude Sonnet 4.5) for code refactoring, modularization, documentation, and best practices implementation"


# =====================================
# IG Strategy Definitions
# =====================================

# To disable a strategy, set "enabled": False
# To enable a strategy, set "enabled": True
# Note:
# If all DR strategies are disabled (enabled=False), only the base case
# simulation is checked, and then KPI analysis and plotting are performed
# on existing results.

IG_STRATEGIES = [
    {
        "name": "IG1",
        "type": "heating",
        "description": "Increase heating setpoints by 2°C if internal gains production > 0",
        "enabled": True
    },
    {
        "name": "IG2",
        "type": "cooling",
        "description": "Increase cooling setpoints by 2°C if internal gains production > 0",
        "enabled": True
    },
    {
        "name": "IG3",
        "type": "heating",
        "description": "Decrease heating setpoints by 2°C if internal gains production > 0",
        "enabled": True
    },
]


# =====================================
# Helper Functions
# =====================================

def get_enabled_strategies():
    """Get list of enabled IG strategies."""
    return [s for s in IG_STRATEGIES if s.get("enabled", True)]


def is_strategy_enabled(strategy_name: str) -> bool:
    """Check if a specific strategy is enabled."""
    for strategy in IG_STRATEGIES:
        if strategy["name"] == strategy_name:
            return strategy.get("enabled", True)
    return True  # Default to enabled if not found


def print_strategy_status():
    """Print overview of enabled/disabled strategies."""
    logger.info("\n" + "="*80)
    logger.info("INTERNAL GAINS STRATEGY CONFIGURATION")
    logger.info("="*80)

    enabled = get_enabled_strategies()
    disabled = [s for s in IG_STRATEGIES if not s.get("enabled", True)]

    logger.info(f"\nTotal Strategies: {len(IG_STRATEGIES)}")
    logger.info(f"Enabled: {len(enabled)}")
    logger.info(f"Disabled: {len(disabled)}")

    if enabled:
        logger.info("\nEnabled strategies:")
        for s in enabled:
            logger.info(f"  - {s['name']}: {s['description']}")

    if disabled:
        logger.info("\nDisabled strategies:")
        for s in disabled:
            logger.info(f"  - {s['name']}: {s['description']}")

    logger.info("="*80 + "\n")

@hydra.main(config_path="../configs", config_name="main", version_base=None)
def main(cfg: DictConfig) -> None:
    """Main entry point for running multiple demand response strategies and generating KPI tables."""

    # Print strategy configuration
    print_strategy_status()

    facility = InternalGainsScenarios(
        idf_path=cfg.single_building_internal_gains_analysis.eplus_model_files.idf_path,
        epw_path=cfg.single_building_internal_gains_analysis.eplus_model_files.epw_path,
        idd_path=cfg.single_building_internal_gains_analysis.eplus_model_files.idd_path,
        assignment_csv=cfg.single_building_internal_gains_analysis.eplus_model_files.assignment_csv,
        production_equipment_dict=cfg.single_building_internal_gains_analysis.production_equipment,
    )

    # Check if a base case simulation is already present and doesn't have to be run again.
    # Specify the file path
    file_path = f"../models/single_building_scenario_storage/eplus_output_files/{facility.idf_name}/eplustbl.htm"
    # Check if the file exists
    if not os.path.exists(file_path):
        logger.info(
            f"The file '{file_path}' does not exist. Running the method for base case simulation."
        )
        facility.run_base_simulation()
    else:
        logger.info(
            f"The file '{file_path}' already exists. Method for base case simulation will not be executed."
        )

    # Run enabled strategies
    enabled_strategies = get_enabled_strategies()

    if not enabled_strategies:
        logger.warning("No strategies enabled. Skipping strategy execution.")
    else:
        logger.info(f"\n Executing {len(enabled_strategies)} enabled strategies...")

        for strategy in enabled_strategies:
            strategy_name = strategy["name"]
            description = strategy["description"]

            logger.info(f"\n Running DR strategy '{strategy_name}': {description}")
            facility.run_modified_simulation(
                facility.modify_strategy_intgains_analysis(strategy_name)
            )

    logger.info(
        "\n Setting up the KPI and percentage changes tables for the different scenarios ..."
    )
    facility.process_kpi_changes(facility.kpi_table_setup_internal_gains())

    # Generate all plots for internal gains analysis
    logger.info("\n Generating plots for internal gains analysis...")
    facility.generate_all_ig_plots()


if __name__ == "__main__":
    main()
