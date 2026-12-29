# DataWave — CSV Inspector & Data Quality (v0.2.0)

A lightweight, traditional desktop application for inspecting CSV files
and assessing data quality. Built with Python,
[PySide6](https://www.qt.io/) (Qt 6), and [Polars](https://pola.rs/).

The application follows a classic open-source desktop aesthetic: menu bar,
toolbar, status bar, dockable side panels, and a central workspace — no
modern web-like conventions.

## Features

- **Open CSV files** via menu (`File > Open CSV`, `Ctrl+O`) or toolbar button.
- **Automatic delimiter detection** (comma, semicolon, tab) and encoding
  fallback (UTF-8, UTF-8 with BOM, Latin-1, CP1252, ISO-8859-1).
- **Interactive data grid** with alternating row colours, column sorting
  headers, and row numbers in the vertical header.
- **Dataset Information panel** (dockable): filename, file size, row/column
  counts, total missing values, and a per-column name/type table.
- **Column Statistics panel** (dockable): per-column summary statistics
  (min/max/mean/median/std-dev for numerics; unique count, most frequent
  value, top-value frequency table for strings).  Statistics are cached and
  computed on a background thread so the GUI stays responsive.
- **Data Quality dashboard** (central workspace page): accessible from
  `View > Data Quality` (`Ctrl+2`) or the toolbar.  It provides four
  overview metric cards, a sortable per-column quality table, and an
  adaptive column inspection panel.  Analysis runs automatically when a
  dataset is loaded, on a background thread, with cached results and a
  manual **Refresh Analysis** action.  Use `View > Data Viewer` (`Ctrl+1`)
  to return to the data grid without losing the current session.
- **Text filtering toolbar**: select a column, enter a case-insensitive
  search term, apply or clear the filter.  Numeric columns can be filtered
  by their textual representation.  The number of matching records is
  displayed.  Filtering always operates on the original (unmodified)
  dataset, so filters never compound.
- **Traditional desktop look** using the Qt Fusion style.

## Data Quality Analysis

The Data Quality dashboard analyses the loaded dataset (the original,
unfiltered DataFrame) using Polars.  The source dataset is never modified
and potential outliers are reported only, never removed.

### Overview cards

| Card | Meaning |
|------|---------|
| **Completeness** | Percentage of all cells (`rows × columns`) that are not null.  Empty or whitespace-only strings are reported separately and do not change this figure.  An empty dataset (zero cells) is shown as 100% complete because it has no missing cells. |
| **Duplicate Rows** | Number of rows that exactly duplicate an earlier row across every column (excess copies beyond the first), plus that count as a percentage of total rows. |
| **Columns with Missing Data** | Number of columns containing at least one null value. |
| **Potential Outliers** | Number of numerical columns containing at least one potential IQR outlier. |

### Column-level metrics and inspection

Selecting a column in the quality table opens the **Column Inspector**,
which adapts to the column's data type.

- **Missing / Missing %**: Null count and its percentage of all rows,
  calculated per column with Polars.  Nulls are handled consistently;
  distinct counts exclude nulls.
- **Unique**: Number of distinct non-null values.  This is not a
  duplicate-row count; repeated individual values are tracked separately
  as *repeated values* in the inspector.
- **Completeness**: Non-null percentage (`100% − Missing %`).
- **Duplicate value frequency**: The inspector shows repeated-value
  occurrences (`non-null values − distinct values`) and the top 10 values
  with counts for non-numerical columns.
- **Constant columns**: A column with exactly one distinct non-null value.
  A completely null column is classified as **empty**, not constant.
- **Empty and whitespace-only strings**: For string columns, a separate
  diagnostic counts values that are exactly `""` or contain only
  whitespace.  These are reported in the inspector and status checks but
  are never silently changed or folded into the primary null counts.
- **Numerical inspection**: Minimum, maximum, mean and median are computed
  on finite, non-null values.  Non-finite values (NaN, `+inf`, `-inf`) are
  counted separately and excluded from statistics and outlier detection.
- **Potential outliers (IQR method)**:
  `IQR = Q3 − Q1`, `lower = Q1 − 1.5 × IQR`, `upper = Q3 + 1.5 × IQR`.
  Values strictly below the lower bound or above the upper bound are
  flagged; values equal to a bound are not.  Quartiles use linear
  interpolation.  At least 4 finite observations are required; otherwise
  outlier detection is reported as not applicable.  When IQR is zero the
  bounds collapse to the shared quartile value, so any differing value
  falls outside the bounds.  Outlier count and percentage are relative to
  the finite observations considered.
- **Type consistency**: Reports generic `Object` dtypes and string columns
  that are mostly numeric (at least 80% numeric-like) but contain some
  non-numeric values (at least 5 non-empty values required).  Ordinary
  mixed categorical data is not flagged.

### Status classification

Statuses are heuristic assessments based on transparent thresholds; a
**Good** status means no configured issue was detected, not that the
dataset is objectively correct.

| Status | Column rule | Dataset rule |
|--------|-------------|--------------|
| **Good** | No detected issues. | No Poor columns, no Review columns, and no duplicate rows. |
| **Review** | Any missing value (below 50%), constant column, potential outlier, empty/whitespace-only string, non-finite numerical value, or possible type inconsistency. | Any Review column or at least one duplicate row (unless Poor applies). |
| **Poor** | Completely empty column (all null while rows exist) or missing percentage ≥ 50%. | Any Poor column or more than 50% duplicate rows. |

### Dashboard behaviour

- Analysis runs automatically when a CSV is loaded and uses the existing
  `QThread` worker architecture; the loading state is shown while work is
  in progress and duplicate requests are ignored.
- Results are cached by `DataQualityAnalyzer` and invalidated when a new
  dataset is loaded.  **Refresh Analysis** discards the cache and
  recomputes.
- Errors are shown in a dedicated error state with a **Try Again** button;
  the application keeps running.
- An empty state is displayed when no dataset is loaded.

## Screenshots

> **Screenshot placeholder** — add a capture of the Data Quality dashboard
> here in a future update (`docs/screenshots/data-quality-dashboard.png`).

## Dependencies

| Package | Minimum version | License |
|---------|----------------|---------|
| PySide6 | 6.6.0 | LGPL-3.0-only / GPL-2.0-only / GPL-3.0-only (commercial alternative available) |
| polars | 1.0.0 | MIT |

No new runtime dependencies were introduced for the Data Quality feature.
The test suite uses `pytest` as a development-only dependency.

See `THIRD_PARTY_NOTICES.md` for full license texts and compliance
obligations.

## Installation

```bash
# Clone the repository
git clone https://github.com/HadiFaheemFarooqi/DataWave.git
cd DataWave

# Create and activate a virtual environment (recommended)
python -m venv .venv
# On Windows:
.venv\\Scripts\\Activate.ps1
# On macOS/Linux:
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

## Running

```bash
python -m csv_inspector.app
```

Or run the entry point directly:

```bash
python main.py
```

## Usage

1. Launch the application.
2. Click **Open CSV** (or press `Ctrl+O`) and select a CSV file.
3. The data grid, dataset information panel, and column statistics panel
   populate automatically.  The filter toolbar appears above the grid.
4. To filter: choose a column from the dropdown, type a search term, and
   click **Apply Filter** (or press Enter).  Click **Clear Filter** to
   restore the full dataset.
5. Switch to **Data Quality** via `View > Data Quality`, `Ctrl+2`, or the
   toolbar to inspect the automatically generated quality assessment.
   Click a column row to inspect it; click **Refresh Analysis** to
   recompute.  Use `View > Data Viewer` or `Ctrl+1` to return to the grid.
6. Dock/undock the side panels via the **View** menu.

## Testing

```bash
# Run the full test suite (development dependency: pytest)
python -m pytest tests -q

# Existing standalone headless GUI smoke test
python tests/smoke_gui_filtering.py
```

## Known Limitations

- **File loading runs on a background thread**, but filtering and the
  initial table render occur on the GUI thread.  For extremely large files
  (many millions of rows) there may be a brief pause when the table view
  is first populated or when a filter is applied.
- **Statistics are computed per-column on demand.**  Selecting a column
  with very high cardinality (many unique string values) triggers a
  frequency-count computation; only the top 20 values are displayed.
- **Data quality statuses are heuristics**, not guarantees of correctness.
  Thresholds are documented in the README and in the UI tooltips.
- **Whitespace diagnostics apply to string values that remain in the
  file.**  Polars' CSV reader treats empty fields as null, so an empty
  CSV field is counted as missing while a field containing only spaces is
  reported by the separate whitespace diagnostic.
- **Top value tables are capped at 10 entries** per column for readability;
  counts and unique metrics always cover the full column.
- **No editing** — the data grid is read-only.
- **No export** — there is no "save filtered data as CSV" feature yet.
- **Duplicate column names** in the source CSV are renamed by Polars to
  unique names automatically; no warning is shown.

## Project Structure

```
csv_inspector/
  __init__.py        Package metadata and version
  app.py             QApplication bootstrap and entry point
  window.py          Main window, menu/toolbar/status bar, central
                     viewer/Data Quality stack, filter panel, load worker
  column_statistics_panel.py  Dockable statistics panel (background computation)
  dataset_info_panel.py       Dockable dataset information panel
  data_quality_panel.py       Data Quality dashboard (cards, table, inspector)
  core/
    __init__.py
    async_workers.py   QThread worker classes (CSV load, statistics, quality)
    csv_loader.py      CSV loading with delimiter/encoding detection
    dataframe_model.py Read-only QAbstractTableModel backed by Polars
    column_statistics.py Per-column summary statistics (cached)
    data_quality.py    Data quality metrics, status rules and analyzer cache
    filtering.py       Case-insensitive text filter engine
tests/
  test_filtering.py            Unit tests for the filter engine
  test_data_quality.py         Unit tests for data quality calculations
  test_data_quality_gui.py     Headless GUI tests for the dashboard
  smoke_gui_filtering.py       Headless GUI smoke test
  bench_performance.py         Performance benchmark
resources/
  icon.png             Application icon
```
## Download

**[Download DataWave for Windows](https://github.com/HadiFaheemFarooqi/DataWave/releases/latest)**

Download the latest release, extract the ZIP archive, and run `DataWave.exe`. No Python installation is required.

## License

DataWave's own source code is licensed under the MIT License (see `LICENSE`).
Third-party components are distributed under their own licenses.  PySide6 and
its sub-packages are licensed under LGPL-3.0-only OR GPL-2.0-only OR
GPL-3.0-only.  Polars and its runtime packages are licensed under the MIT
License.  See `THIRD_PARTY_NOTICES.md` for full license texts, copyright
notices, and LGPL compliance obligations.

The application icon (`resources/icon.png`) is an original work created by
Hadi Faheem Farooqi and is licensed under the MIT License.
