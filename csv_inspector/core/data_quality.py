"""Data quality analysis for CSV Inspector.

Pure, GUI-free logic for computing comprehensive data quality metrics
from a Polars DataFrame.  Results are deterministic and the original
DataFrame is never mutated.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import polars as pl


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Threshold for "unusually high" missing-value percentage (as a fraction).
# Note: missing percentages from _safe_percentage are in 0-100 range,
# so compare against 50.0, not 0.5.
_HIGH_MISSING_THRESHOLD = 50.0  # 50%

# Outlier detection constants (IQR method).
_IQR_MULTIPLIER = 1.5


# ---------------------------------------------------------------------------
# Dataclasses for results
# -------------------------------------------------------------------------


@dataclass
class MissingValueResult:
    """Missing-value analysis for a single column."""

    total_missing: int
    """Total count of missing (null/NaN) values."""

    total_non_missing: int
    """Total count of non-missing values."""

    missing_percentage: float
    """Percentage of values that are missing, 0.0 - 100.0."""


@dataclass
class DuplicateRowResult:
    """Duplicate-row analysis for the entire dataset."""

    total_duplicates: int
    """Total number of duplicate rows (excess copies beyond the first)."""

    duplicate_percentage: float
    """Percentage of rows that are duplicates, 0.0 - 100.0."""

    unique_rows: int
    """Number of unique rows in the dataset."""


@dataclass
class UniqueValueResult:
    """Unique-value analysis for a single column."""

    distinct_count: int
    """Number of distinct (unique) non-null values."""

    repeated_count: int
    """Number of values that appear more than once (sum of (count-1) for
    values with count > 1). Equivalent to ``row_count - distinct_count``
    when counting only non-null values."""

    cardinality_percentage: float
    """Percentage of distinct non-null values relative to total non-null
    values: ``distinct_count / non_null_count * 100``, or 0.0 if there
    are no non-null values."""

    is_constant: bool
    """``True`` if the column contains exactly one unique non-null value."""


@dataclass
class OutlierResult:
    """Outlier detection result for a single numerical column."""

    lower_bound: float
    """Lower outlier bound: ``Q1 - 1.5 * IQR``."""

    upper_bound: float
    """Upper outlier bound: ``Q3 + 1.5 * IQR``."""

    num_outliers: int
    """Count of values outside the ``[lower_bound, upper_bound]`` range.

    Values equal to the bounds are *not* counted as outliers."""

    outlier_percentage: float
    """Percentage of values that are potential outliers, 0.0 - 100.0."""


@dataclass
class DataQualityWarnings:
    """Warnings raised about a column's data quality."""

    has_single_distinct_non_null: bool
    """``True`` if the column contains only one unique non-null value."""

    is_empty: bool
    """``True`` if the column has no non-null values."""

    missing_percentage_too_high: bool
    """``True`` if the column's missing-value percentage exceeds the
    ``_HIGH_MISSING_THRESHOLD``."""

    potentially_inconsistent: bool
    """``True`` if the column shows signs of inconsistent date or
    numerical representations that can be detected without expensive
    inference."""


@dataclass
class ColumnQualityResult:
    """Complete quality result for a single column."""

    column_name: str
    data_type: str
    missing: MissingValueResult
    unique: UniqueValueResult
    outliers: OutlierResult
    warnings: DataQualityWarnings
    status: str
    """Human-readable status label (e.g. ``"OK"``, ``"High missing"``,
    ``"Constant"``, ``"Empty"``)."""


@dataclass
class DatasetQualityResult:
    """Complete quality result for an entire dataset."""

    rows: int
    columns: int
    missing_value_summary: MissingValueSummary
    duplicate_rows: DuplicateRowResult
    column_results: dict[str, ColumnQualityResult]
    warnings: list[str]
    """Dataset-level warning messages."""


@dataclass
class MissingValueSummary:
    """Dataset-wide missing-value summary."""

    total_missing: int
    """Total number of missing values across all columns and rows."""

    total_cells: int
    """Total number of cells (``rows * columns``)."""

    missing_percentage: float
    """Overall missing-value percentage, 0.0 - 100.0."""


def _safe_percentage(part: int, whole: int) -> float:
    """Return ``part / whole * 100``, safely handling ``whole == 0``."""
    if whole == 0:
        return 0.0
    return round(100.0 * part / whole, 2)


def _is_numeric(dtype: str | type[pl.BaseType]) -> bool:
    """Check whether a Polars dtype is a numeric type."""
    numeric_types = {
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
    }
    if isinstance(dtype, str):
        return dtype.strip() in {
            "i8", "i16", "i32", "i64",
            "u8", "u16", "u32", "u64",
            "f32", "f64",
        }
    return dtype in numeric_types

def compute_missing_values(df: pl.DataFrame) -> tuple[MissingValueSummary, dict[str, MissingValueResult]]:
    """Compute missing-value analysis for the entire dataset and per column."""
    total_cells = df.height * df.width

    if df.height == 0 or df.width == 0:
        total_missing = 0
        dataset_missing_percentage = 0.0
    else:
        null_counts_df = df.null_count()
        # null_counts_df is a DataFrame with one row, columns are column names, values are counts
        # Sum all values in the single row
        total_missing = int(sum(null_counts_df.row(0)))
        dataset_missing_percentage = round(100.0 * total_missing / total_cells, 2)

    dataset_summary = MissingValueSummary(
        total_missing=total_missing,
        total_cells=total_cells,
        missing_percentage=dataset_missing_percentage,
    )

    column_results: dict[str, MissingValueResult] = {}
    for col_name in df.columns:
        col_null_count = int(df[col_name].null_count())
        col_non_missing = df.height - col_null_count
        col_missing_percentage = _safe_percentage(col_null_count, df.height)
        column_results[col_name] = MissingValueResult(
            total_missing=col_null_count,
            total_non_missing=col_non_missing,
            missing_percentage=col_missing_percentage,
        )

    return dataset_summary, column_results

def compute_duplicate_rows(df: pl.DataFrame) -> DuplicateRowResult:
    """Compute duplicate-row analysis for the entire dataset."""
    total_rows = df.height
    if total_rows <= 1:
        return DuplicateRowResult(
            total_duplicates=0,
            duplicate_percentage=0.0,
            unique_rows=total_rows,
        )

    unique_df = df.unique()
    unique_count = unique_df.height
    duplicate_count = total_rows - unique_count
    duplicate_percentage = _safe_percentage(duplicate_count, total_rows)

    return DuplicateRowResult(
        total_duplicates=duplicate_count,
        duplicate_percentage=duplicate_percentage,
        unique_rows=unique_count,
    )


def compute_unique_values(df: pl.DataFrame) -> dict[str, UniqueValueResult]:
    """Compute unique-value analysis for every column."""
    column_results: dict[str, UniqueValueResult] = {}

    for col_name in df.columns:
        series = df[col_name]
        non_null = series.drop_nulls()
        row_count = df.height
        null_count = series.null_count()
        non_null_count = row_count - null_count

        distinct_count = non_null.n_unique() if not non_null.is_empty() else 0

        repeated_count = non_null_count - distinct_count if non_null_count > 0 else 0

        if non_null_count > 0:
            cardinality_percentage = _safe_percentage(distinct_count, non_null_count)
        else:
            cardinality_percentage = 0.0

        is_constant = distinct_count == 1 if non_null_count > 0 else False

        column_results[col_name] = UniqueValueResult(
            distinct_count=distinct_count,
            repeated_count=repeated_count,
            cardinality_percentage=cardinality_percentage,
            is_constant=is_constant,
        )

    return column_results


def compute_outliers(df: pl.DataFrame) -> dict[str, OutlierResult]:
    """Compute outlier detection for numerical columns using the IQR method."""
    from csv_inspector.core.data_quality import _is_numeric

    column_results: dict[str, OutlierResult] = {}

    for col_name in df.columns:
        dtype = df.schema[col_name]
        if not _is_numeric(dtype):
            continue

        series = df[col_name]
        non_null = series.drop_nulls()
        non_null_count = non_null.shape[0]

        # Constant column: skip outlier detection
        if non_null_count == 0 or non_null.n_unique() <= 1:
            column_results[col_name] = OutlierResult(
                lower_bound=float("nan"),
                upper_bound=float("nan"),
                num_outliers=0,
                outlier_percentage=0.0,
            )
            continue

        # Compute quartiles using Polars describe()
        desc = non_null.describe()
        desc_dict: dict[str, float] = {}
        for i in range(desc.height):
            stat_name = desc[i, 0]
            stat_val = desc[i, 1]
            if stat_name in ("25%", "75%"):
                desc_dict[stat_name] = float(stat_val)

        if "25%" in desc_dict and "75%" in desc_dict:
            q1 = desc_dict["25%"]
            q3 = desc_dict["75%"]
        else:
            # Fallback: manual percentile calculation
            sorted_vals = non_null.sort().to_list()
            n = len(sorted_vals)
            if n == 0:
                column_results[col_name] = OutlierResult(
                    lower_bound=float("nan"),
                    upper_bound=float("nan"),
                    num_outliers=0,
                    outlier_percentage=0.0,
                )
                continue
            q1_idx = int(0.25 * (n - 1))
            q3_idx = int(0.75 * (n - 1))
            q1 = float(sorted_vals[q1_idx])
            q3 = float(sorted_vals[q3_idx])

        iqr = q3 - q1
        lower_bound = q1 - _IQR_MULTIPLIER * iqr
        upper_bound = q3 + _IQR_MULTIPLIER * iqr

        # Count outliers: values < lower_bound or > upper_bound (not equal)
        outlier_mask = (non_null < lower_bound) | (non_null > upper_bound)
        num_outliers = int(outlier_mask.sum())
        # Use non_null.shape[0] for Polars Series length
        outlier_percentage = _safe_percentage(num_outliers, non_null.shape[0])

        column_results[col_name] = OutlierResult(
            lower_bound=lower_bound,
            upper_bound=upper_bound,
            num_outliers=num_outliers,
            outlier_percentage=outlier_percentage,
        )

    return column_results


def compute_warnings(df: pl.DataFrame, column_results: dict) -> dict[str, DataQualityWarnings]:
    """Compute data quality warnings for each column."""
    warnings_dict: dict[str, DataQualityWarnings] = {}

    for col_name in df.columns:
        series = df[col_name]
        null_count = series.null_count()
        non_null_count = df.height - null_count
        dtype = df.schema[col_name]

        # Get missing percentage from column results
        missing_pct = 0.0
        if col_name in column_results and hasattr(column_results[col_name], "missing"):
            missing_pct = column_results[col_name].missing.missing_percentage

        # has_single_distinct_non_null: exactly one unique non-null value
        non_null_series = series.drop_nulls()
        distinct_non_null = non_null_series.n_unique() if not non_null_series.is_empty() else 0
        has_single_distinct = distinct_non_null == 1

        # is_empty: no non-null values
        is_empty = non_null_count == 0

        # missing_percentage_too_high: exceeds threshold
        too_high_missing = missing_pct > _HIGH_MISSING_THRESHOLD

        # potentially_inconsistent: detect inconsistent representations
        potentially_inconsistent = False
        if dtype in (pl.String, pl.Utf8, pl.Categorical, pl.Enum):
            if non_null_count > 0 and non_null_series.n_unique() > 50:
                potentially_inconsistent = True
        elif _is_numeric(dtype):
            if not non_null_series.is_empty() and missing_pct < 0.5:
                col_outliers = column_results.get(col_name, {})
                if isinstance(col_outliers, OutlierResult):
                    if col_outliers.outlier_percentage > 0.5:
                        potentially_inconsistent = True

        warnings_dict[col_name] = DataQualityWarnings(
            has_single_distinct_non_null=has_single_distinct,
            is_empty=is_empty,
            missing_percentage_too_high=too_high_missing,
            potentially_inconsistent=potentially_inconsistent,
        )

    return warnings_dict


def compute_dataset_quality(df: pl.DataFrame) -> DatasetQualityResult:
    """Compute complete data quality analysis for an entire dataset."""
    missing_summary, missing_per_column = compute_missing_values(df)
    duplicate_result = compute_duplicate_rows(df)
    unique_per_column = compute_unique_values(df)
    outlier_per_column = compute_outliers(df)

    column_warnings = compute_warnings(df, {**missing_per_column, **unique_per_column, **outlier_per_column})

    # Build column quality results
    column_results: dict[str, ColumnQualityResult] = {}
    all_cols = set(df.columns)

    for col_name in all_cols:
        mr = missing_per_column.get(col_name)
        ur = unique_per_column.get(col_name)
        oor = outlier_per_column.get(col_name)
        cwr = column_warnings.get(col_name)

        # Determine status label
        if cwr is None:
            cwr = DataQualityWarnings(
                has_single_distinct_non_null=False,
                is_empty=False,
                missing_percentage_too_high=False,
                potentially_inconsistent=False,
            )

        if cwr.is_empty:
            status = "Empty"
        elif cwr.has_single_distinct_non_null:
            status = "Constant"
        elif cwr.missing_percentage_too_high:
            status = "High missing"
        else:
            status = "OK"

        column_results[col_name] = ColumnQualityResult(
            column_name=col_name,
            data_type=str(df.schema[col_name]),
            missing=mr if mr is not None else MissingValueResult(0, 0, 0.0),
            unique=ur if ur is not None else UniqueValueResult(0, 0, 0.0, False),
            outliers=oor if oor is not None else OutlierResult(float("nan"), float("nan"), 0, 0.0),
            warnings=cwr,
            status=status,
        )

    # Dataset-level warnings
    dataset_warnings: list[str] = []
    if missing_summary.missing_percentage > _HIGH_MISSING_THRESHOLD:
        dataset_warnings.append(
            f"Dataset has {missing_summary.missing_percentage:.1f}% missing values (above 50% threshold)"
        )
    if duplicate_result.duplicate_percentage > 0.1:
        dataset_warnings.append(
            f"Dataset has {duplicate_result.duplicate_percentage:.1f}% duplicate rows"
        )

    high_missing_cols = [
        c for c, wr in column_warnings.items() if wr.missing_percentage_too_high
    ]
    if high_missing_cols:
        dataset_warnings.append(
            f"{len(high_missing_cols)} column(s) with unusually high missing values"
        )

    return DatasetQualityResult(
        rows=df.height,
        columns=df.width,
        missing_value_summary=missing_summary,
        duplicate_rows=duplicate_result,
        column_results=column_results,
        warnings=dataset_warnings,
    )

