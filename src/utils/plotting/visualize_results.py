# -*- coding: utf-8 -*-

"""Graphing tool for multiple CSV files using Hydra."""

import os
import re
from typing import Optional, List

import hydra
import pandas as pd
import numpy as np
import plotly.graph_objects as plgo
from omegaconf import DictConfig


# === HARDCODED OUTPUT FORMAT SWITCH ===
# Setze hier "svg" oder "pdf"
OUTPUT_FORMAT = "pdf"  # oder "pdf"
assert OUTPUT_FORMAT in ("svg", "pdf")
FILE_EXT = ".svg" if OUTPUT_FORMAT == "svg" else ".pdf"

ENERGY_COLOR_MAPPING = {
    "DistrictCooling:Facility [kWh]": "#003554",
    "DistrictCooling:Facility [kWh](Hourly)": "#003554",
    "DistrictHeatingWater:Facility [kWh]": "#af4d98",
    "DistrictHeatingWater:Facility [kWh](Hourly)": "#af4d98",
    "Total_Production_Internal_Gains [kWh]": "#b6ce44",
    "Total_Surface_Heat_Storage_Energy [kWh]": "#00a9d2",
    "Waste Heat [kWh]": "#7a6c5d",
}

# Temperature pattern detection (unchanged)
TEMP_PATTERNS = [
    "Site Outdoor Air Drybulb Temperature",
    "Zone Air Temperature",
    "Zone Thermostat Cooling Setpoint Temperature",
    "Zone Thermostat Heating Setpoint Temperature",
]

def _is_temperature_column(col: str) -> bool:
    c = str(col)
    return any(p in c for p in TEMP_PATTERNS)

# Feste Styles (Farbe + Dash) je Temperatur-Pattern: immer gleich
TEMP_STYLE_MAPPING = {
    "Site Outdoor Air Drybulb Temperature": dict(color="#1f77b4", dash="dash", width=2),        # Blau, gestrichelt
    "Zone Air Temperature": dict(color="#9467bd", dash="dot", width=2),                         # Lila, gepunktet
    "Zone Thermostat Cooling Setpoint Temperature": dict(color="#17becf", dash="longdash", width=2),   # Cyan, lang gestr.
    "Zone Thermostat Heating Setpoint Temperature": dict(color="#d62728", dash="longdashdot", width=2),# Rot, langdashdot
}

def _temp_style_for(col: str) -> dict:
    """Returns the fixed style for a temperature column based on TEMP_PATTERNS."""
    for pat in TEMP_PATTERNS:
        if pat in str(col):
            return TEMP_STYLE_MAPPING[pat]
    # Fallback
    return dict(color="#7f7f7f", dash="dash", width=2)

def save_figure(fig: plgo.Figure, path: str) -> str:
    """Save Plotly figure in the chosen format and return the final path."""
    base, ext = os.path.splitext(path)
    out = base + FILE_EXT if not ext or ext.lower() not in (".svg", ".pdf") else path
    fig.write_image(out, format=OUTPUT_FORMAT)
    # fig.write_image(out, format=OUTPUT_FORMAT, engine="kaleido")
    return out


class Debug:
    """Debugging class for verbose output."""

    verbose: bool = False

    @staticmethod
    def message(message: str) -> None:
        """Print a message on the console if verbose output is enabled."""
        if Debug.verbose:
            print(message)

    @staticmethod
    def progress(char: str = ".", initial: bool = False) -> None:
        """Print progress indicator dots on the console if verbose output is enabled."""
        if Debug.verbose:
            if initial:
                print("    ", end="")
            print(char, end="", flush=True)


class Diagram:
    """Main class for the barplot diagram creation."""

    def __init__(self, source: str, graph_type: str, combined: bool) -> None:
        self.type = graph_type
        self.combined = combined
        self.data = pd.read_csv(source).set_index("Scenario")
        Debug.message(f"... Loaded data from {source}")

    def draw_figure(self, f_data: pd.DataFrame) -> plgo.Bar:
        """Generate a single Plotly figure."""
        colors = [
            "gray",
            "#00a9d2",
            "#b6ce44",
            "#f49080",
            "#af4d98",
            "#d66ba0",
            "#003554",
            "#3f6634",
            "#7a6c5d",
            "#345511",
        ]
        if self.type == "percentage":
            colors.pop(0)

        y_vals = f_data.iloc[0].values.astype(float)

        # Prozent-Beschriftungen nur, wenn explizit "percentage"
        text_kwargs = {}
        if self.type == "percentage":
            # Prozent-Beschriftungen
            if np.nanmax(np.abs(y_vals)) <= 1.05:
                labels = [f"{v * 100:.0f}%" if np.isfinite(v) else "" for v in y_vals]
            else:
                labels = [f"{v:.0f}%" if np.isfinite(v) else "" for v in y_vals]
            text_kwargs = dict(
                text=labels,
                textposition="outside",
                cliponaxis=False,
                textfont=dict(size=14),
            )
        else:
            # Numbers for other types
            labels = [f"{v:.0f}" if np.isfinite(v) else "" for v in y_vals]
            text_kwargs = dict(
                text=labels,
                textposition="outside",
                cliponaxis=False,
                textfont=dict(size=14),
            )

        return plgo.Bar(x=f_data.columns, y=y_vals, marker_color=colors, **text_kwargs)

    def generate_plots(self, outfile: str) -> None:
        """Generate plots (either combined or separate)."""
        if self.combined:
            self.generate_combined_barplots(outfile)
        else:
            self.generate_individual_barplots(outfile)

    def write_svg(self, file: str) -> None:
        """Save the generated figure to a file using the selected format."""
        if Debug.verbose:
            self.figure.show()
        else:
            save_figure(self.figure, file)  # File extension will be enforced

    def generate_individual_barplots(self, outfile: str) -> None:
        """Generate separate bar plots for each KPI."""
        for i, col_name in enumerate(self.data.columns):
            f_data = self.data.iloc[:, i].to_frame().transpose()
            self.figure = plgo.Figure()
            self.figure.add_trace(self.draw_figure(f_data))

            match = re.search(r"\[(.*?)\]", col_name)
            y_axis_label: Optional[str] = match.group(1) if match else col_name

            self.figure.update_layout(
                title=col_name,
                xaxis_title=f_data.columns.name if f_data.columns.name else "X-Axis",
                yaxis_title=y_axis_label,
                height=600,
                width=1200,
                barmode="group",
                bargap=0,
                bargroupgap=0.25,
                showlegend=False,
                font=dict(family="Arial", size=20, color="black"),
                uniformtext_minsize=12,
                uniformtext_mode="hide",
                margin=dict(t=80)  # Space for labels above
            )

            safe_col = re.sub(r"[^\w\-\.]", "_", col_name.split(" [")[0])  # Clean filename up to " ["
            base, _ = os.path.splitext(outfile)
            output_file = f"{base}_{safe_col}"  # no extension here
            self.write_svg(output_file)  # Extension via save_figure

    def generate_combined_barplots(self, outfile: str) -> None:
        """Generate a single output image with all plots combined."""
        f_data = self.data.transpose()
        f_size = len(f_data)

        self.figure = plgo.Figure()
        for _, row in f_data.iterrows():
            self.figure.add_trace(self.draw_figure(row.to_frame().transpose()))

        self.figure.update_layout(
            height=600 * f_size,
            width=1200,
            barmode="group",
            bargap=0,
            bargroupgap=0.25,
            showlegend=False,
            uniformtext_minsize=12,
            uniformtext_mode="hide",
            margin=dict(t=80)
        )
        self.write_svg(outfile)


class TimeseriesDiagram:
    """Class TimeseriesDiagram:
    A class to process energy analysis data, generate seasonal and grouped plots, and save them to a specified directory.

    Attributes:
        None

    Methods:
        __init__(self):
            Initializes the TimeseriesDiagram object and prepares for analysis and plotting by setting up internal data structures or properties.

        combine_analysis_files(self, file_paths: list[str]) -> pd.DataFrame:
            Combines multiple CSV files into a single DataFrame while ensuring that global columns like 'Date/Time',
            'Waste Heat [kWh]', and 'Total_Production_Internal_Gains [kWh]' are handled consistently. Updates column names to
            include scenario-specific prefixes and saves the combined DataFrame to a specified directory.

        plot_seasonal_groups(self, combined_df: pd.DataFrame, output_dir: str) -> None:
            Generates and saves time-series plots for defined seasonal periods (winter and summer weeks) based on grouped scenarios and columns. Ensures plots are saved in the specified output directory.

        _generate_filtered_plot(
            self,
            combined_df: pd.DataFrame,
            scenarios: list[str],
            columns: list[str],
            output_path: str,
            title: str,
            color_mapping: dict
        ) -> None:
            Generates and saves a filtered plot for specific scenarios and columns using the given data. Configures plot appearance with titles, colors, and labels derived from input parameters.

    """

    def __init__(self) -> None:
        """Generate and save time-series energy analysis plots.

        Reads a CSV file with energy data, extracts relevant time periods,
        and creates year, winter, and summer week plots. The plots are saved
        as SVG images in the results directory.
        """

    def combine_analysis_files(self, file_paths: list[str]) -> pd.DataFrame:
        """Combines multiple CSV files into one DataFrame while ensuring only one global
        'Date/Time', 'Waste Heat [kWh]', or 'Total_Production_Internal_Gains [kWh]' column.
        Handles cases where not all CSVs have the same set of global columns.
        """
        combined_df = pd.DataFrame()
        scenarios = {"wh", "1b", "1c", "2b", "2c", "ig", "3b", "3c", "3d", "3e"}

        # Define global columns and a temporary DataFrame to store them (handled only once)
        global_columns = [
            "Date/Time",
            "Waste Heat [kWh]",
            "Total_Production_Internal_Gains [kWh]",
        ]
        global_temp_df = pd.DataFrame()

        for file_path in file_paths:
            Debug.message(f"... Processing file: {file_path}")
            # Extract project name and scenario name from file name
            file_name = os.path.basename(file_path)
            parts = file_name.split("_")

            if len(parts) >= 2:
                project_name = parts[0]  # Part before the first "_"
                scenario_name = parts[1]  # Part between the first and second "_"

                if scenario_name not in scenarios:
                    Debug.message(
                        f"... Ignored file {file_name}: Unknown scenario '{scenario_name}'."
                    )
                    continue  # Skip if the scenario is not recognized
            else:
                Debug.message(
                    f"... Skipping file {file_name}: Filename does not match expected format."
                )
                continue

            # Load the CSV
            try:
                temp_df = pd.read_csv(file_path)
            except FileNotFoundError:
                Debug.message(f"[WARNING] No file {file_path} found. This type of analysis was not executed yet.")
                continue  # Skip to next file

            if "Total_Surface_Heat_Storage_Energy [kWh]" in temp_df.columns:
                temp_df = temp_df.drop(
                    columns=["Total_Surface_Heat_Storage_Energy [kWh]"]
                )
            # Check and handle global columns dynamically
            # Check and handle global columns dynamically
            for col in global_columns:
                if col in temp_df.columns:
                    if col not in global_temp_df.columns:
                        # Add the column to global_temp_df if not already present
                        global_temp_df[col] = temp_df[col]
                    elif not temp_df[col].equals(global_temp_df[col]):
                        # Log a warning if a mismatch is detected but retain the original
                        Debug.message(
                            f"... Warning: '{col}' column differs across files. Retaining the first occurrence."
                        )

            # Drop any existing global columns from `temp_df`
            temp_df = temp_df.drop(columns=global_columns, errors="ignore")

            # Update column names to include the scenario name
            temp_df = temp_df.rename(
                columns=lambda col: (
                    f"{scenario_name}_{col}" if col not in global_columns else col
                )
            )

            # Combine the data into the final DataFrame (horizontal merging for scenarios)
            combined_df = pd.concat([combined_df, temp_df], axis=1)
            Debug.message(
                f"... Added data for scenario '{scenario_name}' from project '{project_name}'."
            )

        # Concatenate the global columns with the combined scenario-specific data
        combined_df = pd.concat([global_temp_df, combined_df], axis=1)
        # Rename columns with "wh" and "ig" prefixes to "base_wh" and "base_ig"
        combined_df.rename(
            columns=lambda col: col.replace("wh", "base_wh").replace("ig", "base_ig"),
            inplace=True,
        )

        # Debug output to verify renaming
        Debug.message(f"Columns after renaming: {list(combined_df.columns)}")

        # Save the combined DataFrame as a CSV file
        output_csv_path = "../results/single_building_results/combined_analysis_data.csv"  # Update the path as needed
        combined_df.to_csv(output_csv_path, index=False)
        Debug.message(f"... Combined DataFrame saved to {output_csv_path}.")

        Debug.message("... Combined all files into a single DataFrame.")
        return combined_df

    def plot_seasonal_groups(self, combined_df: pd.DataFrame, output_dir: str) -> None:
        """Generates winter and summer plots for each scenario group in the filters."""
        os.makedirs(output_dir, exist_ok=True)  # Ensure the output directory exists

        # Define colors for scenarios
        color_mapping = {
            "wh": "#1f77b4",  # Blue: Waste Heat for base scenario
            "1b": "#ff7f0e",  # Orange
            "1c": "#2ca02c",  # Green
            "2b": "#d62728",  # Red
            "2c": "#9467bd",  # Purple
            "ig": "#8c564b",  # Brown: Internal Gains for base scenario
            "3b": "#e377c2",  # Pink
            "3c": "red",  # Gray
            "3d": "orange",  # Yellow-Green
            "3e": "#17becf",  # Cyan
            "Waste Heat [kWh]": "#7a6c5d",
            "Total_Production_Internal_Gains [kWh]": "#b6ce44",
        }

        # Define the grouped scenarios and columns for plotting
        filters = {
            "waste_heat_heating": {
                "scenarios": ["base_wh", "1b", "1c", "2b", "2c"],
                "columns": [
                    "DistrictHeatingWater:Facility [kWh](Hourly)",
                    "Waste Heat [kWh]",
                ],
            },
            "waste_heat_cooling": {
                "scenarios": ["base_wh", "1b", "1c", "2b", "2c"],
                "columns": [
                    "DistrictCooling:Facility [kWh](Hourly)",
                    "Waste Heat [kWh]",
                ],
            },
            "internal_gains_heating": {
                "scenarios": ["base_ig", "3b", "3c", "3d", "3e"],
                "columns": [
                    "DistrictHeatingWater:Facility [kWh]",
                    "Total_Production_Internal_Gains [kWh]",
                ],
            },
            "internal_gains_cooling": {
                "scenarios": ["base_ig", "3b", "3c", "3d", "3e"],
                "columns": [
                    "DistrictCooling:Facility [kWh]",
                    "Total_Production_Internal_Gains [kWh]",
                ],
            },
        }

        # Define winter and summer week ranges
        winter_week_df = combined_df.iloc[24:194]  # Winter week
        summer_week_df = combined_df.iloc[4391:4560]  # Summer week

        # Loop through each filter to generate plots for winter and summer
        for plot_name, filter_data in filters.items():
            self._generate_filtered_plot(
                combined_df=winter_week_df,
                scenarios=filter_data["scenarios"],
                columns=filter_data["columns"],
                output_path=os.path.join(output_dir, f"{plot_name}_winter.svg"),
                title=f"{plot_name} (Winter Week)",
                color_mapping=color_mapping,
            )

            self._generate_filtered_plot(
                combined_df=summer_week_df,
                scenarios=filter_data["scenarios"],
                columns=filter_data["columns"],
                output_path=os.path.join(output_dir, f"{plot_name}_summer.svg"),
                title=f"{plot_name} (Summer Week)",
                color_mapping=color_mapping,
            )

    def _generate_filtered_plot(
        self,
        combined_df: pd.DataFrame,
        scenarios: list[str],
        columns: list[str],
        output_path: str,
        title: str,
        color_mapping: dict,
    ) -> None:
        """Generates filtered plots including right °C axis with fixed styles."""
        fig = plgo.Figure()

        # Energy traces (left axis, per scenario)
        for scenario in scenarios:
            for column in columns:
                scenario_column = f"{scenario}_{column}"
                if scenario_column in combined_df.columns:
                    fig.add_trace(
                        plgo.Scatter(
                            x=combined_df["Date/Time"],
                            y=combined_df[scenario_column],
                            mode="lines",
                            name=f"{scenario} - {column}",
                            line=dict(color=color_mapping.get(scenario, "#7f7f7f"), width=2),
                            yaxis="y",
                    )
                )

        # Global energy columns (without prefix) with fixed colors
        for column in columns:
            if column in combined_df.columns:
                col_color = ENERGY_COLOR_MAPPING.get(column, color_mapping.get(column, "#7f7f7f"))
                fig.add_trace(
                    plgo.Scatter(
                        x=combined_df["Date/Time"],
                        y=combined_df[column],
                        mode="lines",
                        name=f"Global - {column}",
                        line=dict(color=col_color, width=2),
                        yaxis="y",
                    )
                )

        # Temperature traces (right axis, °C) – fixed style per pattern
        added_temp = False

        # Scenario-specific temperature columns
        for scenario in scenarios:
            prefix = f"{scenario}_"
            scenario_temp_cols = [
                c for c in combined_df.columns
                if c.startswith(prefix) and _is_temperature_column(c)
            ]
            for c in scenario_temp_cols:
                fig.add_trace(
                    plgo.Scatter(
                        x=combined_df["Date/Time"],
                        y=combined_df[c],
                        mode="lines",
                        name=c,
                        line=_temp_style_for(c),
                        yaxis="y2",
                    )
                )
                added_temp = True

        # Global temperature columns (without prefix)
        global_temp_cols = [
            c for c in combined_df.columns
            if _is_temperature_column(c) and not any(c.startswith(f"{s}_") for s in scenarios)
        ]
        for c in global_temp_cols:
            fig.add_trace(
                plgo.Scatter(
                    x=combined_df["Date/Time"],
                    y=combined_df[c],
                    mode="lines",
                    name=c,
                    line=_temp_style_for(c),
                    yaxis="y2",
                )
            )
            added_temp = True

        # Layout
        layout = dict(
            title=f"{title}",
            xaxis_title="Date/Time",
            yaxis_title="kWh",
            legend_title="Legend",
            width=1600,
            font=dict(family="Arial", size=18, color="black"),
            xaxis=dict(tickangle=30, tickfont=dict(color="black", size=12, family="Arial")),
        )
        if added_temp:
            layout["yaxis2"] = dict(title="°C", overlaying="y", side="right", showgrid=False)

        fig.update_layout(**layout)
        final_path = save_figure(fig, output_path)
        Debug.message(f"... Plot saved to {final_path}.")




    def make_analysis_timeseries_plots(self, csv_path: str) -> None:
        # ...
        def save_plot(
            dataframe: pd.DataFrame,
            path_no_ext: str,
            title_suffix: str,
            tick_interval: int,
            scenario: str,
            tickfont: int,
        ) -> str:
            # Separate columns
            cols = [c for c in dataframe.columns if c != "Date/Time"]
            temp_cols = [c for c in cols if _is_temperature_column(c)]
            energy_cols = [c for c in cols if c not in temp_cols]

            fig = plgo.Figure()

            # Energy traces (left) with fixed colors
            for column in energy_cols:
                col_color = ENERGY_COLOR_MAPPING.get(column, "#7f7f7f")
                fig.add_trace(
                    plgo.Scatter(
                        x=dataframe["Date/Time"],
                        y=dataframe[column],
                        mode="lines",
                        name=column,
                        line=dict(color=col_color, width=2),
                        yaxis="y",
                    )
                )

            # Temperature traces (right) with fixed styles
            added_temp = False
            for column in temp_cols:
                fig.add_trace(
                    plgo.Scatter(
                        x=dataframe["Date/Time"],
                        y=dataframe[column],
                        mode="lines",
                        name=column,
                        line=_temp_style_for(column),
                        yaxis="y2",
                    )
                )
                added_temp = True

            # Titel
            if "3" in str(scenario):
                title = f"Demand, Internal Gains and Surface Energy Storage Over Time {title_suffix} {scenario}"
            elif "1" in str(scenario) or "2" in str(scenario):
                title = f"Demand and Waste Heat Over Time {title_suffix} {scenario}"
            else:
                title = f"Energy Analysis Over Time {title_suffix} {scenario}"

            layout = dict(
                title=title,
                xaxis_title="Date/Time",
                yaxis_title="kWh",
                xaxis=dict(
                    tickmode="array",
                    tickvals=dataframe["Date/Time"][::tick_interval],
                    tickangle=30,
                    tickfont=dict(color="black", size=tickfont, family="Arial"),
                    automargin=True,
                ),
                legend_title="Legend",
                width=1600,
                font=dict(family="Arial", size=18, color="black"),
            )
            if added_temp:
                layout["yaxis2"] = dict(title="°C", overlaying="y", side="right", showgrid=False)

            fig.update_layout(**layout)
            final_path = save_figure(fig, path_no_ext)
            return final_path

        qualitative_df = pd.read_csv(csv_path)
        winter_week_df = qualitative_df.iloc[24:194]
        summer_week_df = qualitative_df.iloc[4391:4560]

        file_name = os.path.basename(csv_path)
        scenario_name = file_name.split("_analysis_data")[0]

        results_dir = os.path.abspath(os.path.join(os.getcwd(), "..", "results/single_building_results"))
        os.makedirs(results_dir, exist_ok=True)

        # Pfade ohne Endung
        full_plot_path = os.path.join(results_dir, f"{scenario_name}_analysis_year")
        winter_plot_path = os.path.join(results_dir, f"{scenario_name}_analysis_winter_week")
        summer_plot_path = os.path.join(results_dir, f"{scenario_name}_analysis_summer_week")

        p1 = save_plot(
            qualitative_df.drop(["Total_Surface_Heat_Storage_Energy [kWh]"], axis=1, errors="ignore"),
            full_plot_path,
            "- one year",
            tick_interval=168,
            scenario=scenario_name,
            tickfont=12,
        )
        p2 = save_plot(
            winter_week_df,
            winter_plot_path,
            "- winter week",
            tick_interval=24,
            scenario=scenario_name,
            tickfont=18,
        )
        p3 = save_plot(
            summer_week_df,
            summer_plot_path,
            "- summer week",
            tick_interval=24,
            scenario=scenario_name,
            tickfont=18,
        )

        print(f"[INFO] Year plot saved to {p1}")
        print(f"[INFO] Week plot saved to {p2}")
        print(f"[INFO] Week plot saved to {p3}")

    @staticmethod
    def plot_heat_comparison_timeseries(
        df: pd.DataFrame,
        heat_load_column: str,
        industrial_process_heat_column: str,
        output_dir: str,
        filename_prefix: str,
        title_prefix: Optional[str] = None,
        highlight_areas: bool = True,
        plot_full_year: bool = True,
        plot_seasons: bool = True,
    ) -> List[str]:
        """Creates time series plots of heat load vs industrial process heat with deficit/surplus highlighting.

        Args:
            df (pd.DataFrame): DataFrame containing time series data with datetime index
            heat_load_column (str): Column name for heat load data
            industrial_process_heat_column (str): Column name for industrial process heat data
            output_dir (str): Directory to save the plot files
            filename_prefix (str): Prefix for the output filenames
            title_prefix (str, optional): Prefix for the plot titles, defaults to filename_prefix if None
            highlight_areas (bool, optional): Whether to highlight deficit/surplus areas. Defaults to True.
            plot_full_year (bool, optional): Whether to create a full year plot. Defaults to True.
            plot_seasons (bool, optional): Whether to create seasonal plots (winter and summer week). Defaults to True.

        Returns:
            List[str]: Paths to the created plot files
        """
        # Ensure output directory exists
        os.makedirs(output_dir, exist_ok=True)

        if title_prefix is None:
            title_prefix = filename_prefix

        # Create copy of DataFrame with Date/Time column for plotting
        plot_df = df.copy()
        plot_df.reset_index(inplace=True)
        plot_df.rename(columns={plot_df.columns[0]: "Date/Time"}, inplace=True)

        # Calculate deficit/surplus
        plot_df["deficit_surplus"] = (
            plot_df[industrial_process_heat_column] - plot_df[heat_load_column]
        )

        created_files = []


        def save_plot(
            dataframe: pd.DataFrame,
            time_period: str,
            tick_interval: int,
            tickfont: int
        ) -> str:
            """Creates and saves a plot for a specific time period."""
            color_mapping = {
                "DistrictCooling:Facility [kWh]": "#003554",
                "DistrictCooling:Facility [kWh](Hourly)": "#003554",
                "DistrictHeatingWater:Facility [kWh]": "#af4d98",
                "DistrictHeatingWater:Facility [kWh](Hourly)": "#af4d98",
                "Total_Production_Internal_Gains [kWh]": "#b6ce44",
                "Total_Surface_Heat_Storage_Energy [kWh]": "#00a9d2",
                "Waste Heat [kWh]": "#7a6c5d",
            }

            heat_load_color = color_mapping.get(heat_load_column, "#af4d98")
            industrial_process_heat_color = color_mapping.get(industrial_process_heat_column, "#00a9d2")
            surplus_color = "rgba(182, 206, 68, 0.3)"
            deficit_color = "rgba(244, 144, 128, 0.3)"

            fig = plgo.Figure()

            # Hauptlinien
            fig.add_trace(
                plgo.Scatter(
                    x=dataframe["Date/Time"],
                    y=dataframe[heat_load_column],
                    mode="lines",
                    name=heat_load_column,
                    line=dict(color=heat_load_color, width=2),
                    marker=dict(opacity=0)
                )
            )
            fig.add_trace(
                plgo.Scatter(
                    x=dataframe["Date/Time"],
                    y=dataframe[industrial_process_heat_column],
                    mode="lines",
                    name=industrial_process_heat_column,
                    line=dict(color=industrial_process_heat_color, width=2),
                    marker=dict(opacity=0)
                )
            )

            # Shade deficit/surplus
            if highlight_areas:
                is_surplus = dataframe['deficit_surplus'] > 0
                surplus_in_legend = False
                deficit_in_legend = False
                change_indices = []
                prev_status = is_surplus.iloc[0]
                for i in range(1, len(is_surplus)):
                    curr_status = is_surplus.iloc[i]
                    if curr_status != prev_status:
                        change_indices.append(i)
                        prev_status = curr_status
                segment_boundaries = [0] + change_indices + [len(dataframe)]

                for i in range(len(segment_boundaries) - 1):
                    start_idx = segment_boundaries[i]
                    end_idx = segment_boundaries[i + 1]
                    if end_idx - start_idx <= 2:
                        continue

                    segment = dataframe.iloc[start_idx:end_idx]
                    segment_surplus = is_surplus.iloc[start_idx]

                    if segment_surplus:
                        fill_color = surplus_color
                        name = "Surplus"
                        show_in_legend = not surplus_in_legend
                        surplus_in_legend = True
                        x_fill = segment["Date/Time"].tolist() + segment["Date/Time"].tolist()[::-1]
                        y_fill = segment[heat_load_column].tolist() + segment[industrial_process_heat_column].tolist()[::-1]
                    else:
                        fill_color = deficit_color
                        name = "Deficit"
                        show_in_legend = not deficit_in_legend
                        deficit_in_legend = True
                        x_fill = segment["Date/Time"].tolist() + segment["Date/Time"].tolist()[::-1]
                        y_fill = segment[industrial_process_heat_column].tolist() + segment[heat_load_column].tolist()[::-1]

                    fig.add_trace(
                        plgo.Scatter(
                            x=x_fill,
                            y=y_fill,
                            fill="toself",
                            fillcolor=fill_color,
                            mode="none",
                            line=dict(width=0),
                            name=name,
                            showlegend=show_in_legend,
                            hoverinfo="none"
                        )
                    )

            fig.update_layout(
                title=f"{title_prefix} - Heat Load vs Industrial Process Heat - {time_period}",
                xaxis_title="Date/Time",
                yaxis_title="kWh",
                xaxis=dict(
                    tickmode="array",
                    tickvals=dataframe["Date/Time"][::tick_interval],
                    tickangle=30,
                    tickfont=dict(color="black", size=tickfont, family="Arial"),
                    automargin=True,
                    gridcolor='white',
                    showgrid=True,
                ),
                yaxis=dict(
                    gridcolor='white',
                    showgrid=True,
                ),
                legend_title="Legend",
                width=1600,
                font=dict(family="Arial", size=18, color="black"),
                plot_bgcolor='#e5ecf6',
                paper_bgcolor='white',
            )

            # Path without extension + Save via central switch (SVG/PDF)
            path_no_ext = os.path.join(
                output_dir,
                f"{filename_prefix}_{time_period.replace(' ', '_').lower()}"
            )
            final_path = save_figure(fig, path_no_ext)
            Debug.message(f"... {time_period} plot saved to {final_path}")
            print(f"[INFO] {time_period} plot saved to {final_path}")
            created_files.append(final_path)
            return final_path

        # Volljahr
        if plot_full_year:
            save_plot(
                dataframe=plot_df,
                time_period="Full Year",
                tick_interval=168,
                tickfont=12
            )

        # Winterwoche
        if plot_seasons:
            winter_start, winter_end = 24, 194
            if len(plot_df) > winter_end:
                winter_week_df = plot_df.iloc[winter_start:winter_end]
                save_plot(
                    dataframe=winter_week_df,
                    time_period="Winter Week",
                    tick_interval=24,
                    tickfont=18
                )

            # Sommerwoche
            summer_start, summer_end = 4391, 4560
            if len(plot_df) > summer_end:
                summer_week_df = plot_df.iloc[summer_start:summer_end]
                save_plot(
                    dataframe=summer_week_df,
                    time_period="Summer Week",
                    tick_interval=24,
                    tickfont=18
                )
        return created_files

    @staticmethod
    def plot_heat_kpi_bars(
        cumulative_energy_df: pd.DataFrame,
        monthly_df: pd.DataFrame,
        output_dir: str,
        filename_prefix: str,
        title_prefix: Optional[str] = None,
    ) -> List[str]:
        """Creates bar plots for heat KPIs - separate plots for energy metrics.

        Args:
            cumulative_energy_df (pd.DataFrame): DataFrame containing cumulative energy KPIs
            monthly_df (pd.DataFrame): DataFrame containing monthly KPIs with monthly indices
            output_dir (str): Directory to save the plot files
            filename_prefix (str): Prefix for the output filenames
            title_prefix (str, optional): Prefix for the plot titles, defaults to filename_prefix
                if None

        Returns:
            List[str]: Paths to the created plot files
        """
        # Ensure output directory exists
        os.makedirs(output_dir, exist_ok=True)

        if title_prefix is None:
            title_prefix = filename_prefix

        created_files = []

        # Define color scheme based exactly on the Diagram class
        colors = [
            "gray",
            "#00a9d2",  # Blue
            "#b6ce44",  # Light green
            "#f49080",  # Light orange
            "#af4d98",  # Purple
            "#d66ba0",  # Pink
            "#003554",  # Dark blue
            "#3f6634",  # Dark green
            "#7a6c5d",  # Brown
            "#345511",  # Dark olive
        ]

        # Helper function to create and save KPI plots
        def create_kpi_plot(df, plot_title, output_filename):
            if df.empty:
                return None

            # Determine the primary unit for y-axis
            primary_unit = df["Unit"].iloc[0] if not df.empty else ""

            fig = plgo.Figure()

            # Check for percentage metrics (like Demand Coverage)
            percentage_rows = df[df["Unit"] == "%"]
            has_percentage = not percentage_rows.empty

            # Lists to track values for range calculation
            primary_y_values = []

            # Add each metric
            for i, row in df.iterrows():
                metric, value, unit = row["Metric"], row["Value"], row["Unit"]

                # Special handling for Heat Multipliers: markers with text, no legend
                if "Heat Multiplier" in metric:
                    fig.add_trace(
                        plgo.Scatter(
                            x=[metric],
                            y=[value],
                            mode="markers+text",
                            name=f"{metric} - {unit}",
                            text=[f"{value:.2f}"],
                            textposition="top center",
                            marker=dict(size=15, color=colors[i % len(colors)]),
                            showlegend=False
                        )
                    )
                    primary_y_values.append(value)

                # Handle % metrics (Demand Coverage, Curtailment) on secondary axis
                elif unit == "%":
                    fig.add_trace(
                        plgo.Bar(
                            x=[metric],
                            y=[value],
                            name=f"{metric} - {unit}",
                            marker_color=colors[i % len(colors)],
                            yaxis="y2",  # Use secondary y-axis
                        )
                    )

                # Standard bars (kWh, etc.)
                else:
                    fig.add_trace(
                        plgo.Bar(
                            x=[metric],
                            y=[value],
                            name=f"{metric} - {unit}",
                            marker_color=colors[i % len(colors)],
                        )
                    )
                    primary_y_values.append(value)

            # Calculate y-axis range to properly align zeros
            min_val = (
                min(0, min(primary_y_values))
                if primary_y_values
                else 0
            )
            max_val = (
                max(0, max(primary_y_values))
                if primary_y_values
                else 1
            )

            # Add some padding to the range
            range_padding = (max_val - min_val) * 0.1
            y_range = [
                min_val - range_padding if min_val < 0 else 0,
                max_val + range_padding,
            ]

            # Format layout
            layout_dict = {
                "title": plot_title,
                "width": 1200,
                "height": 600,  # Fixed height for consistency
                "barmode": "group",
                "bargap": 0.2,
                "bargroupgap": 0.1,
                "showlegend": True,  # Show the legend
                "legend_title": "Metrics",
                "legend": dict(
                    x=1.15,  # Position legend outside of the plot area
                    y=1.0,  # Start from the top
                    xanchor="left",  # Anchor the legend by its left side
                    yanchor="top",  # Anchor the legend by its top
                    orientation="v",  # Vertical orientation
                    traceorder="normal",  # Default order
                ),
                "font": dict(family="Arial", size=20, color="black"),
                "plot_bgcolor": "#e5ecf6",  # Light blue background
                "paper_bgcolor": "white",
                "xaxis": dict(
                    title="",
                    gridcolor="white",
                    showgrid=True,
                ),
                "yaxis": dict(
                    title=f"Value - {primary_unit}",
                    gridcolor="white",
                    showgrid=True,
                    range=y_range,
                ),
                # Add right margin to accommodate legend outside the plot
                "margin": dict(
                    r=250
                ),  # Increased right margin for legend outside the plot area
            }

            # Add secondary y-axis for Percentages if they exist
            if has_percentage:
                # Calculate appropriate scaling to align zeros
                # Use the range of the primary axis to determine the scaling
                y_range_span = y_range[1] - y_range[0]

                # Add secondary y-axis configuration with black color and proper unit format
                layout_dict["yaxis2"] = dict(
                    title="Value - %",
                    title_font=dict(color="black"),
                    tickfont=dict(color="black"),
                    overlaying="y",
                    side="right",
                    range=(
                        [
                            y_range[0] / y_range_span * 100,
                            (y_range[1] / y_range_span) * 100,
                        ]
                        if min_val < 0
                        else [0, 100]
                    ),
                    showgrid=False,
                )

            fig.update_layout(**layout_dict)

            # Save the figure
            path = os.path.join(output_dir, output_filename)
            fig.write_image(path, format="svg")
            return path

        # Plot cumulative energy KPIs
        if not cumulative_energy_df.empty:
            energy_path = create_kpi_plot(
                cumulative_energy_df,
                f"{title_prefix} - Energy KPIs",
                f"{filename_prefix}_energy_kpi.svg",
            )
            if energy_path:
                created_files.append(energy_path)
                print(f"[INFO] Energy KPI plot saved to {energy_path}")

        # Plot monthly KPIs
        if not monthly_df.empty:
            # Convert index to month names
            month_names = [
                "Jan",
                "Feb",
                "Mar",
                "Apr",
                "May",
                "Jun",
                "Jul",
                "Aug",
                "Sep",
                "Oct",
                "Nov",
                "Dec",
            ]
            monthly_df_plot = monthly_df.copy()
            monthly_df_plot.index = month_names

            # Generate individual plots for each monthly KPI
            for i, col_name in enumerate(monthly_df_plot.columns):
                fig = plgo.Figure()

                # Prepare data
                f_data = monthly_df_plot[col_name].to_frame()

                # Special handling for deficit/surplus
                if "Deficit/Surplus" in col_name:
                    values = f_data[col_name].values
                    marker_colors = [colors[2] if v >= 0 else colors[3] for v in values]

                    fig.add_trace(
                        plgo.Bar(x=month_names, y=values, marker_color=marker_colors)
                    )

                    # Add a horizontal line at y=0 for deficit/surplus
                    fig.add_shape(
                        type="line",
                        x0=-0.5,
                        y0=0,
                        x1=11.5,
                        y1=0,
                        line=dict(color="black", width=2, dash="dash"),
                    )

                    # Calculate y-axis range with some padding
                    y_min = min(0, min(values))
                    y_max = max(0, max(values))
                    range_padding = (y_max - y_min) * 0.1
                    y_range = [
                        y_min - range_padding if y_min < 0 else 0,
                        y_max + range_padding,
                    ]

                elif "%" in col_name:
                    values = f_data[col_name].values

                    # Plot on secondary y-axis
                    fig.add_trace(
                        plgo.Bar(
                            x=month_names,
                            y=values,
                            marker_color=colors[i % len(colors)],
                            yaxis="y2",  # Use secondary y-axis
                        )
                    )

                    # Add reference line at 100%
                    fig.add_shape(
                        type="line",
                        x0=-0.5,
                        y0=100,
                        x1=11.5,
                        y1=100,
                        line=dict(color="black", width=2, dash="dash"),
                        yref="y2",  # Reference to secondary y-axis
                    )

                    # Calculate appropriate range for primary axis to align with secondary
                    y_min = min(0, min(values))
                    y_max = max(100, max(values))
                    range_padding = (y_max - y_min) * 0.1
                    y_range = [
                        y_min - range_padding if y_min < 0 else 0,
                        y_max + range_padding,
                    ]

                else:
                    values = f_data[col_name].values
                    fig.add_trace(
                        plgo.Bar(
                            x=month_names,
                            y=values,
                            marker_color=colors[i % len(colors)],
                        )
                    )

                    # Calculate y-axis range with some padding
                    y_min = min(0, min(values))
                    y_max = max(0, max(values))
                    range_padding = (y_max - y_min) * 0.1
                    y_range = [
                        y_min - range_padding if y_min < 0 else 0,
                        y_max + range_padding,
                    ]

                # Extract unit from column name
                match = re.search(r"\[(.*?)\]", col_name)
                y_axis_label = match.group(1) if match else col_name

                # Format layout - consistent size
                layout_dict = {
                    "title": col_name,
                    "yaxis_title": y_axis_label,
                    "xaxis_title": "Month",
                    "height": 600,
                    "width": 1200,  # Consistent width
                    "barmode": "group",
                    "bargap": 0,
                    "bargroupgap": 0.25,
                    "showlegend": False,
                    "font": dict(family="Arial", size=20, color="black"),
                    "plot_bgcolor": "#e5ecf6",  # Light blue background
                    "paper_bgcolor": "white",
                    "xaxis": dict(
                        gridcolor="white",
                        showgrid=True,
                    ),
                    "yaxis": dict(gridcolor="white", showgrid=True, range=y_range),
                }

                # Add secondary y-axis for Percentages
                if "%" in col_name:
                    # Calculate the span of the primary axis to align zeros
                    y_range_span = y_range[1] - y_range[0]

                    # Add secondary y-axis with range [0, 100] aligned at zero with primary axis
                    layout_dict["yaxis2"] = dict(
                        title="Value - %",
                        title_font=dict(color="black"),
                        tickfont=dict(color="black"),
                        overlaying="y",
                        side="right",
                        range=(
                            [
                                y_range[0] / y_range_span * 100,
                                (y_range[1] / y_range_span) * 100,
                            ]
                            if y_min < 0
                            else [0, 100]
                        ),
                        showgrid=False,
                    )

                fig.update_layout(**layout_dict)

                # Save the figure
                safe_col_name = (
                    col_name.replace("/", "_")
                    .replace(" ", "_")
                    .replace("[", "")
                    .replace("]", "")
                )
                output_path = os.path.join(
                    output_dir, f"{filename_prefix}_monthly_{safe_col_name}.svg"
                )
                fig.write_image(output_path, format="svg")
                print(f"[INFO] Monthly KPI plot for {col_name} saved to {output_path}")
                created_files.append(output_path)

        return created_files

    @staticmethod
    def build_cumulative_energy_df(df: pd.DataFrame, unit_suffix: str = "[kWh]") -> pd.DataFrame:
        """
        Builds a DataFrame with cumulative energy values from hourly data.
        Expects hourly time series over one year. Takes all columns with 'unit_suffix'.
        Return format: Columns 'Metric', 'Value', 'Unit'.
        """
        records = []
        # If 'Date/Time' exists as column, set as index (optional)
        if "Date/Time" in df.columns:
            try:
                tmp = df.copy()
                tmp["Date/Time"] = pd.to_datetime(tmp["Date/Time"])
                tmp = tmp.set_index("Date/Time")
                df = tmp
            except Exception:
                pass

        for col in df.columns:
            if isinstance(col, str) and unit_suffix in col:
                try:
                    total_val = pd.to_numeric(df[col], errors="coerce").sum(min_count=1)
                except Exception:
                    total_val = np.nan
                records.append({"Metric": col, "Value": float(total_val) if pd.notna(total_val) else np.nan, "Unit": "kWh"})
        return pd.DataFrame.from_records(records)




@hydra.main(config_path="../../../configs", config_name="main", version_base=None)
def main(cfg: DictConfig) -> None:
    """Main function to process the input visualization configurations and generate corresponding output files.

    Args:
        cfg: A DictConfig object containing the configuration parameters for visualization. The configuration should include:
             - `visualize_single_building_results.input.infiles`: List of input file paths to process.
             - `visualize_single_building_results.input.outfile`: Path for the output file or directory.
             - `visualize_single_building_results.input.type`: Type of graph to generate (e.g., "percentage" or "column").
             - `visualize_single_building_results.input.combined`: Boolean to indicate if combined visualization should be generated.
             - `visualize_single_building_results.input.force`: Boolean to overwrite existing output files.
             - `visualize_single_building_results.input.analysis_files`: List of analysis file paths for time-series and seasonal group analysis.

    Raises:
        Exception: Catches and logs errors during individual file processing including graph generation.
        FileNotFoundError: Warns if an analysis file is not found during time-series and combined file operations.
    """
    infiles = cfg.visualize_single_building_results.input.infiles
    outfile = cfg.visualize_single_building_results.input.outfile
    graph_type = cfg.visualize_single_building_results.input.type
    combined = cfg.visualize_single_building_results.input.combined
    force = cfg.visualize_single_building_results.input.force
    analysis_files = cfg.visualize_single_building_results.input.analysis_files

    for infile in infiles:
        if os.path.isdir(outfile):
            outfile_path = os.path.join(
                outfile, os.path.basename(infile).replace(".csv", ".svg")
            )
        else:
            outfile_path = outfile.replace(
                ".svg", f"_{os.path.basename(infile).replace('.csv', '')}.svg"
            )

        try:
            base_filename = os.path.splitext(os.path.basename(infile))[0]
            # look for "percentage" denominator in the filename
            if base_filename[-8:] == "_changes":
                graph_type = "percentage"
            else:
                graph_type = "column"
            graph = Diagram(infile, graph_type, combined)
            graph.generate_plots(outfile_path)
            Debug.message(f"\nDone processing {infile} -> {outfile_path}")
        except Exception as e:
            Debug.message(f"Error processing {infile}: {e}")
            print(f"*** Could not process '{infile}', skipping.")

    timeseries_graph = TimeseriesDiagram()
    for analysis_file in analysis_files:
        try:

            timeseries_graph.make_analysis_timeseries_plots(analysis_file)
        except FileNotFoundError:
            print(
                f"[WARNING] No file {analysis_file} found. This type of analysis was not executed yet."
            )
    combined_df = timeseries_graph.combine_analysis_files(analysis_files)
    output_directory = "../results/single_building_results"
    timeseries_graph.plot_seasonal_groups(
        combined_df,
        output_directory,
    )
    print(f"[INFO] Combined time-series analysis plots saved to {output_directory}.")

    # Heat-Comparison + KPI-Bars for all 'wh' files
    for analysis_file in analysis_files:
        base = os.path.basename(analysis_file)
        if "wh" in base:

            # 1) Heat-Comparison (bereits vorhanden)
            analysis_file_df = pd.read_csv(analysis_file, index_col="Date/Time", parse_dates=True)
            scenario_name = base.split("_analysis_data")[0]
            TimeseriesDiagram.plot_heat_comparison_timeseries(
                analysis_file_df,
                "DistrictHeatingWater:Facility [kWh](Hourly)",
                "Waste Heat [kWh]",
                output_directory,
                f"{scenario_name}_heat_load_vs_industrial_process_heat",
                title_prefix=f"{scenario_name} Heat Load vs Industrial Process Heat",
            )
            print(f"[INFO] Heat load vs industrial process heat plots saved to {output_directory}.")

            # 2) KPI barplots: cumulative energy metrics from hourly values

            cumulative_energy_df = TimeseriesDiagram.build_cumulative_energy_df(analysis_file_df)  # only [kWh] columns
            cumulative_peak_df = pd.DataFrame()  # currently not available
            monthly_df = pd.DataFrame()  # currently not available

            created = TimeseriesDiagram.plot_heat_kpi_bars(
                cumulative_energy_df=cumulative_energy_df,
                cumulative_peak_df=cumulative_peak_df,
                monthly_df=monthly_df,
                output_dir=output_directory,
                filename_prefix=f"{scenario_name}_heat_kpis",
                title_prefix=f"{scenario_name} Heat KPIs",
            )
            if created:
                print(f"[INFO] KPI bar plots saved: {created}")
            else:
                print(f"[INFO] No KPI bar plots created for {scenario_name} (no data).")




if __name__ == "__main__":
    main()
