"""Module for adding time shift variations to building load profiles."""

import logging

import numpy as np
import pandas as pd


class ProfileVariator:
    """Class for applying variation to building load profiles.

    Args:
        logger (logging.logger): Logger instance for logging messages
        seed (int): Random seed for reproducibility.

    """
    def __init__(self,
                 logger: logging.Logger,
                 seed: int = 42
    ) -> None:
        self.logger = logger
        self.seed = seed
        self.rng = np.random.default_rng(seed=seed)

    def apply_time_shift(
        self,
            profile: pd.DataFrame,
            building_id: str,
            max_shift_hours: int
    ) -> pd.DataFrame:
        """Apply random time shift to heat load and collong load profiles.

        Args:
            profile (pd.DataFrame): DataFrame containing load profile.
            building_id (str): Identifier for the building.
            max_shift_hours (int): Maximum time shift in hours (±).

        Returns:
            pd.DataFrame with shifted profile.
        """
        if max_shift_hours <= 0:
            # No shift requested or possible, return original profile
            return profile

        # Generate random shift between -max_hours and +max_hours (inclusive)
        possible_shifts = list(range(-max_shift_hours, max_shift_hours + 1))
        # Ensure there are choices before calling choice() - handles max_shift_hours=0 edge case
        if not possible_shifts:
             self.logger.warning(f"No possible shifts generated for building {building_id} with "
                                 f"max_shift_hours={max_shift_hours}. No shift applied.")
             return profile
        try:
            shift_periods = self.rng.choice(possible_shifts)
        except ValueError: # Catches choice from empty sequence if range was invalid
             self.logger.warning(f"Could not generate shift periods for building {building_id} with "
                                 f"max_shift_hours={max_shift_hours}. No shift applied.")
             return profile

        # Create shifted copy of the profile
        shifted = profile.copy()

        columns_to_shift = ['heat_load', 'cooling_load']
        shifted_columns_log = [] # Keep track of which columns were actually shifted

        for col in columns_to_shift:
            if col in shifted.columns:
                try:
                    # Apply the *same* shift_periods to the column
                    shifted[col] = profile[col].shift(shift_periods, fill_value=0)
                    shifted_columns_log.append(col)
                except KeyError:
                    self.logger.warning(f"Attempted to shift column '{col}' but encountered KeyError for building "
                                        f"{building_id}.")
            else:
                # Log if an expected column is missing, but don't stop the process
                self.logger.debug(f"Column '{col}' not found in profile for building {building_id}. Cannot apply shift "
                                  f"to this column.")

        if shifted_columns_log:
            # Log info only if a shift was actually applied
            self.logger.info(
                f"Applied time shift of {shift_periods} hours to columns {shifted_columns_log} for building "
                f"{building_id}."
            )
        return shifted
