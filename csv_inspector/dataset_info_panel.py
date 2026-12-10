"""Dataset information panel for CSV Inspector.

Provides a traditional dockable panel that displays metadata about the
currently loaded dataset, including filename, file size, row/column
counts, missing value totals, and a compact table of column names with
their inferred data types.
"""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDockWidget,
    QFrame,
    QGridLayout,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

import polars as pl


class DatasetInfoPanel(QDockWidget):
    """A dockable panel showing information about the loaded dataset.

    The panel displays simple labels for dataset-level metrics and a
    compact read-only table listing each column's name and inferred type.
    It updates automatically whenever a new CSV is loaded.
    """

    def __init__(self, parent=None) -> None:
        super().__init__("Dataset Information", parent)
        self.setAllowedAreas(
            Qt.DockWidgetArea.LeftDockWidgetArea
            | Qt.DockWidgetArea.RightDockWidgetArea
        )
        self.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetClosable
            | QDockWidget.DockWidgetFeature.DockWidgetMovable
        )

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        # ------------------------------------------------------------------
        # Dataset-level metrics (simple labels in a grid)
        # ------------------------------------------------------------------
        info_grid = QGridLayout()
        info_grid.setContentsMargins(0, 0, 0, 0)
        info_grid.setHorizontalSpacing(12)
        info_grid.setVerticalSpacing(4)

        self._label_filename = QLabel("—")
        self._label_file_size = QLabel("—")
        self._label_rows = QLabel("—")
        self._label_columns = QLabel("—")
        self._label_missing = QLabel("—")

        info_grid.addWidget(QLabel("Filename:"), 0, 0)
        info_grid.addWidget(self._label_filename, 0, 1)
        info_grid.addWidget(QLabel("File size:"), 1, 0)
        info_grid.addWidget(self._label_file_size, 1, 1)
        info_grid.addWidget(QLabel("Rows:"), 2, 0)
        info_grid.addWidget(self._label_rows, 2, 1)
        info_grid.addWidget(QLabel("Columns:"), 3, 0)
        info_grid.addWidget(self._label_columns, 3, 1)
        info_grid.addWidget(QLabel("Missing values:"), 4, 0)
        info_grid.addWidget(self._label_missing, 4, 1)

        layout.addLayout(info_grid)

        # ------------------------------------------------------------------
        # Separator
        # ------------------------------------------------------------------
        separator = QFrame()
        separator.setFrameShape(QFrame.Shape.HLine)
        separator.setFrameShadow(QFrame.Shadow.Sunken)
        layout.addWidget(separator)

        # ------------------------------------------------------------------
        # Column names and data types (compact table)
        # ------------------------------------------------------------------
        self._column_header = QLabel("Columns")
        self._column_header.setStyleSheet("font-weight: bold;")
        layout.addWidget(self._column_header)

        self._column_table = QTableWidget(0, 2)
        self._column_table.setHorizontalHeaderLabels(
            ["Column Name", "Data Type"]
        )
        self._column_table.horizontalHeader().setStretchLastSection(True)
        self._column_table.setAlternatingRowColors(True)
        self._column_table.setEditTriggers(
            QTableWidget.EditTrigger.NoEditTriggers
        )
        self._column_table.setSelectionBehavior(
            QTableWidget.SelectionBehavior.SelectRows
        )
        layout.addWidget(self._column_table)

        layout.addStretch()

        self.setWidget(content)
        self.hide()  # Hidden until a CSV is loaded.

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def set_dataset(
        self, df: pl.DataFrame | None, file_path: str | None = None
    ) -> None:
        """Update the panel with information about the given DataFrame.

        Args:
            df: The loaded Polars DataFrame, or ``None`` to clear.
            file_path: Path to the loaded file, used for filename and size.
        """
        if df is None:
            self._clear()
            self.hide()
            return

        self.show()

        rows, cols = df.shape

        # Filename and file size.
        if file_path:
            self._label_filename.setText(Path(file_path).name)
            try:
                size_bytes = os.path.getsize(file_path)
                self._label_file_size.setText(
                    self._format_file_size(size_bytes)
                )
            except OSError:
                self._label_file_size.setText("Unknown")
        else:
            self._label_filename.setText("Unknown")
            self._label_file_size.setText("Unknown")

        self._label_rows.setText(str(rows))
        self._label_columns.setText(str(cols))

        # Total missing values across all columns (single Polars pass).
        null_counts_df = df.null_count()
        if null_counts_df.width > 0:
            total_missing = int(sum(null_counts_df.row(0)))
        else:
            total_missing = 0
        self._label_missing.setText(str(total_missing))

        # Column name / data type table.
        self._column_table.setRowCount(cols)
        for i, col_name in enumerate(df.columns):
            dtype_str = str(df.schema[col_name])
            item_name = QTableWidgetItem(col_name)
            item_type = QTableWidgetItem(dtype_str)
            self._column_table.setItem(i, 0, item_name)
            self._column_table.setItem(i, 1, item_type)

        self._column_table.resizeColumnsToContents()

    def _clear(self) -> None:
        """Reset all displayed values to their empty state."""
        self._label_filename.setText("—")
        self._label_file_size.setText("—")
        self._label_rows.setText("—")
        self._label_columns.setText("—")
        self._label_missing.setText("—")
        self._column_table.setRowCount(0)

    @staticmethod
    def _format_file_size(size_bytes: int) -> str:
        """Format a byte count into a human-readable string."""
        if size_bytes < 1024:
            return f"{size_bytes} B"
        if size_bytes < 1024 * 1024:
            return f"{size_bytes / 1024:.1f} KB"
        if size_bytes < 1024 * 1024 * 1024:
            return f"{size_bytes / (1024 * 1024):.1f} MB"
        return f"{size_bytes / (1024 * 1024 * 1024):.1f} GB"