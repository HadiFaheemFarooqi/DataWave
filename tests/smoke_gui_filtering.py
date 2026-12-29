"""Headless smoke test for the filter panel integration.

Requires no display; uses Qt's offscreen platform.
"""

from __future__ import annotations

import csv
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# Ensure the project root is importable when run as a script.
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication  # noqa: E402

from csv_inspector.window import MainWindow  # noqa: E402


def write_sample_csv() -> str:
    path = os.path.join(tempfile.gettempdir(), "datawave_smoke.csv")
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["name", "city", "age"])
        writer.writerow(["Alice", "New York", "30"])
        writer.writerow(["Bob", "Yorkshire", "25"])
        writer.writerow(["alice", "Paris", "30"])
        writer.writerow(["ALICE", "York", "30"])
        writer.writerow(["Bob", "Newark", "25"])
        writer.writerow(["Dana", None, "40"])
    return path


def main() -> None:
    app = QApplication([])  # noqa: QApplication must exist before widgets

    window = MainWindow()
    window.show()

    csv_path = write_sample_csv()
    # Load synchronously via the core loader, then simulate the worker
    # result slot (which runs on the GUI thread in production).
    from csv_inspector.core.csv_loader import load_csv  # noqa: E402
    df = load_csv(csv_path)
    window._on_csv_loaded(df, csv_path)

    assert window._dataframe is not None
    assert window._dataframe.height == 6

    # Filter panel should now be visible and enabled.
    assert window._filter_panel is not None
    assert window._filter_panel.isVisible()
    assert window._filter_column_combo is not None
    assert window._filter_column_combo.count() == 3

    # Select column "name", enter "alice", apply.
    window._filter_column_combo.setCurrentText("name")
    window._filter_search_edit.setText("alice")
    window._on_apply_filter()

    model = window._table_model
    assert model is not None
    assert model.rowCount() == 3, model.rowCount()
    assert window._filter_engine.is_filtered
    assert window._filter_engine.match_count == 3
    assert "3 of 6" in window._filter_count_label.text()

    # Original DataFrame is unchanged.
    assert window._dataframe.height == 6

    # Filtering again operates on the original: switch column to "city",
    # term "York" -> matches New York, Yorkshire, York (3 rows).
    window._filter_column_combo.setCurrentText("city")
    window._filter_search_edit.setText("York")
    window._on_apply_filter()
    assert model.rowCount() == 3, model.rowCount()

    # Clear filter -> back to all 6 rows.
    window._on_clear_filter()
    assert model.rowCount() == 6
    assert not window._filter_engine.is_filtered
    assert window._filter_count_label.text() == ""

    # Load another dataset -> filter state resets.
    second_csv = os.path.join(tempfile.gettempdir(), "datawave_smoke2.csv")
    with open(second_csv, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["name", "city", "age"])
        writer.writerow(["Carol", "Oslo", "33"])
    df2 = load_csv(second_csv)
    window._on_csv_loaded(df2, second_csv)
    assert window._dataframe.height == 1
    assert not window._filter_engine.is_filtered
    assert window._table_model.rowCount() == 1

    # Filtering works on the newly loaded dataset.
    window._filter_column_combo.setCurrentText("name")
    window._filter_search_edit.setText("Carol")
    window._on_apply_filter()
    assert window._table_model.rowCount() == 1
    assert window._filter_engine.match_count == 1

    window._on_clear_filter()
    assert window._table_model.rowCount() == 1
    assert not window._filter_engine.is_filtered

    # Clean up temp files.
    os.remove(csv_path)
    os.remove(second_csv)

    window.close()
    app.quit()
    print("GUI smoke test passed")


if __name__ == "__main__":
    main()