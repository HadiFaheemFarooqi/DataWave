"""Column statistics calculations for CSV Inspector.

Pure, GUI-free logic for computing summary statistics of a single column
from a Polars DataFrame.  Results are cached so that repeatedly selecting
the same column does not trigger redundant calculations.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import polars as pl


# Polars numeric dtypes.
_NUMERIC_DTYPES = (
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

# Polars string / categorical dtypes.
_STRING_DTYPES = (
    pl.String,
    pl.Utf8,
    pl.Categorical,
    pl.Enum,
)

# Placeholder used when a statistic cannot be computed.
_NOT_AVAILABLE = "N/A"


@dataclass
class NumericStats:
    """Statistics for a numeric column."""

    min: Any = _NOT_AVAILABLE
    max: Any = _NOT_AVAILABLE
    mean: Any = _NOT_AVAILABLE
    median: Any = _NOT_AVAILABLE
    std_dev: Any = _NOT_AVAILABLE
    missing: int = 0


@dataclass
class StringStats:
    """Statistics for a string / categorical column."""

    unique: int = 0
    most_frequent: Any = _NOT_AVAILABLE
    most_frequent_count: int = 0
    distinct_non_null: int = 0
    missing: int = 0
    top_values: list[tuple[Any, int]] = field(default_factory=list)


@dataclass
class ColumnStatsResult:
    """Combined result of column statistics computation.

    Only one of ``numeric`` or ``string`` will be populated, depending on
    the column's data type.
    """

    column_name: str = ""
    data_type: str = ""
    row_count: int = 0
    missing_count: int = 0
    is_empty: bool = False
    numeric: NumericStats = field(default_factory=NumericStats)
    string: StringStats = field(default_factory=StringStats)


class ColumnStatistics:
    """Computes and caches summary statistics for DataFrame columns.

    The cache is keyed by column name.  When a new DataFrame is set, the
    cache is cleared to avoid stale results.
    """

    def __init__(self) -> None:
        self._dataframe: pl.DataFrame | None = None
        self._cache: dict[str, ColumnStatsResult] = {}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def set_dataframe(self, dataframe: pl.DataFrame | None) -> None:
        """Set the backing DataFrame and clear the cache."""
        self._dataframe = dataframe
        self._cache.clear()

    def get_stats(self, column_name: str) -> ColumnStatsResult | None:
        """Return cached or freshly computed statistics for ``column_name``.

        Returns ``None`` if no DataFrame is set or the column does not
        exist.
        """
        if self._dataframe is None or column_name not in self._dataframe.columns:
            return None

        if column_name in self._cache:
            return self._cache[column_name]

        result = self._compute_stats(column_name)
        self._cache[column_name] = result
        return result

    # ------------------------------------------------------------------
    # Internal computation
    # ------------------------------------------------------------------

    def _compute_stats(self, column_name: str) -> ColumnStatsResult:
        """Compute statistics for a single column."""
        df = self._dataframe
        assert df is not None

        series = df[column_name]
        dtype = df.schema[column_name]
        dtype_str = str(dtype)
        row_count = df.height
        missing_count = series.null_count()
        is_empty = row_count == 0 or missing_count == row_count

        result = ColumnStatsResult(
            column_name=column_name,
            data_type=dtype_str,
            row_count=row_count,
            missing_count=missing_count,
            is_empty=is_empty,
        )

        if dtype in _NUMERIC_DTYPES:
            result.numeric = self._compute_numeric_stats(series)
        elif dtype in _STRING_DTYPES or dtype == pl.Boolean:
            result.string = self._compute_string_stats(series)
        # Other types (dates, etc.) fall through with empty stats.

        return result

    def _compute_numeric_stats(self, series: pl.Series) -> NumericStats:
        """Compute statistics for a numeric series.

        Uses a single ``describe()`` pass where possible to avoid
        multiple scans over the data.
        """
        stats = NumericStats()
        stats.missing = series.null_count()

        non_null = series.drop_nulls()
        if non_null.is_empty():
            return stats

        # Polars' describe() computes min/max/mean/median/std in one pass.
        desc = non_null.describe()
        # describe returns rows: count, null_count, mean, std, min, median, max,
        # q1, q3, with columns [statistic, value].  We index by the
        # statistic label in column 0.
        desc_dict = {desc[i, 0]: desc[i, 1] for i in range(desc.height)}

        stats.min = desc_dict.get("min", _NOT_AVAILABLE)
        stats.max = desc_dict.get("max", _NOT_AVAILABLE)
        stats.mean = desc_dict.get("mean", _NOT_AVAILABLE)
        stats.median = desc_dict.get("median", _NOT_AVAILABLE)
        stats.std_dev = desc_dict.get("std", _NOT_AVAILABLE)

        return stats

    def _compute_string_stats(self, series: pl.Series) -> StringStats:
        """Compute statistics for a string / categorical series."""
        stats = StringStats()
        stats.missing = series.null_count()

        non_null = series.drop_nulls()
        if non_null.is_empty():
            return stats

        # Number of distinct non-null values.
        stats.distinct_non_null = non_null.n_unique()

        # Frequency table: value -> count, sorted by count descending.
        value_counts = non_null.value_counts().sort("count", descending=True)
        if value_counts.height > 0:
            # Convert to lists in one shot instead of row-by-row indexing.
            val_col = value_counts.columns[0]
            cnt_col = value_counts.columns[1]
            values = value_counts[val_col].to_list()
            counts = value_counts[cnt_col].to_list()
            # Limit to the top 20 values to keep the UI responsive on
            # high-cardinality columns.
            limit = min(20, len(values))
            stats.top_values = list(zip(values[:limit], counts[:limit]))
            # Most frequent value and its count (first row after sort).
            stats.most_frequent = values[0]
            stats.most_frequent_count = counts[0]

        stats.unique = stats.distinct_non_null

        return stats