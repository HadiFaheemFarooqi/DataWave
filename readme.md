# DataWave — CSV Inspector

A lightweight, traditional desktop application for inspecting CSV files.
Built with Python, [PySide6](https://www.qt.io/) (Qt 6), and [Polars](https://pola.rs/).

The application follows a classic open-source desktop aesthetic: menu bar,
toolbar, status bar, dockable side panels, and a central data grid — no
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
- **Text filtering toolbar**: select a column, enter a case-insensitive
  search term, apply or clear the filter.  Numeric columns can be filtered
  by their textual representation.  The number of matching records is
  displayed.  Filtering always operates on the original (unmodified)
  dataset, so filters never compound.
- **Traditional desktop look** using the Qt Fusion style.

## Dependencies

| Package | Minimum version | License |
|---------|----------------|---------|
| PySide6 | 6.6.0 | LGPL-3.0-only / GPL-2.0-only / GPL-3.0-only (commercial alternative available) |
| polars | 1.0.0 | MIT |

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
5. Dock/undock the side panels via the **View** menu.

## Known Limitations

- **File loading runs on a background thread**, but filtering and the
  initial table render occur on the GUI thread.  For extremely large files
  (many millions of rows) there may be a brief pause when the table view
  is first populated or when a filter is applied.
- **Statistics are computed per-column on demand.**  Selecting a column
  with very high cardinality (many unique string values) triggers a
  frequency-count computation; only the top 20 values are displayed.
- **No editing** — the data grid is read-only.
- **No export** — there is no "save filtered data as CSV" feature yet.
- **Duplicate column names** in the source CSV are renamed by Polars to
  unique names automatically; no warning is shown.

## Project Structure

```
csv_inspector/
  __init__.py        Package metadata and version
  app.py             QApplication bootstrap and entry point
  window.py          Main window, menu/toolbar/status bar, filter panel,
                     background load worker
  column_statistics_panel.py  Dockable statistics panel (background computation)
  dataset_info_panel.py       Dockable dataset information panel
  core/
    __init__.py
    async_workers.py   QThread worker classes (CSV load, statistics)
    csv_loader.py      CSV loading with delimiter/encoding detection
    dataframe_model.py Read-only QAbstractTableModel backed by Polars
    column_statistics.py Per-column summary statistics (cached)
    filtering.py       Case-insensitive text filter engine
tests/
  test_filtering.py        Unit tests for the filter engine
  smoke_gui_filtering.py   Headless GUI smoke test
  bench_performance.py     Performance benchmark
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
