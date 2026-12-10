"""Column Statistics panel for CSV Inspector.

Provides a dockable panel that lets the user select a column from a
dropdown and displays summary statistics computed by
:class:`csv_inspector.core.column_statistics.ColumnStatistics`.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QThread, Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDockWidget,
    QFrame,
    QGridLayout,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from csv_inspector.core.async_workers import StatisticsWorker
from csv_inspector.core.column_statistics import ColumnStatistics
from csv_inspector.core.column_statistics import ColumnStatsResult
import polars as pl


class ColumnStatisticsPanel(QDockWidget):
    """A dockable panel showing statistics for a selected column.

    The panel contains a QComboBox listing all columns of the loaded
    DataFrame.  Selecting a column triggers computation (or cache lookup)
    of its statistics, which are displayed as simple labels.
    """

    def __init__(self, parent=None) -> None:
        super().__init__("Column Statistics", parent)
        self.setAllowedAreas(
            Qt.DockWidgetArea.LeftDockWidgetArea
            | Qt.DockWidgetArea.RightDockWidgetArea
        )
        self.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetClosable
            | QDockWidget.DockWidgetFeature.DockWidgetMovable
        )

        self._statistics_engine = ColumnStatistics()

        # Background thread handle for statistics computation.
        self._stats_thread: QThread | None = None

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        # ------------------------------------------------------------------
        # Column selector
        # ------------------------------------------------------------------
        self._combo_box = QComboBox()
        self._combo_box.setEnabled(False)
        self._combo_box.currentTextChanged.connect(self._on_column_changed)
        layout.addWidget(self._combo_box)

        # ------------------------------------------------------------------
        # Statistics display (simple labels in a grid)
        # ------------------------------------------------------------------
        self._stats_grid = QGridLayout()
        self._stats_grid.setContentsMargins(0, 0, 0, 0)
        self._stats_grid.setHorizontalSpacing(12)
        self._stats_grid.setVerticalSpacing(4)
        # Column 0 holds labels (fixed width), column 1 holds values (stretches).
        self._stats_grid.setColumnStretch(0, 0)
        self._stats_grid.setColumnStretch(1, 1)

        self._stat_labels: dict[str, QLabel] = {}

        # Common rows.
        self._add_stat_row("Data type:", "data_type")
        self._add_stat_row("Total rows:", "row_count")
        self._add_stat_row("Missing values:", "missing_count")

        # Separator between common and type-specific statistics.
        separator = QFrame()
        separator.setFrameShape(QFrame.Shape.HLine)
        separator.setFrameShadow(QFrame.Shadow.Sunken)
        self._stats_grid.addWidget(separator, self._stats_grid.rowCount(), 0, 1, 2)

        # Numeric-specific rows (shown/hidden as needed).
        self._numeric_rows: list[tuple[str, str]] = [
            ("Minimum:", "min"),
            ("Maximum:", "max"),
            ("Mean:", "mean"),
            ("Median:", "median"),
            ("Standard deviation:", "std_dev"),
        ]
        for label_text, key in self._numeric_rows:
            self._add_stat_row(label_text, key, visible=False)

        # String-specific rows (shown/hidden as needed).
        self._string_rows: list[tuple[str, str]] = [
            ("Unique values:", "unique"),
            ("Most frequent value:", "most_frequent"),
            ("Frequency of most frequent value:", "most_frequent_count"),
        ]
        for label_text, key in self._string_rows:
            self._add_stat_row(label_text, key, visible=False)

        layout.addLayout(self._stats_grid)

        # ------------------------------------------------------------------
        # Frequency table (top values and their counts)
        # ------------------------------------------------------------------
        self._freq_table_label = QLabel("Top values")
        self._freq_table_label.setStyleSheet("font-weight: bold;")
        self._freq_table_label.hide()
        layout.addWidget(self._freq_table_label)

        self._freq_table = QTableWidget(0, 2)
        self._freq_table.setHorizontalHeaderLabels(["Value", "Count"])
        self._freq_table.horizontalHeader().setStretchLastSection(True)
        self._freq_table.setAlternatingRowColors(True)
        self._freq_table.setEditTriggers(
            QTableWidget.EditTrigger.NoEditTriggers
        )
        self._freq_table.setSelectionBehavior(
            QTableWidget.SelectionBehavior.SelectRows
        )
        self._freq_table.hide()
        layout.addWidget(self._freq_table)

        # ------------------------------------------------------------------
        # Empty state / error message
        # ------------------------------------------------------------------
        self._message_label = QLabel("")
        self._message_label.setStyleSheet("color: #888; font-style: italic;")
        layout.addWidget(self._message_label)

        layout.addStretch()

        self.setWidget(content)
        self.hide()  # Hidden until a CSV is loaded.

    # ------------------------------------------------------------------
    # UI construction helpers
    # ------------------------------------------------------------------

    def _add_stat_row(
        self, label_text: str, key: str, visible: bool = True
    ) -> None:
        """Add a label/value row to the stats grid.

        Labels are left-aligned in column 0; values are left-aligned in
        column 1 which stretches to fill available space.
        """
        row = self._stats_grid.rowCount()
        label = QLabel(label_text)
        label.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        value = QLabel("\u2014")  # em dash as placeholder
        value.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        # Allow long values to elide rather than push the layout.
        value.setWordWrap(False)
        self._stats_grid.addWidget(label, row, 0)
        self._stats_grid.addWidget(value, row, 1)
        self._stat_labels[key] = value
        label.setVisible(visible)
        value.setVisible(visible)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def set_dataset(self, df: pl.DataFrame | None) -> None:
        """Update the panel with a new DataFrame.

        Clears the column selector and statistics display.
        """
        self._statistics_engine.set_dataframe(df)

        # Abandon any in-progress statistics computation for the old data.
        if self._stats_thread is not None and self._stats_thread.isRunning():
            self._stats_thread.quit()
            self._stats_thread.wait()
            self._stats_thread = None

        self._combo_box.blockSignals(True)
        self._combo_box.clear()
        self._combo_box.setEnabled(False)
        self._combo_box.blockSignals(False)

        self._clear_stats()
        self._message_label.setText("")

        if df is None:
            self.hide()
            return

        self.show()

        # Populate the column selector.
        self._combo_box.addItems(df.columns)
        self._combo_box.setEnabled(True)

        if df.columns:
            self._on_column_changed(df.columns[0])

    def _on_column_changed(self, column_name: str) -> None:
        """Handle a new column selection from the combo box.

        Statistics are computed on a background worker thread so the GUI
        remains responsive for wide or high-cardinality columns.
        """
        # Do not start a new computation while one is already running.
        if self._stats_thread is not None and self._stats_thread.isRunning():
            return

        if not column_name:
            self._clear_stats()
            self._message_label.setText("")
            return

        # Check cache first (synchronous, fast path).
        cached = self._statistics_engine.get_stats(column_name)
        if cached is not None and column_name in self._statistics_engine._cache:
            self._display_stats(cached)
            return

        self._message_label.setText("Computing statistics…")

        self._stats_thread = QThread(self)
        worker = StatisticsWorker(self._statistics_engine, column_name)
        worker.moveToThread(self._stats_thread)

        self._stats_thread.started.connect(worker.run)
        worker.finished.connect(self._on_stats_computed)
        worker.error.connect(self._on_stats_error)
        worker.finished.connect(self._stats_thread.quit)
        worker.error.connect(self._stats_thread.quit)
        self._stats_thread.finished.connect(self._stats_thread.deleteLater)
        self._stats_thread.finished.connect(self._on_stats_thread_finished)

        self._stats_thread.start()

    def _on_stats_computed(self, result: ColumnStatsResult) -> None:
        """Slot invoked when background statistics computation completes."""
        self._display_stats(result)
        self._message_label.setText("")

    def _on_stats_error(self, message: str) -> None:
        """Slot invoked when background statistics computation fails."""
        self._clear_stats()
        self._message_label.setText(f"Unable to compute statistics: {message}")

    def _on_stats_thread_finished(self) -> None:
        """Clear the stats thread reference after it finishes."""
        self._stats_thread = None

    def _display_stats(self, result: ColumnStatsResult) -> None:
        """Display statistics in the grid."""
        assert isinstance(result, ColumnStatsResult)

        # Show common rows.
        self._stat_labels["data_type"].setText(result.data_type)
        self._stat_labels["row_count"].setText(str(result.row_count))
        self._stat_labels["missing_count"].setText(str(result.missing_count))

        if result.is_empty:
            self._message_label.setText(
                "Column is empty or contains only null values."
            )
            self._hide_type_specific_rows()
            return

        self._message_label.setText("")

        if result.numeric.min != "N/A":
            # Numeric column.
            self._show_numeric_rows()
            self._hide_string_rows()
            self._freq_table_label.hide()
            self._freq_table.hide()
            self._freq_table.setRowCount(0)
            self._stat_labels["min"].setText(
                self._format_value(result.numeric.min)
            )
            self._stat_labels["max"].setText(
                self._format_value(result.numeric.max)
            )
            self._stat_labels["mean"].setText(
                self._format_value(result.numeric.mean)
            )
            self._stat_labels["median"].setText(
                self._format_value(result.numeric.median)
            )
            self._stat_labels["std_dev"].setText(
                self._format_value(result.numeric.std_dev)
            )
        else:
            # String / categorical column.
            self._hide_numeric_rows()
            self._show_string_rows()
            self._stat_labels["unique"].setText(str(result.string.unique))
            self._stat_labels["most_frequent"].setText(
                self._format_value(result.string.most_frequent)
            )
            self._stat_labels["most_frequent_count"].setText(
                str(result.string.most_frequent_count)
            )

            # Frequency table: top values and their counts.
            self._freq_table_label.show()
            self._freq_table.show()
            self._freq_table.setRowCount(len(result.string.top_values))
            for i, (value, count) in enumerate(result.string.top_values):
                value_item = QTableWidgetItem(self._format_value(value))
                count_item = QTableWidgetItem(str(count))
                self._freq_table.setItem(i, 0, value_item)
                self._freq_table.setItem(i, 1, count_item)
            self._freq_table.resizeColumnsToContents()

    def _hide_type_specific_rows(self) -> None:
        """Hide all numeric and string-specific rows."""
        self._hide_numeric_rows()
        self._hide_string_rows()
        self._freq_table_label.hide()
        self._freq_table.hide()
        self._freq_table.setRowCount(0)

    def _hide_numeric_rows(self) -> None:
        for _, key in self._numeric_rows:
            self._stat_labels[key].setVisible(False)

    def _show_numeric_rows(self) -> None:
        for _, key in self._numeric_rows:
            self._stat_labels[key].setVisible(True)

    def _hide_string_rows(self) -> None:
        for _, key in self._string_rows:
            self._stat_labels[key].setVisible(False)

    def _show_string_rows(self) -> None:
        for _, key in self._string_rows:
            self._stat_labels[key].setVisible(True)

    def _clear_stats(self) -> None:
        """Reset all statistic labels to their empty state."""
        for value_label in self._stat_labels.values():
            value_label.setText("—")
        self._hide_type_specific_rows()

    @staticmethod
    def _format_value(value: Any) -> str:
        """Format a statistic value for display."""
        if value is None:
            return "N/A"
        if isinstance(value, float):
            return f"{value:.6g}"
        return str(value)