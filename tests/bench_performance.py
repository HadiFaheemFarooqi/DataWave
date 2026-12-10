"""Performance benchmark for CSV Inspector.

Generates progressively larger CSV datasets and measures:
  - File loading time
  - Memory consumption
  - Statistics calculation time
  - Filtering time

Run with:  python -m tests.bench_performance
"""

from __future__ import annotations

import gc
import os
import sys
import tempfile
import time
from pathlib import Path

import polars as pl

# Ensure the project root is importable when run as a script.
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from csv_inspector.core.csv_loader import load_csv  # noqa: E402
from csv_inspector.core.column_statistics import ColumnStatistics  # noqa: E402
from csv_inspector.core.filtering import DataFrameFilter  # noqa: E402

try:
    import tracemalloc

    TRACEMALLOC = True
except ImportError:  # pragma: no cover
    TRACEMALLOC = False


def human_bytes(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def make_csv(path: str, rows: int, cols: int) -> None:
    """Generate a CSV with mixed string/numeric data."""
    import random

    random.seed(42)
    names = ["Alice", "Bob", "Carol", "Dan", "Eve", "Frank", "Grace", None]
    cities = ["New York", "Yorkshire", "Paris", "Oslo", "Tokyo", None]
    with open(path, "w", newline="", encoding="utf-8") as f:
        f.write("name,city,age,score\n")
        for _ in range(rows):
            f.write(
                f"{random.choice(names)},{random.choice(cities)},"
                f"{random.randint(18, 80)},{random.uniform(0, 100):.2f}\n"
            )


def benchmark() -> None:
    tmpdir = tempfile.mkdtemp(prefix="datawave_bench_")
    sizes = [1_000, 10_000, 100_000, 500_000]

    print(f"{'Rows':>8} | {'Load(s)':>8} | {'Mem(MB)':>8} | "
          f"{'Stats(s)':>8} | {'Filter(s)':>9}")
    print("-" * 50)

    for rows in sizes:
        path = os.path.join(tmpdir, f"bench_{rows}.csv")
        make_csv(path, rows, 4)
        file_size = os.path.getsize(path)

        # --- Load timing ---
        gc.collect()
        if TRACEMALLOC:
            tracemalloc.start()
        t0 = time.perf_counter()
        df = load_csv(path)
        load_s = time.perf_counter() - t0
        if TRACEMALLOC:
            current, peak = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            mem_mb = peak / (1024 * 1024)
        else:
            mem_mb = 0.0

        # --- Stats timing ---
        engine = ColumnStatistics()
        engine.set_dataframe(df)
        t0 = time.perf_counter()
        for col in df.columns:
            engine.get_stats(col)
        stats_s = time.perf_counter() - t0

        # --- Filter timing ---
        filt = DataFrameFilter(df)
        t0 = time.perf_counter()
        filt.apply("name", "ali")
        filter_s = time.perf_counter() - t0

        print(f"{rows:>8} | {load_s:>8.3f} | {mem_mb:>8.1f} | "
              f"{stats_s:>8.3f} | {filter_s:>9.4f}  ({human_bytes(file_size)})")

        # Clean up large frame to keep memory pressure low between sizes.
        del df, engine, filt
        gc.collect()

    # Cleanup temp files.
    import shutil
    shutil.rmtree(tmpdir, ignore_errors=True)


if __name__ == "__main__":
    benchmark()