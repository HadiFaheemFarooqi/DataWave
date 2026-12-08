"""Table model that adapts a Polars DataFrame for use with QTableView.

The model fetches values on demand from the backing DataFrame.  No
per-cell QWidget objects are created and the entire dataset is never
copied into Python lists or dictionaries, keeping memory usage low even
for very large frames.
"""

from __future__ import annotations

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt
import polars as pl


class DataFrameTableModel(QAbstractTableModel):
    """A read-only table model backed by a Polars DataFrame.

    Values are retrieved individually as the view requests them, so only
    the currently visible rows and columns are touched.  The DataFrame is
    used directly as the underlying data source.
    """

    # Display string used for null / missing values.
    NULL_DISPLAY = "NULL"

    # Polars numeric types that should be right-aligned.
    _NUMERIC_TYPES = (
        pl.Int8,
        pl.Int16,
        pl.Int32,
        pl.Int64,
        pl.UInt8,
        pl.UInt16,
        pl.UInt32,
        pl.UInt64,
        pl.Float32,
        pl.Float64,
    )

    def __init__(self, dataframe: pl.DataFrame | None = None) -> None:
        super().__init__()
        self._dataframe = dataframe

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def set_dataframe(self, dataframe: pl.DataFrame | None) -> None:
        """Replace the backing DataFrame and reset the attached view."""
        self.beginResetModel()
        self._dataframe = dataframe
        self.endResetModel()

    def dataframe(self) -> pl.DataFrame | None:
        """Return the backing DataFrame, or ``None`` if unset."""
        return self._dataframe

    # ------------------------------------------------------------------
    # QAbstractTableModel overrides
    # ------------------------------------------------------------------

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if self._dataframe is None:
            return 0
        return self._dataframe.height

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if self._dataframe is None:
            return 0
        return self._dataframe.width

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or self._dataframe is None:
            return None

        row = index.row()
        column = index.column()

        if row < 0 or row >= self._dataframe.height:
            return None
        if column < 0 or column >= self._dataframe.width:
            return None

        # --- Display role -------------------------------------------------
        if role == Qt.ItemDataRole.DisplayRole:
            value = self._dataframe[row, column]
            if value is None:
                return self.NULL_DISPLAY
            return str(value)

        # --- Text alignment -----------------------------------------------
        if role == Qt.ItemDataRole.TextAlignmentRole:
            col_name = self._dataframe.columns[column]
            dtype = self._dataframe.schema[col_name]
            if dtype in self._NUMERIC_TYPES:
                return (
                    Qt.AlignmentFlag.AlignRight
                    | Qt.AlignmentFlag.AlignVCenter
                )
            return (
                Qt.AlignmentFlag.AlignLeft
                | Qt.AlignmentFlag.AlignVCenter
            )

        return None

    def headerData(
        self,
        section: int,
        orientation: Qt.Orientation,
        role: int = Qt.ItemDataRole.DisplayRole,
    ):
        if role != Qt.ItemDataRole.DisplayRole:
            return None

        if self._dataframe is None:
            return None

        if orientation == Qt.Orientation.Horizontal:
            if 0 <= section < self._dataframe.width:
                return self._dataframe.columns[section]
            return None

        if orientation == Qt.Orientation.Vertical:
            # 1-based row numbers displayed in the vertical header.
            return str(section + 1)

        return None

    # ------------------------------------------------------------------
    # Item flags (read-only, selectable)
    # ------------------------------------------------------------------

    def flags(self, index: QModelIndex) -> Qt.ItemFlag:
        if not index.isValid():
            return Qt.ItemFlag.NoItemFlags
        return Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEnabled