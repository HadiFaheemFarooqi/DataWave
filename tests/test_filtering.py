"""Tests for the text-based filtering logic.

Covers matching records, no matching records, empty search terms,
case-insensitive matching, clearing filters, filtering numeric columns
by their textual representation, and filtering after loading another
dataset.
"""

from __future__ import annotations

import polars as pl
import pytest

from csv_inspector.core.filtering import DataFrameFilter


@pytest.fixture
def dataframe() -> pl.DataFrame:
    return pl.DataFrame(
        {
            "name": ["Alice", "Bob", "alice", "ALICE", "Bob", None],
            "city": ["New York", "Yorkshire", "Newark", "Paris", "York", None],
            "age": [30, 25, 30, 30, 25, 40],
        }
    )


def test_matching_records(dataframe: pl.DataFrame) -> None:
    """Filtering returns only rows whose column contains the term."""
    engine = DataFrameFilter(dataframe)
    result = engine.apply("name", "alice")

    assert engine.is_filtered
    assert engine.match_count == 3
    assert result.height == 3
    assert result["name"].to_list() == ["Alice", "alice", "ALICE"]


def test_no_matching_records(dataframe: pl.DataFrame) -> None:
    """A term that matches nothing yields an empty frame."""
    engine = DataFrameFilter(dataframe)
    result = engine.apply("name", "zzz")

    assert engine.is_filtered
    assert engine.match_count == 0
    assert result.height == 0
    assert result.columns == dataframe.columns


def test_empty_search_term_clears_filter(dataframe: pl.DataFrame) -> None:
    """An empty search term clears the filter and shows all rows."""
    engine = DataFrameFilter(dataframe)
    engine.apply("name", "alice")
    assert engine.is_filtered

    result = engine.apply("name", "")

    assert not engine.is_filtered
    assert engine.match_count == 0
    assert result is dataframe
    assert result.height == dataframe.height


def test_clear_removes_filter(dataframe: pl.DataFrame) -> None:
    """clear() removes the active filter."""
    engine = DataFrameFilter(dataframe)
    engine.apply("name", "alice")
    assert engine.is_filtered

    engine.clear()

    assert not engine.is_filtered
    assert engine.match_count == 0
    assert engine.column is None
    assert engine.term == ""
    assert engine.filtered_dataframe is None


def test_case_insensitive_matching(dataframe: pl.DataFrame) -> None:
    """Matching ignores case on both the column values and the term."""
    engine = DataFrameFilter(dataframe)

    lower_result = engine.apply("name", "ALICE")
    assert lower_result.height == 3

    engine.apply("name", "alice")
    assert engine.match_count == 3

    engine.apply("name", "BoB")
    assert engine.match_count == 2


def test_null_values_never_match(dataframe: pl.DataFrame) -> None:
    """Null values in the searched column are excluded from results."""
    engine = DataFrameFilter(dataframe)
    result = engine.apply("city", "York")

    # "York" is contained in "New York", "Yorkshire", and "York".
    assert engine.match_count == 3
    assert result["city"].to_list() == ["New York", "Yorkshire", "York"]
    assert None not in result["city"].to_list()


def test_numeric_column_filtered_by_textual_representation(
    dataframe: pl.DataFrame,
) -> None:
    """Numeric columns can be filtered by their text rendering."""
    engine = DataFrameFilter(dataframe)
    result = engine.apply("age", "3")

    # Three rows have age 30, whose textual representation contains "3".
    assert engine.match_count == 3
    assert result["age"].to_list() == [30, 30, 30]


def test_filter_always_operates_on_original_dataset(dataframe: pl.DataFrame) -> None:
    """A second filter is applied to the original data, not the previous
    result, so filters do not compound."""
    engine = DataFrameFilter(dataframe)
    engine.apply("name", "alice")  # 3 rows from the full dataset
    assert engine.match_count == 3

    # "Paris" does not appear in the previous (alice) result; if the
    # second filter operated on that result it would be empty.
    engine.apply("city", "Paris")
    assert engine.match_count == 1
    assert engine.filtered_dataframe["city"].to_list() == ["Paris"]


def test_filtering_after_loading_another_dataset() -> None:
    """Replacing the DataFrame clears the old filter; the new dataset
    can be filtered independently."""
    first = pl.DataFrame({"name": ["Alice", "Bob"], "value": [1, 2]})
    second = pl.DataFrame({"name": ["Carol", "Dan"], "value": [3, 4]})

    engine = DataFrameFilter(first)
    engine.apply("name", "Ali")
    assert engine.is_filtered
    assert engine.match_count == 1

    engine.set_dataframe(second)
    assert not engine.is_filtered
    assert engine.match_count == 0
    assert engine.columns() == ["name", "value"]

    result = engine.apply("name", "Dan")
    assert engine.match_count == 1
    assert result["name"].to_list() == ["Dan"]


def test_unknown_column_raises(dataframe: pl.DataFrame) -> None:
    engine = DataFrameFilter(dataframe)
    with pytest.raises(ValueError):
        engine.apply("nonexistent", "alice")


def test_no_dataset_raises() -> None:
    engine = DataFrameFilter()
    with pytest.raises(ValueError):
        engine.apply("name", "alice")


