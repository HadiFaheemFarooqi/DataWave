"""Data Quality dashboard for DataWave.

A central workspace page providing:
  * four overview metric cards (completeness, duplicate rows, columns with
    missing data, numerical columns with potential outliers);
  * a sortable per-column quality table;
  * an adaptive column inspection panel;
  * empty, loading and error states;
  * background analysis through :class:`DataQualityWorker` with cached
    results from :class:`DataQualityAnalyzer`.

All calculations happen in ``csv_inspector.core.data_quality`` using
Polars; this module only presents the results.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, QThread
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSplitter,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from csv_inspector.core.async_workers import DataQualityWorker
from csv_inspector.core.data_quality import (
    STATUS_GOOD,
    STATUS_POOR,
    STATUS_REVIEW,
    ColumnQualityResult,
    DataQualityAnalyzer,
    DatasetQualityResult,
    HIGH_MISSING_THRESHOLD,
    MIN_OUTLIER_OBSERVATIONS,
)


# ---------------------------------------------------------------------------
# Presentation constants
# ---------------------------------------------------------------------------

_PAGE_EMPTY = 0
_PAGE_LOADING = 1
_PAGE_ERROR = 2
_PAGE_CONTENT = 3

_CARD_STYLE = (
    "QFrame#qualityCard {"
    " border: 1px solid #c8c8c8;"
    " border-radius: 3px;"
    " background-color: #fafafa;"
    "}"
)
_MUTED_STYLE = "color: #666666;"
_HINT_STYLE = "color: #888888; font-style: italic;"
_SECTION_STYLE = "font-weight: bold;"

_STATUS_STYLES = {
    STATUS_GOOD: "color: #1b7f3b; font-weight: bold;",
    STATUS_REVIEW: "color: #8a4b00; font-weight: bold;",
    STATUS_POOR: "color: #b3261e; font-weight: bold;",
}
_STATUS_COLORS = {
    STATUS_GOOD: QColor("#1b7f3b"),
    STATUS_REVIEW: QColor("#8a4b00"),
    STATUS_POOR: QColor("#b3261e"),
}
_STATUS_ROW_TINTS = {
    STATUS_REVIEW: QColor("#fff8e1"),
    STATUS_POOR: QColor("#fdecea"),
}
_STATUS_RANK = {STATUS_GOOD: 0, STATUS_REVIEW: 1, STATUS_POOR: 2}

_STATUS_EXPLANATION = (
    "Heuristic quality status based on documented thresholds — not a "
    "guarantee that the data is correct.\n"
    "Good: no configured issue detected.\n"
    "Review: missing values, constant column, potential outliers, "
    "empty/whitespace-only strings, non-finite numbers, or possible type "
    "inconsistency.\n"
    f"Poor: column is all null or at least {HIGH_MISSING_THRESHOLD:.0f}% "
    "missing; dataset has a Poor column or more than 50% duplicate rows."
)

_KIND_LABELS = {
    "numeric": "numerical",
    "string": "string / categorical",
    "boolean": "boolean",
    "temporal": "temporal",
    "null": "empty / null",
    "other": "other",
}

_TABLE_HEADERS = [
    ("Column", "Original column name."),
    ("Data Type", "Data type detected by Polars."),
    ("Missing", "Count of null values in the column."),
    ("Missing %", "Null values as a percentage of all rows."),
    (
        "Unique",
        "Number of distinct non-null values in the column (not duplicate rows).",
    ),
    (
        "Completeness",
        "Percentage of non-missing (non-null) values in the column.",
    ),
    (
        "Status",
        "Heuristic quality status: Good, Review or Poor. "
        "See the metric tooltips or README for thresholds.",
    ),
]


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------


class _SortableItem(QTableWidgetItem):
    """Table item that sorts by an explicit key instead of display text."""

    def __init__(self, text: str, sort_key: Any) -> None:
        super().__init__(text)
        self._sort_key = sort_key

    def __lt__(self, other: QTableWidgetItem) -> bool:
        if isinstance(other, _SortableItem):
            try:
                return self._sort_key < other._sort_key
            except TypeError:
                return str(self._sort_key) < str(other._sort_key)
        return super().__lt__(other)


def _format_count(value: int) -> str:
    """Format an integer count with thousands separators."""
    return f"{int(value):,}"


def _format_percentage(value: float) -> str:
    """Format a percentage with one decimal place."""
    return f"{value:.1f}%"


def _format_value(value: Any) -> str:
    """Format an inspection value for display."""
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "True" if value else "False"
    if isinstance(value, int):
        return f"{value:,}"
    if isinstance(value, float):
        if math.isnan(value):
            return "NaN"
        if math.isinf(value):
            return "∞" if value > 0 else "-∞"
        return f"{value:,.6g}"
    return str(value)


def _format_category(value: Any, count: int) -> str:
    """Format a categorical value with its frequency."""
    if value is None:
        return "—"
    if isinstance(value, str):
        display = repr(value) if value.strip() == "" else value
    else:
        display = _format_value(value)
    return f"{display} ({_format_count(count)}×)"


def _shorten(text: str, limit: int = 60) -> str:
    """Truncate long text for table cells; the full text is in a tooltip."""
    if len(text) <= limit:
        return text
    return text[: limit - 1] + "…"


# ---------------------------------------------------------------------------
# Dashboard widget
# ---------------------------------------------------------------------------


class DataQualityPanel(QWidget):
    """Data Quality analysis dashboard page."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._analyzer = DataQualityAnalyzer()
        self._current_file: str | None = None
        self._result: DatasetQualityResult | None = None
        self._generation = 0
        self._pending_analysis = False

        # Background thread / worker handles (kept to avoid GC).
        self._thread: QThread | None = None
        self._worker: DataQualityWorker | None = None

        self._build_ui()
        self._show_empty_state()

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 10)
        root.setSpacing(8)

        root.addWidget(self._build_header())

        self._state_stack = QStackedWidget()
        self._state_stack.addWidget(self._build_empty_page())
        self._state_stack.addWidget(self._build_loading_page())
        self._state_stack.addWidget(self._build_error_page())
        self._state_stack.addWidget(self._build_content_page())
        root.addWidget(self._state_stack, 1)

    def _build_header(self) -> QWidget:
        header = QWidget()
        layout = QVBoxLayout(header)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)

        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        self._title_label = QLabel("Data Quality")
        title_font = self._title_label.font()
        title_font.setBold(True)
        if title_font.pointSize() > 0:
            title_font.setPointSize(title_font.pointSize() + 3)
        self._title_label.setFont(title_font)
        top_row.addWidget(self._title_label)
        top_row.addStretch(1)

        self._refresh_button = QPushButton("Refresh Analysis")
        self._refresh_button.setToolTip(
            "Recompute data quality metrics for the current dataset. "
            "Cached results are discarded."
        )
        self._refresh_button.setEnabled(False)
        self._refresh_button.clicked.connect(self.refresh)
        top_row.addWidget(self._refresh_button)
        layout.addLayout(top_row)

        sub_row = QHBoxLayout()
        sub_row.setContentsMargins(0, 0, 0, 0)
        self._dataset_label = QLabel("No dataset loaded")
        self._dataset_label.setStyleSheet(_MUTED_STYLE)
        sub_row.addWidget(self._dataset_label)
        sub_row.addStretch(1)

        self._overall_label = QLabel("")
        self._overall_label.setToolTip(_STATUS_EXPLANATION)
        sub_row.addWidget(self._overall_label)
        layout.addLayout(sub_row)

        return header

    def _build_empty_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addStretch(1)

        title = QLabel("No dataset loaded")
        title_font = title.font()
        title_font.setBold(True)
        if title_font.pointSize() > 0:
            title_font.setPointSize(title_font.pointSize() + 1)
        title.setFont(title_font)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        hint = QLabel(
            "Open a CSV file (File > Open CSV) to run a data quality "
            "assessment."
        )
        hint.setStyleSheet(_MUTED_STYLE)
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setWordWrap(True)
        layout.addWidget(hint)
        layout.addStretch(1)
        return page

    def _build_loading_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addStretch(1)

        self._loading_label = QLabel("Analysing data quality…")
        self._loading_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._loading_label)

        self._progress_bar = QProgressBar()
        self._progress_bar.setRange(0, 0)  # indeterminate busy indicator
        self._progress_bar.setTextVisible(False)
        self._progress_bar.setFixedWidth(260)
        self._progress_bar.setMaximumHeight(14)
        bar_row = QHBoxLayout()
        bar_row.addStretch(1)
        bar_row.addWidget(self._progress_bar)
        bar_row.addStretch(1)
        layout.addLayout(bar_row)

        hint = QLabel(
            "Metrics are computed with Polars on a background thread so the "
            "interface stays responsive."
        )
        hint.setStyleSheet(_MUTED_STYLE)
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setWordWrap(True)
        layout.addWidget(hint)
        layout.addStretch(1)
        return page

    def _build_error_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addStretch(1)

        title = QLabel("Data quality analysis failed")
        title_font = title.font()
        title_font.setBold(True)
        if title_font.pointSize() > 0:
            title_font.setPointSize(title_font.pointSize() + 1)
        title.setFont(title_font)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        self._error_message = QLabel("")
        self._error_message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._error_message.setWordWrap(True)
        layout.addWidget(self._error_message)

        self._retry_button = QPushButton("Try Again")
        self._retry_button.setToolTip("Retry the data quality analysis.")
        self._retry_button.setEnabled(False)
        self._retry_button.clicked.connect(self.refresh)
        button_row = QHBoxLayout()
        button_row.addStretch(1)
        button_row.addWidget(self._retry_button)
        button_row.addStretch(1)
        layout.addLayout(button_row)
        layout.addStretch(1)
        return page

    def _build_content_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        # --- Overview metric cards -------------------------------------
        cards_layout = QHBoxLayout()
        cards_layout.setContentsMargins(0, 0, 0, 0)
        cards_layout.setSpacing(8)

        self._card_values: dict[str, QLabel] = {}
        self._card_subtitles: dict[str, QLabel] = {}

        card_specs = [
            (
                "completeness",
                "Completeness",
                "Percentage of all dataset cells (rows × columns) that are "
                "not null. Empty or whitespace-only strings are reported "
                "separately.",
            ),
            (
                "duplicates",
                "Duplicate Rows",
                "Rows that exactly duplicate an earlier row across every "
                "column (excess copies). Percentage is relative to total rows.",
            ),
            (
                "missing_columns",
                "Columns with Missing Data",
                "Number of columns containing at least one null value.",
            ),
            (
                "outliers",
                "Potential Outliers",
                "Number of numerical columns with at least one value outside "
                "Q1 − 1.5×IQR to Q3 + 1.5×IQR. Null and non-finite values are "
                "excluded.",
            ),
        ]
        for key, title, tooltip in card_specs:
            card, value_label, subtitle_label = self._create_card(
                title, tooltip
            )
            self._card_values[key] = value_label
            self._card_subtitles[key] = subtitle_label
            cards_layout.addWidget(card, 1)

        layout.addLayout(cards_layout)

        # --- Table + inspector splitter --------------------------------
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)

        self._table = self._build_quality_table()
        splitter.addWidget(self._table)

        self._inspector = self._build_inspector()
        splitter.addWidget(self._inspector)

        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([720, 300])
        layout.addWidget(splitter, 1)

        return page

    def _create_card(
        self, title: str, tooltip: str
    ) -> tuple[QFrame, QLabel, QLabel]:
        card = QFrame()
        card.setObjectName("qualityCard")
        card.setFrameShape(QFrame.Shape.StyledPanel)
        card.setFrameShadow(QFrame.Shadow.Plain)
        card.setStyleSheet(_CARD_STYLE)
        card.setToolTip(tooltip)
        card.setMinimumHeight(94)

        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 9, 12, 9)
        layout.setSpacing(2)

        title_label = QLabel(title)
        title_label.setStyleSheet("font-weight: bold; color: #555555;")
        title_label.setToolTip(tooltip)
        title_label.setWordWrap(True)
        layout.addWidget(title_label)

        value_label = QLabel("—")
        value_font = value_label.font()
        value_font.setBold(True)
        if value_font.pointSize() > 0:
            value_font.setPointSize(value_font.pointSize() + 9)
        value_label.setFont(value_font)
        value_label.setToolTip(tooltip)
        layout.addWidget(value_label)

        subtitle_label = QLabel("")
        subtitle_label.setStyleSheet(_MUTED_STYLE)
        subtitle_label.setWordWrap(True)
        subtitle_label.setToolTip(tooltip)
        layout.addWidget(subtitle_label, 1)

        return card, value_label, subtitle_label

    def _build_quality_table(self) -> QTableWidget:
        table = QTableWidget(0, len(_TABLE_HEADERS))
        table.setHorizontalHeaderLabels([h[0] for h in _TABLE_HEADERS])
        for index, (_, tooltip) in enumerate(_TABLE_HEADERS):
            item = table.horizontalHeaderItem(index)
            if item is not None:
                item.setToolTip(tooltip)

        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        table.setAlternatingRowColors(True)
        table.verticalHeader().setVisible(False)
        table.setHorizontalScrollMode(
            QAbstractItemView.ScrollMode.ScrollPerPixel
        )

        header = table.horizontalHeader()
        header.setStretchLastSection(False)
        header.setSectionsClickable(True)
        header.setSortIndicatorShown(True)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setMinimumSectionSize(60)

        # Explicit widths keep information dense; horizontal scrolling
        # appears automatically when the viewport is narrower.
        for index, width in enumerate([200, 110, 95, 100, 90, 115, 90]):
            table.setColumnWidth(index, width)

        table.setSortingEnabled(False)
        table.itemSelectionChanged.connect(self._on_selection_changed)
        return table

    def _build_inspector(self) -> QFrame:
        frame = QFrame()
        frame.setFrameShape(QFrame.Shape.StyledPanel)
        frame.setFrameShadow(QFrame.Shadow.Plain)
        frame.setMinimumWidth(270)

        outer = QVBoxLayout(frame)
        outer.setContentsMargins(10, 10, 10, 10)
        outer.setSpacing(6)

        self._inspector_title = QLabel("Column Inspector")
        self._inspector_title.setStyleSheet(_SECTION_STYLE)
        outer.addWidget(self._inspector_title)

        self._inspector_hint = QLabel(
            "Select a column in the table to inspect its values."
        )
        self._inspector_hint.setStyleSheet(_HINT_STYLE)
        self._inspector_hint.setWordWrap(True)
        outer.addWidget(self._inspector_hint)

        self._inspector_body = QWidget()
        body_layout = QVBoxLayout(self._inspector_body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(4)

        name_row = QHBoxLayout()
        name_row.setContentsMargins(0, 0, 0, 0)
        self._inspect_name = QLabel("")
        name_font = self._inspect_name.font()
        name_font.setBold(True)
        self._inspect_name.setFont(name_font)
        self._inspect_name.setWordWrap(True)
        name_row.addWidget(self._inspect_name, 1)

        self._inspect_status = QLabel("")
        name_row.addWidget(self._inspect_status, 0)
        body_layout.addLayout(name_row)

        self._inspect_type = QLabel("")
        self._inspect_type.setStyleSheet(_MUTED_STYLE)
        self._inspect_type.setWordWrap(True)
        body_layout.addWidget(self._inspect_type)

        separator = QFrame()
        separator.setFrameShape(QFrame.Shape.HLine)
        separator.setFrameShadow(QFrame.Shadow.Sunken)
        body_layout.addWidget(separator)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )

        inner = QWidget()
        inner_layout = QVBoxLayout(inner)
        inner_layout.setContentsMargins(0, 0, 2, 0)
        inner_layout.setSpacing(6)

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(4)
        grid.setColumnStretch(0, 0)
        grid.setColumnStretch(1, 1)

        self._inspection_rows: dict[str, tuple[QLabel, QLabel]] = {}

        self._add_inspection_row(
            grid,
            "total_values",
            "Total values:",
            "Number of rows in the dataset, including missing values.",
        )
        self._add_inspection_row(
            grid,
            "missing",
            "Missing values:",
            "Count and percentage of null values in this column.",
        )
        self._add_inspection_row(
            grid,
            "unique",
            "Unique values:",
            "Number of distinct non-null values.",
        )
        self._add_inspection_row(
            grid,
            "repeated",
            "Repeated values:",
            "Occurrences beyond the first for repeated non-null values "
            "(sum of count − 1 per distinct value). This is not a "
            "duplicate-row count.",
        )
        self._add_inspection_row(
            grid,
            "completeness",
            "Completeness:",
            "Percentage of non-missing (non-null) values in this column.",
        )

        # String-only diagnostic.
        self._add_inspection_row(
            grid,
            "whitespace",
            "Empty / whitespace strings:",
            "Empty strings and whitespace-only strings in this string "
            "column. Reported separately as a diagnostic; these values are "
            "not counted as null in the primary missing metrics.",
        )

        # Numerical rows.
        self._add_inspection_row(
            grid,
            "nonfinite",
            "Non-finite values:",
            "Count of NaN and ±infinity values. Excluded from numeric "
            "statistics and outlier detection.",
        )
        self._add_inspection_row(
            grid,
            "min",
            "Minimum:",
            "Minimum of finite non-null values.",
        )
        self._add_inspection_row(
            grid,
            "max",
            "Maximum:",
            "Maximum of finite non-null values.",
        )
        self._add_inspection_row(
            grid,
            "mean",
            "Mean:",
            "Arithmetic mean of finite non-null values.",
        )
        self._add_inspection_row(
            grid,
            "median",
            "Median:",
            "Median (50th percentile) of finite non-null values.",
        )
        self._add_inspection_row(
            grid,
            "outliers",
            "Potential outliers:",
            "Values strictly outside Q1 − 1.5×IQR to Q3 + 1.5×IQR using "
            "the IQR rule on finite values.",
        )
        self._add_inspection_row(
            grid,
            "outlier_bounds",
            "Outlier bounds:",
            "Lower and upper Tukey fences: Q1 − 1.5×IQR and "
            "Q3 + 1.5×IQR.",
        )

        # Categorical / non-numeric row.
        self._add_inspection_row(
            grid,
            "most_frequent",
            "Most frequent:",
            "Value with the highest frequency among non-null values.",
        )

        inner_layout.addLayout(grid)

        self._issues_title = QLabel("Detected issues")
        self._issues_title.setStyleSheet(_SECTION_STYLE)
        inner_layout.addWidget(self._issues_title)

        self._issues_label = QLabel("")
        self._issues_label.setWordWrap(True)
        self._issues_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        inner_layout.addWidget(self._issues_label)

        self._freq_title = QLabel("Top values")
        self._freq_title.setStyleSheet(_SECTION_STYLE)
        inner_layout.addWidget(self._freq_title)

        self._freq_table = QTableWidget(0, 2)
        self._freq_table.setHorizontalHeaderLabels(["Value", "Count"])
        self._freq_table.horizontalHeader().setStretchLastSection(True)
        self._freq_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Interactive
        )
        self._freq_table.setColumnWidth(0, 170)
        self._freq_table.verticalHeader().setVisible(False)
        self._freq_table.setAlternatingRowColors(True)
        self._freq_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self._freq_table.setSelectionMode(
            QAbstractItemView.SelectionMode.NoSelection
        )
        self._freq_table.setMaximumHeight(190)
        inner_layout.addWidget(self._freq_table)

        inner_layout.addStretch(1)
        scroll.setWidget(inner)
        body_layout.addWidget(scroll, 1)

        outer.addWidget(self._inspector_body, 1)
        self._inspector_body.hide()
        return frame

    def _add_inspection_row(
        self,
        grid: QGridLayout,
        key: str,
        label_text: str,
        tooltip: str,
    ) -> None:
        row = grid.rowCount()
        label = QLabel(label_text)
        label.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
        )
        label.setToolTip(tooltip)
        value = QLabel("—")
        value.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
        )
        value.setWordWrap(True)
        value.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        value.setToolTip(tooltip)
        grid.addWidget(label, row, 0)
        grid.addWidget(value, row, 1)
        self._inspection_rows[key] = (label, value)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def set_dataset(self, df, file_path: str | None = None) -> None:
        """Set a new dataset and automatically start quality analysis.

        Passing ``None`` clears the panel back to its empty state.
        Analysis runs on a background thread; if a previous analysis is
        still running, the new request is queued and started as soon as
        the current worker finishes.
        """
        if df is None:
            self._analyzer.set_dataframe(None)
            self._current_file = None
            self._result = None
            self._generation += 1
            self._pending_analysis = False
            self._dataset_label.setText("No dataset loaded")
            self._overall_label.setText("")
            self._reset_content()
            self._refresh_button.setEnabled(False)
            self._retry_button.setEnabled(False)
            self._show_empty_state()
            return

        self._analyzer.set_dataframe(df)
        self._current_file = file_path
        self._result = None
        self._generation += 1
        self._pending_analysis = False

        name = Path(file_path).name if file_path else "Dataset"
        self._dataset_label.setText(
            f"{name} — {_format_count(df.height)} rows × "
            f"{_format_count(df.width)} columns"
        )
        self._overall_label.setText("")
        self._reset_content()

        if self._thread is not None:
            # Prevent duplicate concurrent analyses; start this dataset's
            # analysis as soon as the old worker finishes.
            self._pending_analysis = True
            self._show_loading_state()
            self._refresh_button.setEnabled(False)
            self._retry_button.setEnabled(False)
        else:
            self._start_worker(force=False)

    def refresh(self) -> None:
        """Discard cached results and recompute the current dataset."""
        if self._analyzer.dataframe is None:
            return
        if self._thread is not None:
            # Ignore duplicate requests while analysis is already running.
            return

        self._analyzer.invalidate()
        self._result = None
        self._generation += 1
        self._overall_label.setText("")
        self._reset_content()
        self._start_worker(force=True)

    def select_column(self, column_name: str) -> bool:
        """Select a column row by name and show its inspection details."""
        for row in range(self._table.rowCount()):
            item = self._table.item(row, 0)
            if item is not None and item.data(Qt.ItemDataRole.UserRole) == column_name:
                self._table.selectRow(row)
                self._table.scrollToItem(
                    item, QAbstractItemView.ScrollHint.EnsureVisible
                )
                self._show_inspection(column_name)
                return True
        return False

    def shutdown(self) -> None:
        """Wait for any running analysis worker before destruction."""
        self._pending_analysis = False
        self._generation += 1  # ignore results delivered during shutdown
        thread = self._thread
        if thread is not None and thread.isRunning():
            thread.quit()
            thread.wait()
        self._thread = None
        self._worker = None

    # ------------------------------------------------------------------
    # State helpers
    # ------------------------------------------------------------------

    def _show_empty_state(self) -> None:
        self._state_stack.setCurrentIndex(_PAGE_EMPTY)

    def _show_loading_state(self) -> None:
        self._loading_label.setText("Analysing data quality…")
        self._state_stack.setCurrentIndex(_PAGE_LOADING)

    def _show_error_state(self, message: str) -> None:
        self._error_message.setText(
            "Unable to analyse the current dataset.\n" + message
        )
        self._state_stack.setCurrentIndex(_PAGE_ERROR)

    def _reset_content(self) -> None:
        for key in self._card_values:
            self._card_values[key].setText("—")
            self._card_subtitles[key].setText("")
        self._overall_label.setStyleSheet("")
        self._table.blockSignals(True)
        self._table.setSortingEnabled(False)
        self._table.clearContents()
        self._table.setRowCount(0)
        self._table.blockSignals(False)
        self._clear_inspection()

    # ------------------------------------------------------------------
    # Background analysis
    # ------------------------------------------------------------------

    def _start_worker(self, force: bool) -> None:
        if self._analyzer.dataframe is None:
            return
        if self._thread is not None:
            self._pending_analysis = True
            return

        self._show_loading_state()
        self._refresh_button.setEnabled(False)
        self._retry_button.setEnabled(False)

        self._thread = QThread(self)
        self._worker = DataQualityWorker(
            self._analyzer, generation=self._generation, force=force
        )
        self._worker.moveToThread(self._thread)

        self._thread.started.connect(self._worker.run)
        self._worker.finished.connect(self._on_analysis_finished)
        self._worker.error.connect(self._on_analysis_error)
        self._worker.finished.connect(self._thread.quit)
        self._worker.error.connect(self._thread.quit)
        self._thread.finished.connect(self._thread.deleteLater)
        self._thread.finished.connect(self._on_thread_finished)

        self._thread.start()

    def _on_analysis_finished(
        self, result: DatasetQualityResult, generation: int
    ) -> None:
        if generation != self._generation:
            return  # stale result from a previous dataset/request
        if not isinstance(result, DatasetQualityResult):
            self._show_error_state("The analysis returned an unexpected result.")
            return

        self._result = result
        self._populate(result)
        self._state_stack.setCurrentIndex(_PAGE_CONTENT)
        self._overall_label.setText(f"Overall: {result.status}")
        self._overall_label.setStyleSheet(
            _STATUS_STYLES.get(result.status, "")
        )
        self._overall_label.setToolTip(_STATUS_EXPLANATION)

    def _on_analysis_error(self, message: str, generation: int) -> None:
        if generation != self._generation:
            return
        self._result = None
        self._overall_label.setText("")
        self._show_error_state(message)

    def _on_thread_finished(self) -> None:
        self._thread = None
        self._worker = None

        if self._pending_analysis and self._analyzer.dataframe is not None:
            self._pending_analysis = False
            self._start_worker(force=False)
            return

        self._pending_analysis = False
        has_dataset = self._analyzer.dataframe is not None
        self._refresh_button.setEnabled(has_dataset)
        self._retry_button.setEnabled(has_dataset)

    # ------------------------------------------------------------------
    # Result presentation
    # ------------------------------------------------------------------

    def _populate(self, result: DatasetQualityResult) -> None:
        self._populate_cards(result)
        self._populate_table(result)
        self._clear_inspection()

    def _populate_cards(self, result: DatasetQualityResult) -> None:
        summary = result.missing_value_summary
        duplicates = result.duplicate_rows
        numeric_columns = sum(
            1
            for column in result.column_results.values()
            if column.kind == "numeric"
        )

        self._card_values["completeness"].setText(
            _format_percentage(result.completeness_percentage)
        )
        self._card_subtitles["completeness"].setText(
            f"{_format_count(summary.total_non_missing)} of "
            f"{_format_count(summary.total_cells)} cells populated"
        )

        self._card_values["duplicates"].setText(
            _format_count(duplicates.total_duplicates)
        )
        self._card_subtitles["duplicates"].setText(
            f"{_format_percentage(duplicates.duplicate_percentage)} of rows "
            "are duplicates"
        )

        self._card_values["missing_columns"].setText(
            _format_count(result.columns_with_missing)
        )
        self._card_subtitles["missing_columns"].setText(
            f"of {_format_count(result.columns)} columns contain missing values"
        )

        self._card_values["outliers"].setText(
            _format_count(result.outlier_column_count)
        )
        self._card_subtitles["outliers"].setText(
            f"of {_format_count(numeric_columns)} numerical columns flagged"
        )

    def _populate_table(self, result: DatasetQualityResult) -> None:
        columns = list(result.column_results.values())
        self._table.blockSignals(True)
        self._table.setSortingEnabled(False)
        self._table.clearContents()
        self._table.setRowCount(len(columns))

        for row, column in enumerate(columns):
            item_column = QTableWidgetItem(column.column_name)
            item_column.setData(Qt.ItemDataRole.UserRole, column.column_name)
            item_column.setToolTip(column.column_name)

            item_type = QTableWidgetItem(column.data_type)
            item_type.setToolTip(
                f"Detected Polars data type: {column.data_type} "
                f"({_KIND_LABELS.get(column.kind, column.kind)})"
            )

            missing = column.missing
            completeness = round(100.0 - missing.missing_percentage, 2)

            item_missing = _SortableItem(
                _format_count(missing.total_missing), missing.total_missing
            )
            item_missing.setToolTip(
                f"{_format_count(missing.total_missing)} null value(s) in "
                f"{_format_count(result.rows)} rows"
            )

            item_missing_pct = _SortableItem(
                _format_percentage(missing.missing_percentage),
                missing.missing_percentage,
            )
            item_missing_pct.setToolTip(
                f"{missing.missing_percentage:.2f}% of rows are null"
            )

            item_unique = _SortableItem(
                _format_count(column.unique.distinct_count),
                column.unique.distinct_count,
            )
            item_unique.setToolTip(
                f"{_format_count(column.unique.distinct_count)} distinct "
                "non-null value(s)"
            )

            item_completeness = _SortableItem(
                _format_percentage(completeness), completeness
            )
            item_completeness.setToolTip(
                f"{completeness:.2f}% of rows are non-null"
            )

            item_status = _SortableItem(
                column.status, _STATUS_RANK.get(column.status, 99)
            )
            item_status.setToolTip(
                "\n".join(column.issues)
                if column.issues
                else "No issues detected by the configured checks."
            )
            item_status.setForeground(
                QBrush(
                    _STATUS_COLORS.get(
                        column.status, QColor("#333333")
                    )
                )
            )
            status_font = item_status.font()
            status_font.setBold(True)
            item_status.setFont(status_font)

            for item in (
                item_missing,
                item_missing_pct,
                item_unique,
                item_completeness,
            ):
                item.setTextAlignment(
                    Qt.AlignmentFlag.AlignRight
                    | Qt.AlignmentFlag.AlignVCenter
                )

            tint = _STATUS_ROW_TINTS.get(column.status)
            row_items = (
                item_column,
                item_type,
                item_missing,
                item_missing_pct,
                item_unique,
                item_completeness,
                item_status,
            )
            for col_index, item in enumerate(row_items):
                if tint is not None:
                    item.setBackground(QBrush(tint))
                self._table.setItem(row, col_index, item)

        # Preserve the original column order by default: clear the sort
        # indicator before enabling header sorting.
        self._table.horizontalHeader().setSortIndicator(
            -1, Qt.SortOrder.AscendingOrder
        )
        self._table.setSortingEnabled(True)
        self._table.blockSignals(False)

    # ------------------------------------------------------------------
    # Column inspection
    # ------------------------------------------------------------------

    def _on_selection_changed(self) -> None:
        items = self._table.selectedItems()
        if not items or self._result is None:
            self._clear_inspection()
            return
        row = items[0].row()
        name_item = self._table.item(row, 0)
        if name_item is None:
            self._clear_inspection()
            return
        column_name = name_item.data(Qt.ItemDataRole.UserRole)
        if column_name is None:
            column_name = name_item.text()
        if column_name in self._result.column_results:
            self._show_inspection(column_name)
        else:
            self._clear_inspection()

    def _clear_inspection(self) -> None:
        self._inspector_body.hide()
        self._inspector_hint.show()
        self._inspect_name.setText("")
        self._inspect_type.setText("")
        self._inspect_status.setText("")
        self._inspect_status.setStyleSheet("")
        for _, value_label in self._inspection_rows.values():
            value_label.setText("—")
        self._issues_label.setText("")
        self._freq_table.setRowCount(0)

    def _set_optional_row_visible(self, key: str, visible: bool) -> None:
        label, value = self._inspection_rows[key]
        label.setVisible(visible)
        value.setVisible(visible)

    def _set_inspection_value(self, key: str, text: str) -> None:
        _, value = self._inspection_rows[key]
        value.setText(text)

    def _show_inspection(self, column_name: str) -> None:
        if self._result is None:
            self._clear_inspection()
            return
        column: ColumnQualityResult | None = self._result.column_results.get(
            column_name
        )
        if column is None:
            self._clear_inspection()
            return

        self._inspector_hint.hide()
        self._inspector_body.show()

        self._inspect_name.setText(column.column_name)
        self._inspect_name.setToolTip(column.column_name)
        kind_label = _KIND_LABELS.get(column.kind, column.kind)
        self._inspect_type.setText(f"{column.data_type} · {kind_label}")
        self._inspect_status.setText(column.status)
        self._inspect_status.setStyleSheet(
            _STATUS_STYLES.get(column.status, "")
        )
        self._inspect_status.setToolTip(_STATUS_EXPLANATION)

        missing = column.missing
        self._set_inspection_value(
            "total_values", _format_count(self._result.rows)
        )
        self._set_inspection_value(
            "missing",
            f"{_format_count(missing.total_missing)} "
            f"({_format_percentage(missing.missing_percentage)})",
        )
        self._set_inspection_value(
            "unique", _format_count(column.unique.distinct_count)
        )
        self._set_inspection_value(
            "repeated", _format_count(column.unique.repeated_count)
        )
        self._set_inspection_value(
            "completeness",
            _format_percentage(round(100.0 - missing.missing_percentage, 2)),
        )

        # Hide every type-specific row first, then show what applies.
        optional_keys = [
            "whitespace",
            "nonfinite",
            "min",
            "max",
            "mean",
            "median",
            "outliers",
            "outlier_bounds",
            "most_frequent",
        ]
        for key in optional_keys:
            self._set_optional_row_visible(key, False)

        self._freq_title.hide()
        self._freq_table.hide()
        self._freq_table.setRowCount(0)

        if column.kind == "string":
            diagnostic = column.whitespace
            self._set_optional_row_visible("whitespace", True)
            self._set_inspection_value(
                "whitespace",
                f"{_format_count(diagnostic.affected_count)} "
                f"(empty: {_format_count(diagnostic.empty_string_count)}, "
                f"whitespace-only: "
                f"{_format_count(diagnostic.whitespace_only_count)})",
            )

        if column.kind == "numeric":
            self._set_optional_row_visible("nonfinite", True)
            self._set_inspection_value(
                "nonfinite", _format_count(column.non_finite_count)
            )
            self._set_optional_row_visible("min", True)
            self._set_optional_row_visible("max", True)
            self._set_optional_row_visible("mean", True)
            self._set_optional_row_visible("median", True)
            self._set_inspection_value("min", _format_value(column.min_value))
            self._set_inspection_value("max", _format_value(column.max_value))
            self._set_inspection_value("mean", _format_value(column.mean_value))
            self._set_inspection_value(
                "median", _format_value(column.median_value)
            )

            self._set_optional_row_visible("outliers", True)
            outliers = column.outliers
            if outliers is None:
                outlier_text = "N/A"
            elif not outliers.applicable:
                outlier_text = (
                    "Not enough observations "
                    f"(need ≥{MIN_OUTLIER_OBSERVATIONS} finite; "
                    f"found {outliers.observations:,})"
                )
            else:
                outlier_text = (
                    f"{_format_count(outliers.num_outliers)} "
                    f"({_format_percentage(outliers.outlier_percentage)} of "
                    f"{_format_count(outliers.observations)} finite values)"
                )
            self._set_inspection_value("outliers", outlier_text)

            self._set_optional_row_visible("outlier_bounds", True)
            if outliers is not None and outliers.lower_bound is not None:
                bounds_text = (
                    f"{_format_value(outliers.lower_bound)} to "
                    f"{_format_value(outliers.upper_bound)}"
                )
            else:
                bounds_text = "—"
            self._set_inspection_value("outlier_bounds", bounds_text)
        else:
            if column.most_frequent_value is not None or column.top_values:
                self._set_optional_row_visible("most_frequent", True)
                self._set_inspection_value(
                    "most_frequent",
                    _format_category(
                        column.most_frequent_value,
                        column.most_frequent_count,
                    ),
                )
            if column.top_values:
                self._show_frequency_table(column.top_values)

        if column.issues:
            self._issues_label.setText(
                "\n".join(f"• {issue}" for issue in column.issues)
            )
        else:
            self._issues_label.setText(
                "No issues detected by the configured checks."
            )

    def _show_frequency_table(self, top_values: list[tuple[Any, int]]) -> None:
        self._freq_title.show()
        self._freq_table.show()
        self._freq_table.setRowCount(len(top_values))
        for row, (value, count) in enumerate(top_values):
            display = _format_value(value)
            if isinstance(value, str) and value.strip() == "":
                display = repr(value)
            value_item = QTableWidgetItem(_shorten(display))
            value_item.setToolTip(display)
            count_item = QTableWidgetItem(_format_count(count))
            count_item.setTextAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
            self._freq_table.setItem(row, 0, value_item)
            self._freq_table.setItem(row, 1, count_item)
