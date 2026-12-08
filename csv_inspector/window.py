"""Main application window for CSV Inspector."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QLabel,
    QMenuBar,
    QToolBar,
    QStatusBar,
    QPushButton,
    QFileDialog,
    QMessageBox,
    QTableView,
    QAbstractItemView,
)

from csv_inspector.core.csv_loader import CSVLoadError, load_csv
from csv_inspector.core.dataframe_model import DataFrameTableModel
from csv_inspector.column_statistics_panel import ColumnStatisticsPanel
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
        self._info_panel: DatasetInfoPanel | None = None
        self._stats_panel: ColumnStatisticsPanel | None = None

        self.setWindowTitle("CSV Inspector")
        self.resize(1024, 768)

        self._setup_menu_bar()
        self._setup_toolbar()
        self._setup_central_workspace()
        self._setup_status_bar()
        self._setup_info_panel()
        self._setup_statistics_panel()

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
        """Create the central workspace with placeholder and table view."""
        central_widget = QWidget()
        layout = QVBoxLayout(central_widget)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(4)

        self.placeholder_label = QLabel("No CSV file loaded.")
        self.placeholder_label.setAlignment(
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter
        )
        layout.addWidget(self.placeholder_label)

        # Table view for displaying the loaded DataFrame.
        self.table_view = QTableView()
        self.table_view.setAlternatingRowColors(True)
        self.table_view.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection
        )
        self.table_view.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectItems
        )
        self.table_view.setSortingEnabled(False)
        self.table_view.horizontalHeader().setStretchLastSection(True)
        self.table_view.verticalHeader().setVisible(True)
        self.table_view.hide()  # Hidden until a CSV is loaded.

        layout.addWidget(self.table_view)

        self.setCentralWidget(central_widget)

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

    # ------------------------------------------------------------------
    # Event handlers
    # ------------------------------------------------------------------

    def _on_open_csv(self) -> None:
        """Handle the Open CSV action from the menu or toolbar."""
        file_dialog = QFileDialog(self)
        file_dialog.setWindowTitle("Open CSV File")
        file_dialog.setNameFilter("CSV files (*.csv);;All files (*)")
        file_dialog.setFileMode(QFileDialog.FileMode.ExistingFile)
        if file_dialog.exec():
            selected_files = file_dialog.selectedFiles()
            if selected_files:
                self._load_csv_file(selected_files[0])

    def _load_csv_file(self, file_path: str) -> None:
        """Load a CSV file using the core loader and update the UI.

        On success the window title, status bar, and central placeholder
        are updated.  On failure an error dialog is shown.
        """
        try:
            df = load_csv(file_path)

            self._dataframe = df
            self._current_file = file_path

            path = Path(file_path)
            self.setWindowTitle(f"{path.name} - CSV Inspector")

            rows, cols = df.shape
            self.status_bar.showMessage(
                f"{path.name} ({rows} rows \u00d7 {cols} columns)"
            )

            # Update the table model and show the table view.
            self._table_model = DataFrameTableModel(df)
            self.table_view.setModel(self._table_model)
            self.placeholder_label.hide()
            self.table_view.show()

            # Update the dataset information panel.
            self._info_panel.set_dataset(df, file_path)

            # Update the column statistics panel.
            self._stats_panel.set_dataset(df)

            self.placeholder_label.setText(
                f"Loaded: {path.name}\n{rows} rows \u00d7 {cols} columns"
            )

        except FileNotFoundError as exc:
            QMessageBox.critical(self, "Error", str(exc))
        except CSVLoadError as exc:
            QMessageBox.critical(self, "Error loading CSV", str(exc))
        except Exception as exc:  # pragma: no cover - defensive
            QMessageBox.critical(
                self, "Error", f"Unexpected error while loading CSV:\n{exc}"
            )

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

    def _show_about(self) -> None:
        """Display the About dialog."""
        QMessageBox.about(
            self,
            "About DataWave",
            "DataWave v0.1.0\n\n"
            "A lightweight desktop application for inspecting CSV files.\n"
            "Built with Python.",
        )