import os

import pandas as pd
from bs4 import BeautifulSoup


def _read_html_eplusout(
    html_file: str, table_index: int, table_name: str
) -> pd.DataFrame:
    """Extracts a specific table from an HTML file, converts it into a Pandas DataFrame, and saves it as a CSV file.

    Args:
        html_file (str): Path to the HTML file containing tables.
        table_index (int): Index of the table to extract (0-based index).
        table_name (str): Name of the output CSV file (without extension).

    Returns:
        pd.DataFrame: A DataFrame containing the extracted table data with appropriate headers and converted numeric values.

    Raises:
        FileNotFoundError: If the specified HTML file does not exist.
        IndexError: If the specified table index is out of range.
        ValueError: If no valid table is found at the specified index.
    """
    if not os.path.exists(html_file):
        raise FileNotFoundError(
            f"[ERROR] The specified HTML file '{html_file}' does not exist."
        )

    with open(html_file, "r", encoding="utf-8") as file:
        html_content = file.read()

    soup = BeautifulSoup(html_content, "html.parser")
    tables = soup.find_all("table")

    if table_index >= len(tables):
        raise IndexError(
            f"[ERROR] Table index {table_index} is out of range. The file contains {len(tables)} tables."
        )

    table = tables[table_index]
    first_row = table.find_all("tr")[0]
    potential_headers = [
        header.get_text(strip=True) for header in first_row.find_all("th")
    ]

    headers = (
        potential_headers
        if potential_headers
        else [header.get_text(strip=True) for header in first_row.find_all("td")]
    )

    if not headers:
        raise ValueError(
            f"[ERROR] No valid headers found in table at index {table_index}."
        )

    rows = []
    for row in table.find_all("tr")[1:]:
        columns = row.find_all("td")
        if columns:
            rows.append([col.get_text(strip=True) for col in columns])

    df_table = pd.DataFrame(rows, columns=headers)

    # Convert numeric columns to float where applicable
    for col in df_table.columns:
        df_table[col] = pd.to_numeric(df_table[col], errors="coerce")

    # Get the directory of the HTML file
    directory = os.path.dirname(html_file)

    # Save the DataFrame as a CSV in the same directory as the HTML file
    csv_file_path = os.path.join(directory, f"{table_name}.csv")
    df_table.to_csv(csv_file_path, index=False)

    return df_table
