"""Visualization and consolidation of cluster simulation results.

This script automatically processes CSV files from cluster simulations,
combines them by pattern, and generates bar plots for each metric.
Outputs are saved as SVG files and combined CSV files.
"""

import os
from pathlib import Path

import pandas as pd
import plotly.graph_objects as plgo

# Specify the folder containing the CSV files
input_directory = "all_use_case_results"

# Define the file name patterns
patterns = [
    "waste_heat_results",
    "waste_heat_results_changes",
    "internal_gains_results",
    "internal_gains_results_changes",
]

# Create a folder for storing the plots
output_base_directory = "cluster_result_plots"
os.makedirs(output_base_directory, exist_ok=True)

# Dictionary to store combined DataFrames for each pattern
combined_dataframes = {}

# Get all CSV files from the directory
csv_files = [file for file in os.listdir(input_directory) if file.endswith(".csv")]

# Define a larger color palette
colors = [
    "#00AADE", "#FF5733", "#C70039", "#900C3F", "#FFC300", "#DAF7A6", "#581845",
    "#2ECC71", "#1F618D", "#76448A", "#D98880", "#5DADE2", "#E74C3C", "#3498DB",
    "#45B39D", "#F1C40F", "#F39C12", "#7FB3D5", "#73C6B6", "#AAB7B8", "#B7950B",
    "#AF601A", "#A569BD", "#D35400", "#16A085", "#641E16", "#229954", "#CA6F1E",
    "#884EA0", "#1ABC9C", "#2471A3", "#7DCEA0", "#2E86C1", "#C0392B", "#2980B9",
]  # Add more colors if needed

for pattern in patterns:
    # Filter files that match the current pattern
    matching_files = [file for file in csv_files if pattern in file]

    # Read and combine the matching DataFrames
    dataframes = []
    for file in matching_files:
        file_path = Path(input_directory) / file
        df = pd.read_csv(file_path)
        dataframes.append(df)

    if dataframes:
        # Combine all DataFrames for the current pattern
        combined_dataframe = pd.concat(dataframes, ignore_index=True)
        combined_dataframes[pattern] = combined_dataframe

        # Create a folder for the current pattern
        pattern_folder = Path(output_base_directory) / pattern
        pattern_folder.mkdir(parents=True, exist_ok=True)

        # Save the combined DataFrame as a CSV file in the folder
        combined_csv_path = pattern_folder / f"{pattern}_combined.csv"
        combined_dataframe.to_csv(combined_csv_path, index=False)
        print(f"Combined DataFrame saved to {combined_csv_path}")

        # Generate bar plots for every column except "Scenario"
        for column in combined_dataframe.columns:
            if column != "Scenario":  # Use "Scenario" for grouping
                # Check if the column is numeric
                if pd.api.types.is_numeric_dtype(combined_dataframe[column]):
                    # Create the DataFrame grouped by the 'Scenario' column
                    grouped_data = combined_dataframe.groupby("Scenario")[column].mean().to_frame().transpose()

                    # Generate a bar plot using Plotly
                    figure = plgo.Figure()

                    # Add bar plot
                    figure.add_trace(
                        plgo.Bar(
                            x=grouped_data.columns,
                            y=grouped_data.iloc[0].values,
                            marker_color=colors[: len(grouped_data.columns)],  # Select the necessary number of colors
                        )
                    )

                    # Configure layout
                    figure.update_layout(
                        title=column,
                        xaxis_title=grouped_data.columns.name if grouped_data.columns.name else "Scenario",
                        yaxis_title=column,
                        height=600,
                        width=1200,
                        barmode="group",
                        bargap=0,
                        bargroupgap=0.25,
                        showlegend=False,
                        font=dict(family="Arial", size=20, color="black"),
                    )

                    # Save plot as a SVG file
                    output_path = pattern_folder / f"{column}.svg"
                    figure.write_image(output_path, format="svg", engine="kaleido")
                else:
                    print(f"Skipping non-numeric column: {column} in pattern: {pattern}")

print(f"Bar plots and combined CSV files saved in {output_base_directory}.")
