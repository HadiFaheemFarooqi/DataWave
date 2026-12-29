"""Headless GUI tests for the Data Quality dashboard integration.

Uses Qt's offscreen platform so no display is required.
"""

from __future__ import annotations

import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import polars as pl
import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from csv_inspector.core.csv_loader import load_csv
from csv_inspector.data_quality_panel import DataQualityPanel
from csv_inspector.window import MainWindow


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


def _wait_until(app: QApplication, predicate, timeout: float = 8.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.005)
    return False


def _sample_frame() -> pl.DataFrame:
    return pl.DataFrame(
        {
            "name": ["Alice", "Bob", "Carol", "Dana"],
            "age": [30, 25, None, 40],
            "score": [1.0, 2.0, 3.0, 100.0],
            "category": ["x", "y", "x", "z"],
        }
    )


def test_panel_empty_state(qapp: QApplication) -> None:
    panel = DataQualityPanel()
    assert panel._state_stack.currentIndex() == 0
    assert not panel._refresh_button.isEnabled()
    assert panel._table.rowCount() == 0

    panel.set_dataset(None)
    assert panel._state_stack.currentIndex() == 0
    panel.shutdown()


def test_automatic_analysis_cards_table_and_inspection(
    qapp: QApplication,
) -> None:
    panel = DataQualityPanel()
    panel.show()
    panel.set_dataset(_sample_frame(), "sample.csv")

    # Loading state is shown immediately while the worker runs.
    assert panel._state_stack.currentIndex() == 1
    assert not panel._refresh_button.isEnabled()

    assert _wait_until(
        qapp, lambda: panel._thread is None and panel._result is not None
    )
    assert panel._state_stack.currentIndex() == 3

    # Overview cards.
    assert panel._card_values["completeness"].text() == "93.8%"
    assert panel._card_values["duplicates"].text() == "0"
    assert panel._card_values["missing_columns"].text() == "1"
    assert panel._card_values["outliers"].text() == "1"
    assert "15 of 16 cells" in panel._card_subtitles["completeness"].text()
    assert panel._overall_label.text() == "Overall: Review"

    # Column table: original order preserved by default.
    assert panel._table.columnCount() == 7
    assert panel._table.rowCount() == 4
    assert [
        panel._table.item(row, 0).text() for row in range(4)
    ] == ["name", "age", "score", "category"]

    # Missing and status cells for the "age" column.
    assert panel._table.item(1, 2).text() == "1"
    assert panel._table.item(1, 3).text() == "25.0%"
    assert panel._table.item(1, 4).text() == "3"
    assert panel._table.item(1, 5).text() == "75.0%"
    assert panel._table.item(1, 6).text() == "Review"
    # Problematic row gets a subtle tint; a Good row does not.
    assert panel._table.item(1, 0).background().color().name() == "#fff8e1"
    assert panel._table.item(3, 0).background().style() == Qt.BrushStyle.NoBrush

    # Sorting by a numeric column works; clicking back/selecting still maps
    # to the right column because the column name is stored on the item.
    panel._table.sortItems(2, Qt.SortOrder.DescendingOrder)
    assert panel._table.item(0, 0).text() == "age"
    panel._table.sortItems(0, Qt.SortOrder.AscendingOrder)
    assert panel._table.item(0, 0).text() == "age"

    # Numeric column inspection.
    assert panel.select_column("age")
    assert not panel._inspector_body.isHidden()
    assert panel._inspect_name.text() == "age"
    assert "Int64" in panel._inspect_type.text()
    assert panel._inspect_status.text() == "Review"
    assert panel._inspection_rows["missing"][1].text() == "1 (25.0%)"
    assert panel._inspection_rows["unique"][1].text() == "3"
    assert panel._inspection_rows["min"][1].text() == "25"
    assert panel._inspection_rows["max"][1].text() == "40"
    assert panel._inspection_rows["median"][1].text() == "30"
    assert panel._inspection_rows["mean"][1].text() == "31.6667"
    # Only 3 finite values: outlier detection reports insufficient data.
    assert "Not enough observations" in panel._inspection_rows["outliers"][1].text()
    assert panel._inspection_rows["min"][0].isVisible()
    assert not panel._inspection_rows["most_frequent"][0].isVisible()
    assert panel._freq_table.isHidden()

    # Categorical column inspection adapts to the data type.
    assert panel.select_column("category")
    assert panel._inspect_name.text() == "category"
    assert panel._inspection_rows["most_frequent"][1].text() == "x (2×)"
    assert not panel._inspection_rows["min"][0].isVisible()
    assert not panel._freq_table.isHidden()
    assert panel._freq_table.rowCount() == 3

    # Refresh discards cache and re-runs analysis (duplicate requests ignored).
    first_result = panel._result
    panel.refresh()
    assert panel._state_stack.currentIndex() == 1
    assert not panel._refresh_button.isEnabled()
    generation = panel._generation
    panel.refresh()  # ignored while a worker is active
    assert panel._generation == generation
    assert _wait_until(
        qapp,
        lambda: panel._thread is None
        and panel._result is not None
        and panel._result is not first_result,
    )
    assert panel._state_stack.currentIndex() == 3

    panel.shutdown()
    panel.close()


def test_worker_error_shows_error_state(
    qapp: QApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    import csv_inspector.core.data_quality as dq

    def failing_analysis(df):  # pragma: no cover - invoked in worker
        raise RuntimeError("synthetic analysis failure")

    monkeypatch.setattr(dq, "compute_dataset_quality", failing_analysis)

    panel = DataQualityPanel()
    panel.set_dataset(pl.DataFrame({"a": [1, 2, 3]}), "broken.csv")

    assert _wait_until(
        qapp,
        lambda: panel._thread is None
        and panel._state_stack.currentIndex() == 2,
    )
    assert "synthetic analysis failure" in panel._error_message.text()
    assert panel._refresh_button.isEnabled()
    assert panel._retry_button.isEnabled()
    panel.shutdown()


def test_main_window_navigation_and_auto_analysis(
    qapp: QApplication, tmp_path
) -> None:
    window = MainWindow()
    window.show()

    # Default page is the existing dataset viewer.
    assert window._central_stack.currentIndex() == 0
    assert window._viewer_action.isChecked()
    assert not window._quality_action.isChecked()

    # Data Quality is reachable even before loading a dataset.
    window.show_data_quality()
    assert window._central_stack.currentIndex() == 1
    assert window._quality_action.isChecked()
    assert not window._viewer_action.isChecked()
    assert window._quality_panel._state_stack.currentIndex() == 0
    window.show_data_viewer()
    assert window._central_stack.currentIndex() == 0

    csv_path = tmp_path / "quality_sample.csv"
    csv_path.write_text(
        "name,city,age,score\n"
        "Alice,New York,30,1.0\n"
        "Bob,Yorkshire,25,2.0\n"
        "Alice,New York,30,3.0\n"
        ",Paris,,4.0\n"
        "Dana, ,40,100.0\n",
        encoding="utf-8",
    )
    df = load_csv(str(csv_path))
    window._on_csv_loaded(df, str(csv_path))

    # Loading a dataset starts quality analysis automatically.
    panel = window._quality_panel
    assert panel._analyzer.dataframe is df
    assert _wait_until(
        qapp, lambda: panel._thread is None and panel._result is not None
    )

    # Viewer state remains intact, including the loaded table model.
    assert window._central_stack.currentIndex() == 0
    assert window._table_model is not None
    assert window._table_model.rowCount() == df.height
    assert window._filter_panel.isVisible()

    # Navigate to Data Quality and back without losing the session.
    window.show_data_quality()
    assert window._central_stack.currentIndex() == 1
    assert panel._table.rowCount() == df.width
    assert panel._card_values["duplicates"].text() == "0"
    # The whitespace-only city value is reported separately, not as null.
    assert panel._table.item(1, 2).text() == "0"

    window.show_data_viewer()
    assert window._central_stack.currentIndex() == 0
    assert window._viewer_action.isChecked()
    assert window._table_model.rowCount() == df.height

    # A replacement dataset invalidates previous results and re-analyses.
    second_df = pl.DataFrame({"x": [1, 2], "y": ["a", "b"]})
    window._on_csv_loaded(second_df, str(csv_path))
    assert _wait_until(
        qapp,
        lambda: panel._thread is None
        and panel._result is not None
        and panel._result.rows == 2,
    )
    assert panel._table.rowCount() == 2

    window.close()
    window.deleteLater()
    qapp.processEvents()
