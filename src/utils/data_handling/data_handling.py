"""This module contains helper functions for data handling."""

import json
import os
from typing import Dict, List, Optional

import numpy as np
import pandas as pd


class DataSetHandler:
    """A class loading and saving csv files using pandas dataframes connecting process steps inside the data pipeline.

    Args:
        source_dir (str, optional): Directory of data source for this data processing step.
        target_dir (str, optional): Directory of data target for this data processing step.
        experiment_id (str, optional): An identifier for the experiment associated with the dataset processes.

    """

    def __init__(
        self,
        source_dir: Optional[str] = None,
        target_dir: Optional[str] = None,
        experiment_id: Optional[str] = None,
    ) -> None:
        self.source_dir: Optional[str] = source_dir
        self.experiment_id: Optional[str] = experiment_id
        self.target_dir: Optional[str] = None
        if target_dir and experiment_id:
            self.target_dir = os.path.join(target_dir, experiment_id)
            os.makedirs(self.target_dir, exist_ok=True)
        elif target_dir:
            self.target_dir = target_dir
            os.makedirs(self.target_dir, exist_ok=True)
        else:
            self.target_dir = None

    def load_csv(self, file_name: str) -> pd.DataFrame:
        """Loads a csv file from the source directory for this data processing step into a pandas dataframe.

        Args:
            file_name (str): The name of the csv file to be loaded.

        Returns:
            df (pd.DataFrame): A pandas dataframe containing the loaded data.

        Raises:
            ValueError: If the source directory is not set.
            FileNotFoundError: If the specified file is not found in the source directory.

        """
        if self.source_dir is None:
            raise ValueError("Source directory is not set.")

        file_path = os.path.join(self.source_dir, file_name)
        try:
            df = pd.read_csv(file_path, delimiter=",", header=0, index_col=0)
            return df
        except FileNotFoundError:
            raise FileNotFoundError(
                f"File {file_name} not found in source directory {self.source_dir}"
            )

    def save_csv(self, df: pd.DataFrame, file_name: str, index: bool = True) -> None:
        """Saves a pandas dataframe to the target directory for this data processing step as a csv file.

        Args:
            df (pd.DataFrame): The pandas dataframe to be saved.
            file_name (str): The name of the csv file to be saved.
            index (bool): Whether the dataframe should be indexed or not.

        Returns:
            None: -

        Raises:
            ValueError: If the target directory is not set.

        """
        if self.target_dir is None:
            raise ValueError("Target directory is not set.")

        file_path = os.path.join(self.target_dir, file_name)
        df.to_csv(file_path, encoding="utf-8", index=index)

    def load_json(self, file_name: str) -> dict:
        """Loads a json file from the source directory.

        Args:
            file_name (str): The name of the json file to be loaded.

        Returns:
            data (dict): A dictionary containing the loaded data.

        Raises:
            ValueError: If the source directory is not set.
            FileNotFoundError: If the specified file path is not found.

        """
        if self.source_dir is None:
            raise ValueError("Source directory is not set.")

        file_path = os.path.join(self.source_dir, file_name)
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"File not found: {file_path}")

        with open(file_path, "r") as file:
            data = json.load(fp=file)

        return data

    def save_json(self, data: dict, file_name: str) -> None:
        """Saves a dictionary to the target directory as a json file.

        Args:
            data (dict): The data to be saved.
            file_name (str): The name of the json file to be saved.

        Returns:
            None: -

        Raises:
            ValueError: If the target directory is not set.

        """
        if self.target_dir is None:
            raise ValueError("Target directory is not set.")

        file_path = os.path.join(self.target_dir, file_name)
        with open(file_path, "w") as file:
            json.dump(obj=data, fp=file, indent=2)


class MOSDataHandler(DataSetHandler):
    """A class extending DataSetHandler to handle MOS weather data files."""

    def __init__(
        self,
        source_dir: Optional[str] = None,
        target_dir: Optional[str] = None,
        experiment_id: Optional[str] = None,
        time_resolution: str = "1h",
    ) -> None:
        super().__init__(source_dir, target_dir, experiment_id)
        self.time_resolution = time_resolution
        self.metadata: Dict[str, List[str]] = {}
        self.column_info: Dict[int, str] = {}

    def load_mos(self, file_name: str) -> pd.DataFrame:
        """Loads a MOS file and converts it to a pandas DataFrame."""
        if self.source_dir is None:
            raise ValueError("Source directory is not set.")

        file_path = os.path.join(self.source_dir, file_name)

        if not os.path.exists(file_path):
            raise FileNotFoundError(
                f"File {file_name} not found in source directory {self.source_dir}"
            )

        data = []
        with open(file_path, "r") as f:
            for line in f:
                if not line.strip():
                    continue

                if line.startswith("#"):
                    self._parse_metadata(line)
                elif line[0].isdigit() or line[0] == "-":
                    try:
                        parsed_data = self._parse_mos_line(line)
                        if parsed_data:
                            data.append(parsed_data)
                    except ValueError as e:
                        print(f"Warning: Skipping invalid line in {file_name}: {e}")
                        continue

        df = self._create_dataframe(data)
        return self._postprocess_dataframe(df)

    def _parse_metadata(self, line: str) -> None:
        """Parses metadata lines starting with #."""
        if not line.startswith("#"):
            return

        # Remove the # and split into key and rest
        line = line[1:].strip()

        # Handle column information lines (starting with C)
        if line.startswith("C"):
            try:
                # Split after 'C' and then by space, but only for the first space
                parts = line[1:].strip().split(" ", 1)
                if len(parts) == 2:
                    col_num = int(parts[0])
                    col_desc = parts[1].strip()
                    self.column_info[col_num] = col_desc
            except (ValueError, IndexError):
                # Skip if we can't parse the column number
                pass
        else:
            # Handle other metadata lines
            try:
                # Split by comma for other metadata
                parts = line.split(",")
                key = parts[0].strip()
                if len(parts) > 1:
                    self.metadata[key] = [p.strip() for p in parts[1:]]
                else:
                    self.metadata[key] = []
            except Exception:
                # Skip if we can't parse the metadata line
                pass

    def _parse_mos_line(self, line: str) -> List[float]:
        """Parses a single line of weather data from a MOS file."""
        try:
            values = line.strip().split("\t")
            # Handle None values by converting them to 0.0 or another appropriate default
            return [float(v) if v.strip() else 0.0 for v in values]
        except ValueError as e:
            raise ValueError(f"Error parsing line: {line}") from e

    def _create_dataframe(self, data: List[List[float]]) -> pd.DataFrame:
        """Creates a DataFrame from parsed MOS data."""
        if not data:
            return pd.DataFrame()

        # Create column names based on column_info
        columns = []
        for i in range(len(data[0])):
            col_name = self.column_info.get(i + 1, f"Column_{i + 1}")
            # Clean column name to make it DataFrame-friendly
            col_name = col_name.split(".")[0].strip()  # Remove everything after period
            col_name = col_name.replace(" ", "_")  # Replace spaces with underscores
            columns.append(col_name)

        df = pd.DataFrame(data, columns=columns)

        # Convert seconds to timestamp
        df["timestamp"] = pd.Timestamp("2024-01-01") + pd.to_timedelta(
            df["Time_in_seconds"], unit="s"
        )
        df = df.set_index("timestamp")

        # Drop the original time column if it exists
        if "Time_in_seconds" in df.columns:
            df = df.drop("Time_in_seconds", axis=1)

        return df

    def _postprocess_dataframe(self, df: pd.DataFrame) -> pd.DataFrame:
        """Performs post-processing operations on the DataFrame."""
        # Remove duplicates
        df = df[~df.index.duplicated(keep="first")]

        # Resample to desired frequency
        df = df.resample(self.time_resolution).mean()

        # Basic quality checks for temperature (Dry bulb temperature)
        temp_col = "Dry_bulb_temperature"  # Using the cleaned column name
        if temp_col in df.columns:
            df[temp_col] = df[temp_col].clip(-50, 50)

            # Flag missing data
            df["quality_flag"] = np.where(df[temp_col].isna(), 0, 1)

        # Interpolate missing values
        df = df.interpolate(method="linear", limit=24)

        return df

    def get_metadata(self) -> Dict:
        """Returns the parsed metadata."""
        return self.metadata

    def get_column_info(self) -> Dict:
        """Returns the parsed column information."""
        return self.column_info
