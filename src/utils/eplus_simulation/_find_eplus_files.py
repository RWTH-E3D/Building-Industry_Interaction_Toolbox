from pathlib import Path
from typing import Dict, Tuple
import logging

logger = logging.getLogger(__name__)



def _find_eplus_files() -> Dict[str, Tuple[Path, Path, Path]]:
    """Searches for EnergyPlus simulation output files in a predefined directory structure.

    Returns:
        dict: A dictionary where keys are subfolder names and values are tuples containing the
              full Paths of `eplusmtr.csv`, `eplustbl.htm`, and `eplusout.csv`.

    Raises:
        FileNotFoundError: If the root directory does not exist.
    """
    result_dict = {}
    root_dir = Path("../models/single_building_scenario_storage/eplus_output_files")

    if not root_dir.exists():
        raise FileNotFoundError(f"[ERROR] Root directory not found: {root_dir}")

    # Traverse all subdirectories
    for subfolder_path in root_dir.iterdir():
        if subfolder_path.is_dir():
            try:
                # Look for required files inside the subfolder
                csv_path = subfolder_path / "eplusmtr.csv"
                htm_path = subfolder_path / "eplustbl.htm"
                eplusout_path = subfolder_path / "eplusout.csv"

                if csv_path.exists() and htm_path.exists() and eplusout_path.exists():
                    # Add to dictionary using subfolder name as key
                    result_dict[subfolder_path.name] = (csv_path, htm_path, eplusout_path)
                else:
                    logger.error(f" Missing required output files in subfolder: {subfolder_path.name}")
            except Exception as e:
                logger.error(f" Error processing subfolder '{subfolder_path.name}': {e}")

    return result_dict
