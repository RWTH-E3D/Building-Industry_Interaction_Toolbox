"""
Script to plot KPI results from waste heat analysis using bar charts.
Reads waste_heat_results.csv and creates bar chart visualizations.
"""

import logging

__author__ = "Sonja Herzogenrath"
__contact__ = "herzogenrath@e3d.rwth-aachen.de"
__copyright__ = "(c)2024-2025, E3D - RWTH Aachen University"
__version__ = "0.2"
__ai_assistance__ = "Developed with assistance from GitHub Copilot (AI model: Claude Sonnet 4.5) for code refactoring, modularization, documentation, and best practices implementation"


logger = logging.getLogger(__name__)

import os
from pathlib import Path
import pandas as pd
import plotly.graph_objects as go

# Import global plot configuration
from src.utils.plotting.plot_config import (
    get_title_config,
    get_output_format
)


def plot_kpi_bars(
    cumulative_energy_df: pd.DataFrame,
    output_dir: str,
    filename_prefix: str,
    title_prefix: str
) -> list:
    """Creates bar plots for KPI metrics.

    Args:
        cumulative_energy_df: DataFrame with columns 'Metric', 'Value', 'Unit'
        output_dir: Directory to save plots
        filename_prefix: Prefix for output filenames
        title_prefix: Title for the plot

    Returns:
        List of created file paths
    """
    os.makedirs(output_dir, exist_ok=True)

    if cumulative_energy_df.empty:
        return []

    created_files = []

    # Color scheme
    colors = [
        "gray", "#00a9d2", "#b6ce44", "#f49080", "#af4d98",
        "#d66ba0", "#003554", "#3f6634", "#7a6c5d", "#345511",
    ]

    # Determine primary unit
    primary_unit = cumulative_energy_df["Unit"].iloc[0] if not cumulative_energy_df.empty else ""

    fig = go.Figure()

    # Check for metrics that should be on secondary y-axis (percentages)
    # Required Heat Factor will be shown as a scatter point, not on any axis
    has_secondary_y = "Coverage Percentage" in cumulative_energy_df["Metric"].values

    # Add bars for each metric
    all_y_values = []
    secondary_y_values = []
    factor_value = None
    factor_metric = None

    for i, row in cumulative_energy_df.iterrows():
        metric, value, unit = row["Metric"], row["Value"], row["Unit"]

        # Format the display value
        if unit == "%":
            text_value = f"{value:.2f}%"
        elif unit == "factor":
            text_value = f"{value:.3f}"
        else:
            text_value = f"{value:.0f}"

        # Required Heat Factor is shown as a purple scatter point (not on axes)
        if metric == "Required Heat Factor":
            factor_value = value
            factor_metric = metric
            continue  # Skip adding as bar

        # Coverage Percentage goes on secondary y-axis (right) - percentage
        elif metric == "Coverage Percentage":
            secondary_y_values.append(value)
            fig.add_trace(
                go.Bar(
                    x=[metric],
                    y=[value],
                    name=f"{metric} [{unit}]",
                    marker_color=colors[i % len(colors)],
                    yaxis="y2",
                    text=[text_value],
                    textposition="outside",
                    textfont=dict(size=18),
                )
            )
        else:
            # All other metrics (energy values) on primary y-axis (left)
            all_y_values.append(value)
            fig.add_trace(
                go.Bar(
                    x=[metric],
                    y=[value],
                    name=f"{metric} [{unit}]",
                    marker_color=colors[i % len(colors)],
                    text=[text_value],
                    textposition="outside",
                    textfont=dict(size=18),
                )
            )

    # Add Required Heat Factor as a purple scatter point
    if factor_value is not None:
        # Position the point between bars (floating, not tied to axes)
        fig.add_trace(
            go.Scatter(
                x=[factor_metric],
                y=[factor_value],
                mode='markers+text',
                name=f"{factor_metric} [factor]",
                marker=dict(
                    color='#af4d98',  # Purple color
                    size=20,
                    symbol='circle',
                    line=dict(color='white', width=2)
                ),
                text=[f"{factor_value:.3f}"],
                textposition="top center",
                textfont=dict(size=18, color='#af4d98'),
                showlegend=True,
            )
        )

    # Calculate y-axis range for primary axis (energy values in kWh)
    min_val = min(all_y_values) if all_y_values else 0
    max_val = max(all_y_values) if all_y_values else 1
    range_padding = (max_val - min_val) * 0.15  # Increased padding for text labels

    primary_range = [
        min_val - range_padding if min_val < 0 else 0,
        max_val + range_padding,
    ]

    # Calculate y-axis range for secondary axis (percentages)
    if secondary_y_values:
        secondary_min = min(0, min(secondary_y_values))
        secondary_max = max(secondary_y_values)
        secondary_padding = (secondary_max - secondary_min) * 0.15  # Increased padding for text labels
        secondary_range = [
            secondary_min - secondary_padding if secondary_min < 0 else 0,
            secondary_max + secondary_padding,
        ]
    else:
        secondary_range = [0, 100]

    # Layout configuration
    title_text = title_prefix if get_title_config() else None

    layout_dict = {
        "title": title_text,
        "width": 1200,
        "height": 600,
        "barmode": "group",
        "bargap": 0.2,
        "bargroupgap": 0.1,
        "showlegend": True,
        "legend_title": "Metrics",
        "legend": dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0.0),
        "font": dict(family="CMU Serif, Computer Modern, serif", size=26, color="black"),
        "template": "plotly_white",
        "xaxis": dict(
            title="",
            showgrid=True, gridcolor="#D3D3D3", gridwidth=1,
        ),
        "yaxis": dict(
            title="Energy [kWh]",
            range=primary_range,
            showgrid=True, gridcolor="#D3D3D3", gridwidth=1,
        ),
    }

    # Add secondary y-axis for percentages
    if secondary_y_values:
        layout_dict["yaxis2"] = dict(
            title="Coverage [%]",
            range=secondary_range,
            tickfont=dict(color="black"),
            overlaying="y",
            side="right",
            showgrid=False,
        )

    fig.update_layout(**layout_dict)

    # Save plot based on global OUTPUT_FORMAT configuration
    output_format = get_output_format()

    if output_format == 'pdf':
        output_file = os.path.join(output_dir, f"{filename_prefix}_energy_kpi.pdf")
        try:
            fig.write_image(output_file, format="pdf", engine="kaleido")
            created_files.append(output_file)
            logger.info(f" PDF saved: {output_file}")
        except Exception as e:
            # Fallback to HTML if PDF export fails
            logger.warning(f" PDF export failed ({e}), falling back to HTML")
            output_file = os.path.join(output_dir, f"{filename_prefix}_energy_kpi.html")
            fig.write_html(output_file, include_plotlyjs="cdn")
            created_files.append(output_file)
            logger.info(f" HTML saved: {output_file}")
    elif output_format == 'svg':
        output_file = os.path.join(output_dir, f"{filename_prefix}_energy_kpi.svg")
        try:
            fig.write_image(output_file, format="svg", engine="kaleido")
            created_files.append(output_file)
            logger.info(f" SVG saved: {output_file}")
        except Exception as e:
            # Fallback to HTML if SVG export fails
            logger.warning(f" SVG export failed ({e}), falling back to HTML")
            output_file = os.path.join(output_dir, f"{filename_prefix}_energy_kpi.html")
            fig.write_html(output_file, include_plotlyjs="cdn")
            created_files.append(output_file)
            logger.info(f" HTML saved: {output_file}")
    else:  # html
        output_file = os.path.join(output_dir, f"{filename_prefix}_energy_kpi.html")
        fig.write_html(output_file, include_plotlyjs="cdn")
        created_files.append(output_file)
        logger.info(f" HTML saved: {output_file}")

    return created_files


def prepare_kpi_dataframe(results_df: pd.DataFrame, scenario_name: str) -> tuple:
    """
    Convert waste heat results CSV to the format expected by plot_kpi_bars.

    Returns:
        tuple: (cumulative_energy_df, cumulative_peak_df, monthly_df)
    """
    # Get the row for the specific scenario
    scenario_row = results_df[results_df['Scenario'] == scenario_name]

    if scenario_row.empty:
        return pd.DataFrame(), pd.DataFrame(), pd.DataFrame()

    # Extract energy KPIs according to specification
    energy_metrics = []

    # 1. Heat Load = Total heating energy [kWh]
    heat_load = 0.0
    if 'Total heating energy [kWh]' in scenario_row.columns:
        heat_load = float(scenario_row['Total heating energy [kWh]'].iloc[0])
        energy_metrics.append({
            'Metric': 'Heat Load',
            'Value': heat_load,
            'Unit': 'kWh'
        })

    # 2. Waste Heat - extract from "Total waste heat unused [kWh]" first row
    # Format: "heating: {value}, cooling: {value}" or just a number
    waste_heat = 0.0
    if 'Total waste heat unused [kWh]' in scenario_row.columns:
        unused_value = str(scenario_row['Total waste heat unused [kWh]'].iloc[0])

        # Check if it's the first row (base case) with format "heating: X, cooling: Y"
        if 'heating:' in unused_value:
            # Parse the heating value
            import re
            match = re.search(r'heating:\s*([\d.]+)', unused_value)
            if match:
                waste_heat = float(match.group(1))
        else:
            # For other rows, calculate total waste heat from used + unused
            try:
                waste_heat_unused = float(unused_value)
                waste_heat_used = 0.0
                if 'Total Waste heat used [kWh]' in scenario_row.columns:
                    try:
                        waste_heat_used = float(scenario_row['Total Waste heat used [kWh]'].iloc[0])
                    except (ValueError, TypeError):
                        pass
                waste_heat = waste_heat_used + waste_heat_unused
            except (ValueError, TypeError):
                pass

        energy_metrics.append({
            'Metric': 'Waste Heat',
            'Value': waste_heat,
            'Unit': 'kWh'
        })

    # 3. Deficit/Surplus = Waste Heat - Heat Load
    deficit_surplus = waste_heat - heat_load
    energy_metrics.append({
        'Metric': 'Deficit/Surplus',
        'Value': deficit_surplus,
        'Unit': 'kWh'
    })

    # 4. Coverage Percentage = Percentage of waste heat in facility energy need for heating [%]
    if 'Percentage of waste heat in facility energy need for heating [%]' in scenario_row.columns:
        coverage_pct = float(scenario_row['Percentage of waste heat in facility energy need for heating [%]'].iloc[0])
        energy_metrics.append({
            'Metric': 'Coverage Percentage',
            'Value': coverage_pct,
            'Unit': '%'
        })

    # 5. Required Heat Factor: Calculate factor such that waste_heat * factor = heat_load
    # This shows how much the waste heat needs to be scaled to meet the heat load
    # Only include if waste heat is less than demand (heat load)
    if waste_heat > 0 and waste_heat < heat_load:
        required_heat_factor = heat_load / waste_heat
        energy_metrics.append({
            'Metric': 'Required Heat Factor',
            'Value': required_heat_factor,
            'Unit': 'factor'
        })

    cumulative_energy_df = pd.DataFrame(energy_metrics)

    # For now, return empty DataFrames for peak and monthly data
    cumulative_peak_df = pd.DataFrame()
    monthly_df = pd.DataFrame()

    return cumulative_energy_df, cumulative_peak_df, monthly_df



def main():
    """Main function to create KPI bar plots for all scenarios."""

    # Set up paths
    script_dir = Path(__file__).parent
    project_root = script_dir.parent
    results_dir = project_root / "results" / "single_building_results"

    # Input CSV file
    csv_files = list(results_dir.glob("*_waste_heat_results.csv"))

    if not csv_files:
        logger.error(f" No CSV file ending with '_waste_heat_results.csv' found in: {results_dir}")
        return

    # Use the first (and only) file
    csv_file = csv_files[0]
    logger.info(f" Found CSV file: {csv_file.name}")

    # Output directory for plots
    output_dir = results_dir / "kpi_bar_plots"
    output_dir.mkdir(parents=True, exist_ok=True)

    # Check if input file exists
    if not csv_file.exists():
        logger.error(f" Input file not found: {csv_file}")
        return

    logger.info(f" Reading KPI results from: {csv_file}")

    # Read the CSV file
    df = pd.read_csv(csv_file)

    logger.info(f" Found {len(df)} scenarios")
    logger.info(f" Scenarios: {df['Scenario'].tolist()}")

    # Process each scenario
    all_plots = []
    for idx, scenario in enumerate(df['Scenario']):
        logger.info(f"\n Processing scenario {idx+1}/{len(df)}: {scenario}")

        # Prepare data
        cumulative_energy_df, _, _ = prepare_kpi_dataframe(df, scenario)

        if cumulative_energy_df.empty:
            logger.warning(f" No data available for scenario: {scenario}")
            continue

        logger.debug(f" Energy metrics: {len(cumulative_energy_df)} items")
        logger.debug(f" Metrics: {cumulative_energy_df['Metric'].tolist()}")

        # Create safe filename
        safe_scenario_name = scenario.replace(" ", "_").replace("/", "_").replace(":", "_")

        try:
            # Call our plotting function
            created_plots = plot_kpi_bars(
                cumulative_energy_df=cumulative_energy_df,
                output_dir=str(output_dir),
                filename_prefix=safe_scenario_name,
                title_prefix=scenario
            )

            if created_plots:
                all_plots.extend(created_plots)
                logger.info(f"[SUCCESS] Created {len(created_plots)} plot(s) for {scenario}")
                for plot_path in created_plots:
                    logger.info(f"  - {plot_path}")
        except Exception as e:
            logger.error(f" Failed to create plots for {scenario}: {e}")
            import traceback
            traceback.print_exc()

    logger.info(f"\n{'='*80}")
    logger.info(f"[DONE] Created {len(all_plots)} total plots in: {output_dir}")
    logger.info(f"{'='*80}")


if __name__ == "__main__":
    main()

