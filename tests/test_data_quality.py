"""Tests for the DataWave data quality analysis layer.

These tests exercise the pure Polars calculations in
``csv_inspector.core.data_quality`` independently of the GUI.
"""

from __future__ import annotations

from datetime import date

import polars as pl
import pytest

from csv_inspector.core.data_quality import (
    HIGH_MISSING_THRESHOLD,
    MIN_OUTLIER_OBSERVATIONS,
    STATUS_GOOD,
    STATUS_POOR,
    STATUS_REVIEW,
    DataQualityAnalyzer,
    compute_dataset_quality,
    compute_duplicate_rows,
    compute_missing_values,
    compute_outliers,
    compute_string_missing_diagnostics,
    compute_unique_values,
)


# ---------------------------------------------------------------------------
# Missing values and whitespace diagnostics
# ---------------------------------------------------------------------------


def test_missing_value_calculations() -> None:
    df = pl.DataFrame(
        {
            "a": [1, None, 3, None],
            "b": ["x", "y", "z", "w"],
            "c": [None, None, None, None],
        }
    )

    summary, per_column = compute_missing_values(df)

    assert summary.total_cells == 12
    assert summary.total_missing == 6
    assert summary.total_non_missing == 6
    assert summary.missing_percentage == 50.0
    assert summary.completeness_percentage == 50.0

    assert per_column["a"].total_missing == 2
    assert per_column["a"].total_non_missing == 2
    assert per_column["a"].missing_percentage == 50.0
    assert per_column["b"].total_missing == 0
    assert per_column["b"].missing_percentage == 0.0
    assert per_column["c"].total_missing == 4
    assert per_column["c"].missing_percentage == 100.0

    result = compute_dataset_quality(df)
    assert result.completeness_percentage == 50.0
    assert result.columns_with_missing == 2


def test_empty_and_whitespace_strings_are_separate_diagnostic() -> None:
    df = pl.DataFrame(
        {
            "text": ["", "   ", "\t\n", "Alice", None, " Bob "],
            "num": [1, 2, 3, 4, 5, 6],
        }
    )
    original = df.clone()

    summary, missing = compute_missing_values(df)
    # Primary missing metrics count only nulls.
    assert summary.total_missing == 1
    assert missing["text"].total_missing == 1
    assert missing["text"].missing_percentage == round(1 / 6 * 100, 2)

    diagnostics = compute_string_missing_diagnostics(df)
    assert "text" in diagnostics
    assert "num" not in diagnostics

    text_diag = diagnostics["text"]
    assert text_diag.empty_string_count == 1
    assert text_diag.whitespace_only_count == 2
    assert text_diag.affected_count == 3
    assert text_diag.effective_missing_count == 4
    assert text_diag.effective_missing_percentage == round(4 / 6 * 100, 2)

    result = compute_dataset_quality(df)
    text_result = result.column_results["text"]
    assert text_result.whitespace.empty_string_count == 1
    assert text_result.whitespace.whitespace_only_count == 2
    assert text_result.whitespace.affected_count == 3
    assert text_result.warnings.has_whitespace_only is True
    assert text_result.status == STATUS_REVIEW
    assert result.whitespace_only_total == 3

    # The source DataFrame is never modified by the diagnostic.
    assert df.equals(original)
    assert df["text"].to_list() == ["", "   ", "\t\n", "Alice", None, " Bob "]


# ---------------------------------------------------------------------------
# Duplicate rows
# ---------------------------------------------------------------------------


def test_duplicate_rows_detection() -> None:
    df = pl.DataFrame(
        {
            "a": [1, 1, 1, None, None],
            "b": ["x", "x", "y", None, None],
        }
    )

    duplicates = compute_duplicate_rows(df)

    # Unique rows: (1, x), (1, y), (None, None) => 3 distinct, 2 excess.
    assert duplicates.unique_rows == 3
    assert duplicates.total_duplicates == 2
    assert duplicates.duplicate_percentage == 40.0

    result = compute_dataset_quality(df)
    assert result.duplicate_rows.total_duplicates == 2

    # Repeated values in a column are distinct from duplicate rows.
    # Column "a" has 3 non-null values with 1 distinct value (2 repeats);
    # column "b" has 3 non-null values with 2 distinct values (1 repeat).
    assert result.column_results["a"].unique.repeated_count == 2
    assert result.column_results["b"].unique.repeated_count == 1


def test_single_row_has_no_duplicates() -> None:
    df = pl.DataFrame({"a": [1], "b": ["x"]})
    duplicates = compute_duplicate_rows(df)
    assert duplicates.total_duplicates == 0
    assert duplicates.duplicate_percentage == 0.0
    assert duplicates.unique_rows == 1


# ---------------------------------------------------------------------------
# Unique and constant values
# ---------------------------------------------------------------------------


def test_unique_value_calculations() -> None:
    df = pl.DataFrame(
        {
            "a": [1, 2, 2, None, 3],
            "const": [5, 5, None, 5, 5],
            "empty": [None, None, None, None, None],
        }
    )

    unique = compute_unique_values(df)

    assert unique["a"].distinct_count == 3
    assert unique["a"].repeated_count == 1
    assert unique["a"].cardinality_percentage == 75.0
    assert unique["a"].is_constant is False

    assert unique["const"].distinct_count == 1
    assert unique["const"].repeated_count == 3
    assert unique["const"].cardinality_percentage == 25.0
    assert unique["const"].is_constant is True

    assert unique["empty"].distinct_count == 0
    assert unique["empty"].repeated_count == 0
    assert unique["empty"].cardinality_percentage == 0.0
    assert unique["empty"].is_constant is False


def test_constant_columns_distinguished_from_empty_columns() -> None:
    df = pl.DataFrame(
        {
            "const": [7, 7, 7, None],
            "empty": pl.Series([None, None, None, None], dtype=pl.Int64),
        }
    )

    result = compute_dataset_quality(df)
    const = result.column_results["const"]
    empty = result.column_results["empty"]

    assert const.unique.is_constant is True
    assert const.warnings.is_constant is True
    assert const.warnings.is_empty is False
    assert const.status == STATUS_REVIEW

    assert empty.unique.is_constant is False
    assert empty.unique.distinct_count == 0
    assert empty.warnings.is_constant is False
    assert empty.warnings.is_empty is True
    assert empty.missing.missing_percentage == 100.0
    assert empty.status == STATUS_POOR
    assert empty.outliers is not None
    assert empty.outliers.applicable is False


# ---------------------------------------------------------------------------
# IQR outliers
# ---------------------------------------------------------------------------


def test_iqr_outlier_detection() -> None:
    df = pl.DataFrame({"values": [1.0, 2.0, 3.0, 4.0, 5.0, 100.0]})
    original = df["values"].to_list()

    outliers = compute_outliers(df)["values"]

    assert outliers.applicable is True
    assert outliers.observations == 6
    assert outliers.q1 == pytest.approx(2.25)
    assert outliers.q3 == pytest.approx(4.75)
    assert outliers.lower_bound == pytest.approx(-1.5)
    assert outliers.upper_bound == pytest.approx(8.5)
    assert outliers.num_outliers == 1
    assert outliers.outlier_percentage == pytest.approx(round(1 / 6 * 100, 2))

    result = compute_dataset_quality(df)
    assert result.outlier_column_count == 1
    assert result.column_results["values"].status == STATUS_REVIEW
    assert result.column_results["values"].outliers.num_outliers == 1
    # Outliers are reported only; the source data is untouched.
    assert df["values"].to_list() == original


def test_zero_iqr_and_constant_column() -> None:
    df = pl.DataFrame(
        {
            "mostly_zero": [0.0, 0.0, 0.0, 0.0, 0.0, 10.0],
            "constant": [5.0, 5.0, 5.0, 5.0, 5.0, 5.0],
        }
    )

    outliers = compute_outliers(df)

    zero = outliers["mostly_zero"]
    assert zero.q1 == pytest.approx(0.0)
    assert zero.q3 == pytest.approx(0.0)
    assert zero.lower_bound == pytest.approx(0.0)
    assert zero.upper_bound == pytest.approx(0.0)
    # Values equal to the bounds are not counted; 10 is outside [0, 0].
    assert zero.num_outliers == 1

    constant = outliers["constant"]
    assert constant.lower_bound == pytest.approx(5.0)
    assert constant.upper_bound == pytest.approx(5.0)
    assert constant.num_outliers == 0


def test_insufficient_observations_for_outliers() -> None:
    df = pl.DataFrame({"few": [1.0, 2.0, 3.0]})
    outliers = compute_outliers(df)["few"]

    assert len(df) < MIN_OUTLIER_OBSERVATIONS
    assert outliers.applicable is False
    assert outliers.observations == 3
    assert outliers.q1 is None
    assert outliers.q3 is None
    assert outliers.lower_bound is None
    assert outliers.upper_bound is None
    assert outliers.num_outliers == 0
    assert outliers.outlier_percentage == 0.0


def test_non_finite_values_excluded_from_stats_and_outliers() -> None:
    df = pl.DataFrame(
        {
            "clean": [
                1.0,
                2.0,
                3.0,
                4.0,
                None,
                float("nan"),
                float("inf"),
                float("-inf"),
            ]
        }
    )

    outlier = compute_outliers(df)["clean"]
    assert outlier.applicable is True
    assert outlier.observations == 4
    assert outlier.q1 == pytest.approx(1.75)
    assert outlier.q3 == pytest.approx(3.25)
    assert outlier.num_outliers == 0

    result = compute_dataset_quality(df)
    column = result.column_results["clean"]

    # Only the explicit None is a null; NaN / infinities are non-finite.
    assert column.missing.total_missing == 1
    assert column.non_finite_count == 3
    assert column.min_value == 1.0
    assert column.max_value == 4.0
    assert column.mean_value == pytest.approx(2.5)
    assert column.median_value == pytest.approx(2.5)
    assert column.warnings.has_non_finite is True
    assert column.status == STATUS_REVIEW


# ---------------------------------------------------------------------------
# Null-only columns, edge-case datasets, mixed types
# ---------------------------------------------------------------------------


def test_null_only_columns() -> None:
    df = pl.DataFrame(
        {
            "all_null": [None, None, None],
            "null_float": pl.Series([None, None, None], dtype=pl.Float64),
        }
    )

    result = compute_dataset_quality(df)

    for name in ("all_null", "null_float"):
        column = result.column_results[name]
        assert column.missing.total_missing == 3
        assert column.missing.missing_percentage == 100.0
        assert column.unique.distinct_count == 0
        assert column.unique.is_constant is False
        assert column.warnings.is_empty is True
        assert column.status == STATUS_POOR

    assert result.column_results["null_float"].outliers is not None
    assert result.column_results["null_float"].outliers.applicable is False
    assert result.column_results["all_null"].outliers is None
    assert result.columns_with_missing == 2
    assert result.status == STATUS_POOR


def test_empty_dataset_with_columns() -> None:
    df = pl.DataFrame(
        {
            "num": pl.Series([], dtype=pl.Int64),
            "text": pl.Series([], dtype=pl.String),
        }
    )

    result = compute_dataset_quality(df)

    assert result.rows == 0
    assert result.columns == 2
    assert result.missing_value_summary.total_cells == 0
    assert result.missing_value_summary.total_missing == 0
    assert result.missing_value_summary.missing_percentage == 0.0
    assert result.completeness_percentage == 100.0
    assert result.duplicate_rows.total_duplicates == 0
    assert result.columns_with_missing == 0
    assert result.outlier_column_count == 0
    assert result.status == STATUS_GOOD
    for column in result.column_results.values():
        assert column.missing.total_missing == 0
        assert column.unique.distinct_count == 0
        assert column.status == STATUS_GOOD
    assert result.column_results["num"].outliers is not None
    assert result.column_results["num"].outliers.applicable is False
    assert result.column_results["text"].outliers is None


def test_empty_dataframe_with_no_columns() -> None:
    df = pl.DataFrame()
    result = compute_dataset_quality(df)

    assert result.rows == 0
    assert result.columns == 0
    assert result.completeness_percentage == 100.0
    assert result.column_results == {}
    assert result.status == STATUS_GOOD


def test_single_row_dataset() -> None:
    df = pl.DataFrame({"name": ["Alice"], "age": [30], "score": [1.5]})
    result = compute_dataset_quality(df)

    assert result.rows == 1
    assert result.columns == 3
    assert result.completeness_percentage == 100.0
    assert result.duplicate_rows.total_duplicates == 0
    assert result.columns_with_missing == 0
    assert result.outlier_column_count == 0
    for column in result.column_results.values():
        assert column.missing.total_missing == 0
        assert column.outliers is None or column.outliers.applicable is False


def test_mixed_data_types() -> None:
    df = pl.DataFrame(
        {
            "id": [1, 2, 3, 4, 5],
            "score": [1.0, 2.0, 3.0, 4.0, 5.0],
            "city": ["A", "B", "C", "D", "E"],
            "active": [True, False, True, False, True],
            "when": [
                date(2024, 1, 1),
                date(2024, 1, 2),
                date(2024, 1, 3),
                date(2024, 1, 4),
                date(2024, 1, 5),
            ],
        }
    )

    result = compute_dataset_quality(df)

    assert result.column_results["id"].kind == "numeric"
    assert result.column_results["score"].kind == "numeric"
    assert result.column_results["city"].kind == "string"
    assert result.column_results["active"].kind == "boolean"
    assert result.column_results["when"].kind == "temporal"

    # Outlier analysis applies only to numerical columns.
    assert result.column_results["city"].outliers is None
    assert result.column_results["active"].outliers is None
    assert result.column_results["when"].outliers is None
    assert result.column_results["id"].outliers is not None
    assert result.column_results["score"].outliers is not None

    # Valid mixed categorical data is not flagged as an error.
    assert result.column_results["city"].warnings.potential_mixed_types is False
    assert result.column_results["city"].status == STATUS_GOOD
    assert result.column_results["when"].status == STATUS_GOOD
    assert result.status == STATUS_GOOD


def test_type_consistency_heuristics() -> None:
    df = pl.DataFrame(
        {
            "mostly_numeric": ["1", "2", "3", "4", "5", "N/A"],
            "valid_mixed": ["1", "2", "A", "B", "C", "D"],
            "all_numeric_text": ["1", "2", "3", "4", "5", "6"],
            "categories": ["red", "green", "blue", "red", "green", "blue"],
        }
    )

    result = compute_dataset_quality(df)

    flagged = result.column_results["mostly_numeric"]
    assert flagged.warnings.potential_mixed_types is True
    assert flagged.status == STATUS_REVIEW

    for name in ("valid_mixed", "all_numeric_text", "categories"):
        column = result.column_results[name]
        assert column.warnings.potential_mixed_types is False
        assert column.status == STATUS_GOOD


# ---------------------------------------------------------------------------
# Status classification and ordering
# ---------------------------------------------------------------------------


def test_status_classification_thresholds() -> None:
    df = pl.DataFrame(
        {
            "good": [1, 2, 3, 4, 5, 6],
            "review_missing": [1, 2, 3, 4, 5, None],
            "poor_half": [1, 2, 3, None, None, None],
            "poor_empty": [None, None, None, None, None, None],
        }
    )

    result = compute_dataset_quality(df)

    assert result.column_results["good"].status == STATUS_GOOD
    assert result.column_results["good"].issues == []
    assert result.column_results["review_missing"].status == STATUS_REVIEW
    assert (
        result.column_results["poor_half"].missing.missing_percentage
        == HIGH_MISSING_THRESHOLD
    )
    assert result.column_results["poor_half"].status == STATUS_POOR
    assert result.column_results["poor_empty"].status == STATUS_POOR
    assert result.status == STATUS_POOR


def test_dataset_status_duplicate_row_thresholds() -> None:
    review_df = pl.DataFrame({"a": [1, 1, 2], "b": ["x", "x", "y"]})
    review_result = compute_dataset_quality(review_df)
    assert review_result.duplicate_rows.total_duplicates == 1
    assert review_result.column_results["a"].status == STATUS_GOOD
    assert review_result.column_results["b"].status == STATUS_GOOD
    assert review_result.status == STATUS_REVIEW

    poor_df = pl.DataFrame(
        {"a": [1, 1, 1, 1, 2, 2], "b": ["x", "x", "x", "x", "y", "y"]}
    )
    poor_result = compute_dataset_quality(poor_df)
    assert poor_result.duplicate_rows.duplicate_percentage == pytest.approx(66.67)
    assert poor_result.column_results["a"].status == STATUS_GOOD
    assert poor_result.column_results["b"].status == STATUS_GOOD
    assert poor_result.status == STATUS_POOR


def test_column_order_is_preserved() -> None:
    df = pl.DataFrame(
        {
            "zeta": [1, 2, 3, 4],
            "alpha": ["a", "b", "c", "d"],
            "middle": [1.0, 2.0, 3.0, 4.0],
        }
    )

    result = compute_dataset_quality(df)

    assert list(result.column_results.keys()) == ["zeta", "alpha", "middle"]
    assert [
        column.column_index for column in result.column_results.values()
    ] == [0, 1, 2]


# ---------------------------------------------------------------------------
# Caching / analyzer
# ---------------------------------------------------------------------------


def test_analyzer_cache_and_invalidation() -> None:
    df1 = pl.DataFrame({"a": [1, 2, 3, 4]})
    df2 = pl.DataFrame({"b": [1, None, 3, 4, 5]})

    analyzer = DataQualityAnalyzer()
    with pytest.raises(ValueError):
        analyzer.analyze()

    analyzer.set_dataframe(df1)
    first = analyzer.analyze()
    assert analyzer.analyze() is first
    assert analyzer.cached_result() is first

    analyzer.invalidate()
    assert analyzer.cached_result() is None
    second = analyzer.analyze()
    assert second is not first

    analyzer.set_dataframe(df2)
    assert analyzer.cached_result() is None
    third = analyzer.analyze()
    assert third.rows == df2.height
    assert list(third.column_results) == ["b"]
    assert third.columns_with_missing == 1

    forced = analyzer.analyze(force=True)
    assert forced is not third

    analyzer.set_dataframe(None)
    with pytest.raises(ValueError):
        analyzer.analyze()


# ---------------------------------------------------------------------------
# Larger dataset
# ---------------------------------------------------------------------------


def test_large_dataset_quality_metrics() -> None:
    n = 100_000
    ids = pl.arange(0, n, eager=True)
    df = pl.DataFrame(
        {
            "id": ids,
            "group": ids % 100,
            "value": ids.cast(pl.Float64) * 0.5,
            "text": [f"item-{i % 1000}" for i in range(n)],
        }
    ).with_columns(
        pl.when(ids % 100 == 0)
        .then(None)
        .otherwise(pl.col("value"))
        .alias("value")
    )

    result = compute_dataset_quality(df)

    assert result.rows == n
    assert result.columns == 4
    assert result.missing_value_summary.total_missing == n // 100
    assert result.column_results["value"].missing.total_missing == n // 100
    assert result.column_results["text"].unique.distinct_count == 1000
    assert result.column_results["group"].unique.distinct_count == 100
    assert result.duplicate_rows.total_duplicates == 0
    assert result.outlier_column_count == 0
    assert result.columns_with_missing == 1
    assert result.column_results["value"].status == STATUS_REVIEW
    # Inspection data remains bounded even for high-cardinality columns.
    assert len(result.column_results["text"].top_values) == 10
