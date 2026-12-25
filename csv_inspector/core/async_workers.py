"""Background workers for long-running CSV Inspector operations.

Provides QObject-based workers that run on QThread instances so the GUI
thread is never blocked by file loading or statistics computation.
"""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal

from csv_inspector.core.column_statistics import ColumnStatistics
from csv_inspector.core.column_statistics import ColumnStatsResult
from csv_inspector.core.csv_loader import CSVLoadError, load_csv
from csv_inspector.core.data_quality import compute_dataset_quality


class CSVLoadWorker(QObject):
    """Worker that loads a CSV file on a background thread."""

    finished = Signal(object, str)  # (DataFrame, file_path)
    error = Signal(str)

    def __init__(self, file_path: str) -> None:
        super().__init__()
        self._file_path = file_path

    def run(self) -> None:
        """Load the CSV and emit the result (called on the worker thread)."""
        try:
            df = load_csv(self._file_path)
        except (FileNotFoundError, CSVLoadError) as exc:
            self.error.emit(str(exc))
            return
        except Exception as exc:  # pragma: no cover - defensive
            self.error.emit(f"Unexpected error while loading CSV: {exc}")
            return
        self.finished.emit(df, self._file_path)


class StatisticsWorker(QObject):
    """Worker that computes column statistics on a background thread."""

    finished = Signal(object)  # ColumnStatsResult
    error = Signal(str)

    def __init__(self, engine: ColumnStatistics, column_name: str) -> None:
        super().__init__()
        self._engine = engine
        self._column_name = column_name

    def run(self) -> None:
        """Compute statistics and emit the result (called on the worker thread)."""
        try:
            result = self._engine.get_stats(self._column_name)
        except Exception as exc:  # pragma: no cover - defensive
            self.error.emit(str(exc))
            return
        self.finished.emit(result)