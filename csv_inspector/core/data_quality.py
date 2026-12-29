"""Data quality analysis for DataWave.

Pure, GUI-free logic for computing data quality metrics from a Polars
DataFrame.  All calculations use Polars expressions/series operations and
the original DataFrame is never modified.

The module also provides :class:`DataQualityAnalyzer`, a small caching
wrapper used by the GUI so that repeated requests for the same dataset do
not recompute metrics and a newly loaded dataset automatically
invalidates stale results.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Any

import polars as pl


# ---------------------------------------------------------------------------
# Status labels and documented thresholds
# ---------------------------------------------------------------------------

STATUS_GOOD = "Good"
STATUS_REVIEW = "Review"
STATUS_POOR = "Poor"

# Column status thresholds (all percentages are 0-100):
#   Poor   : the column is completely empty (all values null while the
#            dataset has rows), or at least 50% of its values are null.
#   Review : any missing value, a constant column (one distinct non-null
#            value), one or more IQR potential outliers, empty/whitespace-
#            only strings, non-finite numeric values (NaN / +/-inf), or a
#            mostly-numeric string column containing non-numeric values.
#   Good   : none of the above detected issues.
HIGH_MISSING_THRESHOLD = 50.0

# Dataset-level duplicate-row threshold: above this percentage the
# dataset status becomes Poor instead of Review.
DUPLICATE_POOR_THRESHOLD = 50.0

# IQR outlier detection constants.
IQR_MULTIPLIER = 1.5

# At least this many finite observations are required before quartiles
# (and therefore IQR outlier detection) are considered meaningful.
MIN_OUTLIER_OBSERVATIONS = 4

# Type-consistency heuristic for string columns: flag a column as
# "mostly numeric strings mixed with non-numeric values" only when at
# least 80% of its non-empty values are numeric-like and some are not.
# This intentionally does not flag ordinary mixed categorical data.
MIXED_NUMERIC_STRING_THRESHOLD = 0.8
MIXED_NUMERIC_STRING_MIN_VALUES = 5

# Maximum number of value/count pairs retained for column inspection.
TOP_VALUES_LIMIT = 10

# Regex matching conventional numeric strings (int, decimal, scientific).
_NUMERIC_STRING_PATTERN = r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$"


# ---------------------------------------------------------------------------
# Result dataclasses
# ---------------------------------------------------------------------------


@dataclass
class MissingValueResult:
    """Missing-value analysis for a single column."""

    total_missing: int
    """Total count of null (and NaN) values reported by Polars."""

    total_non_missing: int
    """Total count of non-null values."""

    missing_percentage: float
    """Percentage of values that are missing, 0.0 - 100.0."""


@dataclass
class MissingValueSummary:
    """Dataset-wide missing-value summary."""

    total_missing: int
    """Total number of missing values across all columns and rows."""

    total_non_missing: int
    """Total number of populated cells (``total_cells - total_missing``)."""

    total_cells: int
    """Total number of cells (``rows * columns``)."""

    missing_percentage: float
    """Overall missing-value percentage, 0.0 - 100.0."""

    completeness_percentage: float
    """Overall non-missing percentage, 0.0 - 100.0.  An empty dataset
    (zero cells) is treated as 100% complete because it has no missing
    cells."""


@dataclass
class DuplicateRowResult:
    """Duplicate-row analysis for the entire dataset."""

    total_duplicates: int
    """Number of duplicate rows (excess copies beyond the first)."""

    duplicate_percentage: float
    """Percentage of rows that are duplicates, 0.0 - 100.0."""

    unique_rows: int
    """Number of distinct rows in the dataset."""


@dataclass
class UniqueValueResult:
    """Unique-value analysis for a single column."""

    distinct_count: int
    """Number of distinct non-null values."""

    repeated_count: int
    """Number of non-null value occurrences beyond the first for each
    distinct value (``non_null_count - distinct_count``).  This is a
    per-value frequency measure, not a duplicate-row count."""

    cardinality_percentage: float
    """Distinct non-null values as a percentage of non-null values."""

    is_constant: bool
    """``True`` when there is exactly one distinct non-null value.  A
    completely null column is *empty*, not constant."""


@dataclass
class WhitespaceDiagnostic:
    """Separate diagnostic for empty and whitespace-only strings.

    This diagnostic never modifies the DataFrame and is not folded into
    the primary null-based missing-value counts.
    """

    empty_string_count: int = 0
    """Number of non-null string values that are exactly ``""``."""

    whitespace_only_count: int = 0
    """Number of non-empty string values containing only whitespace."""

    affected_count: int = 0
    """Total empty + whitespace-only string values."""

    effective_missing_count: int = 0
    """Null count plus ``affected_count`` (diagnostic only)."""

    effective_missing_percentage: float = 0.0
    """``effective_missing_count`` as a percentage of all rows."""


@dataclass
class OutlierResult:
    """IQR outlier detection result for a numerical column."""

    applicable: bool
    """``False`` when the column has fewer than
    :data:`MIN_OUTLIER_OBSERVATIONS` finite observations."""

    observations: int
    """Number of finite, non-null values considered."""

    q1: float | None
    """First quartile (25th percentile) of finite values."""

    q3: float | None
    """Third quartile (75th percentile) of finite values."""

    lower_bound: float | None
    """Lower outlier bound: ``Q1 - 1.5 * IQR``."""

    upper_bound: float | None
    """Upper outlier bound: ``Q3 + 1.5 * IQR``."""

    num_outliers: int
    """Count of finite values strictly below ``lower_bound`` or strictly
    above ``upper_bound``.  Values equal to a bound are not outliers."""

    outlier_percentage: float
    """``num_outliers`` as a percentage of finite observations."""


@dataclass
class DataQualityWarnings:
    """Transparent heuristic flags raised for a column."""

    is_empty: bool
    """``True`` when the dataset has rows but the column has no non-null
    values (a completely null column)."""

    is_constant: bool
    """``True`` when the column has exactly one distinct non-null value."""

    has_missing_values: bool
    """``True`` when at least one null value is present."""

    high_missing: bool
    """``True`` when ``missing_percentage >= HIGH_MISSING_THRESHOLD``."""

    has_outliers: bool
    """``True`` when IQR outlier detection flagged at least one value."""

    has_whitespace_only: bool
    """``True`` when empty or whitespace-only strings are present."""

    has_non_finite: bool
    """``True`` when non-finite numeric values (NaN / +/-inf) exist."""

    potential_mixed_types: bool
    """``True`` when a string column is predominantly numeric-like but
    contains non-numeric values, or when an unsupported Object dtype is
    present.  Valid mixed categorical data is not flagged."""


@dataclass
class ColumnQualityResult:
    """Complete quality result for a single column (and inspection data)."""

    column_name: str
    column_index: int
    data_type: str
    kind: str
    """One of ``"numeric"``, ``"string"``, ``"boolean"``,
    ``"temporal"``, ``"null"`` or ``"other"``."""

    missing: MissingValueResult
    unique: UniqueValueResult
    outliers: OutlierResult | None
    """Populated for numerical columns only; ``None`` otherwise."""

    whitespace: WhitespaceDiagnostic
    non_finite_count: int
    min_value: Any
    max_value: Any
    mean_value: Any
    median_value: Any
    most_frequent_value: Any
    most_frequent_count: int
    top_values: list[tuple[Any, int]] = field(default_factory=list)
    warnings: DataQualityWarnings = field(
        default_factory=lambda: DataQualityWarnings(
            is_empty=False,
            is_constant=False,
            has_missing_values=False,
            high_missing=False,
            has_outliers=False,
            has_whitespace_only=False,
            has_non_finite=False,
            potential_mixed_types=False,
        )
    )
    issues: list[str] = field(default_factory=list)
    status: str = STATUS_GOOD


@dataclass
class DatasetQualityResult:
    """Complete quality result for an entire dataset."""

    rows: int
    columns: int
    missing_value_summary: MissingValueSummary
    completeness_percentage: float
    duplicate_rows: DuplicateRowResult
    columns_with_missing: int
    """Number of columns with at least one null value."""

    outlier_column_count: int
    """Number of numerical columns with at least one potential outlier."""

    whitespace_only_total: int
    """Total empty/whitespace-only string cells across string columns."""

    column_results: dict[str, ColumnQualityResult]
    """Per-column results in the original DataFrame column order."""

    warnings: list[str]
    """Dataset-level warning messages."""

    status: str = STATUS_GOOD
    """Overall heuristic status: Good, Review or Poor."""


# ---------------------------------------------------------------------------
# Type helpers
# ---------------------------------------------------------------------------

_NUMERIC_DTYPE_FALLBACK = (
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

_STRING_DTYPE_FALLBACK = (
    pl.String,
    pl.Utf8,
    pl.Categorical,
    pl.Enum,
)


def _is_numeric(dtype: Any) -> bool:
    """Return ``True`` for Polars numeric dtypes (excluding Boolean)."""
    if isinstance(dtype, str):
        return dtype.strip() in {
            "i8", "i16", "i32", "i64",
            "u8", "u16", "u32", "u64",
            "f32", "f64",
        }
    if dtype == pl.Boolean:
        return False
    checker = getattr(dtype, "is_numeric", None)
    if callable(checker):
        try:
            return bool(checker())
        except Exception:  # pragma: no cover - defensive
            pass
    return dtype in _NUMERIC_DTYPE_FALLBACK


def _is_float(dtype: Any) -> bool:
    """Return ``True`` for floating-point dtypes."""
    checker = getattr(dtype, "is_float", None)
    if callable(checker):
        try:
            return bool(checker())
        except Exception:  # pragma: no cover - defensive
            pass
    return dtype in (pl.Float32, pl.Float64, "f32", "f64")


def _is_string_like(dtype: Any) -> bool:
    """Return ``True`` for string, categorical and enum dtypes."""
    if isinstance(dtype, str):
        return dtype.strip() in {"str", "String", "Categorical", "Enum"}
    return dtype in _STRING_DTYPE_FALLBACK


def _is_temporal(dtype: Any) -> bool:
    """Return ``True`` for date/time/duration dtypes."""
    checker = getattr(dtype, "is_temporal", None)
    if callable(checker):
        try:
            return bool(checker())
        except Exception:  # pragma: no cover - defensive
            pass
    return dtype in (
        pl.Date,
        pl.Datetime,
        pl.Time,
        pl.Duration,
    )


def _is_object(dtype: Any) -> bool:
    """Return ``True`` for generic Object dtypes."""
    object_cls = getattr(pl, "Object", None)
    return object_cls is not None and dtype == object_cls


def _dtype_kind(dtype: Any) -> str:
    """Classify a Polars dtype into a coarse kind used by the UI."""
    if _is_numeric(dtype):
        return "numeric"
    if _is_string_like(dtype):
        return "string"
    if dtype == pl.Boolean or dtype == "Boolean":
        return "boolean"
    if _is_temporal(dtype):
        return "temporal"
    if dtype == pl.Null or dtype == "Null":
        return "null"
    return "other"


def _safe_percentage(part: int, whole: int) -> float:
    """Return ``part / whole * 100``, safely handling ``whole == 0``."""
    if whole == 0:
        return 0.0
    return round(100.0 * part / whole, 2)


def _finite_values(series: pl.Series) -> pl.Series:
    """Return non-null finite values, preserving the numeric dtype.

    For integer columns every non-null value is finite.  For floating
    columns, null, NaN and +/-infinity values are excluded.
    """
    non_null = series.drop_nulls()
    if non_null.is_empty():
        return non_null
    if _is_float(non_null.dtype):
        return non_null.filter(non_null.is_finite())
    return non_null


# ---------------------------------------------------------------------------
# Public calculation functions
# ---------------------------------------------------------------------------


def compute_missing_values(
    df: pl.DataFrame,
) -> tuple[MissingValueSummary, dict[str, MissingValueResult]]:
    """Compute null-based missing-value analysis for the dataset and columns.

    Only null counts are included here.  Empty and whitespace-only strings
    are reported separately by :func:`compute_string_missing_diagnostics`.
    """
    total_cells = df.height * df.width
    column_results: dict[str, MissingValueResult] = {}

    if df.width > 0 and df.height > 0:
        null_counts = df.null_count().row(0)
    else:
        null_counts = ()

    total_missing = 0
    for index, col_name in enumerate(df.columns):
        col_null_count = int(null_counts[index]) if index < len(null_counts) else 0
        total_missing += col_null_count
        col_non_missing = df.height - col_null_count
        column_results[col_name] = MissingValueResult(
            total_missing=col_null_count,
            total_non_missing=col_non_missing,
            missing_percentage=_safe_percentage(col_null_count, df.height),
        )

    total_non_missing = total_cells - total_missing
    missing_percentage = _safe_percentage(total_missing, total_cells)
    completeness_percentage = round(100.0 - missing_percentage, 2)

    summary = MissingValueSummary(
        total_missing=total_missing,
        total_non_missing=total_non_missing,
        total_cells=total_cells,
        missing_percentage=missing_percentage,
        completeness_percentage=completeness_percentage,
    )
    return summary, column_results


def compute_duplicate_rows(df: pl.DataFrame) -> DuplicateRowResult:
    """Detect completely duplicated rows across all columns.

    A row is counted as a duplicate when every column matches an earlier
    row.  Null values compare equal for this purpose, as in Polars'
    ``unique()``.  This is distinct from repeated individual values in a
    column (see :func:`compute_unique_values`).
    """
    total_rows = df.height
    if total_rows <= 1:
        return DuplicateRowResult(
            total_duplicates=0,
            duplicate_percentage=0.0,
            unique_rows=total_rows,
        )

    unique_count = df.unique().height
    duplicate_count = total_rows - unique_count
    return DuplicateRowResult(
        total_duplicates=duplicate_count,
        duplicate_percentage=_safe_percentage(duplicate_count, total_rows),
        unique_rows=unique_count,
    )


def compute_unique_values(df: pl.DataFrame) -> dict[str, UniqueValueResult]:
    """Compute distinct non-null value counts for every column."""
    column_results: dict[str, UniqueValueResult] = {}

    for col_name in df.columns:
        series = df[col_name]
        non_null = series.drop_nulls()
        non_null_count = non_null.len()
        distinct_count = non_null.n_unique() if non_null_count > 0 else 0
        repeated_count = non_null_count - distinct_count if non_null_count > 0 else 0
        is_constant = distinct_count == 1

        column_results[col_name] = UniqueValueResult(
            distinct_count=distinct_count,
            repeated_count=repeated_count,
            cardinality_percentage=(
                _safe_percentage(distinct_count, non_null_count)
                if non_null_count > 0
                else 0.0
            ),
            is_constant=is_constant,
        )

    return column_results


def compute_string_missing_diagnostics(
    df: pl.DataFrame,
) -> dict[str, WhitespaceDiagnostic]:
    """Count empty and whitespace-only strings for string-like columns.

    This is a separate diagnostic: the original values are not modified
    and the primary missing-value metrics still count only nulls.
    """
    results: dict[str, WhitespaceDiagnostic] = {}

    for col_name in df.columns:
        dtype = df.schema[col_name]
        if not _is_string_like(dtype):
            continue

        series = df[col_name]
        null_count = int(series.null_count())
        non_null = series.drop_nulls()

        if non_null.is_empty():
            results[col_name] = WhitespaceDiagnostic(
                effective_missing_count=null_count,
                effective_missing_percentage=_safe_percentage(null_count, df.height),
            )
            continue

        strings = non_null.cast(pl.String)
        empty_count = int(strings.eq("").sum())
        non_empty = strings.filter(strings.ne(""))
        whitespace_only_count = (
            int(non_empty.str.strip_chars().eq("").sum())
            if not non_empty.is_empty()
            else 0
        )
        affected = empty_count + whitespace_only_count
        effective_missing = null_count + affected

        results[col_name] = WhitespaceDiagnostic(
            empty_string_count=empty_count,
            whitespace_only_count=whitespace_only_count,
            affected_count=affected,
            effective_missing_count=effective_missing,
            effective_missing_percentage=_safe_percentage(
                effective_missing, df.height
            ),
        )

    return results


def compute_outliers(df: pl.DataFrame) -> dict[str, OutlierResult]:
    """Compute IQR potential outliers for every numerical column.

    Uses the standard Tukey rule::

        IQR = Q3 - Q1
        lower = Q1 - 1.5 * IQR
        upper = Q3 + 1.5 * IQR

    Only finite, non-null values are considered.  Quartiles use linear
    interpolation.  At least :data:`MIN_OUTLIER_OBSERVATIONS` finite
    observations are required; otherwise the result is marked
    ``applicable=False``.  When IQR is zero the bounds collapse to the
    common quartile value and any value differing from it is outside the
    bounds, which is the direct result of the formula.
    """
    column_results: dict[str, OutlierResult] = {}

    for col_name in df.columns:
        dtype = df.schema[col_name]
        if not _is_numeric(dtype):
            continue

        finite = _finite_values(df[col_name])
        observations = finite.len()

        if observations < MIN_OUTLIER_OBSERVATIONS:
            column_results[col_name] = OutlierResult(
                applicable=False,
                observations=observations,
                q1=None,
                q3=None,
                lower_bound=None,
                upper_bound=None,
                num_outliers=0,
                outlier_percentage=0.0,
            )
            continue

        q1 = float(finite.quantile(0.25, interpolation="linear"))
        q3 = float(finite.quantile(0.75, interpolation="linear"))
        iqr = q3 - q1
        lower_bound = q1 - IQR_MULTIPLIER * iqr
        upper_bound = q3 + IQR_MULTIPLIER * iqr

        # Strict inequalities: values exactly on a bound are not outliers.
        mask = finite.lt(lower_bound) | finite.gt(upper_bound)
        num_outliers = int(mask.sum())
        column_results[col_name] = OutlierResult(
            applicable=True,
            observations=observations,
            q1=q1,
            q3=q3,
            lower_bound=lower_bound,
            upper_bound=upper_bound,
            num_outliers=num_outliers,
            outlier_percentage=_safe_percentage(num_outliers, observations),
        )

    return column_results


def _compute_frequencies(
    series: pl.Series,
) -> tuple[list[tuple[Any, int]], Any, int]:
    """Return top (value, count) pairs, most frequent value and its count."""
    non_null = series.drop_nulls()
    if non_null.is_empty():
        return [], None, 0

    value_counts = non_null.value_counts().sort("count", descending=True)
    value_col = value_counts.columns[0]
    count_col = value_counts.columns[1]
    values = value_counts[value_col].to_list()
    counts = [int(c) for c in value_counts[count_col].to_list()]
    limit = min(TOP_VALUES_LIMIT, len(values))
    top_values = list(zip(values[:limit], counts[:limit]))
    return top_values, values[0], counts[0]


def _detect_mixed_numeric_strings(series: pl.Series) -> bool:
    """Heuristically detect mostly-numeric strings mixed with other text.

    Ordinary mixed categorical data (e.g. city names) contains few
    numeric-like values and is never flagged.  Only columns where at least
    :data:`MIXED_NUMERIC_STRING_MIN_VALUES` non-empty values exist and at
    least :data:`MIXED_NUMERIC_STRING_THRESHOLD` of them are numeric-like
    while some are not are flagged.
    """
    non_null = series.drop_nulls()
    if non_null.is_empty():
        return False
    strings = non_null.cast(pl.String).str.strip_chars()
    non_empty = strings.filter(strings.ne(""))
    total = non_empty.len()
    if total < MIXED_NUMERIC_STRING_MIN_VALUES:
        return False
    numeric_like = int(
        non_empty.str.contains(_NUMERIC_STRING_PATTERN).sum()
    )
    ratio = numeric_like / total
    return (
        MIXED_NUMERIC_STRING_THRESHOLD <= ratio < 1.0
        and numeric_like < total
    )


def compute_dataset_quality(df: pl.DataFrame) -> DatasetQualityResult:
    """Compute the complete data quality analysis for a dataset.

    Column results are stored in the original DataFrame column order.
    The function is pure: it never mutates ``df``.
    """
    missing_summary, missing_per_column = compute_missing_values(df)
    duplicate_result = compute_duplicate_rows(df)
    unique_per_column = compute_unique_values(df)
    outlier_per_column = compute_outliers(df)
    whitespace_per_column = compute_string_missing_diagnostics(df)

    column_results: dict[str, ColumnQualityResult] = {}
    columns_with_missing = 0
    outlier_column_count = 0
    whitespace_only_total = 0

    for index, col_name in enumerate(df.columns):
        series = df[col_name]
        dtype = df.schema[col_name]
        dtype_kind = _dtype_kind(dtype)
        missing = missing_per_column[col_name]
        unique = unique_per_column[col_name]
        outliers = outlier_per_column.get(col_name)
        whitespace = whitespace_per_column.get(col_name, WhitespaceDiagnostic())

        # Non-null count is needed to distinguish an empty column from a
        # constant column and to judge non-finite / whitespace diagnostics.
        non_null_count = missing.total_non_missing
        is_empty = missing.total_missing > 0 and non_null_count == 0 and df.height > 0
        # A column of all nulls is empty even when df.height == 0 is not
        # possible for null_count > 0, so the check above is sufficient.
        high_missing = missing.missing_percentage >= HIGH_MISSING_THRESHOLD
        has_missing = missing.total_missing > 0

        # Numeric inspection values (finite values only).
        min_value = max_value = mean_value = median_value = None
        non_finite_count = 0
        if dtype_kind == "numeric":
            non_null = series.drop_nulls()
            finite = _finite_values(series)
            non_finite_count = non_null.len() - finite.len()
            if not finite.is_empty():
                min_value = finite.min()
                max_value = finite.max()
                mean_value = finite.mean()
                median_value = finite.median()

        top_values, most_frequent_value, most_frequent_count = (
            _compute_frequencies(series)
        )

        has_outliers = bool(
            outliers is not None and outliers.applicable and outliers.num_outliers > 0
        )
        if has_outliers:
            outlier_column_count += 1

        has_whitespace = whitespace.affected_count > 0
        if has_whitespace:
            whitespace_only_total += whitespace.affected_count

        potential_mixed_types = False
        if dtype_kind == "string":
            potential_mixed_types = _detect_mixed_numeric_strings(series)
        elif _is_object(dtype):
            potential_mixed_types = True

        if has_missing:
            columns_with_missing += 1

        warnings = DataQualityWarnings(
            is_empty=is_empty,
            is_constant=unique.is_constant,
            has_missing_values=has_missing,
            high_missing=high_missing,
            has_outliers=has_outliers,
            has_whitespace_only=has_whitespace,
            has_non_finite=non_finite_count > 0,
            potential_mixed_types=potential_mixed_types,
        )

        issues: list[str] = []
        if is_empty:
            issues.append("Column is empty (all values are missing).")
        else:
            if high_missing:
                issues.append(
                    f"{missing.missing_percentage:.1f}% of values are missing "
                    f"({missing.total_missing:,} of {df.height:,})."
                )
            elif has_missing:
                issues.append(
                    f"{missing.total_missing:,} missing value(s) "
                    f"({missing.missing_percentage:.1f}%)."
                )
            if unique.is_constant:
                issues.append(
                    "Column is constant (only one distinct non-null value)."
                )
        if has_whitespace:
            issues.append(
                f"{whitespace.affected_count:,} empty or whitespace-only "
                "string value(s) found."
            )
        if non_finite_count > 0:
            issues.append(
                f"{non_finite_count:,} non-finite numeric value(s) "
                "(NaN or infinite) excluded from statistics and outliers."
            )
        if has_outliers and outliers is not None:
            issues.append(
                f"{outliers.num_outliers:,} potential outlier(s) "
                f"({outliers.outlier_percentage:.1f}% of finite values) "
                "using the IQR method."
            )
        if potential_mixed_types:
            if dtype_kind == "string":
                issues.append(
                    "Mostly numeric strings mixed with non-numeric values "
                    "(possible type inconsistency)."
                )
            else:
                issues.append(
                    "Column has a generic Object dtype; values may be mixed types."
                )

        if is_empty or high_missing:
            status = STATUS_POOR
        elif issues:
            status = STATUS_REVIEW
        else:
            status = STATUS_GOOD

        column_results[col_name] = ColumnQualityResult(
            column_name=col_name,
            column_index=index,
            data_type=str(dtype),
            kind=dtype_kind,
            missing=missing,
            unique=unique,
            outliers=outliers,
            whitespace=whitespace,
            non_finite_count=non_finite_count,
            min_value=min_value,
            max_value=max_value,
            mean_value=mean_value,
            median_value=median_value,
            most_frequent_value=most_frequent_value,
            most_frequent_count=most_frequent_count,
            top_values=top_values,
            warnings=warnings,
            issues=issues,
            status=status,
        )

    # Dataset-level warnings and overall status.
    dataset_warnings: list[str] = []
    statuses = [r.status for r in column_results.values()]
    if missing_summary.missing_percentage >= HIGH_MISSING_THRESHOLD:
        dataset_warnings.append(
            f"Dataset has {missing_summary.missing_percentage:.1f}% missing "
            f"values (threshold: {HIGH_MISSING_THRESHOLD:.0f}%)."
        )
    if duplicate_result.total_duplicates > 0:
        dataset_warnings.append(
            f"{duplicate_result.total_duplicates:,} duplicate row(s) "
            f"({duplicate_result.duplicate_percentage:.1f}% of rows)."
        )
    if outlier_column_count > 0:
        dataset_warnings.append(
            f"{outlier_column_count:,} numerical column(s) contain potential "
            "IQR outliers."
        )
    if whitespace_only_total > 0:
        dataset_warnings.append(
            f"{whitespace_only_total:,} empty or whitespace-only string "
            "value(s) found in string columns."
        )

    if (
        STATUS_POOR in statuses
        or duplicate_result.duplicate_percentage > DUPLICATE_POOR_THRESHOLD
    ):
        overall_status = STATUS_POOR
    elif STATUS_REVIEW in statuses or duplicate_result.total_duplicates > 0:
        overall_status = STATUS_REVIEW
    else:
        overall_status = STATUS_GOOD

    return DatasetQualityResult(
        rows=df.height,
        columns=df.width,
        missing_value_summary=missing_summary,
        completeness_percentage=missing_summary.completeness_percentage,
        duplicate_rows=duplicate_result,
        columns_with_missing=columns_with_missing,
        outlier_column_count=outlier_column_count,
        whitespace_only_total=whitespace_only_total,
        column_results=column_results,
        warnings=dataset_warnings,
        status=overall_status,
    )


# ---------------------------------------------------------------------------
# Cached analyzer
# ---------------------------------------------------------------------------


class DataQualityAnalyzer:
    """Computes and caches a :class:`DatasetQualityResult` for one dataset.

    The cache is invalidated whenever a new DataFrame is assigned.  A
    result is only cached if the backing DataFrame is still the same
    object when computation finishes, preventing a slow background worker
    from storing stale results for a newly loaded dataset.
    """

    def __init__(self) -> None:
        self._dataframe: pl.DataFrame | None = None
        self._cache: DatasetQualityResult | None = None
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # Dataset management
    # ------------------------------------------------------------------

    @property
    def dataframe(self) -> pl.DataFrame | None:
        """The currently assigned DataFrame, or ``None``."""
        with self._lock:
            return self._dataframe

    def set_dataframe(self, dataframe: pl.DataFrame | None) -> None:
        """Set the backing DataFrame and invalidate any cached result."""
        with self._lock:
            self._dataframe = dataframe
            self._cache = None

    def invalidate(self) -> None:
        """Discard the cached result without changing the DataFrame."""
        with self._lock:
            self._cache = None

    def cached_result(self) -> DatasetQualityResult | None:
        """Return the cached result for the current dataset, if any."""
        with self._lock:
            return self._cache

    # ------------------------------------------------------------------
    # Analysis
    # ------------------------------------------------------------------

    def analyze(self, force: bool = False) -> DatasetQualityResult:
        """Return quality metrics for the current DataFrame.

        Args:
            force: When ``True``, recompute even if a cached result exists.

        Raises:
            ValueError: If no DataFrame has been assigned.
        """
        with self._lock:
            df = self._dataframe
            if df is None:
                raise ValueError("No dataset has been loaded.")
            if not force and self._cache is not None:
                return self._cache

        result = compute_dataset_quality(df)

        with self._lock:
            # Only cache if the dataset has not been replaced meanwhile.
            if self._dataframe is df:
                self._cache = result
        return result
