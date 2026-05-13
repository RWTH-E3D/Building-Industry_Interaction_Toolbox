import os

import pandas as pd
import logging

logger = logging.getLogger(__name__)



def convert_relative_paths_in_csv(
    file_path: str, output_file_path: str
) -> pd.DataFrame:
    """Reads a CSV file, checks if any paths in it are relative, and converts them to absolute paths.

    Args:
        file_path (str): The path to the input CSV file containing paths.
        output_file_path (str): The path where the updated CSV file should be saved.

    Returns:
        pd.DataFrame: The modified DataFrame with absolute paths.

    Raises:
        FileNotFoundError: If the specified `file_path` does not exist.
        ValueError: If the CSV file is empty or does not contain valid data.
    """
    # Check if file exists
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"The file '{file_path}' does not exist.")

    # Load CSV
    df = pd.read_csv(file_path)

    # Check if the CSV file is empty
    if df.empty:
        raise ValueError(f"The file '{file_path}' is empty or has invalid content.")

    # Function to convert paths
    def convert_to_absolute_path(path: str) -> str:
        if isinstance(path, str) and not os.path.isabs(
            path
        ):  # Check if it's a relative path
            return os.path.abspath(path)  # Convert to absolute path
        return path  # Return unchanged if it's already absolute

    # Apply conversion function to all columns except the first one
    df.iloc[:, 1:] = df.iloc[:, 1:].map(convert_to_absolute_path)

    # Save updated CSV
    df.to_csv(output_file_path, index=False)
    print(
        "[INFO] Relative paths in zone to setpoint assignment CSV file were replaced by global paths."
    )

    return df  # Return modified DataFrame
