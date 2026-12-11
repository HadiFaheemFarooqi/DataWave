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
        # _row_order maps display row -> source row.  None means natural order.
        self._row_order: list[int] | None = None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def set_dataframe(self, dataframe: pl.DataFrame | None) -> None:
        """Replace the backing DataFrame and reset the attached view."""
        self.beginResetModel()
        self._dataframe = dataframe
        self._row_order = None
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

        # Resolve the source row via the row-order mapping (if sorting).
        source_row = row if self._row_order is None else self._row_order[row]

        # --- Display role -------------------------------------------------
        if role == Qt.ItemDataRole.DisplayRole:
            value = self._dataframe[source_row, column]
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

    # ------------------------------------------------------------------
    # Sorting
    # ------------------------------------------------------------------

    def sort(self, column: int, order: Qt.SortOrder) -> None:
        """Sort the model by ``column`` in the given ``order``.

        Reorders the internal row-order mapping without modifying the
        underlying Polars DataFrame.  Missing values (``None``) sort
        last.  Numerical columns are sorted numerically rather than
        lexicographically.
        """
        if self._dataframe is None:
            return

        col_name = self._dataframe.columns[column]
        dtype = self._dataframe.schema[col_name]

        rows = list(range(self._dataframe.height))

        if dtype in self._NUMERIC_TYPES:
            def sort_key(r):
                v = self._dataframe[r, column]
                if v is None:
                    return (1, 0.0)  # NULLs sort last
                return (0, float(v))
        elif dtype == pl.Boolean:
            def sort_key(r):
                v = self._dataframe[r, column]
                if v is None:
                    return (1, False)
                return (0, bool(v))
        elif dtype in (pl.Date, pl.Datetime):
            def sort_key(r):
                v = self._dataframe[r, column]
                if v is None:
                    return (1, "")
                return (0, str(v))
        else:
            def sort_key(r):
                v = self._dataframe[r, column]
                if v is None:
                    return (1, "")
                return (0, str(v))

        reverse = order == Qt.SortOrder.DescendingOrder
        # Sort ascending first (NULLs sort last via sort_key)
        rows.sort(key=sort_key)
        if reverse:
            # Reverse only the non-NULL portion, keeping NULLs at the end.
            null_start = len(rows)
            for i, r in enumerate(rows):
                if self._dataframe[r, column] is None:
                    null_start = i
                    break
            rows = list(reversed(rows[:null_start])) + rows[null_start:]

        self.layoutAboutToBeChanged.emit()
        self._row_order = rows
        self.layoutChanged.emit()

    def natural_order(self) -> None:
        """Restore the natural (unsorted) row order."""
        if self._row_order is None:
            return
        self.layoutAboutToBeChanged.emit()
        self._row_order = None
        self.layoutChanged.emit()