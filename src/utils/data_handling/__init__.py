"""
Datenverarbeitungs-Utilities für Gebäude- und Energiedaten.

Dieses Paket enthält Module für:
- data_handling: Allgemeine Datenverarbeitungsfunktionen
- data_aggregation: Aggregation von Zeitreihen und Energiedaten
- data_variation: Variation und Transformation von Datensätzen

Funktionen zur Einheitenkonvertierung und Pfadverarbeitung werden
auch im übergeordneten utils-Modul bereitgestellt.
"""

from .data_handling import DataSetHandler
from .data_aggregation import LoadAggregator
from .data_variation import ProfileVariator
from ._relative_to_global_path import convert_relative_paths_in_csv
from ._unit_converter import _convert_gj_to_kwh, _convert_j_to_kwh

__all__ = [
    "DataSetHandler",
    "LoadAggregator",
    "ProfileVariator",
    "convert_relative_paths_in_csv",
    "_convert_gj_to_kwh",
    "_convert_j_to_kwh",
]

