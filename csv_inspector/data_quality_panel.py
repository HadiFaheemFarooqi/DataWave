"""Data Quality Panel for CSV Inspector.

Provides a dockable panel that displays per-column summary statistics
for the loaded CSV dataset.
"""

from __future__ import annotations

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


class DataQualityPanel(QDockWidget):
    """A dockable panel showing per-column data quality statistics."""

    def __init__(self, parent=None) -> None:
        super().__init__("Data Quality", parent)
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

        self._stats_label = QLabel("Column Statistics")
        self._stats_label.setStyleSheet("font-weight: bold;")
        layout.addWidget(self._stats_label)

        self._table = QTableWidget(0, 3)
        self._table.setHorizontalHeaderLabels(["Column", "Type", "Stats"])
        self._table.horizontalHeader().setStretchLastSection(True)
        self._table.setAlternatingRowColors(True)
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        layout.addWidget(self._table)

        layout.addStretch()
        self.setWidget(content)
        self.hide()

    def set_dataset(self, df, file_path=None) -> None:
        """Update the panel with data quality info for the given DataFrame."""
        if df is None:
            self._clear()
            self.hide()
            return

        self.show()
        n_rows = df.height
        cols = df.columns
        self._table.setRowCount(len(cols))

        for i, col_name in enumerate(cols):
            series = df[col_name]
            dtype_str = str(series.dtype)
            self._table.setItem(i, 0, QTableWidgetItem(col_name))
            self._table.setItem(i, 1, QTableWidgetItem(dtype_str))

            # Simple stats placeholder
            self._table.setItem(i, 2, QTableWidgetItem("—"))

        self._table.resizeColumnsToContents()

    def _clear(self) -> None:
        """Reset panel state."""
        self._table.setRowCount(0)
        self._stats_label.setText("Column Statistics")
