"""This module handles the aggregation of building heat loads."""

import logging
from pathlib import Path
from typing import Dict, Optional

import pandas as pd


class LoadAggregator:
    """Class for aggregating heat loads from multiple buildings."""

    def __init__(self, target_dir: Optional[str], logger: logging.Logger):
        """Initialize the LoadAggregator.

        Args:
            target_dir: Directory where aggregated results will be saved
            logger: Logger instance for logging messages
        """
        if target_dir is None:
            raise ValueError("Target directory cannot be None")
        self.target_dir = target_dir
        self.logger = logger

    def aggregate_simple(
        self, building_results: Dict[str, pd.DataFrame]
    ) -> pd.DataFrame:
        """Aggregate heat loads by simple summation across all buildings.

        Args:
            building_results: Dictionary mapping building IDs to their result DataFrames

        Returns:
            DataFrame with aggregated heat loads
        """
        if not building_results:
            self.logger.warning("No building results to aggregate")
            return pd.DataFrame()

        # Initialize with the first building's data
        first_building = next(iter(building_results.values()))
        aggregated = first_building.copy()
        aggregated["heat_load"] = 0

        # Sum up heat loads
        for building_id, df in building_results.items():
            self.logger.info(f"Adding heat load from building {building_id}")
            aggregated["heat_load"] += df["heat_load"]

        # Keep the outdoor temperature from the original data
        aggregated["outdoor_temperature"] = first_building["outdoor_temperature"]

        return aggregated

    def aggregate_by_category(
        self, building_results: Dict[str, pd.DataFrame], building_params: pd.DataFrame
    ) -> Dict[str, pd.DataFrame]:
        """Aggregate heat loads by building category.

        Args:
            building_results: Dictionary mapping building IDs to their result DataFrames
            building_params: DataFrame containing building parameters including categories

        Returns:
            Dictionary mapping categories to their aggregated DataFrames
        """
        if not building_results:
            self.logger.warning("No building results to aggregate")
            return {}

        # Initialize dictionary to store category aggregations
        category_results: Dict[str, pd.DataFrame] = {}

        # Group buildings by category
        for building_id, result_df in building_results.items():
            category = building_params.loc[building_id, "category"]

            if category not in category_results:
                # Initialize new category DataFrame
                category_results[category] = pd.DataFrame(
                    index=result_df.index, columns=["outdoor_temperature", "heat_load"]
                )
                category_results[category]["heat_load"] = 0
                category_results[category]["outdoor_temperature"] = result_df[
                    "outdoor_temperature"
                ]

            # Add heat load to category total
            category_results[category]["heat_load"] += result_df["heat_load"]
            self.logger.info(f"Added building {building_id} to category {category}")

        return category_results

    def aggregate_by_archetype(
        self, building_results: Dict[str, pd.DataFrame], building_params: pd.DataFrame
    ) -> Dict[str, pd.DataFrame]:
        """Aggregate heat loads by building archetype.

        Args:
            building_results: Dictionary mapping building IDs to their result DataFrames
            building_params: DataFrame containing building parameters including archetypes

        Returns:
            Dictionary mapping archetypes to their aggregated DataFrames
        """
        if not building_results:
            self.logger.warning("No building results to aggregate")
            return {}

        # Initialize dictionary to store archetype aggregations
        archetype_results: Dict[str, pd.DataFrame] = {}

        # Group buildings by archetype
        for building_id, result_df in building_results.items():
            archetype = building_params.loc[building_id, "archetype"]

            if archetype not in archetype_results:
                # Initialize new archetype DataFrame
                archetype_results[archetype] = pd.DataFrame(
                    index=result_df.index, columns=["outdoor_temperature", "heat_load"]
                )
                archetype_results[archetype]["heat_load"] = 0
                archetype_results[archetype]["outdoor_temperature"] = result_df[
                    "outdoor_temperature"
                ]

            # Add heat load to archetype total
            archetype_results[archetype]["heat_load"] += result_df["heat_load"]
            self.logger.info(f"Added building {building_id} to archetype {archetype}")

        return archetype_results

    def save_aggregated_results(
        self, results: Dict[str, pd.DataFrame] | pd.DataFrame, method: str
    ) -> None:
        """Save aggregated results to CSV files.

        Args:
            results: Aggregated results (DataFrame for simple, Dict for category/archetype)
            method: Aggregation method used ('simple', 'by_category', 'by_archetype')
        """
        if isinstance(results, pd.DataFrame):
            # Simple aggregation case
            output_path = Path(self.target_dir) / "aggregated_total.csv"
            results.to_csv(output_path)
            self.logger.info(f"Saved total aggregated results to {output_path}")
        else:
            # Category or archetype aggregation case
            prefix = (
                "aggregated_category_"
                if method == "by_category"
                else "aggregated_archetype_"
            )
            for key, df in results.items():
                output_path = Path(self.target_dir) / f"{prefix}{key}.csv"
                df.to_csv(output_path)
                self.logger.info(f"Saved {key} aggregated results to {output_path}")
