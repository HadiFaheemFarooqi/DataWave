"""CSV loading module for CSV Inspector.

Provides pure, GUI-free logic for loading CSV files into Polars DataFrames.
Supports comma, semicolon, and tab delimiters; UTF-8 and common alternative
encodings; empty files; malformed CSVs; and duplicate column names.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import polars as pl


class CSVLoadError(Exception):
    """Raised when a CSV file cannot be loaded or parsed."""

    pass


# Candidate delimiters, ordered by likelihood.
_DELIMITERS = [",", ";", "\t"]

# Candidate encodings, ordered by preference.
_ENCODINGS = ["utf-8", "utf-8-sig", "latin-1", "cp1252", "iso-8859-1"]


def detect_delimiter(
    file_path: str, encodings: Optional[list[str]] = None
) -> str:
    """Detect the delimiter used in a CSV file.

    Reads the first several non-empty lines and scores each candidate
    delimiter by how consistently it appears across those lines.  The
    delimiter with the highest score is returned.
    """
    if encodings is None:
        encodings = _ENCODINGS

    raw_lines: Optional[list[str]] = None
    for encoding in encodings:
        try:
            with open(file_path, "r", encoding=encoding) as f:
                raw_lines = [f.readline().rstrip("\n\r") for _ in range(10)]
            break
        except UnicodeDecodeError:
            continue
        except OSError:
            return ","

    if raw_lines is None:
        return ","

    non_empty = [line for line in raw_lines if line.strip()]
    if not non_empty:
        return ","

    best_delimiter = ","
    best_score = -1.0

    for delim in _DELIMITERS:
        counts = [line.count(delim) for line in non_empty if line]
        if not counts:
            continue
        unique_counts = set(counts)
        consistency = len(unique_counts)
        avg_count = sum(counts) / len(counts)
        # Prefer delimiters that appear frequently and consistently.
        score = avg_count / (consistency + 1)
        if score > best_score:
            best_score = score
            best_delimiter = delim

    return best_delimiter


def _read_header(
    file_path: str, delimiter: str, encoding: str
) -> Optional[list[str]]:
    """Read the header row to check for duplicate column names."""
    try:
        with open(file_path, "r", encoding=encoding) as f:
            header = f.readline()
            if not header:
                return None
            return header.rstrip("\n\r").split(delimiter)
    except Exception:
        return None


def load_csv(file_path: str) -> pl.DataFrame:
    """Load a CSV file into a Polars DataFrame.

    Supports comma, semicolon, and tab delimiters.  Attempts UTF-8 first,
    then falls back to common alternative encodings.  Empty files and
    malformed CSVs produce a :class:`CSVLoadError` with a descriptive
    message.  Duplicate column names are detected; Polars automatically
    renames them to unique names, which is the safe handling.

    Args:
        file_path: Path to the CSV file.

    Returns:
        A Polars DataFrame containing the parsed CSV data.

    Raises:
        FileNotFoundError: If the file does not exist.
        CSVLoadError: If the file is empty or cannot be parsed.
    """
    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    if path.stat().st_size == 0:
        raise CSVLoadError("The file is empty.")

    delimiter = detect_delimiter(file_path)

    last_error: Optional[Exception] = None
    selected_encoding: Optional[str] = None

    for encoding in _ENCODINGS:
        try:
            df = pl.read_csv(
                file_path,
                separator=delimiter,
                encoding=encoding,
                try_parse_dates=False,
                infer_schema_length=1000,
            )
            selected_encoding = encoding
            break
        except UnicodeDecodeError as exc:
            last_error = exc
            continue
        except Exception as exc:
            last_error = exc
            # Structural errors (bad delimiter, malformed rows) will not
            # change with a different encoding, so stop trying.
            break

    if selected_encoding is None:
        raise CSVLoadError(
            f"Could not read the file with any supported encoding. "
            f"Last error: {last_error}"
        )

    # Detect duplicate column names in the raw header for reporting.
    original_header = _read_header(file_path, delimiter, selected_encoding)
    if original_header is not None:
        seen: set[str] = set()
        duplicates = [name for name in original_header if name in seen or seen.add(name)]
        if duplicates:
            # Polars has already renamed duplicates to unique names.
            # This is noted here; no UI action is taken at this layer.
            pass

    return df