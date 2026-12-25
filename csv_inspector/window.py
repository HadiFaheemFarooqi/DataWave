"""Main application window for CSV Inspector."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QThread, Qt
from PySide6.QtWidgets import (
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QMenuBar,
    QToolBar,
    QStatusBar,
    QPushButton,
    QLineEdit,
    QComboBox,
    QFrame,
    QFileDialog,
    QMessageBox,
    QTableView,
    QAbstractItemView,
)

from csv_inspector.core.async_workers import CSVLoadWorker
from csv_inspector.core.dataframe_model import DataFrameTableModel
from csv_inspector.core.filtering import DataFrameFilter
from csv_inspector.column_statistics_panel import ColumnStatisticsPanel
from csv_inspector.data_quality_panel import DataQualityPanel
from csv_inspector.dataset_info_panel import DatasetInfoPanel


class MainWindow(QMainWindow):
    """The main window of the CSV Inspector application.

    Provides a traditional desktop application layout with a menu bar,
    toolbar, empty central workspace, and status bar.
    """

    def __init__(self) -> None:
        super().__init__()

        self._dataframe = None
        self._current_file: str | None = None
        self._table_model: DataFrameTableModel | None = None
        self._sort_column = -1
        self._sort_order = Qt.SortOrder.AscendingOrder
        self._info_panel: DatasetInfoPanel | None = None
        self._stats_panel: ColumnStatisticsPanel | None = None
        self._quality_panel: DataQualityPanel | None = None
        self._filter_engine = DataFrameFilter()
        self._filter_panel: QFrame | None = None
        self._filter_column_combo: QComboBox | None = None
        self._filter_search_edit: QLineEdit | None = None
        self._apply_button: QPushButton | None = None
        self._clear_button: QPushButton | None = None
        self._filter_count_label: QLabel | None = None

        # Background thread / worker handles.  Kept as instance attributes
        # so the worker objects are not garbage-collected mid-operation.
        self._load_thread: QThread | None = None
        self._load_worker: CSVLoadWorker | None = None
        self._stats_thread: QThread | None = None

        self.setWindowTitle("CSV Inspector")
        self.resize(1024, 768)

        self._setup_menu_bar()
        self._setup_toolbar()
        self._setup_central_workspace()
        self._setup_status_bar()
        self._setup_info_panel()
        self._setup_statistics_panel()
        self._setup_data_quality_panel()

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def _setup_menu_bar(self) -> None:
        """Create the traditional menu bar with File, Edit, View, Help."""
        menu_bar: QMenuBar = self.menuBar()

        # File menu
        file_menu = menu_bar.addMenu("&File")
        open_action = file_menu.addAction("&Open CSV...")
        open_action.setShortcut("Ctrl+O")
        open_action.triggered.connect(self._on_open_csv)
        file_menu.addSeparator()
        exit_action = file_menu.addAction("E&xit")
        exit_action.setShortcut("Ctrl+Q")
        exit_action.triggered.connect(self.close)

        # Edit menu
        edit_menu = menu_bar.addMenu("&Edit")
        edit_menu.addAction("&Undo")
        edit_menu.addAction("&Redo")
        edit_menu.addSeparator()
        edit_menu.addAction("Cu&t")
        edit_menu.addAction("&Copy")
        edit_menu.addAction("&Paste")

        # View menu
        view_menu = menu_bar.addMenu("&View")
        view_menu.addAction("&Toolbar", self._toggle_toolbar)
        view_menu.addAction("&Status Bar", self._toggle_status_bar)
        view_menu.addAction("&Dataset Information", self._toggle_info_panel)
        view_menu.addAction("&Column Statistics", self._toggle_statistics_panel)
        view_menu.addAction("&Data Quality", self._toggle_data_quality_panel)

        # Help menu
        help_menu = menu_bar.addMenu("&Help")
        help_menu.addAction("&About", self._show_about)

    def _setup_toolbar(self) -> None:
        """Create the main toolbar with an Open CSV button."""
        self.toolbar = QToolBar("Main Toolbar")
        self.toolbar.setMovable(False)
        self.toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)

        open_button = QPushButton("Open CSV")
        open_button.clicked.connect(self._on_open_csv)
        self.toolbar.addWidget(open_button)

        self.addToolBar(self.toolbar)

    def _setup_central_workspace(self) -> None:
        """Create the central workspace with placeholder, filter panel,
        and table view."""
        central_widget = QWidget()
        self._central_layout = QVBoxLayout(central_widget)
        self._central_layout.setContentsMargins(8, 8, 8, 8)
        self._central_layout.setSpacing(4)

        self.placeholder_label = QLabel("No CSV file loaded.")
        self.placeholder_label.setAlignment(
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter
        )
        self._central_layout.addWidget(self.placeholder_label)

        # Compact filter panel (hidden until a CSV is loaded).
        self._setup_filter_panel()

        # Table view for displaying the loaded DataFrame.
        self.table_view = QTableView()
        self.table_view.setAlternatingRowColors(True)
        self.table_view.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection
        )
        self.table_view.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectItems
        )
        # Sorting is handled manually via the header's sectionClicked
        # signal so we can implement a three-state cycle
        # (unsorted → ascending → descending → unsorted).
        self.table_view.setSortingEnabled(False)
        self.table_view.horizontalHeader().setStretchLastSection(True)
        self.table_view.horizontalHeader().setSectionsClickable(True)
        self.table_view.horizontalHeader().sectionClicked.connect(
            self._on_header_section_clicked
        )
        self.table_view.verticalHeader().setVisible(True)
        self.table_view.hide()  # Hidden until a CSV is loaded.

        self._central_layout.addWidget(self.table_view)

        self.setCentralWidget(central_widget)

    def _setup_filter_panel(self) -> None:
        """Create the compact filter panel above the table view.

        Lets the user select a column, enter a search term, and apply or
        clear a case-insensitive text filter.  The panel is hidden until
        a CSV file is loaded.
        """
        panel = QFrame()
        panel.setFrameShape(QFrame.Shape.StyledPanel)
        panel.setFrameShadow(QFrame.Shadow.Plain)

        panel_layout = QHBoxLayout(panel)
        panel_layout.setContentsMargins(8, 4, 8, 4)
        panel_layout.setSpacing(8)

        panel_layout.addWidget(QLabel("Column:"))
        self._filter_column_combo = QComboBox()
        self._filter_column_combo.setEnabled(False)
        self._filter_column_combo.setMinimumWidth(160)
        panel_layout.addWidget(self._filter_column_combo)

        panel_layout.addWidget(QLabel("Search:"))
        self._filter_search_edit = QLineEdit()
        self._filter_search_edit.setPlaceholderText("Enter search term...")
        self._filter_search_edit.setEnabled(False)
        panel_layout.addWidget(self._filter_search_edit)

        self._apply_button = QPushButton("Apply Filter")
        self._apply_button.setEnabled(False)
        self._apply_button.clicked.connect(self._on_apply_filter)
        panel_layout.addWidget(self._apply_button)

        self._clear_button = QPushButton("Clear Filter")
        self._clear_button.setEnabled(False)
        self._clear_button.clicked.connect(self._on_clear_filter)
        panel_layout.addWidget(self._clear_button)

        panel_layout.addStretch()

        self._filter_count_label = QLabel("")
        panel_layout.addWidget(self._filter_count_label)

        self._filter_search_edit.returnPressed.connect(self._on_apply_filter)
        self._filter_search_edit.textChanged.connect(self._on_filter_text_changed)

        self._central_layout.addWidget(panel)
        self._filter_panel = panel
        self.hide_filter_panel()

    def show_filter_panel(self) -> None:
        """Show the filter panel and enable its controls."""
        if self._filter_panel is not None:
            self._filter_panel.show()
        if self._filter_column_combo is not None:
            self._filter_column_combo.setEnabled(True)
        if self._filter_search_edit is not None:
            self._filter_search_edit.setEnabled(True)

    def hide_filter_panel(self) -> None:
        """Hide the filter panel and disable its controls."""
        if self._filter_panel is not None:
            self._filter_panel.hide()
        if self._filter_column_combo is not None:
            self._filter_column_combo.setEnabled(False)
        if self._filter_search_edit is not None:
            self._filter_search_edit.setEnabled(False)
        if self._apply_button is not None:
            self._apply_button.setEnabled(False)
        if self._clear_button is not None:
            self._clear_button.setEnabled(False)

    def _setup_status_bar(self) -> None:
        """Create the status bar at the bottom of the window."""
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage("Ready")

    def _setup_info_panel(self) -> None:
        """Create and dock the Dataset Information panel."""
        self._info_panel = DatasetInfoPanel(self)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self._info_panel)

    def _setup_statistics_panel(self) -> None:
        """Create and dock the Column Statistics panel."""
        self._stats_panel = ColumnStatisticsPanel(self)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self._stats_panel)

    def _setup_data_quality_panel(self) -> None:
        """Create and dock the Data Quality panel."""
        self._quality_panel = DataQualityPanel(self)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self._quality_panel)

    # ------------------------------------------------------------------
    # Event handlers
    # ------------------------------------------------------------------

    def _on_open_csv(self) -> None:
        """Handle the Open CSV action from the menu or toolbar.

        Launches the CSV load on a background worker thread so the GUI
        remains responsive while large files are being parsed.
        """
        # Do not start a new load while one is already in progress.
        if self._load_thread is not None and self._load_thread.isRunning():
            return

        file_dialog = QFileDialog(self)
        file_dialog.setWindowTitle("Open CSV File")
        file_dialog.setNameFilter("CSV files (*.csv);;All files (*)")
        file_dialog.setFileMode(QFileDialog.FileMode.ExistingFile)
        if file_dialog.exec():
            selected_files = file_dialog.selectedFiles()
            if selected_files:
                self._start_csv_load(selected_files[0])

    def _start_csv_load(self, file_path: str) -> None:
        """Create and start a background thread to load ``file_path``."""
        self._load_thread = QThread(self)
        self._load_worker = CSVLoadWorker(file_path)
        self._load_worker.moveToThread(self._load_thread)

        # Connect signals.
        self._load_thread.started.connect(self._load_worker.run)
        self._load_worker.finished.connect(self._on_csv_loaded)
        self._load_worker.error.connect(self._on_csv_error)
        # Clean up thread resources when finished.
        self._load_worker.finished.connect(self._load_thread.quit)
        self._load_worker.error.connect(self._load_thread.quit)
        self._load_thread.finished.connect(self._load_thread.deleteLater)
        self._load_thread.finished.connect(self._on_load_thread_finished)

        self.status_bar.showMessage("Loading CSV…")
        self._load_thread.start()

    def _on_csv_loaded(self, df, file_path: str) -> None:
        """Slot invoked when the background load completes successfully.

        Runs on the GUI thread and updates all UI elements.
        """
        self._dataframe = df
        self._current_file = file_path

        path = Path(file_path)
        self.setWindowTitle(f"{path.name} - CSV Inspector")

        rows, cols = df.shape
        self.status_bar.showMessage(
            f"{path.name} ({rows} rows × {cols} columns)"
        )

        # Update the table model and show the table view.
        self._table_model = DataFrameTableModel(df)
        self.table_view.setModel(self._table_model)
        self.placeholder_label.hide()
        self.table_view.show()

        # Reset sort state for the newly loaded dataset.
        self._sort_column = -1
        self._sort_order = Qt.SortOrder.AscendingOrder
        self.table_view.horizontalHeader().setSortIndicator(-1, Qt.SortOrder.AscendingOrder)

        # Update the dataset information panel.
        self._info_panel.set_dataset(df, file_path)

        # Update the data quality panel.
        if self._quality_panel is not None:
            self._quality_panel.set_dataset(df, file_path)

        # Update the column statistics panel.
        self._stats_panel.set_dataset(df)

        # Reset the filter state for the newly loaded dataset.  The
        # original DataFrame is kept unchanged by the filter engine;
        # filtering always operates on it directly.
        self._filter_engine.set_dataframe(df)

        self._filter_column_combo.blockSignals(True)
        self._filter_column_combo.clear()
        self._filter_column_combo.addItems(df.columns)
        self._filter_column_combo.blockSignals(False)

        self._filter_search_edit.clear()
        self._apply_button.setEnabled(False)
        self._clear_button.setEnabled(False)
        self._filter_count_label.setText("")

        self.show_filter_panel()

        self.placeholder_label.setText(
            f"Loaded: {path.name}\n{rows} rows × {cols} columns"
        )

    def _on_csv_error(self, message: str) -> None:
        """Slot invoked when the background load fails."""
        QMessageBox.critical(self, "Error loading CSV", message)
        self.status_bar.showMessage("Ready")

    def _on_load_thread_finished(self) -> None:
        """Clear load thread/worker references after the thread finishes."""
        self._load_thread = None
        self._load_worker = None

    # ------------------------------------------------------------------
    # Filtering
    # ------------------------------------------------------------------

    def _on_filter_text_changed(self, text: str) -> None:
        """Enable Apply only when a search term is entered."""
        has_term = bool(text)
        if self._apply_button is not None:
            self._apply_button.setEnabled(
                has_term and self._dataframe is not None
            )

    def _on_apply_filter(self) -> None:
        """Apply the text filter to the original DataFrame."""
        if self._dataframe is None or self._filter_column_combo is None:
            return

        column = self._filter_column_combo.currentText()
        term = (
            self._filter_search_edit.text()
            if self._filter_search_edit is not None
            else ""
        )

        # An empty term means "show everything".
        if not term:
            self._on_clear_filter()
            return

        try:
            self._filter_engine.apply(column, term)
        except ValueError as exc:
            QMessageBox.warning(self, "Filter error", str(exc))
            return

        # Display the filtered result; the original DataFrame stays
        # untouched so the next filter always starts from the full data.
        if self._table_model is not None:
            self._table_model.set_dataframe(
                self._filter_engine.filtered_dataframe
            )

        self._update_filter_count_label()
        if self._clear_button is not None:
            self._clear_button.setEnabled(True)

        self.status_bar.showMessage(
            f"Filter applied: {self._filter_engine.match_count} "
            f"matching record(s)"
        )

    def _on_clear_filter(self) -> None:
        """Clear the active filter and show the original DataFrame."""
        self._filter_engine.clear()

        if self._filter_search_edit is not None:
            self._filter_search_edit.clear()
        if self._apply_button is not None:
            self._apply_button.setEnabled(False)
        if self._clear_button is not None:
            self._clear_button.setEnabled(False)

        if self._table_model is not None:
            self._table_model.set_dataframe(self._dataframe)

        self._filter_count_label.setText("")
        self.status_bar.showMessage("Filter cleared")

    def _update_filter_count_label(self) -> None:
        """Show how many records match the active filter."""
        if self._filter_count_label is None or self._dataframe is None:
            return

        engine = self._filter_engine
        if engine.is_filtered:
            total = self._dataframe.height
            self._filter_count_label.setText(
                f"{engine.match_count} of {total} record(s) matching"
            )
        else:
            self._filter_count_label.setText("")

    def _on_header_section_clicked(self, column: int) -> None:
        """Handle column header clicks to cycle sort order.

        Implements a three-state cycle:
          unsorted → ascending → descending → unsorted

        Clicking a different column always starts with ascending order.
        """
        if self._table_model is None:
            return

        if column == self._sort_column:
            # Same column: cycle ascending → descending → unsorted
            if self._sort_order == Qt.SortOrder.AscendingOrder:
                new_order = Qt.SortOrder.DescendingOrder
            elif self._sort_order == Qt.SortOrder.DescendingOrder:
                # Clear sort (return to natural order)
                self._sort_column = -1
                self._sort_order = Qt.SortOrder.AscendingOrder
                self._table_model.natural_order()
                self.table_view.horizontalHeader().setSortIndicator(
                    -1, Qt.SortOrder.AscendingOrder
                )
                self.status_bar.showMessage("Sort cleared")
                return
            else:
                new_order = Qt.SortOrder.AscendingOrder
        else:
            # Different column: start with ascending order
            self._sort_column = column
            new_order = Qt.SortOrder.AscendingOrder

        self._sort_order = new_order
        self._table_model.sort(column, new_order)
        self.table_view.horizontalHeader().setSortIndicator(column, new_order)

        direction = "ascending" if new_order == Qt.SortOrder.AscendingOrder else "descending"
        self.status_bar.showMessage(f"Sorted by column {column} ({direction})")

    def _toggle_toolbar(self) -> None:
        """Show or hide the main toolbar."""
        self.toolbar.setVisible(not self.toolbar.isVisible())

    def _toggle_status_bar(self) -> None:
        """Show or hide the status bar."""
        self.status_bar.setVisible(not self.status_bar.isVisible())

    def _toggle_info_panel(self) -> None:
        """Show or hide the Dataset Information panel."""
        if self._info_panel is not None:
            self._info_panel.setVisible(not self._info_panel.isVisible())

    def _toggle_statistics_panel(self) -> None:
        """Show or hide the Column Statistics panel."""
        if self._stats_panel is not None:
            self._stats_panel.setVisible(not self._stats_panel.isVisible())

    def _toggle_data_quality_panel(self) -> None:
        """Show or hide the Data Quality panel."""
        if self._quality_panel is not None:
            self._quality_panel.setVisible(not self._quality_panel.isVisible())

    def _show_about(self) -> None:
        """Display the About dialog."""
        QMessageBox.about(
            self,
            "About DataWave",
            "DataWave v0.1.0\n\n"
            "A lightweight desktop application for inspecting CSV files.\n"
            "Built with Python.",
        )