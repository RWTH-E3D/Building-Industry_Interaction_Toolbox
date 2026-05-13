"""
Utility-Module für die Gebäudeanalyse.

Dieses Paket enthält Hilfsfunktionen und -module für:
- EnergyPlus-Simulationen
- Datenverarbeitung und -aggregation
- KPI-Berechnungen
- Visualisierung und Plotting
- Szenario-Komponenten für Demand Response Analysen
"""

from src.utils.eplus_simulation._add_output_idf import _add_output_idf
from src.utils.eplus_simulation._find_eplus_files import _find_eplus_files
from src.utils.eplus_simulation._read_html_eplusout import _read_html_eplusout
from src.utils.data_handling._relative_to_global_path import convert_relative_paths_in_csv
from src.utils.eplus_simulation._replace_idf_schedule_paths import replace_relative_through_global_path
from src.utils.data_handling._unit_converter import _convert_gj_to_kwh, _convert_j_to_kwh

