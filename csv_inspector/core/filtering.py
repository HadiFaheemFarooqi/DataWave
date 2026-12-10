"""Text-based filtering for CSV Inspector.

Provides pure, GUI-free logic for filtering a Polars DataFrame by a
text search term within a single column.

The original (backing) DataFrame is never modified.  Every filter
operation is applied directly to the original DataFrame, never to the
result of a previous filter, so filters cannot compound or drift and no
unnecessary DataFrame copies are made.
"""

from __future__ import annotations

import polars as pl


class DataFrameFilter:
    """Case-insensitive text filter for a single column of a DataFrame.

    The filter holds a reference to the original DataFrame without
    copying it.  :meth:`apply` returns a new DataFrame containing only
    the rows of the original DataFrame whose textual representation in
    the selected column contains the search term.

    Numeric columns are supported by casting their values to strings
    before matching, so they can be filtered by their textual
    representation.
    """

    def __init__(self, dataframe: pl.DataFrame | None = None) -> None:
        self._dataframe: pl.DataFrame | None = dataframe
        self._column: str | None = None
        self._term: str = ""
        self._filtered: pl.DataFrame | None = None

    # ------------------------------------------------------------------
    # State
    # ------------------------------------------------------------------

    @property
    def dataframe(self) -> pl.DataFrame | None:
        """The original (unfiltered) DataFrame, or ``None``."""
        return self._dataframe

    @property
    def filtered_dataframe(self) -> pl.DataFrame | None:
        """The most recent filtered result, or ``None`` when unfiltered."""
        return self._filtered

    @property
    def is_filtered(self) -> bool:
        """``True`` if a filter is currently applied."""
        return self._filtered is not None

    @property
    def column(self) -> str | None:
        """The column the current filter is applied to."""
        return self._column

    @property
    def term(self) -> str:
        """The current search term."""
        return self._term

    @property
    def match_count(self) -> int:
        """Number of rows matching the current filter."""
        if self._filtered is None:
            return 0
        return self._filtered.height

    def columns(self) -> list[str]:
        """Return the column names of the original DataFrame."""
        if self._dataframe is None:
            return []
        return list(self._dataframe.columns)

    # ------------------------------------------------------------------
    # Filtering
    # ------------------------------------------------------------------

    def set_dataframe(self, dataframe: pl.DataFrame | None) -> None:
        """Replace the backing DataFrame and clear any active filter."""
        self._dataframe = dataframe
        self._clear_filtered()

    def apply(self, column_name: str, search_term: str) -> pl.DataFrame:
        """Filter the original DataFrame and return matching rows.

        The match is case-insensitive and treats the search term as
        literal text (no regular expression syntax).  Null values never
        match.  An empty search term clears the active filter and
        returns the original DataFrame unchanged.

        The original DataFrame is never modified; filtering always
        operates on it directly, never on a previously filtered result.

        Args:
            column_name: Column to search in.
            search_term: Text to look for.

        Returns:
            A new DataFrame with the matching rows of the original
            DataFrame.

        Raises:
            ValueError: If no DataFrame is set or the column is missing.
        """
        if self._dataframe is None:
            raise ValueError("No dataset has been loaded.")

        if column_name not in self._dataframe.columns:
            raise ValueError(f"Unknown column: {column_name!r}")

        # An empty term means "show everything": clear the filter rather
        # than matching every row.
        if not search_term:
            self._clear_filtered()
            return self._dataframe

        # Cast to Utf8 so numeric columns can be matched by their
        # textual representation.  Lower-case both sides for a
        # case-insensitive literal substring match.
        mask = (
            pl.col(column_name)
            .cast(pl.Utf8)
            .str.to_lowercase()
            .str.contains(search_term.lower(), literal=True)
        )

        self._filtered = self._dataframe.filter(mask)
        self._column = column_name
        self._term = search_term
        return self._filtered

    def clear(self) -> None:
        """Remove any active filter."""
        self._clear_filtered()
        self._column = None
        self._term = ""

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    def _clear_filtered(self) -> None:
        self._filtered = None