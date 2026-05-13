import pandas as pd


def _convert_gj_to_kwh(df: pd.DataFrame) -> pd.DataFrame:
    """Convert energy values from gigajoules (GJ) to kilowatt-hours (kWh) in a given DataFrame.

    This function finds all numeric columns in the DataFrame and converts values from GJ to kWh
    using a conversion factor of 277.778. It also updates column names, replacing '[GJ]' with '[kWh]'.

    Args:
        df (pd.DataFrame): The input DataFrame containing energy values in GJ.

    Returns:
        pd.DataFrame: A DataFrame with energy values converted to kWh and column names updated accordingly.

    Raises:
        ValueError: If the input is not a pandas DataFrame.
    """
    if not isinstance(df, pd.DataFrame):
        raise ValueError("Input must be a pandas DataFrame.")

    conversion_factor = 277.778  # Conversion factor from GJ to kWh

    # Convert all numeric columns from GJ to kWh
    df_numeric = df.select_dtypes(include=["float64", "int64"])
    df[df_numeric.columns] = df_numeric * conversion_factor

    # Rename columns: replace [GJ] with [kWh]
    df.columns = [
        col.replace("[GJ]", "[kWh]") if "[GJ]" in col else col for col in df.columns
    ]

    return df


def _convert_j_to_kwh(df: pd.DataFrame) -> pd.DataFrame:
    """Convert energy values from joules (J) to kilowatt-hours (kWh) in a given DataFrame.

    This function finds all numeric columns in the DataFrame and converts values from J to kWh
    using a conversion factor of 1 / 3.6e6. It also updates column names, replacing '[J]' with '[kWh]'.

    Args:
        df (pd.DataFrame): The input DataFrame containing energy values in J.

    Returns:
        pd.DataFrame: A DataFrame with energy values converted to kWh and column names updated accordingly.

    Raises:
        ValueError: If the input is not a pandas DataFrame.
    """
    if not isinstance(df, pd.DataFrame):
        raise ValueError("Input must be a pandas DataFrame.")

    conversion_factor = 1 / 3.6e6  # (1 kWh = 3.6 million J)

    # Convert all numeric columns from J to kWh
    df_numeric = df.select_dtypes(include=["float64", "int64"])
    df[df_numeric.columns] = df_numeric * conversion_factor

    # Rename columns: replace [J] with [kWh]
    df.columns = [
        col.replace("[J]", "[kWh]") if "[J]" in col else col for col in df.columns
    ]

    return df
